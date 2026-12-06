#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""创新任务：书房、客厅有序巡检及归位，途中支持记物／寻物、灯控。"""
from __future__ import unicode_literals

import copy
import json
import math
import os
import re
import threading
import time
try:
    import Queue as queue
except ImportError:
    import queue

import actionlib
import requests
import rospkg
import rospy
from actionlib_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseWithCovarianceStamped
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from std_msgs.msg import Bool, String, Int8

from carebot_navigation.innovation_memory import (GoalMailbox, MemoryStore, InspectionTour, ROOM_NAMES,
                                                  ITEMS, ITEM_ALIASES, canonical_item, parse_command)
from carebot_navigation.route_config import load_route_config


def ros_string(text):
    try:
        return text.encode('utf-8') if isinstance(text, unicode) else text
    except NameError:
        return text


class HomeGateway(object):
    """复用已加载的私有家居参数；不改动原综合任务的家居节点。"""
    def __init__(self, getter, timeout=6.0, light_timeout=15.0):
        self.get = getter
        self.timeout = timeout
        self.light_timeout = light_timeout
        self.session = requests.Session()
        self.session.trust_env = False

    def settings(self):
        address = self.get('/home_ip', '').strip().rstrip('/')
        token = self.get('/token', '').strip()
        if not address or not token:
            raise ValueError('家居私有配置未加载')
        if not address.startswith(('http://', 'https://')):
            address = 'http://' + address
        if not token.startswith('Bearer '): token = 'Bearer ' + token
        return address, {'Authorization': token}

    def state(self, key):
        address, headers = self.settings()
        entity = self.get('/' + key + '_id', '')
        if not entity or '/' in entity or '?' in entity:
            raise ValueError('家居实体未配置')
        response = self.session.get(address + '/api/states/' + entity,
                                    headers=headers, timeout=(2, self.timeout))
        response.raise_for_status()
        value = response.json().get('state')
        if value is None or str(value).lower() in ('unknown', 'unavailable', 'none'):
            raise ValueError('家居状态不可用')
        return value

    def number(self, key):
        value = float(self.state(key))
        if math.isnan(value) or math.isinf(value): raise ValueError('非有限传感器数值')
        return value

    def light(self, enabled, still_active):
        address, headers = self.settings()
        entity = self.get('/light_id', '')
        if not entity.startswith('light.'): raise ValueError('灯具实体未配置')
        action = 'turn_on' if enabled else 'turn_off'
        response = self.session.post(address + '/api/services/light/' + action,
                                     headers=headers, json={'entity_id': entity},
                                     timeout=(2, self.timeout))
        response.raise_for_status()
        expected = 'on' if enabled else 'off'
        deadline = time.time() + self.light_timeout
        while still_active() and time.time() < deadline:
            if self.state('light') == expected: return True
            time.sleep(.4)
        return False


