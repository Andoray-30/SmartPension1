#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""统一语音路由：LLM 先决策，只输出回复或标准 /voice_words 指令。

开关由 launch 的 llm_router 参数控制；关闭时本节点不启动，streaming_asr
保持原有本地规则派发。停止/休眠始终由 streaming_asr 本地直通。
"""
from __future__ import unicode_literals

import json
import os
import re
import time

import requests
import rospy
from std_msgs.msg import Bool, String

from carebot_navigation.innovation_memory import MemoryStore, ROOM_NAMES, ITEMS, ROOMS, canonical_item

SYSTEM_PROMPT = (
    '你是养老机器人语音路由决策器。只输出JSON，不要解释。'
    '字段:decision, intent, item, point, reply, confidence, normalized_text。'
    'decision只能是reply或command。'
    '用户输入来自ASR，可能有同音近音错字、漏字或断句错误；只在明显且唯一时做语义纠正，normalized_text填纠正后的文本。'
    '例如“你有什么功课”可纠正为“你有什么功能”；“要是”在找物语境可纠正为“钥匙”。'
    '需要猜测的语义confidence<=0.7；不唯一或无法确定时intent=unknown并简短反问，不要猜具体动作。'
    '停止、休眠、急停、运动方向不能猜测，必须原文明确。'
    'intent:start_comprehensive/start_innovation/navigate/find_object/remember_object/'
    'light_on/light_off/pause/resume/return_home/chat/stop/unknown。'
    'item:任意简短物品标签或空，不限于固定清单（帽子、钥匙、充电器等都一样）; point:A/B/C/D/HOME或空; reply<=40字; confidence:0-1。'
    '只用context事实，不编造，不声称已执行。'
    'intent只能使用上面枚举，禁止query或自造值。'
    '只有纯聊天/回答时decision=reply；任何动作意图decision必须=command。'
    'context.local_command是车端规则已识别的候选命令；如果它明确存在，优先采用对应动作，不要改成聊天。'
    '启动/关闭任务由车端本地规则处理，你不要输出start_*意图，也不要回复“请说启动综合任务或启动创新任务”。'
    '必须输出intent字段；信息不足时intent=unknown，并针对缺失的物品、房间或点位反问。'
    '启动综合任务用start_comprehensive;启动创新功能用start_innovation;'
    '去某地用navigate;找东西用find_object;记东西用remember_object;'
    '开灯关灯用light_on/light_off;停止用stop;聊天提问用chat并给reply。'
)
SAFETY = ('小车停止', '小车休眠')
ACTION_INTENTS = set((
    'start_comprehensive', 'start_innovation', 'navigate', 'find_object',
    'remember_object', 'light_on', 'light_off', 'pause', 'resume',
    'return_home', 'stop'
))
VALID_INTENTS = ACTION_INTENTS | set(('chat', 'unknown'))


def clean_text(text):
    text = re.sub('^(?:我在|我再|我带|我来了|在呢|好的|收到|嗯|呃|那个|喂|请|请你|麻烦你?)+', '', text)
    text = text.strip()
    # 常见 ASR 同音/近音纠错，只做范围很窄的替换。
    text = text.replace('功课', '功能')
    if '要是' in text and any(key in text for key in ('找', '放', '在哪', '哪里')):
        text = text.replace('要是', '钥匙')
    if any(key in text for key in ('回到', '去', '到', '前往', '返回')):
        text = text.replace('书店', '书房').replace('厨师', '厨房')
    return text


class VoiceLLMRouter(object):
    def __init__(self):
        self.url = rospy.get_param('~llm_url', 'http://127.0.0.1:18080/v1/chat/completions')
        self.timeout = float(rospy.get_param('~llm_timeout', 5.0))
        self.max_tokens = int(rospy.get_param('~llm_max_tokens', 2048))
        self.memory = MemoryStore(os.path.expanduser(
            rospy.get_param('~memory_file', '~/.ros/innovation_memory.sqlite3')),
            ['A', 'B', 'C', 'D', 'HOME'])
        self.innovation = False
        self.comprehensive = False
        self.pending_item = None
        self.session = requests.Session()
        self.session.trust_env = False
        self.voice_words = rospy.Publisher('/voice_words', String, queue_size=10)
        self.voice_text = rospy.Publisher('/voiceWords', String, queue_size=20)
        rospy.Subscriber('/voice_recognition/raw', String, self.on_raw, queue_size=30)
        rospy.Subscriber('/innovation/active', Bool, self.on_innovation, queue_size=2)
        rospy.Subscriber('/carebot/comprehensive_task_active', Bool, self.on_comprehensive, queue_size=2)
        rospy.loginfo('LLM voice router ready: %s', self.url)

    def on_innovation(self, msg):
        self.innovation = bool(msg.data)

    def on_comprehensive(self, msg):
        self.comprehensive = bool(msg.data)

    def on_raw(self, msg):
        try:
            data = json.loads(msg.data)
        except (TypeError, ValueError):
            return
        command = data.get('command')
        if command in SAFETY:
            return  # streaming_asr 已本地直通
        text = clean_text(data.get('text', ''))
        if not text:
            return
        # 初始状态只做最基础的启动语义匹配，不调用大模型。
        if not self.innovation and not self.comprehensive:
            if command and data.get('accepted') and command in ('创新功能', '综合任务'):
                self.send(command)
                return
            if text in ('启动创新任务', '启动创新功能', '创新任务', '创新功能',
                        '开启创新任务', '进入创新任务', '打开创新任务'):
                self.send('创新功能')
                return
            if text in ('启动综合任务', '综合任务', '开启综合任务', '进入综合任务', '打开综合任务'):
                self.send('综合任务')
                return
            self.speak('请先说启动创新任务或启动综合任务')
            return
        # 综合任务运行期间只接受本地规则已识别的命令，不引入大模型。
        if self.comprehensive and not self.innovation:
            if command and data.get('accepted'):
                self.send(command)
            return
        if self.pending_item:
            room_point = None
            for room, point in ROOMS.items():
                if room in text:
                    room_point = point
                    break
            if room_point in ('A', 'B', 'C', 'D'):
                self.send('%s放在%s' % (self.pending_item, ROOM_NAMES[room_point]))
                self.pending_item = None
                return
            if '找' in text or '在哪' in text:
                self.send('找' + self.pending_item)
                self.pending_item = None
                return
            if '位置' in text:
                self.speak('%s放在哪个房间？' % self.pending_item)
                return
        if text in ('启动', '开始', '打开', '那个'):
            self.pending_item = None
            self.speak('请说启动综合任务或启动创新任务')
            return
        # 本地已识别的规范命令优先执行；LLM 只处理模糊/自由文本。
        if command and data.get('accepted'):
            self.pending_item = None
            if ('放在' in command or command.startswith('找') or
                    command in ('开灯', '关灯', '暂停巡检', '继续巡检')) and not self.innovation:
                self.speak('创新任务未启动，请先启动创新任务')
                return
            self.send(command)
            return
        find_item = self.item_from_text(text)
        if find_item:
            # 关键词模糊匹配优先：句中出现记忆/常见物品名时直接采用该物品。
            candidates = set(ITEMS)
            candidates.update(row['item'] for row in self.memory.snapshot())
            for name in sorted(candidates, key=len, reverse=True):
                if name and name in text:
                    find_item = name
                    break
        # 记物句式兜底：ASR 多字/LLM 误判时也优先按本地记物执行。
        remember = re.search('(?:我把|把|我的)?(.{1,12}?)(?:放在|放到|放到了)(客厅|书房|厨房|卧室)', text)
        if remember and self.innovation:
            item = canonical_item(remember.group(1).strip())
            point = ROOMS.get(remember.group(2))
            if item and point:
                self.send('%s放在%s' % (item, ROOM_NAMES[point]))
                return
        find_intent = (
            text.startswith(('找', '寻找', '查找')) or
            any(phrase in text for phrase in ('帮我找', '帮忙找', '请找', '找一下', '寻找一下',
                                              '帮我看看', '帮忙看看', '请看看')) or
            '在哪' in text or '哪里' in text)
        if find_item and find_intent:
            if self.innovation:
                self.send('找' + find_item)
            else:
                self.speak('创新任务未启动，请先启动创新任务')
            return
        item_label = self.item_from_text(text, allow_bare=True)
        if item_label:
            self.pending_item = item_label
            self.speak('您是要找%s，还是记录%s的位置？' % (item_label, item_label))
            return
        if any(keyword in text for keyword in ('你能做什么', '有什么功能', '你会什么', '你是谁', '介绍一下自己')):
            self.speak('我可以帮您找物品、记物品、去A/B/C/D点、开关灯和巡检。')
            return
        decision = self.decide(text, command)
        if not decision:
            if command:
                self.send(command)
            else:
                self.speak('我还没听懂，请再说一遍')
            return
        if not decision.get('intent'):
            # 模型输出缺少 intent 时不可信，尤其可能复述启动话术。
            if command:
                self.send(command)
            else:
                self.speak('我还没听懂，请再说一遍')
            return
        intent = decision.get('intent')
        reply = (decision.get('reply') or '').strip()
        if reply and '启动综合任务' in reply and '启动创新任务' in reply:
            reply = ''
        confidence = decision.get('confidence')
        try:
            confidence = float(confidence) if confidence is not None else 0.7
        except (TypeError, ValueError):
            confidence = 0.7
        if confidence <= 0:
            confidence = 0.7
        rospy.loginfo('LLM router text=%s decision=%s', repr(text), repr(decision))
        if intent not in VALID_INTENTS:
            if command:
                self.send(command)
            else:
                self.speak('我还没听懂，请再说一遍')
            return
        if confidence < 0.45:
            if command:
                self.send(command)
            else:
                self.speak(reply if reply and reply != intent else '我还没听懂，请再说一遍')
            return
        if intent in ('chat', 'unknown'):
            if command:
                self.send(command)
            else:
                self.speak(reply or '我还没听懂，请再说一遍')
            return
        if decision.get('decision') == 'reply' and intent not in ACTION_INTENTS:
            self.speak(reply or '我还没听懂，请再说一遍')
            return
        # 启动只由车端基础语义匹配处理，模型不参与启动。
        if intent in ('start_comprehensive', 'start_innovation'):
            self.speak('任务已启动，请直接说找物、记物或导航')
            return
        if intent == 'stop':
            self.send('小车停止')
            return
        if intent == 'navigate':
            point = decision.get('point')
            if point == 'HOME':
                self.send('返回起点')
            elif point in ('A', 'B', 'C', 'D'):
                self.send('前往%s点' % point)
            else:
                self.speak('您要去哪个点位？')
            return
        if intent in ('find_object', 'remember_object', 'light_on', 'light_off', 'pause', 'resume', 'return_home'):
            if not self.innovation:
                self.send('创新功能')
                self.speak('我先进入创新模式，请稍后再说一次')
                return
            if intent == 'return_home':
                self.send('返回起点')
            elif intent == 'pause':
                self.send('暂停巡检')
            elif intent == 'resume':
                self.send('继续巡检')
            elif intent == 'light_on':
                self.send('开灯')
            elif intent == 'light_off':
                self.send('关灯')
            elif intent == 'find_object':
                item = decision.get('item')
                if item:
                    self.send('找' + item)
                else:
                    self.speak('您要找什么？')
            elif intent == 'remember_object':
                item = decision.get('item')
                point = decision.get('point')
                if item and point in ROOM_NAMES:
                    self.send('%s放在%s' % (item, ROOM_NAMES[point]))
                else:
                    self.speak(reply or '请告诉我物品和房间')
            return
        self.speak(reply or '我还没听懂，请再说一遍')

    def item_from_text(self, text, allow_bare=False):
        """把任意短物品名当标签，不做固定物品白名单。"""
        stripped = re.sub('^(?:帮我(?:找|看看|寻找)?|找|寻找|查找|看看|请问)', '', text).strip()
        stripped = re.sub('^(?:一下|下)', '', stripped).strip()
        stripped = re.sub('(?:在哪里|在哪儿|在哪|的位置|呢)$', '', stripped).strip()
        if stripped.endswith('里'):
            stripped = stripped[:-1].strip()
        if not stripped or stripped in ROOMS:
            return None
        if re.search('(?:怎么|什么|为什么|多少|哪里|在哪|天气|时间|温度|湿度|光照|烟雾)', stripped):
            return None
        if stripped.startswith(('启动', '停止', '打开', '关闭', '前往', '去', '到', '回到', '回', '开灯', '关灯', '暂停', '继续', '返回', '记住')):
            return None
        if allow_bare:
            # 裸短语只在像物品时才当作标签；普通聊天/句子交给 LLM。
            if len(stripped) > 6:
                return None
            if re.search('(?:我|你|他|她|它|吗|呢|吧|啊|了|的|是|在|有|没|会|能|要|想|说|听|记|忘|知道|同学|记忆|任务|功能|模式|今天|现在|刚才|这个|那个|聊聊|说说|看看|听听|想想|试试|走走|坐坐|玩玩|问问)', stripped):
                return None
        return canonical_item(stripped)

    def decide(self, text, local_command=None):
        memory = dict((row['item'], row['point']) for row in self.memory.snapshot())
        context = {
            'mode': 'comprehensive' if self.comprehensive else ('innovation' if self.innovation else 'idle'),
            'waypoints': 'A客厅 B书房 C厨房 D卧室 HOME起点',
            'capabilities': '综合任务;创新功能;去A/B/C/D/HOME;找物品;记物品;开灯;关灯;暂停;继续;返回起点;聊天;停止',
            'local_command': local_command or '',
            'memory': memory,
            'sensors': {},
            'pending': None
        }
        payload = {
            'model': 'qwen3',
            'messages': [
                {'role': 'system', 'content': SYSTEM_PROMPT},
                {'role': 'user', 'content': 'context=' + json.dumps(context, ensure_ascii=False) + '\n用户说：' + text}
            ],
            'temperature': 0.1,
            'top_p': 0.9,
            'max_tokens': self.max_tokens
        }
        started = time.time()
        try:
            response = self.session.post(
                self.url,
                data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                headers={'Content-Type': 'application/json'},
                timeout=self.timeout)
            response.raise_for_status()
            content = response.json()['choices'][0]['message']['content']
            start = content.find('{')
            end = content.rfind('}')
            if start < 0 or end <= start:
                return None
            value = json.loads(content[start:end + 1])
            rospy.loginfo('LLM router latency=%.2fs', time.time() - started)
            return value if isinstance(value, dict) else None
        except Exception as error:
            rospy.logwarn('LLM router failed: %s', type(error).__name__)
            return None

    def speak(self, text):
        rospy.loginfo('LLM router speak=%s', repr(text))
        self.voice_text.publish(String(data=text.encode('utf-8') if isinstance(text, unicode) else text))

    def send(self, command):
        self.voice_words.publish(String(data=command.encode('utf-8') if isinstance(command, unicode) else command))
        rospy.loginfo('LLM router dispatch=%s', repr(command))


if __name__ == '__main__':
    rospy.init_node('voice_llm_router')
    VoiceLLMRouter()
    rospy.spin()
