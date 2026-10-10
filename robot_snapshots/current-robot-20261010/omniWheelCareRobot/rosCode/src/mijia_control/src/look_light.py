#! /usr/bin/env python
# -*- coding: utf-8 -*-
import rospy
from std_msgs.msg import String
from requests import get


if __name__ == "__main__":
    #  HomeAssistant的地址和端口,实体ID
     url = "http://192.168.1.240:8123/api/states/light.0x54ef441000707d76"
     # HomeAssistant的Token
     headers = {
     "Authorization": "Bearer TOKEN_REDACTED",
     "content-type": "application/json",
      }
     # 初始化ROS节点
     rospy.init_node("light_get")
     pub = rospy.Publisher("lightGet",String,queue_size=10)
     msg = String()
     rate = rospy.Rate(1)
     while not rospy.is_shutdown():
        response = get(url, headers=headers)
        
        t='6","state":'
        for i in range(len(response.text)):
         if response.text[i:i+11]==t:

            msg.data ="light_state:"+ response.text[i+11:i+16]
            pub .publish(msg)
        rate.sleep()
        rospy.loginfo("%s",msg.data)
     