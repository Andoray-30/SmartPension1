#!/usr/bin/env python2.7
# -*- coding: utf-8 -*-
"""创新任务模块：主动迎宾与引导（独立节点，不改动综合任务）。

口令「启动创新任务」后执行：
  1. 进入迎宾模式，用激光在前方扇区等待有人走到车前 1.2 m 以内；
  2. 播报欢迎语，调用已有的人脸核验模块确认身份；
  3. 已登记的人脸：欢迎回来；未登记：自我介绍并接待；
  4. 引导访客到客厅 A 停靠，播报提示，再返回 HOME，播报任务完成。

只使用车上已有的东西：2D 激光、麦克风阵列、语音合成、
Astra 摄像头（复用 face_detect 的 /face_rst）、move_base 与已有路点。
不新增传感器、不改导航参数。
"""
from __future__ import print_function

import math
import os
import sys
import threading
import time

import actionlib
import rospkg
import rospy
from actionlib_msgs.msg import GoalStatus
from geometry_msgs.msg import Twist
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool, Int8, Int16MultiArray, String

from carebot_navigation.route_config import load_route_config


try:
    text_type = unicode
except NameError:
    text_type = str


START_PHRASES = (u'创新任务',)
STOP_COMMANDS = (u'小车停止', u'小车停', u'小车休眠')


def ros_text(value):
    if isinstance(value, text_type):
        return value.encode('utf-8')
    return value


