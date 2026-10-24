#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""Exercise the two real legacy motion binaries on an isolated ROS master."""
from __future__ import print_function
import json
import os
import signal
import subprocess
import tempfile
import time
import xmlrpclib

import rospy
from geometry_msgs.msg import PoseStamped, Twist
from std_msgs.msg import Bool, Int8, Int32, String


def wait_for(predicate, seconds=10):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(.02)
    raise AssertionError('Timed out waiting for motion-interlock event')


def main():
    uri = 'http://127.0.0.1:11329'
    if os.environ.get('ROS_MASTER_URI') != uri:
        raise RuntimeError('Refusing to use the hardware master')
    def master_ready():
        try:
            return xmlrpclib.ServerProxy(uri).getPid('/interlock_test')[0] == 1
        except Exception:
            return False
    if master_ready():
        raise RuntimeError('Isolated master is already in use')

    processes = []
    log = tempfile.TemporaryFile()
    samples, goals = [], []
    quiet_bin = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'quiet_bin')
    os.chmod(os.path.join(quiet_bin, 'play'), 0o755)
    env = os.environ.copy()
    env['PATH'] = quiet_bin + os.pathsep + env['PATH']
    try:
        processes.append(subprocess.Popen(['roscore', '-p', '11329'],
                         stdout=log, stderr=log, preexec_fn=os.setsid))
        wait_for(master_ready)
        rospy.init_node('interlock_test', disable_signals=True)
        rospy.set_param('/if_akm_yes_or_no', 'no')
        rospy.set_param('/linear_command_duration', 1.0)
        subscribers = [rospy.Subscriber(topic, Twist,
                       lambda msg: samples.append((time.time(), msg)))
                       for topic in ('/cmd_vel', '/mic_vel')]
        subscribers.append(rospy.Subscriber('/move_base_simple/goal', PoseStamped,
                                            lambda msg: goals.append(msg)))
        active = rospy.Publisher('/carebot/comprehensive_active', Bool, queue_size=10, latch=True)
        words = rospy.Publisher('/voice_words', String, queue_size=20)
        follow = rospy.Publisher('/follow_flag', Int8, queue_size=10)
        enable = rospy.Publisher('/cmd_vel_flag', Int8, queue_size=10)
        angle = rospy.Publisher('/current_angle', Int32, queue_size=2, latch=True)
        manual = rospy.Publisher('/ori_vel', Twist, queue_size=10)
        active.publish(Bool(data=False))
        angle.publish(Int32(data=90))
        for binary in ('command_recognition', 'motion_control'):
            processes.append(subprocess.Popen(['rosrun', 'xf_mic_asr_offline', binary],
                             env=env, stdout=log, stderr=log, preexec_fn=os.setsid))
        wait_for(lambda: active.get_num_connections() == 2 and words.get_num_connections() > 0)
        time.sleep(.3)
        nonzero = lambda msg: abs(msg.linear.x) + abs(msg.linear.y) + abs(msg.angular.z) > 1e-9
        words.publish(String(data=u'小车唤醒'.encode('utf-8')))
        time.sleep(.3)
        assert not any(nonzero(msg) for stamp, msg in samples), 'Wake event moved the chassis'

        words.publish(String(data=u'小车前进'.encode('utf-8')))
        wait_for(lambda: any(nonzero(msg) for stamp, msg in samples))
        active.publish(Bool(data=True))
        time.sleep(.35)
        cutoff = time.time()
        cmd = Twist()
        cmd.linear.x, cmd.angular.z = .3, .5
        for phrase in (u'小车前进', u'小车后退', u'小车左转', u'小车右转',
                       u'小车过来', u'小车停止', u'小车唤醒'):
            words.publish(String(data=phrase.encode('utf-8')))
            manual.publish(cmd)
            follow.publish(Int8(data=1))
            enable.publish(Int8(data=1))
            time.sleep(.12)
        time.sleep(.5)
        blocked = [(stamp, msg) for stamp, msg in samples if stamp >= cutoff and nonzero(msg)]
        assert not blocked, 'A legacy node fought autonomous navigation'
        assert not goals, 'Legacy sound-following sent an independent navigation goal'

        active.publish(Bool(data=False))
        time.sleep(.3)
        resumed = time.time()
        words.publish(String(data=u'小车前进'.encode('utf-8')))
        wait_for(lambda: any(stamp > resumed and nonzero(msg) for stamp, msg in samples))
        print(json.dumps(dict(result='PASS', wake_motion_commands=0,
                              autonomous_conflicting_commands=len(blocked),
                              extra_navigation_goals=len(goals), manual_control_restored=True)))
    except Exception:
        log.seek(0)
        print(log.read()[-5000:])
        raise
    finally:
        if rospy.core.is_initialized():
            rospy.signal_shutdown('Interlock regression complete')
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


if __name__ == '__main__':
    main()
