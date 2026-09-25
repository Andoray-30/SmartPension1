#!/usr/bin/python
#coding=utf-8

import rospy
from nav_msgs.msg import Odometry
from sensor_msgs.msg import Imu
import numpy as np

class ImuFilterNode:
    def __init__(self):
        # 初始化节点
        rospy.init_node('imu_filter_node', anonymous=True)
        
        # 订阅里程计话题和IMU话题
        self.odom_sub = rospy.Subscriber('/odom', Odometry, self.odom_callback)
        self.imu_sub = rospy.Subscriber('/imu_data_old', Imu, self.imu_callback)
        
        # 发布修改后的IMU数据
        self.imu_pub = rospy.Publisher('/imu_data', Imu, queue_size=10)
        
        # 存储里程计数据
        self.odom_data = None
        
        # 机器人静止的阈值
        self.velocity_threshold = 0.01  # 速度阈值，可根据实际情况调整
    
    def odom_callback(self, msg):
        """里程计回调函数"""
        self.odom_data = msg
    
    def imu_callback(self, msg):
        """IMU回调函数"""
        # 检查是否有里程计数据
        if self.odom_data is not None:
            # 获取里程计的速度数据
            linear_velocity = np.linalg.norm([self.odom_data.twist.twist.linear.x,
                                             self.odom_data.twist.twist.linear.y,
                                             self.odom_data.twist.twist.linear.z])
            angular_velocity = np.linalg.norm([self.odom_data.twist.twist.angular.x,
                                              self.odom_data.twist.twist.angular.y,
                                              self.odom_data.twist.twist.angular.z])
            
            # 判断机器人是否静止
            if linear_velocity < self.velocity_threshold and angular_velocity < self.velocity_threshold:
                # 如果静止，将IMU的绕z轴旋转角速度设置为0
                msg.angular_velocity.z = 0.0
            
            # 发布修改后的IMU数据
            self.imu_pub.publish(msg)

if __name__ == '__main__':
    try:
        node = ImuFilterNode()
        rospy.spin()
    except rospy.ROSInterruptException:
        pass
