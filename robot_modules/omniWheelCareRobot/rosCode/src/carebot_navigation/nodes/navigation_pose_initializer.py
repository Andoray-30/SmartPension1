#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""设置初始位姿后完成静止定位更新，再刷新旧代价层；不发布运动命令。"""
import copy
import math
import threading
import rospy
from geometry_msgs.msg import PoseWithCovarianceStamped
from std_srvs.srv import Empty


class PoseInitializer(object):
    def __init__(self):
        self.condition = threading.Condition()
        self.generation = 0
        self.latest = None
        self.updates = max(1, min(40, int(rospy.get_param('~updates', 24))))
        self.period = max(.1, float(rospy.get_param('~update_period', .15)))
        self.ready = rospy.Publisher('/navigation/localization_ready', PoseWithCovarianceStamped,
                                     queue_size=1, latch=True)
        self.amcl = rospy.Subscriber('/amcl_pose', PoseWithCovarianceStamped, self.pose, queue_size=1)
        self.initial = rospy.Subscriber('/initialpose', PoseWithCovarianceStamped, self.initialize, queue_size=1)

    def pose(self, msg):
        with self.condition:
            self.latest = copy.deepcopy(msg)
            self.condition.notify_all()

    def initialize(self, msg):
        if msg.header.frame_id.lstrip('/') != 'map':
            rospy.logwarn('Initial pose must use the map frame; initialization skipped.')
            return
        with self.condition:
            self.generation += 1
            generation = self.generation
        thread = threading.Thread(target=self.settle, args=(generation, msg.header.stamp))
        thread.daemon = True
        thread.start()

    def current(self, generation):
        with self.condition:
            return generation == self.generation and not rospy.is_shutdown()

    def settle(self, generation, requested_stamp):
        rospy.loginfo('Initial pose received: collecting stationary AMCL updates; no motion commanded.')
        try:
            rospy.wait_for_service('/request_nomotion_update', timeout=3)
            rospy.wait_for_service('/move_base/clear_costmaps', timeout=3)
            update = rospy.ServiceProxy('/request_nomotion_update', Empty)
            # RViz 与本节点/AMCL 的接收顺序不固定，先留出至少两个扫描周期。
            rospy.sleep(.25)
            for unused in range(self.updates):
                if not self.current(generation):
                    return
                update()
                rospy.sleep(self.period)
            with self.condition:
                pose = copy.deepcopy(self.latest)
            if (pose is None or pose.header.stamp < requested_stamp or
                    pose.header.frame_id.lstrip('/') != 'map'):
                rospy.logerr('No fresh AMCL pose after initialization; localization-ready not published.')
                return
            if not self.current(generation):
                return
            rospy.ServiceProxy('/move_base/clear_costmaps', Empty)()
            # clear_costmaps 清除旧观测，随后让新位姿下的扫描重新进入地图。
            rospy.sleep(.25)
            if not self.current(generation):
                return
            # Header 时间表示本次初始化请求，防止多点节点接受上一轮的 latched 消息。
            pose.header.stamp = requested_stamp
            self.ready.publish(pose)
            deviations = [math.sqrt(max(0., pose.pose.covariance[k])) for k in (0, 7, 35)]
            rospy.loginfo('Localization initialization complete; old costmaps refreshed. std(x,y,yaw)=%s', deviations)
            if max(deviations[:2]) > .15 or deviations[2] > .2:
                rospy.logwarn('Localization uncertainty remains high; verify laser/map alignment before sending a goal.')
        except (rospy.ROSException, rospy.ServiceException) as error:
            if not rospy.is_shutdown():
                rospy.logerr('Localization initialization failed: %s', error)


if __name__ == '__main__':
    rospy.init_node('navigation_pose_initializer')
    PoseInitializer()
    rospy.spin()
