#! /usr/bin/env python
# -*- coding: utf-8 -*-
import rospy
from requests import post
from std_msgs.msg import String


if __name__ == '__main__':
     rospy.init_node("light_post")
     rate = rospy.Rate(10)
     states_pub = rospy.Publisher('get_humidity', String, queue_size=100)
    #  rospy.Subscriber("switchGet", String, switchCallback)
     msg = String()
     msg.data = "open"
     du = rospy.Duration(0.2)
     rospy.sleep(du)
     states_pub.publish(msg.data)

     rate.sleep() 
     rospy.spin()
    #  rospy.loginfo("%s",msg.data)