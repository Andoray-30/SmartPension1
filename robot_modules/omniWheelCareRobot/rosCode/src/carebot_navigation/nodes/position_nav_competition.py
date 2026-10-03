#!/usr/bin/env python
# -*- coding: utf-8 -*-
import rospy
import actionlib
from actionlib_msgs.msg import *
from geometry_msgs.msg import Pose, PoseWithCovarianceStamped, Point, Quaternion, Twist
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from std_msgs.msg import String, Int32
from math import pow, sqrt
import time

class PositionNav():
    def __init__(self):
        rospy.init_node('position_nav_competition', anonymous=True)
        
        # ¶¨ÒåÄ¿±êÎ»ÖÃ - ÐèÒª¸ù¾ÝÊµ¼ÊµØÍ¼ÐÞ¸Ä×ø±ê£¡
        self.locations = dict()
        self.locations['¿ÍÌüÆðµã'] = Pose(Point(0.0, 0.0, 0.0), 
                                        Quaternion(0.000, 0.000, 0.000, 1.000))
        self.locations['¿ÍÌüAµã'] = Pose(Point(1.76256, -2.44824, 0.0), 
                                       Quaternion(0.000, 0.000, 0.0099769, 0.06789))
        self.locations['ÎÔÊÒBµã'] = Pose(Point(1.8259, -1.51216, 0.000), 
                                       Quaternion(0.000, 0.000, 0.99618997, 0.0872096))
        self.locations['³ø·¿Cµã'] = Pose(Point(2.25955486, -0.52708, 0.000), 
                                       Quaternion(0.000, 0.000, 0.999995, -0.0009823))
        self.locations['Êé·¿Dµã'] = Pose(Point(0.635420, -1.468380, 0.000), 
                                       Quaternion(0.000, 0.000, 0.968352, 0.249586))
        
        # µ¼º½Ë³Ðò
        self.nav_sequence = ['¿ÍÌüAµã', 'ÎÔÊÒBµã', '³ø·¿Cµã', 'Êé·¿Dµã', '¿ÍÌüÆðµã']
        
        # ³õÊ¼»¯·¢²¼Æ÷
        self.setup_publishers()
        
        # Á¬½Óµ½µ¼º½·þÎñÆ÷
        self.setup_navigation()
        
        # ¿ªÊ¼µ¼º½
        self.start_navigation()

    def setup_publishers(self):
        """³õÊ¼»¯ËùÓÐROS·¢²¼Æ÷"""
        self.cmd_vel_pub = rospy.Publisher('cmd_vel', Twist, queue_size=10)
        self.voice_pub = rospy.Publisher("voiceWords", String, queue_size=10)
        self.light_pub = rospy.Publisher("post_light", Int32, queue_size=10)
        self.curtain_pub = rospy.Publisher("post_curtain", Int32, queue_size=10)
        self.fan_pub = rospy.Publisher("post_switch", Int32, queue_size=10)
        self.temp_humidity_pub = rospy.Publisher("get_humidity", String, queue_size=10)
        self.light_sensor_pub = rospy.Publisher("get_tluminance", String, queue_size=10)
        self.smoke_pub = rospy.Publisher("get_smoke", String, queue_size=10)
        self.room_pub = rospy.Publisher('/room_number', Int32, queue_size=10)

    def setup_navigation(self):
        """ÉèÖÃµ¼º½Á¬½Ó"""
        self.move_base = actionlib.SimpleActionClient("move_base", MoveBaseAction)
        rospy.loginfo("µÈ´ýmove_base·þÎñÆ÷...")
        
        if not self.move_base.wait_for_server(rospy.Duration(60)):
            rospy.logerr("ÎÞ·¨Á¬½Óµ½move_base·þÎñÆ÷£¡")
            return
        
        rospy.loginfo("µ¼º½·þÎñÆ÷Á¬½Ó³É¹¦")
        rospy.Subscriber('initialpose', PoseWithCovarianceStamped, self.update_initial_pose)
        rospy.loginfo("ÇëÔÚRVizÖÐµã»÷2D Pose EstimateÉèÖÃ³õÊ¼Î»×Ë...")
        
        # µÈ´ý³õÊ¼Î»×Ë
        self.initial_pose_received = False
        while not self.initial_pose_received and not rospy.is_shutdown():
            rospy.sleep(0.5)

    def update_initial_pose(self, msg):
        self.initial_pose_received = True
        rospy.loginfo("³õÊ¼Î»×ËÒÑÉèÖÃ")

    def speak(self, text):
        """ÓïÒô²¥±¨"""
        rospy.loginfo("²¥±¨: " + text)
        self.voice_pub.publish(text)
        rospy.sleep(2)

    def navigate_to_location(self, location_name):
        """µ¼º½µ½Ö¸¶¨Î»ÖÃ"""
        rospy.loginfo("µ¼º½µ½: " + location_name)
        
        goal = MoveBaseGoal()
        goal.target_pose.pose = self.locations[location_name]
        goal.target_pose.header.frame_id = 'map'
        goal.target_pose.header.stamp = rospy.Time.now()
        
        self.move_base.send_goal(goal)
        finished_within_time = self.move_base.wait_for_result(rospy.Duration(300))
        
        if not finished_within_time:
            self.move_base.cancel_goal()
            rospy.logwarn("µ¼º½³¬Ê±: " + location_name)
            return False
        else:
            state = self.move_base.get_state()
            if state == GoalStatus.SUCCEEDED:
                rospy.loginfo("³É¹¦µ½´ï: " + location_name)
                return True
            else:
                rospy.logwarn("µ¼º½Ê§°Ü: " + location_name)
                return False

    def living_room_task(self):
        """¿ÍÌüÈÎÎñ"""
        self.room_pub.publish(1)
        self.speak("ÕýÔÚ¼ì²â¹âÕÕÇ¿¶È")
        self.light_sensor_pub.publish("get")
        rospy.sleep(2)
        self.speak("ÕýÔÚ¼ì²âÎÂÊª¶È")
        self.temp_humidity_pub.publish("get")
        rospy.sleep(2)
        self.speak("ÕýÔÚ¿ªÆô·çÉÈ")
        fan_cmd = Int32()
        fan_cmd.data = 1
        self.fan_pub.publish(fan_cmd)
        rospy.sleep(2)
        self.speak("ÕýÔÚ½øÐÐÈËÁ³Ê¶±ðÑéÖ¤")
        rospy.sleep(3)
        self.speak("ÈËÁ³Ê¶±ð³É¹¦")

    def bedroom_task(self):
        """ÎÔÊÒÈÎÎñ"""
        self.room_pub.publish(2)
        self.speak("ÕýÔÚ¼ì²âÀÏÈË½¡¿µÊý¾Ý")
        rospy.sleep(2)
        self.speak("ÐÄÂÊÑªÑ¹Õý³£")
        self.speak("ÕýÔÚ¿ØÖÆ´°Á±")
        curtain_cmd = Int32()
        curtain_cmd.data = 1
        self.curtain_pub.publish(curtain_cmd)
        rospy.sleep(2)

    def kitchen_task(self):
        """³ø·¿ÈÎÎñ"""
        self.room_pub.publish(3)
        self.speak("ÕýÔÚ¼ì²âÑÌÎíÅ¨¶È")
        self.smoke_pub.publish("get")
        rospy.sleep(2)
        self.speak("ÕýÔÚ¼ì²âÂ©Ë®Çé¿ö")
        rospy.sleep(2)

    def study_room_task(self):
        """Êé·¿ÈÎÎñ"""
        self.room_pub.publish(4)
        self.speak("ÕýÔÚ´ò¿ªÌ¨µÆ")
        light_cmd = Int32()
        light_cmd.data = 1
        self.light_pub.publish(light_cmd)
        rospy.sleep(2)
        self.speak("ÕýÔÚ×¥È¡Ë®Æ¿")
        rospy.sleep(3)

    def start_navigation(self):
        """¿ªÊ¼¶àµãµ¼º½"""
        rospy.loginfo("¿ªÊ¼¶àµãµ¼º½")
        
        for i, location in enumerate(self.nav_sequence):
            rospy.loginfo("µÚ{}/{}Õ¾: {}".format(i+1, len(self.nav_sequence), location))
            
            success = self.navigate_to_location(location)
            
            if success:
                if location != '¿ÍÌüÆðµã':
                    if location == '¿ÍÌüAµã':
                        self.living_room_task()
                    elif location == 'ÎÔÊÒBµã':
                        self.bedroom_task()
                    elif location == '³ø·¿Cµã':
                        self.kitchen_task()
                    elif location == 'Êé·¿Dµã':
                        self.study_room_task()
                
                self.speak("{}ÈÎÎñÍê³É".format(location))
                rospy.sleep(2)
            
            if rospy.is_shutdown():
                break
        
        self.speak("ËùÓÐÈÎÎñÒÑÍê³É")

    def shutdown(self):
        self.move_base.cancel_all_goals()
        stop_cmd = Twist()
        self.cmd_vel_pub.publish(stop_cmd)

if __name__ == '__main__':
    try:
        PositionNav()
        rospy.spin()
    except rospy.ROSInterruptException:
        rospy.loginfo("µ¼º½½áÊø")
