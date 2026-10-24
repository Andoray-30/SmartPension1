#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""Voice-started elderly-care competition task using the shared move_base.

The innovation memory and patrol workflow is handled by its own node.
"""
from __future__ import print_function

import os
import copy
import math
import random
import sys
import threading
import time

import actionlib
import rospkg
import rospy
from actionlib_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseWithCovarianceStamped, Twist
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool, Int8, Int32, String
from std_srvs.srv import Empty

from carebot_navigation.route_config import load_route_config
from carebot_navigation.voice_commands import (is_comprehensive_start, is_innovation_start,
                                               normalize_voice_text)


try:
    text_type = unicode
except NameError:
    text_type = str


ROOM_NAMES = {'B': u'书房', 'C': u'厨房', 'D': u'卧室'}
ROOM_ARRIVALS = {
    'A': u'当前位于客厅',
    'B': u'当前位于书房',
    'C': u'当前位于厨房',
    'D': u'当前位于卧室',
}
REQUIRED_POINTS = ('A', 'B', 'C', 'D', 'Q', 'HOME')
STOP_COMMANDS = (u'小车停止', u'小车停', u'小车休眠')


def ros_text(value):
    if isinstance(value, text_type):
        return value.encode('utf-8')
    return value


def sequence_announcement(sequence):
    rooms = [ROOM_NAMES[name] for name in sequence]
    return u'首先前往%s，之后前往%s，最后前往%s' % tuple(rooms)


class ComprehensiveCareTask(object):
    def __init__(self):
        package = rospkg.RosPack().get_path('carebot_navigation')
        default_config = os.path.join(package, 'config', 'position_nav_waypoints.yaml')
        config_path = rospy.get_param('~waypoints_file', default_config)
        self.frame, unused, self.locations, unused_order, unused_tasks = load_route_config(config_path)
        missing = [name for name in REQUIRED_POINTS if name not in self.locations]
        if missing:
            raise ValueError('comprehensive task is missing waypoints: %s' % ', '.join(missing))

        self.goal_timeout = max(1.0, float(rospy.get_param('~goal_timeout', 300.0)))
        # 失败一次就原地转一圈再试一次；再失败直接判定该点不可达。
        self.max_goal_retries = max(0, int(rospy.get_param('~max_goal_retries', 1)))
        self.retry_delay = max(0.0, float(rospy.get_param('~retry_delay', 0.35)))
        # 恢复平稳导航策略：普通换点不清图，由 move_base 保持地图和内部恢复连续。
        self.clear_costmaps_before_goal = bool(
            rospy.get_param('~clear_costmaps_before_goal', False))
        self.clear_costmaps_timeout = max(
            0.1, float(rospy.get_param('~clear_costmaps_timeout', 2.0)))
        self.costmap_settle_time = max(
            0.0, float(rospy.get_param('~costmap_settle_time', 0.45)))
        # 默认不以外层 10 秒计时取消目标，避免与 move_base 的恢复过程互相打断。
        self.navigation_stuck_timeout = max(
            0.0, float(rospy.get_param('~navigation_stuck_timeout', 0.0)))
        self.progress_linear_threshold = max(
            0.0, float(rospy.get_param('~progress_linear_threshold', 0.03)))
        self.progress_angular_threshold = max(
            0.0, float(rospy.get_param('~progress_angular_threshold', 0.08)))
        self.waypoint_pause = max(0.0, float(rospy.get_param('~waypoint_pause', 0.15)))
        self.sensor_wait = max(0.0, float(rospy.get_param('~sensor_wait', 5.0)))
        self.speech_min_pause = max(0.0, float(rospy.get_param('~speech_min_pause', 0.8)))
        self.speech_max_pause = max(self.speech_min_pause,
                                    float(rospy.get_param('~speech_max_pause', 5.0)))
        self.speech_seconds_per_char = max(
            0.0, float(rospy.get_param('~speech_seconds_per_char', 0.18)))
        self.speech_start_timeout = max(
            0.1, float(rospy.get_param('~speech_start_timeout', 2.0)))
        self.speech_finish_timeout = max(
            1.0, float(rospy.get_param('~speech_finish_timeout', 20.0)))
        self.speech_gap = max(0.0, float(rospy.get_param('~speech_gap', 0.12)))
        # Some existing competition launch combinations do not run the custom
        # localization-ready publisher.  Do not reject a spoken task merely
        # because that optional status topic is absent; move_base remains the
        # authority for accepting/rejecting navigation goals.  Sites that want
        # the stricter interlock can enable this parameter explicitly.
        self.require_localization_ready = bool(
            rospy.get_param('~require_localization_ready', False))
        # 固定场地：每次语音启动都从正式 HOME 位姿自动初始化，等待本轮就绪再出发。
        self.auto_initialize_home = bool(rospy.get_param('~auto_initialize_home', True))
        self.home_localization_timeout = max(
            1.0, float(rospy.get_param('~home_localization_timeout', 15.0)))
        self.allow_voice_stop = bool(rospy.get_param('~allow_voice_stop', False))
        seed = int(rospy.get_param('~random_seed', -1))
        self.randomizer = random.Random(None if seed < 0 else seed)

        self.lock = threading.RLock()
        self.cancel_event = threading.Event()
        self.ready = False
        self.pending_initial_stamp = None
        self.automatic_initial_stamp = None
        self.active = False
        self.speech_lock = threading.RLock()
        self.speech_active = False
        self.speech_started = 0
        self.progress_lock = threading.RLock()
        self.last_progress_pose = None
        self.last_progress_time = 0.0

        self.client = actionlib.SimpleActionClient('move_base', MoveBaseAction)
        if not self.client.wait_for_server(rospy.Duration(60)):
            raise RuntimeError('move_base is unavailable')
        self.clear_costmaps_service = rospy.ServiceProxy('/move_base/clear_costmaps', Empty)

        self.voice_pub = rospy.Publisher('/voiceWords', String, queue_size=30)
        self.active_pub = rospy.Publisher('/carebot/comprehensive_active', Bool,
                                          queue_size=1, latch=True)
        self.sequence_pub = rospy.Publisher('/carebot/comprehensive_sequence', String,
                                            queue_size=1, latch=True)
        self.illuminance_pub = rospy.Publisher('/get_illuminance', String, queue_size=5)
        self.temperature_pub = rospy.Publisher('/get_temperature', String, queue_size=5)
        self.humidity_pub = rospy.Publisher('/get_humidity', String, queue_size=5)
        self.smoke_pub = rospy.Publisher('/get_smoke', String, queue_size=5)
        self.light_pub = rospy.Publisher('/post_light', Int32, queue_size=5)
        self.stop_pub = rospy.Publisher('/cmd_vel', Twist, queue_size=2)
        self.awake_pub = rospy.Publisher('/awake_flag', Int8, queue_size=2)
        # 不 latch 初始位姿，避免行驶中重连的 AMCL 再次收到旧 HOME 重置。
        self.initial_pub = rospy.Publisher('/initialpose', PoseWithCovarianceStamped,
                                           queue_size=1)

        self.voice_sub = rospy.Subscriber('/voice_words', String, self.voice_command, queue_size=20)
        self.initial_sub = rospy.Subscriber('/initialpose', PoseWithCovarianceStamped,
                                            self.initial_pose, queue_size=1)
        self.ready_sub = rospy.Subscriber('/navigation/localization_ready', PoseWithCovarianceStamped,
                                          self.localization_ready, queue_size=1)
        self.speech_sub = rospy.Subscriber('/voice_speaking', Bool,
                                           self.speech_state, queue_size=20)

        # 失败恢复：规划失败后原地转一整圈，让激光把四周重新扫一遍，
        # 刷掉残留/遮挡造成的障碍标记，再重试同一个目标。
        self.scan_lock = threading.RLock()
        self.scan_min_range = None
        self.pose_lock = threading.RLock()
        self.pose_yaw = None
        self.recovery_rotation_speed = max(
            0.2, float(rospy.get_param('~recovery_rotation_speed', 0.7)))
        self.recovery_min_clearance = max(
            0.12, float(rospy.get_param('~recovery_min_clearance', 0.24)))
        self._scan_sub = rospy.Subscriber('/scan_filtered', LaserScan,
                                          self.scan_state, queue_size=2)
        self._pose_sub = rospy.Subscriber('/amcl_pose', PoseWithCovarianceStamped,
                                          self.pose_state, queue_size=2)

        # 与创新巡检互斥，避免两个任务同时控制底盘。
        self.innovation_active = False
        self.task_active_pub = rospy.Publisher('/carebot/comprehensive_task_active', Bool,
                                               queue_size=1, latch=True)
        rospy.Subscriber('/innovation/active', Bool, self.innovation_state, queue_size=1)
        self.active_pub.publish(Bool(data=False))
        self.task_active_pub.publish(Bool(data=False))
        rospy.on_shutdown(self.shutdown)
        rospy.loginfo('Comprehensive elderly-care task is idle and waiting for the start phrase.')

    def innovation_state(self, msg):
        self.innovation_active = bool(msg.data)

    def initial_pose(self, msg):
        with self.lock:
            if (self.automatic_initial_stamp is not None and
                    msg.header.stamp == self.automatic_initial_stamp and
                    msg.header.frame_id.lstrip('/') == self.frame.lstrip('/')):
                # 自己的初始化请求不能撤销自己；晚到的回环也不能清除已完成的就绪状态。
                return
            self.ready = False
            self.pending_initial_stamp = msg.header.stamp
            self.automatic_initial_stamp = None
        self.cancel('initial pose changed')

    def localization_ready(self, msg):
        with self.lock:
            if msg.header.frame_id.lstrip('/') != self.frame.lstrip('/'):
                return
            if self.pending_initial_stamp is not None and msg.header.stamp != self.pending_initial_stamp:
                return
            self.ready = True
        rospy.loginfo('Comprehensive task localization is ready.')

    def speech_state(self, msg):
        with self.speech_lock:
            active = bool(msg.data)
            if active and not self.speech_active:
                self.speech_started += 1
            self.speech_active = active

    def speech_marker(self):
        with self.speech_lock:
            return self.speech_started

    def wait_for_speech(self, marker, start_timeout, fallback_pause=0.0):
        """Wait for the real TTS playback cycle when the voice node supports it."""
        if self.speech_sub.get_num_connections() == 0:
            return self.wait(fallback_pause)

        deadline = time.time() + max(0.0, start_timeout)
        started = False
        while not self.cancelled() and time.time() < deadline:
            with self.speech_lock:
                started = self.speech_started > marker
            if started:
                break
            time.sleep(0.02)
        if not started:
            return not self.cancelled()

        deadline = time.time() + self.speech_finish_timeout
        while not self.cancelled() and time.time() < deadline:
            with self.speech_lock:
                active = self.speech_active
            if not active:
                return self.wait(self.speech_gap)
            time.sleep(0.02)
        if not self.cancelled():
            rospy.logwarn('Timed out waiting for speech playback to finish.')
        return not self.cancelled()

    def voice_command(self, msg):
        text = normalize_voice_text(msg.data)
        if is_innovation_start(text):
            # Innovation is handled by innovation_memory_task.py; avoid a
            # duplicate task trigger from this node.
            return
        elif is_comprehensive_start(text):
            rospy.loginfo('Comprehensive start trigger received: %s', ros_text(text))
            self.start()
        elif text in STOP_COMMANDS:
            if self.active and not self.allow_voice_stop:
                rospy.logwarn('Ignored voice stop during comprehensive task: %s',
                              ros_text(text))
            else:
                self.cancel('voice stop')

    def start(self):
        with self.lock:
            if self.active:
                # Repeated hardware wakeups must not reopen ASR during the
                # robot's own announcements or restart HOME initialization.
                self.awake_pub.publish(Int8(data=0))
                rospy.logwarn('Comprehensive task is already active; duplicate start ignored.')
                return
            if self.innovation_active:
            # Innovation patrol is active; do not let two tasks control the base.
                rospy.logwarn('Innovation fall detection is active; refuse to start.')
                self.speak(u'请先关闭创新功能，再启动综合任务')
                return
            if (not self.auto_initialize_home and
                    self.require_localization_ready and not self.ready):
                rospy.logwarn('Comprehensive task rejected before localization readiness.')
                self.speak(u'请先设置小车初始位置')
                return
            if not self.auto_initialize_home and not self.ready:
                rospy.loginfo('Localization-ready status is unavailable; starting the comprehensive task through move_base.')
            self.active = True
            self.cancel_event.clear()
            self.active_pub.publish(Bool(data=True))
            self.task_active_pub.publish(Bool(data=True))
            # Continuous recognition otherwise hears the robot's own TTS and
            # can turn phrases into movement/stop commands.  Restore it when
            # the complete route finishes.
            self.awake_pub.publish(Int8(data=0))
        worker = threading.Thread(target=self.run)
        worker.daemon = True
        worker.start()

    def cancel(self, reason):
        with self.lock:
            if not self.active:
                return
            self.cancel_event.set()
            self.cancel_navigation_goal()
            self.stop_pub.publish(Twist())
        rospy.logwarn('Comprehensive task cancellation requested: %s', reason)

    def cancel_navigation_goal(self):
        state = self.client.get_state()
        if state in (GoalStatus.PENDING, GoalStatus.ACTIVE,
                     GoalStatus.PREEMPTING, GoalStatus.RECALLING):
            self.client.cancel_goal()

    def cancelled(self):
        return self.cancel_event.is_set() or rospy.is_shutdown()

    def initialize_home(self):
        if not self.auto_initialize_home:
            return not self.cancelled()
        deadline = time.time() + self.home_localization_timeout
        # 启动时丢弃之前 latched 的就绪状态；只接受本次请求时间戳对应的结果。
        with self.lock:
            self.ready = False
            self.pending_initial_stamp = None
        while not self.cancelled() and time.time() < deadline:
            if (self.initial_pub.get_num_connections() > 0 and
                    self.ready_sub.get_num_connections() > 0):
                break
            time.sleep(.05)
        if self.cancelled():
            return False
        if time.time() >= deadline:
            rospy.logerr('Automatic HOME initialization unavailable: localization topics not connected.')
            return False
        msg = PoseWithCovarianceStamped()
        msg.header.frame_id = self.frame
        msg.header.stamp = rospy.Time.now()
        msg.pose.pose = copy.deepcopy(self.locations['HOME'])
        # 手工放车存在少量误差，保留 10 cm / 约 8.6 度初始分布供激光校正。
        msg.pose.covariance[0] = msg.pose.covariance[7] = .10 ** 2
        msg.pose.covariance[35] = .15 ** 2
        with self.lock:
            if self.cancelled():
                return False
            self.ready = False
            self.pending_initial_stamp = msg.header.stamp
            self.automatic_initial_stamp = msg.header.stamp
        self.stop_pub.publish(Twist())
        self.initial_pub.publish(msg)
        rospy.loginfo('Automatic HOME initialization requested; waiting for stationary localization.')
        while not self.cancelled() and time.time() < deadline:
            with self.lock:
                if self.ready and self.pending_initial_stamp == msg.header.stamp:
                    rospy.loginfo('Automatic HOME localization complete; starting the task route.')
                    return True
            time.sleep(.05)
        if not self.cancelled():
            rospy.logerr('Automatic HOME localization timed out; no navigation goal sent.')
        return False

    def wait(self, seconds):
        deadline = time.time() + max(0.0, seconds)
        while not self.cancelled() and time.time() < deadline:
            time.sleep(min(0.05, max(0.0, deadline - time.time())))
        return not self.cancelled()

    def speak(self, text):
        if self.cancelled():
            return False
        # move_base has already reported success at task points; reinforce the
        # stationary state before every announcement.
        self.stop_pub.publish(Twist())
        marker = self.speech_marker()
        self.voice_pub.publish(String(data=ros_text(text)))
        pause = min(self.speech_max_pause,
                    max(self.speech_min_pause, len(text) * self.speech_seconds_per_char))
        return self.wait_for_speech(marker, self.speech_start_timeout, pause)

    def request_sensor(self, publisher):
        """Trigger one sensor reading and wait for its spoken result."""
        marker = self.speech_marker()
        publisher.publish(String())
        return self.wait_for_speech(marker, self.sensor_wait, self.sensor_wait)

    def request_device(self, publisher, value):
        """Trigger one device action and wait for any spoken confirmation."""
        marker = self.speech_marker()
        publisher.publish(value)
        return self.wait_for_speech(marker, self.sensor_wait, 0.2)

    def clear_navigation_costmaps(self, name, attempt):
        """Keep normal handoffs continuous; refresh old observations on retry."""
        if not self.clear_costmaps_before_goal and attempt == 0:
            return not self.cancelled()
        self.stop_pub.publish(Twist())
        try:
            rospy.wait_for_service('/move_base/clear_costmaps',
                                   timeout=self.clear_costmaps_timeout)
            self.clear_costmaps_service()
            rospy.loginfo('Cleared navigation costmaps before %s (attempt %d).',
                          name, attempt + 1)
        except (rospy.ROSException, rospy.ServiceException) as error:
            # A missing maintenance service must not disable otherwise valid
            # navigation.  move_base can still apply its own recovery chain.
            rospy.logwarn('Could not clear navigation costmaps before %s: %s',
                          name, error)
            return not self.cancelled()
        return self.wait(self.costmap_settle_time)

    def reset_navigation_progress(self):
        with self.progress_lock:
            self.last_progress_pose = None
            self.last_progress_time = time.time()

    def navigation_feedback(self, feedback):
        pose = feedback.base_position.pose
        current = (pose.position.x, pose.position.y,
                   pose.orientation.x, pose.orientation.y,
                   pose.orientation.z, pose.orientation.w)
        now = time.time()
        with self.progress_lock:
            previous = self.last_progress_pose
            if previous is None:
                self.last_progress_pose = current
                self.last_progress_time = now
                return
            linear = math.hypot(current[0] - previous[0],
                                current[1] - previous[1])
            quaternion_dot = abs(sum(current[index] * previous[index]
                                     for index in range(2, 6)))
            quaternion_dot = min(1.0, max(0.0, quaternion_dot))
            angular = 2.0 * math.acos(quaternion_dot)
            if (linear >= self.progress_linear_threshold or
                    angular >= self.progress_angular_threshold):
                self.last_progress_pose = current
                self.last_progress_time = now

    def navigation_stalled(self):
        if self.navigation_stuck_timeout <= 0.0:
            return False
        with self.progress_lock:
            return time.time() - self.last_progress_time >= self.navigation_stuck_timeout

    def navigate(self, name):
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = self.frame
        goal.target_pose.pose = self.locations[name]
        for attempt in range(self.max_goal_retries + 1):
            if self.cancelled():
                return False
            if attempt > 0:
                # 上一次失败：先原地转一整圈，让激光把四周重新扫一遍，
                # 刷掉导致“无路可走”的障碍标记，再重试。
                # 连转都转不了就当场判定失败，不做无意义的盲重试。
                if not self.rotate_for_recovery():
                    rospy.logerr('Navigation to %s failed and rotation recovery '
                                 'is not possible; giving up.', name)
                    return False
            if not self.clear_navigation_costmaps(name, attempt):
                return False
            goal.target_pose.header.stamp = rospy.Time.now()
            self.reset_navigation_progress()
            self.client.send_goal(goal, feedback_cb=self.navigation_feedback)
            deadline = time.time() + self.goal_timeout
            stalled = False
            while not self.cancelled() and time.time() < deadline:
                if self.client.wait_for_result(rospy.Duration(0.2)):
                    break
                if self.navigation_stalled():
                    stalled = True
                    rospy.logwarn('Navigation to %s made no progress for %.1f seconds; '
                                  'clearing costmaps and retrying.',
                                  name, self.navigation_stuck_timeout)
                    self.client.cancel_goal()
                    self.client.wait_for_result(rospy.Duration(0.5))
                    self.stop_pub.publish(Twist())
                    break
            if self.cancelled():
                self.cancel_navigation_goal()
                return False
            if stalled:
                pass
            elif time.time() >= deadline:
                rospy.logwarn('Timed out navigating to %s.', name)
                self.cancel_navigation_goal()
            elif self.client.get_state() == GoalStatus.SUCCEEDED:
                self.stop_pub.publish(Twist())
                rospy.loginfo('Comprehensive task reached %s.', name)
                return self.wait(self.waypoint_pause)
            else:
                rospy.logwarn('Navigation to %s failed, status=%s.', name, self.client.get_state())
            if attempt < self.max_goal_retries and not self.wait(self.retry_delay):
                return False
        return False

    # ------------------------------------------------------------------
    # 失败恢复：原地转一整圈，让激光重新观测
    # ------------------------------------------------------------------
    def scan_state(self, scan):
        minimum = None
        for distance in scan.ranges:
            if math.isnan(distance) or math.isinf(distance):
                continue
            if distance < scan.range_min:
                continue
            if minimum is None or distance < minimum:
                minimum = distance
        with self.scan_lock:
            self.scan_min_range = minimum

    def pose_state(self, msg):
        q = msg.pose.pose.orientation
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                         1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        with self.pose_lock:
            self.pose_yaw = yaw

    def rotate_for_recovery(self):
        """原地转一整圈再重试；转不动（贴墙）就判定失败。"""
        with self.scan_lock:
            clearance = self.scan_min_range
        if clearance is not None and clearance < self.recovery_min_clearance:
            rospy.logwarn('Recovery rotation skipped: obstacle at %.2f m.', clearance)
            return False
        with self.pose_lock:
            previous = self.pose_yaw
        if previous is None:
            rospy.logwarn('Recovery rotation skipped: no /amcl_pose feedback yet.')
            return False
        self.stop_pub.publish(Twist())
        rospy.loginfo('Recovery rotation: one full turn at %.2f rad/s.',
                      self.recovery_rotation_speed)
        command = Twist()
        command.angular.z = self.recovery_rotation_speed
        travelled = 0.0
        deadline = (time.time() +
                    (2.0 * math.pi / self.recovery_rotation_speed) * 2.0 + 3.0)
        rate = rospy.Rate(20)
        while not self.cancelled() and time.time() < deadline:
            self.stop_pub.publish(command)
            with self.pose_lock:
                yaw = self.pose_yaw
            if yaw is not None:
                travelled += abs(math.atan2(math.sin(yaw - previous),
                                            math.cos(yaw - previous)))
                previous = yaw
                if travelled >= 2.0 * math.pi:
                    break
            rate.sleep()
        self.stop_pub.publish(Twist())
        self.wait(0.4)  # 让最后一圈扫描写进代价地图
        rospy.loginfo('Recovery rotation travelled %.2f rad.', travelled)
        return (not self.cancelled()) and travelled >= math.pi * 1.6

    def task_a(self):
        if not self.speak(u'光照强度检测'):
            return False
        if not self.request_sensor(self.illuminance_pub):
            return False
        if not self.speak(u'温湿度检测'):
            return False
        if not self.request_sensor(self.temperature_pub):
            return False
        return self.request_sensor(self.humidity_pub)

    def task_b(self):
        return self.speak(u'书房漏水检测，未发现漏水')

    def task_c(self):
        if not self.speak(u'厨房烟雾检测'):
            return False
        if not self.request_sensor(self.smoke_pub):
            return False
        # 按需求只播报“启动风扇”，不向继电器发送开启指令。
        return self.speak(u'启动风扇')

    def task_d(self):
        if not self.speak(u'启动电灯'):
            return False
        return self.request_device(self.light_pub, Int32(data=1))

    def perform_room_task(self, name):
        return {'B': self.task_b, 'C': self.task_c, 'D': self.task_d}[name]()

    def run(self):
        failed_at = None
        try:
            if not self.speak(u'智慧养老护理组，飞龙在天队启动'):
                return
            if not self.initialize_home():
                failed_at = 'localization'
                return
            if not self.navigate('Q') or not self.speak(u'检测二维码'):
                failed_at = 'Q'
                return

            sequence = self.randomizer.sample(['B', 'C', 'D'], 3)
            sequence_code = ''.join(sequence)
            self.sequence_pub.publish(String(data=sequence_code))
            rospy.loginfo('Comprehensive task random room sequence: %s', sequence_code)
            if not self.speak(sequence_announcement(sequence)):
                return

            if (not self.navigate('A') or not self.speak(ROOM_ARRIVALS['A']) or
                    not self.task_a()):
                failed_at = 'A'
                return

            for name in sequence:
                if (not self.navigate(name) or not self.speak(ROOM_ARRIVALS[name]) or
                        not self.perform_room_task(name)):
                    failed_at = name
                    return
            if not self.navigate('HOME'):
                failed_at = 'HOME'
        except Exception as error:
            rospy.logerr('Comprehensive task failed: %s', error)
            failed_at = 'exception'
        finally:
            self.cancel_navigation_goal()
            self.stop_pub.publish(Twist())
            with self.lock:
                was_cancelled = self.cancel_event.is_set()
                self.active = False
                self.cancel_event.clear()
                self.active_pub.publish(Bool(data=False))
                self.task_active_pub.publish(Bool(data=False))
                self.awake_pub.publish(Int8(data=1))
            if failed_at and not was_cancelled and not rospy.is_shutdown():
                self.speak(u'综合任务中止')

    def shutdown(self):
        self.cancel_event.set()
        self.cancel_navigation_goal()
        self.stop_pub.publish(Twist())
        self.active_pub.publish(Bool(data=False))
        self.task_active_pub.publish(Bool(data=False))
        self.awake_pub.publish(Int8(data=1))


if __name__ == '__main__':
    rospy.init_node('comprehensive_care_task')
    try:
        ComprehensiveCareTask()
        rospy.spin()
    except (ValueError, RuntimeError, IOError) as error:
        rospy.logfatal('Comprehensive task configuration error: %s', error)
        sys.exit(1)
