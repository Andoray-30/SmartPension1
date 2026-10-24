#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""隔离 master 中验证真实语音桥接；不启动麦克风、底盘或导航驱动。"""
from __future__ import print_function
import json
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
from geometry_msgs.msg import PoseWithCovarianceStamped
from move_base_msgs.msg import MoveBaseAction, MoveBaseResult
from std_msgs.msg import String
from carebot_navigation.route_config import load_route_config


def wait_until(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(.02)
    raise AssertionError('Timed out waiting for integration event')


def main():
    uri = 'http://127.0.0.1:11329'
    if os.environ.get('ROS_MASTER_URI') != uri:
        raise RuntimeError('Dedicated isolated master required')
    try:
        xmlrpclib.ServerProxy(uri).getPid('/voice_navigation_regression')
    except Exception:
        pass
    else:
        raise RuntimeError('Isolated test port is already in use')
    package = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    frame, append_home, locations, order, tasks = load_route_config(
        os.path.join(package, 'config', 'position_nav_waypoints.yaml'))
    temp = tempfile.mkdtemp(prefix='smartpension-voice-test-')
    os.environ['ROS_HOME'] = temp
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    os.environ['PYTHONUNBUFFERED'] = '1'
    processes, goals, velocities = [], [], []
    hold, cancelled = threading.Event(), threading.Event()
    log = open(os.path.join(temp, 'test.log'), 'w+')
    try:
        processes.append(subprocess.Popen(['roscore', '-p', '11329'], cwd=temp,
                         preexec_fn=os.setsid, stdout=log, stderr=log))
        wait_until(lambda: master_ready(uri), timeout=15.0)
        rospy.init_node('voice_navigation_regression', disable_signals=True)

        def execute(goal):
            goals.append(goal.target_pose)
            if hold.is_set():
                wait_until(lambda: server.is_preempt_requested() or rospy.is_shutdown())
                cancelled.set()
                server.set_preempted(MoveBaseResult())
            else:
                server.set_succeeded(MoveBaseResult())

        server = actionlib.SimpleActionServer('/move_base', MoveBaseAction,
                                              execute_cb=execute, auto_start=False)
        server.start()
        # 若桥接错误地发布速度，本测试立即记录；没有任何真实底盘订阅者。
        from geometry_msgs.msg import Twist
        velocity_sub = rospy.Subscriber('/cmd_vel', Twist, lambda m: velocities.append(m))
        voice = rospy.Publisher('/voice_words', String, queue_size=10)
        initial = rospy.Publisher('/initialpose', PoseWithCovarianceStamped, queue_size=1)
        ready = rospy.Publisher('/navigation/localization_ready', PoseWithCovarianceStamped,
                                queue_size=1, latch=True)
        processes.append(subprocess.Popen([sys.executable,
                         os.path.join(package, 'nodes', 'voice_navigation_goals.py')],
                         cwd=temp, preexec_fn=os.setsid, stdout=log, stderr=log))
        wait_until(lambda: voice.get_num_connections() > 0)
        voice.publish(String(data=u'前往A点'.encode('utf-8')))
        time.sleep(.3)
        assert not goals, 'A goal was sent before localization readiness'

        pose = PoseWithCovarianceStamped()
        pose.header.frame_id, pose.header.stamp = frame, rospy.Time.now()
        pose.pose.pose.orientation.w = 1.
        initial.publish(pose)
        time.sleep(.15)
        ready.publish(pose)
        time.sleep(.2)
        phrases = [(u'前往A点', 'A'), (u'小车前往B点', 'B'),
                   (u'去厨房', 'C'), (u'前往卧室', 'D'),
                   (u'前往Q点', 'Q'), (u'返回起点', 'HOME')]
        for phrase, name in phrases:
            count = len(goals)
            voice.publish(String(data=phrase.encode('utf-8')))
            wait_until(lambda: len(goals) == count + 1)
            assert goals[-1].header.frame_id == frame
            assert goals[-1].pose == locations[name], name
            time.sleep(.12)
        for phrase in (u'不要前往A点', u'前往E点', u'小车去I点', u'小车唤醒'):
            voice.publish(String(data=phrase.encode('utf-8')))
            time.sleep(.1)
        assert len(goals) == 6, 'Unknown or legacy text was dispatched twice'

        hold.set()
        voice.publish(String(data=u'前往A点'.encode('utf-8')))
        wait_until(lambda: len(goals) == 7)
        voice.publish(String(data=u'小车停止'.encode('utf-8')))
        wait_until(cancelled.is_set)
        assert not velocities, 'Voice goal bridge must not publish chassis velocity'
        print(json.dumps(dict(result='PASS', aliases=[n for p, n in phrases],
                              goal_count=len(goals), stop_cancelled=True,
                              blocked_before_localization=True, velocity_count=len(velocities))))
    except Exception:
        log.flush()
        with open(os.path.join(temp, 'test.log')) as stream:
            print(''.join(stream.readlines()[-45:]))
        raise
    finally:
        if rospy.core.is_initialized():
            rospy.signal_shutdown('Isolated voice test finished')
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


def master_ready(uri):
    try:
        xmlrpclib.ServerProxy(uri).getPid('/voice_navigation_regression')
        return True
    except Exception:
        return False


if __name__ == '__main__':
    main()
