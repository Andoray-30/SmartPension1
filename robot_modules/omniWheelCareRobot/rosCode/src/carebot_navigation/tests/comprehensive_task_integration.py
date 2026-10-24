#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""Isolated comprehensive-task regression; starts no hardware or real navigation."""
from __future__ import print_function

import json
import argparse
import copy
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import shutil
import xmlrpclib

import actionlib
import rospy
from geometry_msgs.msg import PoseWithCovarianceStamped, Twist
from move_base_msgs.msg import MoveBaseAction, MoveBaseResult
from std_msgs.msg import Bool, Int8, Int32, String
from std_srvs.srv import Empty, EmptyResponse

from carebot_navigation.route_config import load_route_config


def wait_until(predicate, timeout=8.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(.02)
    raise AssertionError('Timed out waiting for comprehensive-task event')


def decode(value):
    return value.decode('utf-8') if isinstance(value, bytes) else value


def master_ready(uri):
    try:
        xmlrpclib.ServerProxy(uri).getPid('/comprehensive_task_regression')
        return True
    except Exception:
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--hold-first-goal', type=float, default=0.0)
    parser.add_argument('--localization-timeout-test', action='store_true')
    args = parser.parse_args()
    if args.hold_first_goal < 0 or args.hold_first_goal > 30:
        raise ValueError('hold-first-goal must be between 0 and 30 seconds')
    uri = 'http://127.0.0.1:11329'
    if os.environ.get('ROS_MASTER_URI') != uri:
        raise RuntimeError('Dedicated isolated master required')
    if master_ready(uri):
        raise RuntimeError('Isolated test port is already in use')

    package = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config_path = os.path.join(package, 'config', 'position_nav_waypoints.yaml')
    frame, unused_home, locations, unused_order, unused_tasks = load_route_config(config_path)
    node_path = os.path.join(package, 'nodes', 'comprehensive_care_task.py')
    temp = tempfile.mkdtemp(prefix='smartpension-comprehensive-test-')
    os.environ['ROS_HOME'] = temp
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    os.environ['PYTHONUNBUFFERED'] = '1'
    processes, goals, voices, active_states, sequences, events, velocities, awake_states = [], [], [], [], [], [], [], []
    clear_requests = []
    preempted_goals = []
    initial_requests, ready_messages, goals_before_localization = [], [], []
    nomotion_updates = []
    fake_speaking, goals_started_while_speaking = [False], []
    log = open(os.path.join(temp, 'test.log'), 'w+')

    try:
        processes.append(subprocess.Popen(['roscore', '-p', '11329'], cwd=temp,
                         preexec_fn=os.setsid, stdout=log, stderr=log))
        wait_until(lambda: master_ready(uri), timeout=15.0)
        rospy.init_node('comprehensive_task_regression', disable_signals=True)

        speaking = rospy.Publisher('/voice_speaking', Bool, queue_size=10, latch=True)
        speaking.publish(Bool(data=False))
        amcl = rospy.Publisher('/amcl_pose', PoseWithCovarianceStamped, queue_size=10)
        stale_ready = rospy.Publisher('/navigation/localization_ready',
                                      PoseWithCovarianceStamped, queue_size=1, latch=True)
        stale = PoseWithCovarianceStamped()
        stale.header.frame_id = frame
        stale.header.stamp = rospy.Time.now() - rospy.Duration(60)
        stale.pose.pose = copy.deepcopy(locations['HOME'])
        stale_ready.publish(stale)

        def publish_amcl():
            if initial_requests and not args.localization_timeout_test:
                pose = copy.deepcopy(initial_requests[-1])
                pose.header.stamp = rospy.Time.now()
                amcl.publish(pose)

        def initialize_pose(msg):
            initial_requests.append(copy.deepcopy(msg))
            stale_ready.publish(stale)  # 本次初始化期间再注入旧就绪消息，必须被忽略。
            publish_amcl()

        initial_sub = rospy.Subscriber('/initialpose', PoseWithCovarianceStamped, initialize_pose)
        ready_sub = rospy.Subscriber('/navigation/localization_ready', PoseWithCovarianceStamped,
                                     lambda msg: ready_messages.append(copy.deepcopy(msg)))

        def nomotion(unused_request):
            nomotion_updates.append(time.time())
            publish_amcl()
            return EmptyResponse()

        nomotion_service = rospy.Service('/request_nomotion_update', Empty, nomotion)

        def finish_speech():
            fake_speaking[0] = False
            if not rospy.is_shutdown():
                try:
                    speaking.publish(Bool(data=False))
                except rospy.ROSException:
                    if not rospy.is_shutdown():
                        raise

        def voice_output(msg):
            voices.append(decode(msg.data))
            fake_speaking[0] = True
            speaking.publish(Bool(data=True))
            timer = threading.Timer(.03, finish_speech)
            timer.daemon = True
            timer.start()

        def execute(goal):
            if len(initial_requests) != 1 or len(nomotion_updates) < 3 or not clear_requests:
                goals_before_localization.append(len(goals))
            goals_started_while_speaking.append(fake_speaking[0])
            goals.append(goal.target_pose)
            # 在假 action server 保持首目标超过旧 10 秒门槛，验证不会被外层抢先撤销。
            if len(goals) == 1:
                deadline = time.time() + args.hold_first_goal
                while time.time() < deadline and not rospy.is_shutdown():
                    if server.is_preempt_requested():
                        preempted_goals.append(len(goals))
                        server.set_preempted(MoveBaseResult())
                        return
                    time.sleep(.02)
            server.set_succeeded(MoveBaseResult())

        server = actionlib.SimpleActionServer('/move_base', MoveBaseAction,
                                              execute_cb=execute, auto_start=False)
        server.start()

        def clear_costmaps(unused_request):
            clear_requests.append(time.time())
            return EmptyResponse()

        clear_service = rospy.Service('/move_base/clear_costmaps', Empty, clear_costmaps)

        subscribers = [
            rospy.Subscriber('/voiceWords', String, voice_output),
            rospy.Subscriber('/carebot/comprehensive_active', Bool,
                             lambda msg: active_states.append(bool(msg.data))),
            rospy.Subscriber('/carebot/comprehensive_sequence', String,
                             lambda msg: sequences.append(decode(msg.data))),
            rospy.Subscriber('/get_illuminance', String,
                             lambda msg: events.append(('get_illuminance', msg.data))),
            rospy.Subscriber('/get_temperature', String,
                             lambda msg: events.append(('get_temperature', msg.data))),
            rospy.Subscriber('/get_humidity', String,
                             lambda msg: events.append(('get_humidity', msg.data))),
            rospy.Subscriber('/get_smoke', String,
                             lambda msg: events.append(('get_smoke', msg.data))),
            rospy.Subscriber('/post_light', Int32,
                             lambda msg: events.append(('post_light', msg.data))),
            rospy.Subscriber('/post_switch1', Int32,
                             lambda msg: events.append(('post_switch1', msg.data))),
            rospy.Subscriber('/post_switch', Int32,
                             lambda msg: events.append(('post_switch', msg.data))),
            rospy.Subscriber('/cmd_vel', Twist, lambda msg: velocities.append(msg)),
            rospy.Subscriber('/awake_flag', Int8, lambda msg: awake_states.append(msg.data)),
        ]
        voice = rospy.Publisher('/voice_words', String, queue_size=10)
        # 真实定位初始化节点 + 合成 AMCL，不连接任何实车驱动。
        processes.append(subprocess.Popen([
            sys.executable, os.path.join(package, 'nodes', 'navigation_pose_initializer.py'),
            '_updates:=3', '_update_period:=0.1'], cwd=temp,
            preexec_fn=os.setsid, stdout=log, stderr=log))
        processes.append(subprocess.Popen([
            sys.executable, node_path,
            '_waypoints_file:=' + config_path,
            '_random_seed:=7', '_goal_timeout:=' + str(max(5, args.hold_first_goal + 5)),
            '_max_goal_retries:=0',
            '_home_localization_timeout:=' + ('1.5' if args.localization_timeout_test else '5'),
            '_waypoint_pause:=0', '_sensor_wait:=0', '_speech_min_pause:=0',
            '_speech_max_pause:=0', '_speech_seconds_per_char:=0'], cwd=temp,
            preexec_fn=os.setsid, stdout=log, stderr=log))

        wait_until(lambda: voice.get_num_connections() > 0)
        wait_until(lambda: subscribers[0].get_num_connections() > 0)
        wait_until(lambda: subscribers[1].get_num_connections() > 0)
        wait_until(lambda: subscribers[-1].get_num_connections() > 0)
        wait_until(lambda: speaking.get_num_connections() > 0)
        wait_until(lambda: amcl.get_num_connections() > 0)
        # 连接计数建立后留出首帧握手时间，避免假 TTS 漏掉启动时的一次性播报。
        time.sleep(.5)
        voice.publish(String(data=u'开启综合任务'.encode('utf-8')))
        wait_until(lambda: active_states and active_states[-1] is True)
        if args.localization_timeout_test:
            wait_until(lambda: active_states[-1] is False, timeout=8)
            wait_until(lambda: u'综合任务中止' in voices)
            wait_until(lambda: awake_states and awake_states[-1] == 1)
            wait_until(lambda: not fake_speaking[0])
            assert not goals, goals
            assert len(initial_requests) == 1, initial_requests
            assert not events and not sequences and not clear_requests
            assert all(abs(msg.linear.x) < 1e-9 and abs(msg.angular.z) < 1e-9 for msg in velocities)
            print(json.dumps(dict(result='PASS', scenario='localization_timeout',
                                  initial_requests=len(initial_requests), navigation_goals=len(goals),
                                  stale_ready_rejected=True, hardware_commands=0)))
            return
        # A false recognition of the ordinary stop phrase must not destroy the
        # stored QR room sequence after the living-room tasks begin.
        wait_until(lambda: u'当前位于客厅' in voices, timeout=8 + args.hold_first_goal)
        voice.publish(String(data=u'小车停止'.encode('utf-8')))
        wait_until(lambda: len(goals) == 6 and active_states and active_states[-1] is False,
                   timeout=15.0)
        wait_until(lambda: awake_states and awake_states[-1] == 1)

        assert u'请先设置小车初始位置' not in voices, voices

        assert len(sequences) == 1, sequences
        sequence = list(sequences[0])
        assert sorted(sequence) == ['B', 'C', 'D'] and len(sequence) == 3, sequence
        expected_names = ['Q', 'A'] + sequence + ['HOME']
        assert [goal.pose for goal in goals] == [locations[name] for name in expected_names]
        assert all(goal.header.frame_id == frame for goal in goals)

        expected_voice = [u'智慧养老护理组，飞龙在天队启动', u'光照强度检测',
                          u'温湿度检测', u'检测二维码', u'启动风扇', u'启动电灯',
                          u'书房漏水检测，未发现漏水', u'厨房烟雾检测',
                          u'当前位于客厅', u'当前位于书房', u'当前位于厨房',
                          u'当前位于卧室']
        for phrase in expected_voice:
            assert phrase in voices, (phrase, voices)
        room_names = {'B': u'书房', 'C': u'厨房', 'D': u'卧室'}
        announcement = u'首先前往%s，之后前往%s，最后前往%s' % tuple(
            room_names[name] for name in sequence)
        assert announcement in voices, (announcement, voices)
        # 不同 ROS 话题由独立线程接收，零等待假服务不保证跨话题的回调到达顺序。
        # 精确检查每种动作只出现一次；房间执行顺序由上面的 action 目标序列检查。
        assert sorted(name for name, value in events) == sorted([
            'get_illuminance', 'get_temperature', 'get_humidity',
            'get_smoke', 'post_light']), events
        assert ('post_light', 1) in events
        assert not any(name.startswith('post_switch') for name, value in events), events
        assert active_states.count(True) == 1 and active_states[-1] is False, active_states
        assert 0 in awake_states and awake_states[-1] == 1, awake_states
        assert not any(goals_started_while_speaking), goals_started_while_speaking
        assert len(initial_requests) == 1, initial_requests
        initial = initial_requests[0]
        assert initial.pose.pose == locations['HOME'], initial
        assert initial.header.frame_id == frame
        assert initial.pose.covariance[0] > 0 and initial.pose.covariance[35] > 0
        assert any(msg.header.stamp == initial.header.stamp for msg in ready_messages)
        assert not goals_before_localization, goals_before_localization
        assert len(clear_requests) == 1, clear_requests  # 只在本轮初始化完成时刷新一次。
        assert not preempted_goals, preempted_goals
        assert all(abs(msg.linear.x) < 1e-9 and abs(msg.angular.z) < 1e-9 for msg in velocities)
        print(json.dumps(dict(result='PASS', route=expected_names,
                              sequence=sequences[0], event_names=[name for name, value in events],
                              active_states=active_states, clear_costmaps=len(clear_requests),
                              first_goal_hold_seconds=args.hold_first_goal,
                              preempted_goals=preempted_goals,
                              automatic_home_initializations=len(initial_requests),
                              nomotion_updates=len(nomotion_updates),
                              goals_before_localization=len(goals_before_localization),
                              zero_velocity_messages=len(velocities))))
    except Exception:
        log.flush()
        with open(os.path.join(temp, 'test.log')) as stream:
            print(''.join(stream.readlines()[-60:]))
        raise
    finally:
        if rospy.core.is_initialized():
            rospy.signal_shutdown('Isolated comprehensive task test finished')
        for process in reversed(processes):
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGINT)
                deadline = time.time() + 5
                while process.poll() is None and time.time() < deadline:
                    time.sleep(.1)
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                process.wait()
        log.close()
        shutil.rmtree(temp)


if __name__ == '__main__':
    main()
