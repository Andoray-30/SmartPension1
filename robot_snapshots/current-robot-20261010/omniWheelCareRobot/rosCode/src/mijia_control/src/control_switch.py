#! /usr/bin/env python
# -*- coding: utf-8 -*-
import rospy
from requests import post
from std_msgs.msg import String


def switchCallback(msg):
    rospy.loginfo("Subcribes states Info: name:%s ", msg.data)

url = "http://192.168.1.240:8123/api/services/switch/turn_on"
headers = {
    "Authorization": "Bearer TOKEN_REDACTED",
}

data = {"entity_id": "switch.0xa4c1384d3c4d8403"}

response = post(url, headers=headers, json=data)
print(response.text)
if __name__ == '__main__':
     rospy.init_node("switch_post")
     states_pub = rospy.Publisher('switch_states', String, queue_size=1)
     rospy.Subscriber("switchGet", String, switchCallback)
     msg = String()
     rate = rospy.Rate(1)
     while not rospy.is_shutdown():
          msg.data = response.text + "switch is turn on"
          states_pub.publish(msg)
     rate.sleep() 
     rospy.loginfo("%s",msg.data)