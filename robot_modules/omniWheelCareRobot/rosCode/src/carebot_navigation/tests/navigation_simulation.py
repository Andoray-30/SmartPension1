#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""隔离 master 下的二维理想运动学回归，不驱动实车。

运行前必须设置专用 ROS_MASTER_URI=http://127.0.0.1:11329。
脚本自己启动/停止该 master 和 move_base，不连接默认 11311。
验证真实已安装规划器，不以几何可行性推算代替插件测试。
"""
from __future__ import print_function
import argparse
import hashlib
import json
import math
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import xmlrpclib

import actionlib
import rospy
import tf
from actionlib_msgs.msg import GoalStatus
from geometry_msgs.msg import Twist
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from nav_msgs.msg import OccupancyGrid, Odometry


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


class World(object):
    def __init__(self, scenario, pose_noise=0.0):
        self.lock = threading.Lock()
        self.pose = [0.0, 0.0, math.pi / 2.0]
        self.command = [0.0, 0.0]
        self.last_command = time.time()
        self.samples = []
        self.command_times = []
        self.min_clearance = float('inf')
        self.scenario = scenario
        self.pose_noise = pose_noise
        self.map = OccupancyGrid()
        self.map.header.frame_id = 'map'
        self.map.info.resolution = 0.05
        self.map.info.width = self.map.info.height = 120
        self.map.info.origin.position.x = self.map.info.origin.position.y = -2.0
        self.map.info.origin.orientation.w = 1.0
        data, self.obstacles = [], []
        for j in range(120):
            for i in range(120):
                x, y = -2 + (i + 0.5) * 0.05, -2 + (j + 0.5) * 0.05
                if scenario == 'wall_turn':
                    occupied = (-0.8 < x < 2.0 and 0.30 < y < 0.35)
                elif scenario in ('corridor', 'turn_in_place', 'short_turn'):
                    occupied = (-0.8 < x < 2.0 and 0.30 < abs(y) < 0.35)
                    self.pose[2] = math.pi if scenario in ('turn_in_place', 'short_turn') else 0.0
                else:
                    # 宽 0.70 m 的直角通道；从水平段转入竖直段。
                    free = (-0.8 < x < 1.35 and abs(y) < 0.35) or (abs(x - 1.0) < 0.35 and -0.35 < y < 1.8)
                    occupied = not free
                    self.pose[2] = 0.0
                data.append(100 if occupied else 0)
                if occupied:
                    self.obstacles.append((x, y))
        self.map.data = data
        self.goal = (1.0, 1.3, math.pi / 2.0) if scenario == 'corner' else (1.5, 0.0, 0.0)
        if scenario == 'turn_in_place':
            self.goal = (0.0, 0.0, 0.0)
        elif scenario == 'short_turn':
            self.goal = (0.25, 0.0, 0.0)
        self.map_pub = rospy.Publisher('/map', OccupancyGrid, queue_size=1, latch=True)
        self.odom_pub = rospy.Publisher('/odometry/filtered', Odometry, queue_size=1)
        self.sub = rospy.Subscriber('/navigation_test/cmd_vel', Twist, self.receive, queue_size=1)
        self.tf = tf.TransformBroadcaster()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run)
        self.thread.daemon = True
        self.thread.start()

    def receive(self, msg):
        with self.lock:
            self.command = [msg.linear.x, msg.angular.z]
            self.last_command = time.time()
            self.command_times.append(self.last_command)

    def run(self):
        previous, last_map = time.time(), 0.0
        while not self.stop.is_set() and not rospy.is_shutdown():
            now = time.time()
            dt, previous = min(now - previous, 0.05), now
            with self.lock:
                v, w = self.command if now - self.last_command < 0.3 else (0.0, 0.0)
            x, y, yaw = self.pose
            x += v * math.cos(yaw + w * dt / 2.0) * dt
            y += v * math.sin(yaw + w * dt / 2.0) * dt
            yaw = wrap(yaw + w * dt)
            self.pose = [x, y, yaw]
            # 对栅格方块计算距离，不把障碍物当成无面积的点。
            clearance = min(math.hypot(max(abs(x - ox) - .025, 0.0),
                                       max(abs(y - oy) - .025, 0.0))
                            for ox, oy in self.obstacles)
            self.min_clearance = min(self.min_clearance, clearance)
            self.samples.append((now, x, y, yaw, v, w))
            stamp = rospy.Time.now()
            # 可选的确定性位姿扰动，检查轻微定位误差下的真实几何余量。
            noise = self.pose_noise
            sensed_x = x + noise * math.sin(now * 3.0)
            sensed_y = y + noise * math.sin(now * 2.1)
            q = tf.transformations.quaternion_from_euler(0.0, 0.0, yaw + 2 * noise * math.sin(now * 2.5))
            self.tf.sendTransform((0, 0, 0), (0, 0, 0, 1), stamp, 'odom', 'map')
            self.tf.sendTransform((sensed_x, sensed_y, 0), q, stamp, 'base_link', 'odom')
            odom = Odometry()
            odom.header.stamp, odom.header.frame_id, odom.child_frame_id = stamp, 'odom', 'base_link'
            odom.pose.pose.position.x, odom.pose.pose.position.y = sensed_x, sensed_y
            odom.pose.pose.orientation.x, odom.pose.pose.orientation.y = q[0], q[1]
            odom.pose.pose.orientation.z, odom.pose.pose.orientation.w = q[2], q[3]
            odom.twist.twist.linear.x, odom.twist.twist.angular.z = v, w
            self.odom_pub.publish(odom)
            if now - last_map > 1.0:
                self.map.header.stamp = stamp
                self.map_pub.publish(self.map)
                last_map = now
            time.sleep(0.02)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scenario', choices=['wall_turn', 'corridor', 'corner',
                                              'turn_in_place', 'short_turn'], required=True)
    parser.add_argument('--planner', choices=['teb', 'dwa'], default='teb')
    parser.add_argument('--pose-noise', type=float, default=0.0)
    parser.add_argument('--goal-yaw', type=float, default=None)
    args = parser.parse_args()
    uri = 'http://127.0.0.1:11329'
    if os.environ.get('ROS_MASTER_URI') != uri:
        raise RuntimeError('Refusing to run outside isolated master ' + uri)
    try:
        xmlrpclib.ServerProxy(uri).getPid('/navigation_regression')
    except Exception:
        pass
    else:
        raise RuntimeError('Test port is already in use; not touching the existing master')
    temp = tempfile.mkdtemp(prefix='smartpension-nav-test-')
    os.environ['ROS_HOME'] = temp
    processes, world, log = [], None, open(os.path.join(temp, 'launch.log'), 'w+')
    try:
        processes.append(subprocess.Popen(['roscore', '-p', '11329'], stdout=log, stderr=log,
                                           preexec_fn=os.setsid))
        for unused in range(100):
            try:
                xmlrpclib.ServerProxy(uri).getPid('/navigation_regression')
                break
            except Exception:
                time.sleep(0.1)
        rospy.init_node('navigation_regression', disable_signals=True)
        world = World(args.scenario, args.pose_noise)
        if args.goal_yaw is not None:
            world.goal = (world.goal[0], world.goal[1], args.goal_yaw)
        launch_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'navigation_simulation.launch')
        processes.append(subprocess.Popen(['roslaunch', launch_file,
                                           'local_planner:=' + args.planner], stdout=log, stderr=log,
                                          preexec_fn=os.setsid))
        client = actionlib.SimpleActionClient('/move_base', MoveBaseAction)
        if not client.wait_for_server(rospy.Duration(30)):
            raise RuntimeError('move_base plugin did not initialize')
        # 记录实际映射的库，不仅依据 rospack 路径判断补丁是否已加载。
        loaded_libraries = []
        if args.planner == 'teb':
            node_uri = xmlrpclib.ServerProxy(uri).lookupNode('/navigation_regression', '/move_base')[2]
            node_pid = xmlrpclib.ServerProxy(node_uri).getPid('/navigation_regression')[2]
            with open('/proc/%d/maps' % node_pid) as stream:
                loaded_libraries = sorted(set(line.split()[-1] for line in stream
                                              if 'libteb_local_planner.so' in line))
            if not loaded_libraries:
                raise RuntimeError('TEB plugin library not mapped in move_base')
            workspace = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..'))
            if os.path.isdir(os.path.join(workspace, 'src/teb_local_planner')):
                expected = os.path.join(workspace, 'devel/lib/libteb_local_planner.so')
                assert os.path.realpath(expected) in loaded_libraries, 'Workspace TEB patch not loaded'
        # 从本次真实加载的规划器配置读取上限，避免配置提速后仍拿旧速度验收。
        planner_ns = '/move_base/' + ('TebLocalPlannerROS' if args.planner == 'teb' else 'DWAPlannerROS')
        linear_limit = rospy.get_param(planner_ns + '/max_vel_x')
        angular_limit = rospy.get_param(planner_ns + ('/max_vel_theta' if args.planner == 'teb' else '/max_rot_vel'))
        yaw_tolerance = rospy.get_param(planner_ns + '/yaw_goal_tolerance')
        time.sleep(2)
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = 'map'
        goal.target_pose.header.stamp = rospy.Time.now()
        gx, gy, gyaw = world.goal
        goal.target_pose.pose.position.x, goal.target_pose.pose.position.y = gx, gy
        goal.target_pose.pose.orientation.z, goal.target_pose.pose.orientation.w = math.sin(gyaw/2), math.cos(gyaw/2)
        began = time.time()
        client.send_goal(goal)
        done = client.wait_for_result(rospy.Duration(90))
        state = client.get_state()
        if not done:
            client.cancel_goal()
        gaps = [b-a for a, b in zip(world.command_times, world.command_times[1:])]
        result = dict(scenario=args.scenario, planner=args.planner, state=state, finished=done,
                      pose_noise_m=args.pose_noise,
                      elapsed_s=round(time.time()-began, 3), pose=world.pose,
                      min_center_wall_distance_m=round(world.min_clearance, 4),
                      max_command_gap_s=round(max(gaps), 4) if gaps else None,
                      linear_limit_mps=linear_limit, angular_limit_rps=angular_limit,
                      max_linear_mps=max(abs(s[4]) for s in world.samples),
                      max_angular_rps=max(abs(s[5]) for s in world.samples))
        result['final_position_error_m'] = math.hypot(world.pose[0]-gx, world.pose[1]-gy)
        result['final_yaw_error_rad'] = abs(wrap(world.pose[2]-gyaw))
        result['yaw_goal_tolerance_rad'] = yaw_tolerance
        result['teb_loaded_libraries'] = loaded_libraries
        if loaded_libraries:
            with open(loaded_libraries[0], 'rb') as stream:
                result['teb_library_sha256'] = hashlib.sha256(stream.read()).hexdigest()
        log.flush()
        with open(os.path.join(temp, 'launch.log')) as stream:
            lines = stream.readlines()
        result['warnings'] = [line.strip() for line in lines if 'WARN' in line or 'ERROR' in line][-12:]
        print(json.dumps(result, sort_keys=True))
        assert done and state == GoalStatus.SUCCEEDED, 'Navigation goal failed'
        assert world.min_clearance >= .19, 'Circular footprint collided'
        assert result['max_linear_mps'] <= linear_limit + .001 and result['max_angular_rps'] <= angular_limit + .001, 'Speed limit violated'
        assert result['final_yaw_error_rad'] <= yaw_tolerance + 2 * abs(args.pose_noise) + .02, 'Final heading not reached'
    except Exception:
        log.flush()
        with open(os.path.join(temp, 'launch.log')) as stream:
            print(''.join(stream.readlines()[-50:]))
        raise
    finally:
        if world:
            world.stop.set()
            world.thread.join(3)
        rospy.signal_shutdown('Regression finished')
        for process in reversed(processes):
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGINT)
            try:
                process.wait(timeout=10)
            except TypeError:
                # Python 2.7 没有 wait(timeout)。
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
