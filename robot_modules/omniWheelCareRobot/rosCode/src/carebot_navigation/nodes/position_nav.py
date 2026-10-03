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
from actionlib_msgs.msg import *  
from geometry_msgs.msg import Pose, PoseWithCovarianceStamped, Point, Quaternion, Twist  
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal  
from random import sample  
from math import pow, sqrt 
from iot_modules.msg import IOTnet 
from std_msgs.msg import Int32
from std_msgs.msg import String
class PositionNav():  
    def __init__(self):  
        rospy.init_node('position_nav_node', anonymous=True)  
        rospy.on_shutdown(self.shutdown)  
          
        # How long in seconds should the robot pause at each location?  
        self.rest_time = rospy.get_param("~rest_time", 10)  
          
        # Are we running in the fake simulator?  
        self.fake_test = rospy.get_param("~fake_test", False)  
          
        # Goal state return values  
        goal_states = ['PENDING', 'ACTIVE', 'PREEMPTED',   
                       'SUCCEEDED', 'ABORTED', 'REJECTED',  
                       'PREEMPTING', 'RECALLING', 'RECALLED',  
                       'LOST']  
          
        # Set up the goal locations. Poses are defined in the map frame.
        # An easy way to find the pose coordinates is to point-and-click  
        # Nav Goals in RViz when running in the simulator.  
        #  
        # Pose coordinates are then displayed in the terminal  
        # that was used to launch RViz.  
        locations = dict()
        # Waypoints captured from /move_base_simple/goal in RViz.
        locations['point_01'] = Pose(Point(1.03702151775, 0.529576539993, 0.0), Quaternion(0.0, 0.0, 0.0317579032649, 0.999495590576))
        locations['point_02'] = Pose(Point(1.62815928459, -0.101039007306, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_03'] = Pose(Point(2.41139316559, -0.0583693385124, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_04'] = Pose(Point(1.67748570442, -0.144044369459, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_05'] = Pose(Point(1.52760398388, 0.649003863335, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_06'] = Pose(Point(2.30060529709, 0.928010106087, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_07'] = Pose(Point(1.38582897186, 0.876557648182, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_08'] = Pose(Point(1.45752167702, 1.86374115944, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_09'] = Pose(Point(2.15823745728, 1.88235580921, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_10'] = Pose(Point(1.3275680542, 1.69761502743, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        locations['point_11'] = Pose(Point(1.39165794849, 0.697961390018, 0.0), Quaternion(0.0, 0.0, -0.683408634211, 0.730036053004))
        locations['point_12'] = Pose(Point(-0.0255874097347, -0.025646135211, 0.0), Quaternion(0.0, 0.0, 0.0, 1.0))
        # Publisher to manually control the robot (e.g. to stop it)  
        self.cmd_vel_pub = rospy.Publisher('cmd_vel', Twist, queue_size=10)  
        self.IOTnet_pub = rospy.Publisher('/IOT_cmd', IOTnet, queue_size=10)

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
        self.goal_flag = Int32()
        # Subscribe to the move_base action server  
        self.move_base = actionlib.SimpleActionClient("move_base", MoveBaseAction)  
        rospy.loginfo("Waiting for move_base action server...")  
          
        # Wait 60 seconds for the action server to become available  
        self.move_base.wait_for_server(rospy.Duration(60))  
          
        rospy.loginfo("Connected to move base server")  

        # A variable to hold the initial pose of the robot to be set by   
        # the user in RViz  
        initial_pose = PoseWithCovarianceStamped()  
          
        # Variables to keep track of success rate, running time,  
        # and distance traveled  
        n_locations = len(locations)  
        n_goals = 0  
        n_successes = 0  
        i = 0  
        distance_traveled = 0  
        start_time = rospy.Time.now()  
        running_time = 0  
        location = ""  
        last_location = ""  
        sequeue=['point_01', 'point_02', 'point_03', 'point_04',
                 'point_05', 'point_06', 'point_07', 'point_08',
                 'point_09', 'point_10', 'point_11', 'point_12']
          
        # Get the initial pose from the user  
        rospy.loginfo("*** Click the 2D Pose Estimate button in RViz to set the robot's initial pose...")  
        rospy.wait_for_message('initialpose', PoseWithCovarianceStamped)  
        self.last_location = Pose()  
        rospy.Subscriber('initialpose', PoseWithCovarianceStamped, self.update_initial_pose)  
          
        # Make sure we have the initial pose  
        while initial_pose.header.stamp == "":  
            rospy.sleep(1)  
              
        rospy.loginfo("Starting position navigation ")  
          
        # Begin the main loop and run through a sequence of locations  
        while not rospy.is_shutdown():  
            du = rospy.Duration(0.3)
            du2 =rospy.Duration(0.5)
            # If we've gone through the all sequence, then exit
            if i == n_locations:  
              rospy.logwarn("Now reach all destination, now exit...")
              rospy.signal_shutdown('Quit')  
              break
              
            # Get the next location in the current sequence  
            location = sequeue[i]  
                          
            # Keep track of the distance traveled.  
            # Use updated initial pose if available.  
            if initial_pose.header.stamp == "":  
                distance = sqrt(pow(locations[location].position.x -   
                                    locations[last_location].position.x, 2) +  
                                pow(locations[location].position.y -   
                                    locations[last_location].position.y, 2))  
            else:  
                rospy.loginfo("Updating current pose.")  
                distance = sqrt(pow(locations[location].position.x -   
                                    initial_pose.pose.pose.position.x, 2) +  
                                pow(locations[location].position.y -   
                                    initial_pose.pose.pose.position.y, 2))  
                initial_pose.header.stamp = ""  
              
            # Store the last location for distance calculations  
            last_location = location  
              
            # Increment the counters  
            i += 1  
            n_goals += 1  
          
            # Set up the next goal location  
            self.goal = MoveBaseGoal()
            self.goal.target_pose.pose = locations[location]  
            self.goal.target_pose.header.frame_id = 'map'  
            self.goal.target_pose.header.stamp = rospy.Time.now()  
              
            # Let the user know where the robot is going next  
            rospy.loginfo("Going to: " + str(location))  
              
            # Start the robot toward the next location  
            self.move_base.send_goal(self.goal) #move_base.send_goal()  
              
            # Allow 5 minutes to get there  
            finished_within_time = self.move_base.wait_for_result(rospy.Duration(300)) 
            
            # Check for success or failure  
            if not finished_within_time:  
                self.move_base.cancel_goal() #move_base.cancle_goal()  
                rospy.loginfo("Timed out achieving goal")  
            else:  
                state = self.move_base.get_state() #move_base.get_state()  
                if state == GoalStatus.SUCCEEDED:  
                    rospy.loginfo("Goal succeeded!")  
                    n_successes += 1  
                    distance_traveled += distance  
                    rospy.loginfo("State:" + str(state)) 
                    # Run home-service tasks only at goals 1, 3, and 6.
                    if n_successes == 1:
                        self.goal_flag = 1
                        self.room_pub.publish(self.goal_flag)
                        rospy.sleep(0.5)
                        # Query and announce temperature, humidity, and illuminance.
                        t1pub.publish(String())
                        rospy.sleep(3)
                        h1pub.publish(String())
                        rospy.sleep(3)
                        i1pub.publish(String())
                        rospy.sleep(3)
                    elif n_successes == 3:
                        open1 = Int32()
                        open1.data = 2
                        self.goal_flag = 3
                        self.room_pub.publish(self.goal_flag)
                        rospy.sleep(0.5)
                        lightpub.publish(open1.data)
                        rospy.sleep(3)
                    elif n_successes == 6:
                        self.goal_flag = 6
                        self.room_pub.publish(self.goal_flag)
                        rospy.sleep(0.5)
                        smokepub.publish(String())
                        rospy.sleep(3)
                    # Legacy serial-IOT command disabled: Task 13 uses Home Assistant topics.
                    rospy.sleep(2)     
                else:  
                  rospy.loginfo("Goal failed with error code: " + str(goal_states[state]))  
              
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
      
    def update_initial_pose(self, initial_pose):  
        self.initial_pose = initial_pose  
  
    def shutdown(self):  
        rospy.loginfo("Stopping the robot...")  
        self.move_base.cancel_goal()  
        rospy.sleep(2)  
        self.cmd_vel_pub.publish(Twist())  
        rospy.sleep(1)  
        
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

