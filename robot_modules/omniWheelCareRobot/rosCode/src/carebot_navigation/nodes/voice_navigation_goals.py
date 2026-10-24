#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""把语音点名接入同一个 move_base，不直接发送速度。"""
import io
import math
import os
import sys
import threading
import actionlib
import rospkg
import rospy
import yaml
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from actionlib_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseWithCovarianceStamped
from std_msgs.msg import Bool, Float64, String
from carebot_navigation.route_config import load_route_config
from carebot_navigation.voice_commands import (LEGACY_ALIASES, normalize_voice_text,
                                               parse_voice_goal, validate_voice_aliases)


class VoiceNavigationGoals(object):
    def __init__(self):
        package = rospkg.RosPack().get_path('carebot_navigation')
        path = rospy.get_param('~waypoints_file', os.path.join(package, 'config', 'position_nav_waypoints.yaml'))
        self.frame, unused, self.locations, sequence, tasks = load_route_config(path)
        with io.open(path, encoding='utf-8') as stream:
            aliases = yaml.safe_load(stream).get('voice_goals', {})
        self.aliases = validate_voice_aliases(aliases, self.locations)
        self.goals = {number: self.aliases[alias]
                      for number, alias in enumerate(LEGACY_ALIASES, 1) if alias in self.aliases}
        self.lock = threading.RLock()
        self.ready = False
        self.pending_initial_stamp = None
        self.active_goal = False
        self.comprehensive_active = False
        self.generation = 0
        self.client = actionlib.SimpleActionClient('move_base', MoveBaseAction)
        if not self.client.wait_for_server(rospy.Duration(60)):
            raise RuntimeError('move_base is unavailable')
        rospy.loginfo('Voice goal aliases: %s; waiting for localization initialization.', self.aliases)
        self.sub = rospy.Subscriber('/move_instruction', Float64, self.receive, queue_size=1)
        self.manual_sub = rospy.Subscriber('/voice_words', String, self.voice_command, queue_size=10)
        self.initial_sub = rospy.Subscriber('/initialpose', PoseWithCovarianceStamped,
                                            self.initial_pose, queue_size=1)
        self.ready_sub = rospy.Subscriber('/navigation/localization_ready', PoseWithCovarianceStamped,
                                          self.localization_ready, queue_size=1)
        self.comprehensive_sub = rospy.Subscriber('/carebot/comprehensive_active', Bool,
                                                  self.comprehensive_state, queue_size=1)
        rospy.on_shutdown(self.cancel_active_goal)

    def comprehensive_state(self, msg):
        with self.lock:
            self.comprehensive_active = bool(msg.data)
            if self.comprehensive_active:
                self.cancel_active_goal()

    def initial_pose(self, msg):
        with self.lock:
            self.ready = False
            self.pending_initial_stamp = msg.header.stamp
            self.cancel_active_goal()

    def localization_ready(self, msg):
        with self.lock:
            if msg.header.frame_id.lstrip('/') != self.frame.lstrip('/'):
                return
            if self.pending_initial_stamp is not None and msg.header.stamp != self.pending_initial_stamp:
                return
            self.ready = True
        rospy.loginfo('Voice navigation ready: say a configured point or room name.')

    def cancel_active_goal(self):
        with self.lock:
            if self.active_goal:
                self.generation += 1
                self.active_goal = False
                self.client.cancel_goal()

    def manual_command(self, msg):
        # 手动语音指令接管时撤销本节点的导航目标，避免两路运动命令争用。
        text = normalize_voice_text(msg.data)
        if text in (u'小车前进', u'小车后退', u'小车左转', u'小车右转',
                    u'小车停止', u'小车停', u'小车休眠', u'小车过来'):
            self.cancel_active_goal()
            return True
        return False

    def voice_command(self, msg):
        if self.manual_command(msg):
            return
        alias = parse_voice_goal(msg.data)
        if alias is None:
            return
        if alias not in self.aliases:
            rospy.logwarn('No configured waypoint for voice alias %s', alias)
            return
        self.send_waypoint(self.aliases[alias])

    def receive(self, msg):
        value = msg.data
        if math.isnan(value) or math.isinf(value) or value not in self.goals:
            rospy.logwarn('No configured legacy waypoint for instruction %s', value)
            return
        self.send_waypoint(self.goals[value])

    def send_waypoint(self, name):
        with self.lock:
            if self.comprehensive_active:
                rospy.logwarn('Standalone voice navigation is locked while the comprehensive task is active.')
                return
            if not self.ready:
                rospy.logwarn('Set the real initial pose in RViz and wait for localization before voice navigation.')
                return
            goal = MoveBaseGoal()
            goal.target_pose.header.frame_id = self.frame
            goal.target_pose.header.stamp = rospy.Time.now()
            goal.target_pose.pose = self.locations[name]
            self.generation += 1
            generation = self.generation
            self.active_goal = True
            self.client.send_goal(goal, done_cb=lambda status, result:
                                  self.goal_done(name, generation, status))
        rospy.loginfo('Voice navigation goal: %s', name)

    def goal_done(self, name, generation, status):
        with self.lock:
            if generation != self.generation:
                return
            self.active_goal = False
        if status == GoalStatus.SUCCEEDED:
            rospy.loginfo('Voice navigation reached: %s', name)
        else:
            rospy.logwarn('Voice navigation ended: %s, status=%s', name, status)


if __name__ == '__main__':
    rospy.init_node('voice_navigation_goals')
    try:
        node = VoiceNavigationGoals()
        rospy.spin()
    except (ValueError, RuntimeError, IOError) as error:
        rospy.logfatal('Voice navigation configuration error: %s', error)
        sys.exit(1)
