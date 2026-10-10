#! /usr/bin/env python
# -*- coding: utf-8 -*-
import rospy
from std_msgs.msg import String
from requests import get


if __name__ == "__main__":
    #  HomeAssistant的地址和端口,实体ID
     url = "http://192.168.1.240:8123/api/states/sensor.0x00124b00252be679_humidity"
     # HomeAssistant的Token
     headers = {
     "Authorization": "Bearer TOKEN_REDACTED",
     "content-type": "application/json",
      }
     # 初始化ROS节点
     rospy.init_node("sonsor_get")
     pub = rospy.Publisher("temperature_humidity",String,queue_size=10)
     msg = String()
     rate = rospy.Rate(1)
     while not rospy.is_shutdown():
        response = get(url, headers=headers)
        t='"temperature":'
        j='"humidity":'
        for i in range(len(response.text)):
         if response.text[i:i+14]==t:

          for a in range(len(response.text)):
           if response.text[a:a+11]==j:
            msg.data ="temperature:"+ response.text[i+14:i+19]+"  "+"humidity:"+response.text[a+11:a+16]
            pub .publish(msg)
        rate.sleep()
        rospy.loginfo("%s",msg.data)
     