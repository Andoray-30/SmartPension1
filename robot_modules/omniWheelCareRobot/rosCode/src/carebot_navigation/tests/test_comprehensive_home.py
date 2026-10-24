#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""自动 HOME 初始化的消息归属回归，不启动 ROS 节点。"""
import imp
import os
import threading
import unittest
import rospy
from geometry_msgs.msg import PoseWithCovarianceStamped

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
module = imp.load_source('comprehensive_home_under_test',
                         os.path.join(PACKAGE, 'nodes', 'comprehensive_care_task.py'))


class HomeInitializationTest(unittest.TestCase):
    def task(self):
        task = module.ComprehensiveCareTask.__new__(module.ComprehensiveCareTask)
        task.lock = threading.RLock()
        task.frame = 'map'
        task.ready = True
        task.automatic_initial_stamp = rospy.Time(123, 1)
        task.pending_initial_stamp = task.automatic_initial_stamp
        task.cancellations = []
        task.cancel = task.cancellations.append
        return task

    def pose(self, stamp, frame='map'):
        msg = PoseWithCovarianceStamped()
        msg.header.frame_id = frame
        msg.header.stamp = stamp
        return msg

    def test_own_initial_pose_does_not_cancel_task_or_clear_ready(self):
        task = self.task()
        task.initial_pose(self.pose(task.automatic_initial_stamp))
        self.assertTrue(task.ready)
        self.assertEqual(task.cancellations, [])

    def test_manual_pose_still_cancels_current_task(self):
        task = self.task()
        task.initial_pose(self.pose(rospy.Time(124, 1)))
        self.assertFalse(task.ready)
        self.assertIsNone(task.automatic_initial_stamp)
        self.assertEqual(task.cancellations, ['initial pose changed'])

    def test_stale_ready_message_cannot_complete_new_request(self):
        task = self.task()
        task.ready = False
        task.localization_ready(self.pose(rospy.Time(122, 1)))
        self.assertFalse(task.ready)
        task.localization_ready(self.pose(task.pending_initial_stamp))
        self.assertTrue(task.ready)

    def test_wrong_frame_cannot_complete_request(self):
        task = self.task()
        task.ready = False
        task.localization_ready(self.pose(task.pending_initial_stamp, 'odom'))
        self.assertFalse(task.ready)


if __name__ == '__main__':
    unittest.main()
