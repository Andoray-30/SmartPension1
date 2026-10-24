#!/usr/bin/python2.7
# -*- coding: utf-8 -*- 
################################################
# Copyright(c): 2016-2018 www.corvin.cn
################################################
# Author: corvin
################################################
# Description:
#   four destination postion auto navigation.
################################################
# History:
#   20180413: init this file.
################################################

import rospy  
import actionlib  
import os
import rospkg
from actionlib_msgs.msg import *  
from geometry_msgs.msg import Pose, PoseWithCovarianceStamped, Point, Quaternion, Twist  
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal  
from math import pow, sqrt 
from std_msgs.msg import Int32
from std_msgs.msg import String


from carebot_navigation.route_config import load_route_config


class PositionNav():  
    def __init__(self):  
        rospy.init_node('position_nav_node', anonymous=True)  
        rospy.on_shutdown(self.shutdown)  
          
        # How long in seconds should the robot pause at each location?  
        self.rest_time = rospy.get_param("~rest_time", 10)  
          
        # Are we running in the fake simulator?  
        self.fake_test = rospy.get_param("~fake_test", False)  
        self.goal_timeout = rospy.get_param("~goal_timeout", 300.0)
        self.max_goal_retries = max(0, int(rospy.get_param("~max_goal_retries", 1)))
        self.retry_delay = max(0.0, float(rospy.get_param("~retry_delay", 1.0)))
          
        # 路点从地图专属配置读取；空配置时禁止沿用旧地图坐标启动。
        try:
            package_path = rospkg.RosPack().get_path('carebot_navigation')
            default_config = os.path.join(package_path, 'config', 'position_nav_waypoints.yaml')
            config_path = rospy.get_param('~waypoints_file', default_config)
            map_frame, return_to_start, locations, sequence, waypoint_tasks = load_route_config(config_path)
        except Exception as error:
            rospy.logerr("Navigation route is not ready: %s", error)
            rospy.signal_shutdown("Navigation route is not configured")
            return

        # Goal state return values  
        goal_states = ['PENDING', 'ACTIVE', 'PREEMPTED',   
                       'SUCCEEDED', 'ABORTED', 'REJECTED',  
                       'PREEMPTING', 'RECALLING', 'RECALLED',  
                       'LOST']  
        # Publisher to manually control the robot (e.g. to stop it)  
        self.cmd_vel_pub = rospy.Publisher('cmd_vel', Twist, queue_size=10)  

        v1pub  = rospy.Publisher("voiceWords",String,queue_size=50)
        t1pub = rospy.Publisher("get_temperature",String,queue_size=50)
        h1pub = rospy.Publisher("get_humidity",String,queue_size=50)
        smokepub = rospy.Publisher("get_smoke",String,queue_size=50)
        i1pub  = rospy.Publisher("get_illuminance",String,queue_size=50)
        lightpub = rospy.Publisher("post_light",Int32,queue_size=50)
        curtainpub = rospy.Publisher("post_curtain",Int32,queue_size=50)
        switchpub = rospy.Publisher("post_switch",Int32,queue_size=50)
        dianchipub = rospy.Publisher("post_dianchi",Int32,queue_size=50)

        self.room_pub = rospy.Publisher('/room_number', Int32, queue_size=10) 
        # Subscribe to the move_base action server  
        self.move_base = actionlib.SimpleActionClient("move_base", MoveBaseAction)  
        rospy.loginfo("Waiting for move_base action server...")  
          
        # Wait 60 seconds for the action server to become available  
        if not self.move_base.wait_for_server(rospy.Duration(60)):
            rospy.logerr("move_base action server is unavailable; route not started.")
            rospy.signal_shutdown("No navigation controller")
            return
          
        rospy.loginfo("Connected to move base server")  

        # Variables to keep track of success rate, running time,  
        # and distance traveled  
        n_goals = 0  
        n_successes = 0  
        i = 0  
        distance_traveled = 0  
        start_time = rospy.Time.now()  
        running_time = 0  
        location = ""  
        route_sequence = list(sequence)
          
        # Get the initial pose from the user  
        rospy.loginfo("*** Click the 2D Pose Estimate button in RViz to set the robot's initial pose...")  
        initial_pose_msg = rospy.wait_for_message('initialpose', PoseWithCovarianceStamped)
        if initial_pose_msg.header.frame_id.lstrip('/') != map_frame.lstrip('/'):
            rospy.logerr("Initial pose frame does not match the route map frame.")
            rospy.signal_shutdown("Initial pose frame mismatch")
            return
        home_pose = initial_pose_msg.pose.pose
        try:
            # 优先使用初始位姿更新后的 AMCL 地图位姿作为归位点。
            deadline = rospy.Time.now() + rospy.Duration(10.0)
            while not rospy.is_shutdown():
                remaining = (deadline - rospy.Time.now()).to_sec()
                if remaining <= 0:
                    raise rospy.ROSException('Timed out waiting for stationary localization initialization')
                amcl_pose_msg = rospy.wait_for_message('/navigation/localization_ready',
                                                       PoseWithCovarianceStamped, timeout=remaining)
                if (amcl_pose_msg.header.frame_id.lstrip('/') == map_frame.lstrip('/') and
                        amcl_pose_msg.header.stamp == initial_pose_msg.header.stamp):
                    break
                rospy.sleep(.05)
            if rospy.is_shutdown():
                return
            home_pose = amcl_pose_msg.pose.pose
            rospy.loginfo("Captured the localized starting pose for the return waypoint.")
        except rospy.ROSException:
            rospy.logerr('Localization initialization did not complete; route not started.')
            rospy.signal_shutdown('Localization initialization incomplete')
            return
        if return_to_start:
            locations['return_to_start'] = home_pose
            route_sequence.append('return_to_start')
        last_pose = home_pose
        n_locations = len(route_sequence)
              
        rospy.loginfo("Starting position navigation ")  
          
        # Begin the main loop and run through a sequence of locations  
        while not rospy.is_shutdown():  
            # If we've gone through the all sequence, then exit
            if i == n_locations:  
              rospy.logwarn("Now reach all destination, now exit...")
              rospy.signal_shutdown('Quit')  
              break
              
            # Get the next location in the current sequence  
            location = route_sequence[i]
                          
            # 以最近一个成功到达的位姿估算分段距离。
            distance = sqrt(pow(locations[location].position.x - last_pose.position.x, 2) +
                            pow(locations[location].position.y - last_pose.position.y, 2))
              
            # Increment the counters  
            n_goals += 1  
          
            # Set up the next goal location  
            self.goal = MoveBaseGoal()
            self.goal.target_pose.pose = locations[location]  
            self.goal.target_pose.header.frame_id = map_frame
            self.goal.target_pose.header.stamp = rospy.Time.now()  
              
            # Let the user know where the robot is going next  
            rospy.loginfo("Going to: " + str(location))  
              
            # 当前航点成功前不推进序列。
            goal_succeeded = False
            for attempt in range(self.max_goal_retries + 1):
                if rospy.is_shutdown():
                    break
                rospy.loginfo("Sending %s (attempt %d/%d)." %
                              (location, attempt + 1, self.max_goal_retries + 1))
                self.move_base.send_goal(self.goal)
                finished_within_time = self.move_base.wait_for_result(
                    rospy.Duration(self.goal_timeout))
                if not finished_within_time:
                    rospy.logwarn("Timed out at %s; cancelling before retry." % location)
                    self.move_base.cancel_goal()
                    self.move_base.wait_for_result(rospy.Duration(5.0))
                if rospy.is_shutdown():
                    break

                state = self.move_base.get_state()
                if state == GoalStatus.SUCCEEDED:
                    goal_succeeded = True
                    break

                state_name = goal_states[state] if 0 <= state < len(goal_states) else str(state)
                rospy.logwarn("Goal %s ended in state %s." % (location, state_name))
                if attempt < self.max_goal_retries and not rospy.is_shutdown():
                    rospy.sleep(self.retry_delay)

            if not goal_succeeded:
                rospy.logerr("Waypoint %s failed after retries; stopping the route instead of skipping ahead."
                             % location)
                self.move_base.cancel_goal()
                self.cmd_vel_pub.publish(Twist())
                rospy.signal_shutdown("Waypoint navigation failed")
                break

            rospy.loginfo("Goal succeeded: " + str(location))
            n_successes += 1
            distance_traveled += distance
            last_pose = locations[location]
            i += 1

            # 在指定服务航点保留已验证的传感器和灯光动作。
            task = waypoint_tasks.get(location, 'none')
            if task == 'sensors':
                self.room_pub.publish(Int32(data=1))
                rospy.sleep(0.5)
                t1pub.publish(String())
                rospy.sleep(3)
                h1pub.publish(String())
                rospy.sleep(3)
                i1pub.publish(String())
                rospy.sleep(3)
            elif task == 'light':
                self.room_pub.publish(Int32(data=3))
                rospy.sleep(0.5)
                lightpub.publish(Int32(data=2))
                rospy.sleep(3)
            elif task == 'smoke':
                self.room_pub.publish(Int32(data=6))
                rospy.sleep(0.5)
                smokepub.publish(String())
                rospy.sleep(3)
              
            # How long have we been running?  
            running_time = rospy.Time.now() - start_time  
            running_time = running_time.secs / 60.0  
              
            # Print a summary success/failure, distance traveled and time elapsed  
            rospy.loginfo("Success so far: " + str(n_successes) + "/" +   
                          str(n_goals) + " = " +   
                          str(100 * n_successes/n_goals) + "%")  
            rospy.loginfo("Running time: " + str(trunc(running_time, 1)) +   
                          " min Distance: " + str(trunc(distance_traveled, 1)) + " m")  
            #rospy.sleep(self.rest_time)  
      
    def shutdown(self):  
        rospy.loginfo("Stopping the robot...")  
        if hasattr(self, 'move_base'):
            self.move_base.cancel_goal()
        if hasattr(self, 'cmd_vel_pub'):
            self.cmd_vel_pub.publish(Twist())
        
def trunc(f, n):  
    # Truncates/pads a float f to n decimal places without rounding  
    slen = len('%.*f' % (n, f))  
    return float(str(f)[:slen])  
  
if __name__ == '__main__':  
    try:  
        PositionNav()  
        rospy.spin()  
    except rospy.ROSInterruptException:  
        rospy.loginfo("AMCL position navigation finished.")  

