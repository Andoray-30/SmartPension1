#!/usr/bin/env python2
# -*- coding: utf-8 -*-
"""Gate velocity commands using a 2D laser scan.

Commands arrive on ~input_cmd_vel and are forwarded to ~output_cmd_vel only
when the corresponding travel direction is clear.  A detected hazard latches
the output at zero until the command source sends a zero-velocity command.
"""

import math
import threading

import rospy
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan


def is_zero(command):
    return (abs(command.linear.x) < 1e-4 and
            abs(command.linear.y) < 1e-4 and
            abs(command.angular.z) < 1e-4)


class LaserSafetyStop(object):
    def __init__(self):
        self.lock = threading.Lock()
        self.latest_command = Twist()
        self.command_time = rospy.Time(0)
        self.latest_scan = None
        self.scan_time = rospy.Time(0)
        self.blocked = False

        self.front_stop_distance = rospy.get_param("~front_stop_distance", 0.45)
        self.rear_stop_distance = rospy.get_param("~rear_stop_distance", 0.35)
        self.turn_stop_distance = rospy.get_param("~turn_stop_distance", 0.30)
        self.front_sector_deg = rospy.get_param("~front_sector_deg", 60.0)
        self.rear_sector_deg = rospy.get_param("~rear_sector_deg", 60.0)
        self.command_timeout = rospy.get_param("~command_timeout", 0.30)
        self.scan_timeout = rospy.get_param("~scan_timeout", 0.50)
        self.publish_rate = rospy.get_param("~publish_rate", 30.0)

        input_topic = rospy.get_param("~input_cmd_vel", "/cmd_vel")
        output_topic = rospy.get_param("~output_cmd_vel", "/cmd_vel_safe")
        scan_topic = rospy.get_param("~scan_topic", "/scan_filtered")

        self.output_pub = rospy.Publisher(output_topic, Twist, queue_size=10)
        rospy.Subscriber(input_topic, Twist, self.command_callback, queue_size=20)
        rospy.Subscriber(scan_topic, LaserScan, self.scan_callback, queue_size=5)
        rospy.Timer(rospy.Duration(1.0 / self.publish_rate), self.publish_callback)
        rospy.on_shutdown(self.stop)

        rospy.loginfo("laser_safety_stop: %s -> %s, scan=%s",
                      input_topic, output_topic, scan_topic)

    def command_callback(self, command):
        with self.lock:
            self.latest_command = command
            self.command_time = rospy.Time.now()
            if is_zero(command):
                self.blocked = False

    def scan_callback(self, scan):
        with self.lock:
            self.latest_scan = scan
            self.scan_time = rospy.Time.now()

    @staticmethod
    def angle_distance(scan, center, width):
        minimum = float("inf")
        half_width = width / 2.0
        for index, distance in enumerate(scan.ranges):
            # Python 2.7 (used by ROS Kinetic) does not provide math.isfinite.
            if math.isnan(distance) or math.isinf(distance):
                continue
            if distance < scan.range_min or distance > scan.range_max:
                continue
            angle = scan.angle_min + index * scan.angle_increment
            delta = math.atan2(math.sin(angle - center), math.cos(angle - center))
            if abs(delta) <= half_width:
                minimum = min(minimum, distance)
        return minimum

    def is_hazard(self, command, scan):
        front_width = math.radians(self.front_sector_deg)
        rear_width = math.radians(self.rear_sector_deg)
        if command.linear.x > 1e-4:
            return self.angle_distance(scan, 0.0, front_width) < self.front_stop_distance
        if command.linear.x < -1e-4:
            return self.angle_distance(scan, math.pi, rear_width) < self.rear_stop_distance
        if abs(command.angular.z) > 1e-4:
            return self.angle_distance(scan, 0.0, 2.0 * math.pi) < self.turn_stop_distance
        return False

    def publish_callback(self, _event):
        now = rospy.Time.now()
        with self.lock:
            command = self.latest_command
            command_age = (now - self.command_time).to_sec()
            scan = self.latest_scan
            scan_age = (now - self.scan_time).to_sec()
            blocked = self.blocked

            moving = not is_zero(command)
            stale_command = command_age > self.command_timeout
            stale_scan = scan is None or scan_age > self.scan_timeout
            hazardous = moving and not stale_scan and self.is_hazard(command, scan)

            if moving and (stale_scan or hazardous):
                self.blocked = True
                blocked = True

        if blocked or stale_command:
            self.output_pub.publish(Twist())
            if blocked:
                rospy.logwarn_throttle(1.0,
                    "laser_safety_stop: emergency stop; clear obstacle, then issue a new command")
        else:
            self.output_pub.publish(command)

    def stop(self):
        self.output_pub.publish(Twist())


if __name__ == "__main__":
    rospy.init_node("laser_safety_stop")
    LaserSafetyStop()
    rospy.spin()