class InnovationMemoryTask(object):
    def __init__(self):
        package = rospkg.RosPack().get_path('carebot_navigation')
        route = rospy.get_param('~waypoints_file', os.path.join(package, 'config/position_nav_waypoints.yaml'))
        self.frame, unused, self.locations, unused, unused = load_route_config(route)
        self.store = MemoryStore(rospy.get_param('~memory_file', '~/.ros/innovation_memory.sqlite3'), self.locations)
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.active = False
        self.external_active = False
        self.session_id = 0
        self.mailbox = GoalMailbox()
        self.goal_owned = False
        self.patrol_paused = False
        self.tour = InspectionTour(rospy.get_param('~patrol_points', ['B', 'A']))
        if any(p not in self.locations for p in self.tour.points) or 'HOME' not in self.locations:
            raise ValueError('正式点位配置缺少巡检房间或起点')
        self.dwell_pending = False
        self.next_patrol = 0.0
        self.dialog_until = 0.0
        self.running_job = None
        self.ready = False
        self.pending_initial_stamp = None
        self.own_initial_stamp = None
        self.speaking = False
        self.speech_epoch = 0
        self._last_listening = None
        self.speech_busy = False
        self.last_command = (None, 0.0)
        self.speech_queue = queue.Queue()
        self.device_queue = queue.Queue()
        self.llm_url = rospy.get_param('~llm_url', 'http://127.0.0.1:18080/v1/chat/completions')
        self.llm_timeout = float(rospy.get_param('~llm_timeout', 5.0))
        enabled_value = rospy.get_param('~llm_enabled', False)
        self.llm_enabled = (enabled_value if isinstance(enabled_value, bool)
                            else str(enabled_value).lower() in ('1', 'true', 'yes', 'on'))
        router_value = rospy.get_param('~llm_router', False)
        self.llm_router = (router_value if isinstance(router_value, bool)
                           else str(router_value).lower() in ('1', 'true', 'yes', 'on'))
        self.llm_session = requests.Session()
        self.llm_session.trust_env = False
        self.client = actionlib.SimpleActionClient('move_base', MoveBaseAction)
        self.gateway = HomeGateway(rospy.get_param, float(rospy.get_param('~sensor_timeout', 6)),
                                   float(rospy.get_param('~light_state_timeout', 15)))
        self.voice_pub = rospy.Publisher('/voiceWords', String, queue_size=20)
        self.mode_pub = rospy.Publisher('/innovation/active', Bool, queue_size=1, latch=True)
        self.listening_pub = rospy.Publisher('/innovation/listening', Bool, queue_size=1, latch=True)
        self.motion_owner_pub = rospy.Publisher('/carebot/comprehensive_active', Bool, queue_size=1, latch=True)
        self.status_pub = rospy.Publisher('/innovation/memory/status', String, queue_size=1, latch=True)
        self.initial_pub = rospy.Publisher('/initialpose', PoseWithCovarianceStamped, queue_size=1)
        self.ready_sub = rospy.Subscriber('/navigation/localization_ready', PoseWithCovarianceStamped, self.on_ready, queue_size=2)
        rospy.Subscriber('/initialpose', PoseWithCovarianceStamped, self.on_initial, queue_size=2)
        rospy.Subscriber('/voice_words', String, self.on_voice, queue_size=30)
        rospy.Subscriber('/voice_recognition/raw', String, self.on_raw, queue_size=30)
        rospy.Subscriber('/voice_speaking', Bool, self.on_speaking, queue_size=20)
        rospy.Subscriber('/awake_flag', Int8, self.on_awake, queue_size=10)
        rospy.Subscriber('/carebot/comprehensive_task_active', Bool, self.on_external, queue_size=1)
        self.mode_pub.publish(Bool(data=False))
        self.listening_pub.publish(Bool(data=False))
        self.publish_status('idle')
        # 不在初始化时向共享的自主运动互斥话题发布 False，避免释放他人任务。
        rospy.on_shutdown(self.shutdown)
        for target in (self.worker, self.speech_worker, self.device_worker):
            thread = threading.Thread(target=target); thread.daemon = True; thread.start()
        rospy.loginfo('Memory innovation ready; old fall detection is not used.')

    def publish_status(self, state):
        payload = dict(active=self.active, state=state, memories=self.store.snapshot(),
                       tour_index=self.tour.index, tour_points=self.tour.points,
                       returned_home=self.tour.home)
        self.status_pub.publish(String(data=ros_string(json.dumps(payload, ensure_ascii=False))))

    def update_listening(self):
        # listening 只应在真正播报时关闭；speech_busy/队列积压不应长期关闭拾音。
        allowed = self.active and not self.speaking
        if allowed != getattr(self, '_last_listening', None):
            rospy.loginfo('Innovation listening=%s active=%s speaking=%s busy=%s queue=%s',
                          allowed, self.active, self.speaking, self.speech_busy,
                          self.speech_queue.qsize())
            self._last_listening = allowed
        self.listening_pub.publish(Bool(data=allowed))

    def on_speaking(self, msg):
        with self.changed:
            if msg.data and not self.speaking: self.speech_epoch += 1
            self.speaking = bool(msg.data)
            self.update_listening()
            self.changed.notify_all()

    def on_external(self, msg):
        with self.changed:
            self.external_active = bool(msg.data)
            if self.external_active and self.active:
                self.deactivate('综合任务已接管，创新模式已退出')

    def on_initial(self, msg):
        with self.changed:
            if self.own_initial_stamp is not None and msg.header.stamp == self.own_initial_stamp:
                return
            self.ready = False
            self.pending_initial_stamp = msg.header.stamp
            self.own_initial_stamp = None
            if self.active:
                self.mailbox.invalidate()
                self.cancel_owned_goal()
            self.changed.notify_all()

    def on_awake(self, msg):
        if not msg.data: return
        with self.changed:
            if not self.active: return
            # 唤醒优先于巡检：结束当前目标并腾出安静对话窗口。
            self.session_id += 1
            self.dialog_until = time.time() + float(rospy.get_param('~dialog_pause', 20))
            self.next_patrol = max(self.next_patrol, self.dialog_until)
            interrupted = self.mailbox.pending or self.running_job
            if interrupted and not self.mailbox.current(interrupted): interrupted = None
            self.mailbox.invalidate()
            self.cancel_owned_goal()
            if interrupted and interrupted['kind'] != 'patrol':
                self.mailbox.replace(interrupted['point'], interrupted['item'], interrupted['kind'])
            while True:
                try: self.speech_queue.get_nowait(); self.speech_queue.task_done()
                except queue.Empty: break
            self.update_listening()
            self.publish_status('listening')
            self.changed.notify_all()

    def on_ready(self, msg):
        with self.changed:
            if msg.header.frame_id.lstrip('/') != self.frame.lstrip('/'): return
            if self.pending_initial_stamp is not None and msg.header.stamp != self.pending_initial_stamp: return
            self.ready = True
            self.changed.notify_all()

    def say(self, text, inactive=False):
        with self.changed:
            self.speech_queue.put((text, self.session_id, inactive))
            self.update_listening()
            self.changed.notify_all()

    def on_raw(self, msg):
        """只处理未被本地规则接受的自然语言；动作仍由本地逻辑决定。"""
        if self.llm_router:
            return  # 统一路由模式下由 voice_llm_router 独占处理
        if not self.active or self.external_active or self.speaking or not self.llm_enabled:
            return
        try:
            data = json.loads(msg.data)
        except (TypeError, ValueError):
            return
        if data.get('accepted'):
            return
        text = data.get('text', '')
        if not text:
            return
        text = re.sub('^(?:我在|我再|我带|我来了|在呢|好的|收到|嗯|呃|那个|喂|请|请你|麻烦你?)+', '', text).strip()
        if not text:
            return
        rospy.loginfo('Innovation free text=%s', repr(text))
        thread = threading.Thread(target=self.handle_free_text, args=(text,))
        thread.daemon = True
        thread.start()

    SYSTEM_PROMPT = (
        '你是养老机器人创新功能决策器。只输出JSON，不要解释。'
        '字段:intent,item,point,reply,confidence。'
        'intent:find_object/remember_object/navigate/light_on/light_off/chat/idle/stop/unknown。'
        'item:物品或空;point:A/B/C/D/HOME或空;reply<=40字;confidence:0-1。'
        '只用context事实，不编造，不声称已执行。'
        'ASR可能有同音近音错字或漏字；只在明显且唯一时纠正，不明确时intent=unknown并简短反问。'
        '停止、休眠、急停、运动方向不能猜测。'
        '物品是通用标签，任意简短物品名（帽子、钥匙、充电器等）都同样处理，不要限定固定清单。'
        '找物intent=find_object,item=物品;去某地intent=navigate,point=点位;信息不足intent=unknown并问一句。'
        '示例:{"intent":"find_object","item":"钥匙","point":"","reply":"我去卧室D帮您找钥匙","confidence":0.9}'
    )

    def handle_free_text(self, text):
        if not self.active or self.external_active:
            return
        stripped = re.sub('^(?:帮我(?:找|看看|寻找)?|找|寻找|查找|看看|请问)', '', text).strip()
        stripped = re.sub('^(?:一下|下)', '', stripped).strip()
        stripped = re.sub('(?:在哪里|在哪儿|在哪|的位置|呢)$', '', stripped).strip()
        if stripped.endswith('里'):
            stripped = stripped[:-1].strip()
        item = canonical_item(stripped) if stripped else None
        memory = self.store.lookup(item) if item else None
        target = memory['point'] if memory else None
        sensors, sensor_query = self.collect_sensors(text)
        if sensor_query and not any(value is not None for value in sensors.values()):
            self.say('我现在读不到这个数据')
            return
        decision = self.llm_decide(text, item, target, sensors) or {}
        intent = decision.get('intent') or 'unknown'
        reply = (decision.get('reply') or '').strip()
        confidence = float(decision.get('confidence') or 0)

        if intent == 'find_object' and item:
            if memory:
                target_name = ROOM_NAMES[memory['point']]
                if not reply or target_name not in reply:
                    reply = '我这就去%s帮您找%s' % (target_name, item)
                self.say(reply[:60])
                self.set_goal(memory['point'], item)
            else:
                self.say(reply or '还没有%s的存放记录，请先告诉我放在哪里' % item)
            return
        if intent == 'remember_object' and item:
            point = decision.get('point')
            if point in self.locations and point != 'HOME':
                self.store.remember(item, point)
                self.say(reply or '已记住%s在%s' % (item, ROOM_NAMES.get(point, point)))
            else:
                self.say(reply or '请告诉我%s放在哪个房间' % item)
            return
        if intent == 'navigate':
            point = decision.get('point')
            if point in self.locations:
                self.say(reply or '正在前往%s' % ROOM_NAMES.get(point, point))
                self.set_goal(point)
            else:
                self.say(reply or '请告诉我要去哪个点位')
            return
        if intent in ('light_on', 'light_off'):
            self.device_queue.put((intent == 'light_on', self.session_id))
            self.say(reply or ('好的，开灯' if intent == 'light_on' else '好的，关灯'))
            return
        if intent == 'stop':
            self.deactivate()
            return
        if confidence < 0.45:
            self.say(reply or '我还没听懂，请再说一遍')
            return
        self.say((reply or '我还没听懂，请再说一遍')[:60])

    def collect_sensors(self, text):
        mapping = (
            ('温度', 'temperature', 'number'),
            ('湿度', 'humidity', 'number'),
            ('光照', 'illuminance', 'number'),
            ('亮度', 'illuminance', 'number'),
            ('烟雾', 'smoke', 'state'),
            ('灯', 'light', 'state')
        )
        asked = False
        values = {}
        for keyword, key, kind in mapping:
            if keyword not in text:
                continue
            asked = True
            try:
                if kind == 'state':
                    values[key] = self.gateway.state(key)
                else:
                    values[key] = self.gateway.number(key)
            except Exception as error:
                values[key] = None
                rospy.logwarn('Innovation sensor %s unavailable (%s)', key, type(error).__name__)
        return values, asked

    def llm_context(self, text, item=None, target=None, sensors=None):
        point = self.tour.points[self.tour.index - 1] if self.tour.index > 0 else 'HOME'
        memory = dict((row['item'], row['point']) for row in self.store.snapshot())
        context = {
            'mode': 'innovation',
            'robot': {'state': 'active' if self.active else 'idle',
                      'current_point': point,
                      'patrol_paused': bool(self.patrol_paused)},
            'waypoints': 'A客厅 B书房 C厨房 D卧室 HOME起点',
            'capabilities': '找物品;记物品;去A/B/C/D/HOME;开灯;关灯;巡检;聊天;停止',
            'memory': memory,
            'sensors': dict((k, v) for k, v in (sensors or {}).items() if v is not None),
            'pending': None
        }
        if item:
            context['item'] = item
        if target:
            context['target'] = target
        return context

    def llm_decide(self, text, item=None, target=None, sensors=None):
        if not self.llm_enabled:
            return None
        context = self.llm_context(text, item, target, sensors)
        payload = {
            'model': 'qwen3',
            'messages': [
                {'role': 'system', 'content': self.SYSTEM_PROMPT},
                {'role': 'user', 'content': 'context=' + json.dumps(context, ensure_ascii=False) + '\n用户说：' + text}
            ],
            'temperature': 0.1,
            'top_p': 0.9,
            'max_tokens': 1024
        }
        started = time.time()
        try:
            response = self.llm_session.post(self.llm_url,
                                             data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                                             headers={'Content-Type': 'application/json'},
                                             timeout=self.llm_timeout)
            response.raise_for_status()
            content = response.json()['choices'][0]['message']['content']
            decision = self.extract_decision(content)
            rospy.loginfo('LLM text=%s decision=%s elapsed=%.2fs',
                          repr(text), repr(decision), time.time() - started)
            return decision
        except Exception as error:
            rospy.logwarn('LLM dialog failed: %s', type(error).__name__)
            return None

    def extract_decision(self, content):
        if not content:
            return None
        start = content.find('{')
        end = content.rfind('}')
        if start < 0 or end <= start:
            return None
        try:
            value = json.loads(content[start:end + 1])
            return value if isinstance(value, dict) else None
        except ValueError:
            return None

    def activate(self):
        rospy.loginfo('Innovation activate requested: external=%s active=%s',
                      self.external_active, self.active)
        with self.changed:
            if self.external_active:
                self.say('综合任务正在运行，请结束后再启动创新模式', True)
                return
            if self.active:
                self.say('创新模式已经开启，可以直接说记物、寻物或开关灯指令')
                return
            self.session_id += 1
            self.active = True
            self.tour.restart()
            self.dwell_pending = False
            self.patrol_paused = False
            self.dialog_until = time.time() + float(rospy.get_param('~dialog_pause', 20))
            self.next_patrol = max(time.time() + float(rospy.get_param('~patrol_start_delay', 0)),
                                   self.dialog_until)
            self.mode_pub.publish(Bool(data=True))
            self.motion_owner_pub.publish(Bool(data=True))
            self.say('我是您的居家记忆小助手。东西放好后告诉我，需要时我就能带您去找。我也会查看家里的环境，让您的日常生活更省心。')
            self.publish_status('patrol')
            self.changed.notify_all()

    def cancel_owned_goal(self):
        if self.goal_owned:
            self.client.cancel_goal()
            self.goal_owned = False

    def deactivate(self, announcement='创新模式已关闭，记忆已保存'):
        with self.changed:
            if not self.active: return
            self.active = False
            self.session_id += 1
            self.mailbox.invalidate()
            self.cancel_owned_goal()
            self.mode_pub.publish(Bool(data=False))
            self.listening_pub.publish(Bool(data=False))
            # 综合任务已经接管时，不发送 False 去解锁它的运动互斥。
            if not self.external_active: self.motion_owner_pub.publish(Bool(data=False))
            self.say(announcement, True)
            self.publish_status('idle')
            self.changed.notify_all()

    def set_goal(self, point, item=None):
        with self.changed:
            self.dialog_until = 0.0
            self.patrol_paused = True
            self.mailbox.replace(point, item)
            self.cancel_owned_goal()
            self.changed.notify_all()

    def on_voice(self, msg):
        command = parse_command(msg.data)
        if command is None: return
        with self.changed:
            now = time.time()
            # 关键词匹配也可能命中自身播报，启动与退出同样要过滤回声。
            if self.speaking: return
            if command == self.last_command[0] and now - self.last_command[1] < .8: return
            self.last_command = (command, now)
            if command.kind == 'start':
                self.activate(); return
            if not self.active: return
            if command.kind == 'stop':
                self.deactivate(); return
            if command.kind == 'remember':
                if command.point not in self.locations:
                    self.say('这个房间没有配置导航点'); return
                self.store.remember(command.item, command.point)
                self.dialog_until = time.time() + float(rospy.get_param('~dialog_pause', 20))
                self.next_patrol = max(self.next_patrol, self.dialog_until)
                self.say('已记住，%s放在%s' % (command.item, ROOM_NAMES[command.point]))
                self.publish_status('remembered')
            elif command.kind == 'find':
                memory = self.store.lookup(command.item)
                if not memory:
                    self.say('还没有%s的存放记录，请先告诉我放在哪里' % command.item); return
                self.set_goal(memory['point'], command.item)
                self.say('您上次告诉我%s放在%s，我现在前往该区域' %
                         (command.item, ROOM_NAMES[memory['point']]))
            elif command.kind == 'navigate':
                self.set_goal(command.point)
            elif command.kind == 'light':
                self.device_queue.put((command.value, self.session_id))
            elif command.kind == 'pause':
                self.patrol_paused = True
                self.mailbox.invalidate(); self.cancel_owned_goal()
                self.say('巡检已暂停，仍可记物、寻物和开关灯')
            elif command.kind == 'resume':
                self.mailbox.invalidate(); self.cancel_owned_goal()
                if self.tour.home: self.tour.restart()
                self.patrol_paused = False
                self.dialog_until = 0.0
                self.next_patrol = now + 2
                self.say('继续环境巡检')
            self.changed.notify_all()

    def current(self, job, session):
        with self.lock:
            return self.active and not self.external_active and self.session_id == session and self.mailbox.current(job)

    def ensure_localization(self, job, session):
        with self.lock:
            if self.ready: return True
        deadline = time.time() + float(rospy.get_param('~home_localization_timeout', 15))
        # 只在本轮尚无有效初始化时请求既有 HOME 初始化，不在房间切换时重置定位。
        with self.lock:
            should_initialize = self.pending_initial_stamp is None and bool(rospy.get_param('~auto_initialize_home', True))
        if should_initialize:
            while self.current(job, session) and time.time() < deadline:
                if self.initial_pub.get_num_connections() and self.ready_sub.get_num_connections(): break
                time.sleep(.05)
            with self.lock:
                if not self.current(job, session): return False
                if self.initial_pub.get_num_connections() and self.ready_sub.get_num_connections():
                    msg = PoseWithCovarianceStamped()
                    msg.header.frame_id = self.frame
                    msg.header.stamp = rospy.Time.now()
                    msg.pose.pose = copy.deepcopy(self.locations['HOME'])
                    msg.pose.covariance[0] = msg.pose.covariance[7] = .10 ** 2
                    msg.pose.covariance[35] = .15 ** 2
                    self.pending_initial_stamp = self.own_initial_stamp = msg.header.stamp
                    self.initial_pub.publish(msg)
        while self.current(job, session) and time.time() < deadline:
            with self.lock:
                if self.ready: return True
            time.sleep(.05)
        return False

    def navigate(self, job, session):
        if not self.current(job, session): return False
        if not self.client.wait_for_server(rospy.Duration(2)):
            self.say('导航服务尚未就绪'); return False
        if not self.ensure_localization(job, session):
            if self.current(job, session): self.say('尚未获得初始定位，请在地图中设置实际初始位置')
            return False
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = self.frame
        goal.target_pose.header.stamp = rospy.Time.now()
        goal.target_pose.pose = copy.deepcopy(self.locations[job['point']])
        with self.lock:
            if not self.current(job, session): return False
            self.client.send_goal(goal)
            self.goal_owned = True
        self.publish_status('navigating:' + job['point'])
        deadline = time.time() + float(rospy.get_param('~goal_timeout', 300))
        while self.current(job, session) and not rospy.is_shutdown() and time.time() < deadline:
            if self.client.wait_for_result(rospy.Duration(.1)):
                with self.lock:
                    if not self.current(job, session): return False
                    self.goal_owned = False
                    return self.client.get_state() == GoalStatus.SUCCEEDED
        with self.lock: self.cancel_owned_goal()
        return False

    def inspect(self, point, session):
        # 只读真实实体状态；巡检不自动切换灯或执行器。
        if point == 'B':
            requests_to_make = [('illuminance', '光照', '勒克斯'), ('light', '灯具状态', None)]
        elif point == 'A':
            requests_to_make = [('temperature', '温度', '摄氏度'), ('humidity', '湿度', '%')]
        else:
            requests_to_make = [('smoke', '烟雾数值', '')]
        readings = []
        for key, label, unit in requests_to_make:
            with self.lock:
                if not self.active or session != self.session_id or self.mailbox.pending: return
            try:
                if key == 'light':
                    value = self.gateway.state(key)
                    if value not in ('on', 'off'): raise ValueError('灯具状态不可用')
                    readings.append('灯具目前%s' % ('开启' if value == 'on' else '关闭'))
                else:
                    value = self.gateway.number(key)
                    readings.append('%s为%.1f%s' % (label, value, unit))
            except Exception as error:
                rospy.logwarn('Innovation sensor %s unavailable (%s)', key, type(error).__name__)
                readings.append('%s暂时读取不到' % label)
        with self.lock:
            if self.active and session == self.session_id and not self.mailbox.pending:
                self.say('已到%s，%s。我将在这里停留约三十秒，您可以唤醒我记物或寻物。' %
                         (ROOM_NAMES[point], '，'.join(readings)))

    def worker(self):
        while not rospy.is_shutdown():
            with self.changed:
                if not self.active:
                    self.changed.wait(.2); continue
                if time.time() < self.dialog_until or self.speaking or self.speech_busy or not self.speech_queue.empty():
                    self.changed.wait(.1); continue
                job = self.choose_job()
                if job is None:
                    self.changed.wait(.1); continue
                session = self.session_id
                self.running_job = job
            try:
                success = self.navigate(job, session)
                if not self.current(job, session): continue
                if not success:
                    with self.lock: self.patrol_paused = True
                    self.say('这次导航未完成，巡检已暂停，可以重新指定目标')
                    self.publish_status('navigation_failed')
                elif job['kind'] == 'patrol':
                    self.inspect(job['point'], session)
                    self.complete_job(job, session)
                else:
                    self.complete_job(job, session)
            except Exception as error:
                rospy.logerr('Innovation worker failed (%s)', type(error).__name__)
                with self.lock:
                    self.cancel_owned_goal(); self.patrol_paused = True
                self.say('本次创新任务出现错误，已暂停导航')
            finally:
                with self.lock:
                    if self.running_job is job: self.running_job = None

    def choose_job(self):
        """调用者持锁，且已等到播报结束；寻物优先于站点停留。"""
        job = self.mailbox.take()
        if job is not None: return job
        if self.dwell_pending:
            self.dwell_pending = False
            self.next_patrol = max(self.next_patrol, time.time() + float(rospy.get_param('~patrol_pause', 30)))
            self.publish_status('dwelling')
        if self.patrol_paused or time.time() < self.next_patrol: return None
        job = self.tour.next_job(self.mailbox.revision)
        if job is None: self.patrol_paused = True
        return job

    def complete_job(self, job, session):
        with self.changed:
            if not self.current(job, session): return
            if job['kind'] == 'patrol':
                self.tour.arrived(job)
                self.dwell_pending = True
            elif job['kind'] == 'tour_return' or (job['point'] == 'HOME' and not job['item']):
                self.tour.finish_at_home()
                self.patrol_paused = True
                self.dwell_pending = False
                self.say('已返回初始点，本轮巡检结束，记忆助手继续待命')
            else:
                self.tour.detour()
                self.patrol_paused = False
                self.dwell_pending = False
                self.next_patrol = time.time() + float(rospy.get_param('~find_pause', 10))
                self.say('已到%s，这是您记录的%s存放区域。稍后继续未完成的巡检并返回起点。' %
                         (ROOM_NAMES[job['point']], job['item']))
            self.publish_status('arrived:' + job['point'])
            self.changed.notify_all()

    def speech_worker(self):
        while not rospy.is_shutdown():
            try: text, session, inactive = self.speech_queue.get(timeout=.2)
            except queue.Empty: continue
            try:
                with self.changed:
                    if session != self.session_id or (not self.active and not inactive): continue
                    self.speech_busy = True
                    self.update_listening()
                    marker = self.speech_epoch
                self.voice_pub.publish(String(data=ros_string(text)))
                start_deadline = time.time() + float(rospy.get_param('~speech_start_timeout', 3))
                while not rospy.is_shutdown() and time.time() < start_deadline:
                    with self.changed:
                        if session != self.session_id: break
                        if self.speech_epoch > marker: break
                        self.changed.wait(.05)
                finish_deadline = time.time() + float(rospy.get_param('~speech_finish_timeout', 30))
                with self.lock: received = self.speech_epoch > marker
                if received:
                    while not rospy.is_shutdown() and time.time() < finish_deadline:
                        with self.changed:
                            if session != self.session_id: break
                            if not self.speaking: break
                            self.changed.wait(.05)
                else:
                    deadline = time.time() + min(6, max(.5, len(text) * .15))
                    with self.changed:
                        while session == self.session_id and time.time() < deadline and not rospy.is_shutdown():
                            self.changed.wait(.05)
                time.sleep(.25)
            except Exception as error:
                rospy.logwarn('Innovation speech failed (%s)', type(error).__name__)
            finally:
                with self.changed:
                    self.speech_busy = False; self.update_listening(); self.changed.notify_all()
                self.speech_queue.task_done()

    def device_worker(self):
        while not rospy.is_shutdown():
            try: enabled, session = self.device_queue.get(timeout=.2)
            except queue.Empty: continue
            try:
                def allowed():
                    with self.lock: return self.active and not self.external_active and session == self.session_id
                if not allowed(): continue
                success = self.gateway.light(enabled, allowed)
                if allowed():
                    if success: self.say('灯已打开' if enabled else '灯已关闭')
                    else: self.say('开关灯请求已发送，尚未确认灯具状态')
            except Exception as error:
                rospy.logwarn('Innovation light request failed (%s)', type(error).__name__)
                with self.lock:
                    if self.active and session == self.session_id: self.say('灯具控制暂时不可用，请检查家居连接')
            finally: self.device_queue.task_done()

    def shutdown(self):
        with self.changed:
            if self.active: self.deactivate('')
            self.changed.notify_all()


if __name__ == '__main__':
    rospy.init_node('innovation_memory')
    try:
        task = InnovationMemoryTask()
        rospy.spin()
    except (ValueError, IOError) as error:
        rospy.logfatal('Innovation memory startup failed (%s)', type(error).__name__)
