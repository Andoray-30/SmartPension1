#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""隔离 master 中验证多点重试、服务动作及归位；不启动底盘或 move_base。"""
from __future__ import print_function
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import shutil
import xmlrpclib
import actionlib
import rospy
import yaml
from geometry_msgs.msg import PoseWithCovarianceStamped
from move_base_msgs.msg import MoveBaseAction, MoveBaseResult
from std_msgs.msg import String, Int32
from std_srvs.srv import Empty, EmptyResponse


def main():
    uri = 'http://127.0.0.1:11329'
    if os.environ.get('ROS_MASTER_URI') != uri:
        raise RuntimeError('Dedicated isolated master required')
    try:
        xmlrpclib.ServerProxy(uri).getPid('/route_regression')
    except Exception:
        pass
    else:
        raise RuntimeError('Test master port already in use')
    temp = tempfile.mkdtemp(prefix='smartpension-route-test-')
    os.environ['ROS_HOME'] = temp
    log = open(os.path.join(temp, 'test.log'), 'w+')
    processes = []
    try:
        processes.append(subprocess.Popen(['roscore', '-p', '11329'], preexec_fn=os.setsid, stdout=log, stderr=log))
        for unused in range(100):
            try:
                xmlrpclib.ServerProxy(uri).getPid('/route_regression')
                break
            except Exception:
                time.sleep(.1)
        rospy.init_node('route_regression', disable_signals=True)
        goals, events = [], []
        fail_all = [False]
        def execute(goal):
            goals.append((goal.target_pose.header.frame_id, goal.target_pose.pose.position.x,
                          goal.target_pose.pose.position.y))
            if len(goals) == 1 or fail_all[0]:
                server.set_aborted(MoveBaseResult())
            else:
                server.set_succeeded(MoveBaseResult())
        server = actionlib.SimpleActionServer('/move_base', MoveBaseAction, execute_cb=execute, auto_start=False)
        server.start()
        subscribers = []
        for topic, kind in (('get_temperature', String), ('get_humidity', String), ('get_illuminance', String),
                            ('post_light', Int32), ('get_smoke', String), ('room_number', Int32)):
            subscribers.append(rospy.Subscriber('/' + topic, kind, lambda msg, name=topic: events.append((name, msg.data))))
        initial_pub = rospy.Publisher('/initialpose', PoseWithCovarianceStamped, queue_size=1)
        amcl_pub = rospy.Publisher('/amcl_pose', PoseWithCovarianceStamped, queue_size=1, latch=True)
        updates, clears = [], []
        def update_pose(request):
            pose = PoseWithCovarianceStamped()
            pose.header.frame_id, pose.header.stamp = 'map', rospy.Time.now()
            pose.pose.pose.position.x, pose.pose.pose.position.y = .05, .02
            pose.pose.pose.orientation.w = 1.
            amcl_pub.publish(pose)
            updates.append(time.time())
            return EmptyResponse()
        def clear(request):
            clears.append(time.time())
            return EmptyResponse()
        services = [rospy.Service('/request_nomotion_update', Empty, update_pose),
                    rospy.Service('/move_base/clear_costmaps', Empty, clear)]
        initializer_script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                          'nodes', 'navigation_pose_initializer.py')
        processes.append(subprocess.Popen([sys.executable, initializer_script, '_updates:=4',
                                           '_update_period:=0.1'], preexec_fn=os.setsid, stdout=log, stderr=log))
        deadline = time.time() + 10
        while initial_pub.get_num_connections() == 0 and time.time() < deadline:
            time.sleep(.05)
        assert initial_pub.get_num_connections() == 1, 'Initializer did not subscribe'
        route_path = os.path.join(temp, 'route.yaml')
        with open(route_path, 'w') as stream:
            yaml.safe_dump(dict(map_frame='map', return_to_start=True, waypoints=[
                dict(name='sensors', x=1., y=0., yaw=0., task='sensors'),
                dict(name='light', x=2., y=0., yaw=0., task='light'),
                dict(name='smoke', x=3., y=0., yaw=0., task='smoke')]), stream)
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'nodes', 'position_nav.py')
        def run_route():
            process = subprocess.Popen([sys.executable, script, '_waypoints_file:=' + route_path,
                                        '_retry_delay:=0.01'], preexec_fn=os.setsid, stdout=log, stderr=log)
            processes.append(process)
            deadline = time.time() + 15
            while initial_pub.get_num_connections() < 2 and time.time() < deadline and process.poll() is None:
                time.sleep(.05)
            if initial_pub.get_num_connections() < 2:
                raise RuntimeError('Route did not subscribe to the initialization pose')
            pose = PoseWithCovarianceStamped()
            pose.header.frame_id, pose.header.stamp = 'map', rospy.Time.now()
            pose.pose.pose.orientation.w = 1.
            amcl_pub.publish(pose)
            initial_pub.publish(pose)
            deadline = time.time() + 45
            while process.poll() is None and time.time() < deadline:
                time.sleep(.1)
            assert process.poll() == 0, 'Route process failed or hung'
            return process
        run_route()
        assert [goal[1] for goal in goals] == [1., 1., 2., 3., .05], goals
        assert goals[-1][2] == .02, goals
        assert len(updates) == 4 and len(clears) == 1, (updates, clears)
        assert all(goal[0] == 'map' for goal in goals), goals
        assert [name for name, value in events] == ['room_number', 'get_temperature', 'get_humidity',
                                                   'get_illuminance', 'room_number', 'post_light',
                                                   'room_number', 'get_smoke'], events
        assert [value for name, value in events if name == 'room_number'] == [1, 3, 6]
        assert [value for name, value in events if name == 'post_light'] == [2]
        print(json.dumps(dict(result='route_success', goals=goals, events=events)))
        # 失败场景不能跳过首点、执行服务或返回假成功。
        fail_all[0] = True
        goals[:], events[:] = [], []
        time.sleep(.3)
        run_route()
        assert len(goals) == 2 and all(goal[1] == 1. for goal in goals), goals
        assert not events, events
        assert len(updates) == 8 and len(clears) == 2, (updates, clears)
        print(json.dumps(dict(result='route_failure_stops', goals=goals, events=events)))
    except Exception:
        log.flush()
        with open(os.path.join(temp, 'test.log')) as stream:
            print(''.join(stream.readlines()[-50:]))
        raise
    finally:
        rospy.signal_shutdown('Test finished')
        for process in reversed(processes):
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGINT)
                deadline = time.time() + 10
                while process.poll() is None and time.time() < deadline:
                    time.sleep(.1)
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        log.close()
        shutil.rmtree(temp)


if __name__ == '__main__':
    main()