class ReceptionTask(object):
    def __init__(self):
        package = rospkg.RosPack().get_path('carebot_navigation')
        default_config = os.path.join(package, 'config', 'position_nav_waypoints.yaml')
        config_path = rospy.get_param('~waypoints_file', default_config)
        self.frame, unused, self.locations, unused_order, unused_tasks = load_route_config(
            config_path)
        for name in ('A', 'HOME'):
            if name not in self.locations:
                raise ValueError('reception task needs waypoint %s' % name)

        self.presence_distance = float(rospy.get_param('~presence_distance', 1.2))
        self.presence_sector_deg = float(rospy.get_param('~presence_sector_deg', 70.0))
        self.presence_hold = max(0.2, float(rospy.get_param('~presence_hold', 1.0)))
        self.presence_timeout = max(5.0, float(rospy.get_param('~presence_timeout', 90.0)))
        self.face_check_timeout = max(1.0, float(rospy.get_param('~face_check_timeout', 8.0)))
        self.face_min_confidence = max(
            0, min(100, int(rospy.get_param('~face_min_confidence', 15))))
        # 演示模式：开启后任何检测到的人脸都按"已登记"接待，但不编造身份编号。
        # 设为 false 恢复真实核验（只接受 LBPH 匹配到已登记 ID 的人脸）。
        self.face_accept_all = bool(rospy.get_param('~face_accept_all', True))
        self.goal_timeout = max(10.0, float(rospy.get_param('~goal_timeout', 300.0)))
        self.speech_start_timeout = 2.0
        self.speech_finish_timeout = 20.0

        self.lock = threading.RLock()
        self.cancel_event = threading.Event()
        self.active = False
        self.speech_lock = threading.RLock()
        self.speech_active = False
        self.speech_started = 0
        self.scan_lock = threading.RLock()
        self.scan_min_front = None
        self.face_lock = threading.RLock()
        self.face_result_event = threading.Event()
        self.face_result_data = None
        self.face_check_active = False

        self.client = actionlib.SimpleActionClient('move_base', MoveBaseAction)
        if not self.client.wait_for_server(rospy.Duration(60)):
            raise RuntimeError('move_base is unavailable')

        self.voice_pub = rospy.Publisher('/voiceWords', String, queue_size=30)
        self.active_pub = rospy.Publisher('/carebot/comprehensive_active', Bool,
                                          queue_size=1, latch=True)
        self.face_enable_pub = rospy.Publisher('/carebot/face_check_enable', Bool,
                                               queue_size=2, latch=True)
        self.stop_pub = rospy.Publisher('/cmd_vel', Twist, queue_size=2)
        self.awake_pub = rospy.Publisher('/awake_flag', Int8, queue_size=2)

        rospy.Subscriber('/voice_words', String, self.voice_command, queue_size=20)
        rospy.Subscriber('/voice_speaking', Bool, self.speech_state, queue_size=20)
        rospy.Subscriber('/scan_filtered', LaserScan, self.scan_state, queue_size=2)
        rospy.Subscriber('/face_rst', Int16MultiArray, self.face_result, queue_size=10)

        self.active_pub.publish(Bool(data=False))
        self.face_enable_pub.publish(Bool(data=False))
        rospy.on_shutdown(self.shutdown)
        rospy.loginfo('Reception module is idle; say the innovation phrase to start.')

    # ------------------------------------------------------------------
    # 输入
    # ------------------------------------------------------------------
    def speech_state(self, msg):
        with self.speech_lock:
            active = bool(msg.data)
            if active and not self.speech_active:
                self.speech_started += 1
            self.speech_active = active

    def scan_state(self, scan):
        half = math.radians(self.presence_sector_deg) / 2.0
        minimum = None
        for index, distance in enumerate(scan.ranges):
            if math.isnan(distance) or math.isinf(distance):
                continue
            if distance < scan.range_min:
                continue
            angle = scan.angle_min + index * scan.angle_increment
            delta = math.atan2(math.sin(angle), math.cos(angle))
            if abs(delta) > half:
                continue
            if minimum is None or distance < minimum:
                minimum = distance
        with self.scan_lock:
            self.scan_min_front = minimum

    def face_result(self, msg):
        data = list(msg.data)
        if not data or data[0] <= 0:
            return
        with self.face_lock:
            if not self.face_check_active:
                return
            self.face_result_data = data
            self.face_result_event.set()

    def voice_command(self, msg):
        text = msg.data
        if isinstance(text, bytes):
            try:
                text = text.decode('utf-8')
            except UnicodeDecodeError:
                return
        text = u''.join(text.split()).strip(u'。.!！?？,，')
        if any(phrase in text for phrase in START_PHRASES):
            self.start()
        elif text in STOP_COMMANDS and self.active:
            rospy.logwarn('Reception task cancelled by voice.')
            self.cancel_event.set()

    # ------------------------------------------------------------------
    # 输出
    # ------------------------------------------------------------------
    def speak(self, text):
        if self.cancelled():
            return False
        self.stop_pub.publish(Twist())
        with self.speech_lock:
            marker = self.speech_started
        self.voice_pub.publish(String(data=ros_text(text)))
        deadline = time.time() + self.speech_start_timeout
        started = False
        while not self.cancelled() and time.time() < deadline:
            with self.speech_lock:
                started = self.speech_started > marker
            if started:
                break
            time.sleep(0.02)
        if not started:
            return self.wait(min(4.0, 1.0 + len(text) * 0.18))
        deadline = time.time() + self.speech_finish_timeout
        while not self.cancelled() and time.time() < deadline:
            with self.speech_lock:
                active = self.speech_active
            if not active:
                return self.wait(0.12)
            time.sleep(0.02)
        return not self.cancelled()

    def wait(self, seconds):
        deadline = time.time() + max(0.0, seconds)
        while not self.cancelled() and time.time() < deadline:
            time.sleep(min(0.05, max(0.0, deadline - time.time())))
        return not self.cancelled()

    def cancelled(self):
        return self.cancel_event.is_set() or rospy.is_shutdown()

    # ------------------------------------------------------------------
    # 流程
    # ------------------------------------------------------------------
    def start(self):
        with self.lock:
            if self.active:
                rospy.logwarn('Reception task is already active; duplicate start ignored.')
                return
            self.active = True
            self.cancel_event.clear()
            self.active_pub.publish(Bool(data=True))
            self.awake_pub.publish(Int8(data=0))
        worker = threading.Thread(target=self.run)
        worker.daemon = True
        worker.start()

    def wait_for_visitor(self):
        """等待有人进入车前扇区。

        启动时先记录一次基线距离：如果车前本来就贴着墙或家具（基线已经小于
        阈值），只有距离再明显靠近 0.3 m 才算“有人过来”，避免一启动就误判。
        """
        with self.scan_lock:
            baseline = self.scan_min_front
        rospy.loginfo('Waiting for a visitor within %.2f m (timeout %.0f s, baseline %s).',
                      self.presence_distance, self.presence_timeout,
                      'n/a' if baseline is None else '%.2f m' % baseline)
        deadline = time.time() + self.presence_timeout
        seen_since = None
        while not self.cancelled() and time.time() < deadline:
            with self.scan_lock:
                distance = self.scan_min_front
            approaching = False
            if distance is not None and distance <= self.presence_distance:
                if baseline is None or baseline > self.presence_distance:
                    approaching = True
                elif baseline - distance >= 0.3:
                    approaching = True
            if approaching:
                if seen_since is None:
                    seen_since = time.time()
                elif time.time() - seen_since >= self.presence_hold:
                    rospy.loginfo('Visitor detected at %.2f m.', distance)
                    return True
            else:
                seen_since = None
            time.sleep(0.1)
        return False

    def check_face(self):
        """返回 (是否已登记, 编号, 置信度)。"""
        self.stop_pub.publish(Twist())
        with self.face_lock:
            self.face_result_data = None
            self.face_result_event.clear()
            self.face_check_active = True
        self.face_enable_pub.publish(Bool(data=True))
        deadline = time.time() + self.face_check_timeout
        while not self.cancelled() and time.time() < deadline:
            if self.face_result_event.wait(0.05):
                break
        self.face_enable_pub.publish(Bool(data=False))
        with self.face_lock:
            data = self.face_result_data
            self.face_check_active = False
            self.face_result_data = None
            self.face_result_event.clear()
        if not data or data[0] <= 0:
            return False, None, 0
        entries = [(data[index], data[index + 1])
                   for index in range(1, min(len(data), 1 + 2 * data[0]), 2)]
        known = [(identity, confidence) for identity, confidence in entries
                 if identity != 255 and confidence >= self.face_min_confidence]
        if known:
            identity, confidence = max(known, key=lambda item: item[1])
            return True, identity, confidence
        if self.face_accept_all and entries:
            # 演示模式：只要有人脸就通过，身份编号保持未知，不做假匹配。
            confidence = max(entries, key=lambda item: item[1])[1]
            return True, None, confidence
        return False, None, 0

    def navigate(self, name):
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = self.frame
        goal.target_pose.header.stamp = rospy.Time.now()
        goal.target_pose.pose = self.locations[name]
        self.client.send_goal(goal)
        deadline = time.time() + self.goal_timeout
        while not self.cancelled() and time.time() < deadline:
            if self.client.wait_for_result(rospy.Duration(0.2)):
                break
        if self.cancelled():
            self.client.cancel_goal()
            return False
        if self.client.get_state() == GoalStatus.SUCCEEDED:
            self.stop_pub.publish(Twist())
            return self.wait(0.2)
        rospy.logwarn('Reception navigation to %s failed, status=%s.',
                      name, self.client.get_state())
        self.client.cancel_goal()
        return False

    def run(self):
        try:
            if not self.speak(u'已进入迎宾模式，请走到我面前，我来接待您'):
                return
            if not self.wait_for_visitor():
                if not self.cancelled():
                    self.speak(u'暂时没有检测到访客，迎宾结束')
                return
            if not self.speak(u'您好，欢迎光临，我是养老陪护小车'):
                return
            known, identity, confidence = self.check_face()
            if known:
                rospy.loginfo('Visitor accepted: id=%s confidence=%d.',
                              'unknown(demo mode)' if identity is None else identity,
                              confidence)
                if not self.speak(u'欢迎您回来，很高兴又见到您'):
                    return
            else:
                rospy.loginfo('Visitor is not registered; receiving as a new guest.')
                if not self.speak(u'您好，我是这里的陪护小车，很高兴为您服务'):
                    return
            if not self.speak(u'请跟我来，我带您到客厅'):
                return
            if not self.navigate('A'):
                self.speak(u'抱歉，我暂时无法带您过去，请稍等')
                return
            if not self.speak(u'客厅到了，请您在这里稍候，有需要随时叫我'):
                return
            if not self.navigate('HOME'):
                return
            self.speak(u'迎宾任务完成，我回到原位待命')
        except Exception as error:
            rospy.logerr('Reception task failed: %s', error)
        finally:
            self.client.cancel_goal()
            self.stop_pub.publish(Twist())
            with self.lock:
                self.active = False
                self.cancel_event.clear()
                self.active_pub.publish(Bool(data=False))
                self.awake_pub.publish(Int8(data=1))
            rospy.loginfo('Reception module is idle again.')

    def shutdown(self):
        self.cancel_event.set()
        self.face_enable_pub.publish(Bool(data=False))
        self.client.cancel_goal()
        self.stop_pub.publish(Twist())
        self.active_pub.publish(Bool(data=False))
        self.awake_pub.publish(Int8(data=1))


if __name__ == '__main__':
    rospy.init_node('reception_task')
    try:
        ReceptionTask()
        rospy.spin()
    except (ValueError, RuntimeError, IOError) as error:
        rospy.logfatal('Reception task configuration error: %s', error)
        sys.exit(1)
