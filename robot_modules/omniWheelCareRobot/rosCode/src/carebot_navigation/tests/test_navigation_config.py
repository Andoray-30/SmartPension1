#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
from __future__ import print_function
import io
import imp
import math
import os
import tempfile
import threading
import unittest
import yaml
import rospy
from geometry_msgs.msg import Pose, PoseWithCovarianceStamped
from actionlib_msgs.msg import GoalStatus
from std_msgs.msg import Bool, Float64, String
from carebot_navigation.route_config import load_route_config
from carebot_navigation.voice_commands import (is_comprehensive_start, parse_voice_goal,
                                               validate_voice_aliases)

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class RouteConfigTest(unittest.TestCase):
    def load(self, config):
        descriptor, path = tempfile.mkstemp(prefix='smartpension-route-', suffix='.yaml')
        try:
            with os.fdopen(descriptor, 'w') as stream:
                yaml.safe_dump(config, stream)
            return load_route_config(path)
        finally:
            os.unlink(path)

    def point(self, **changes):
        point = dict(name='room', x=1.0, y=2.0, yaw=math.pi, task='sensors')
        point.update(changes)
        return point

    def test_service_and_home(self):
        frame, home, locations, order, tasks = self.load(dict(waypoints=[self.point()]))
        self.assertEqual((frame, home, order, tasks), ('map', True, ['room'], {'room': 'sensors'}))
        q = locations['room'].orientation
        self.assertAlmostEqual(q.z * q.z + q.w * q.w, 1.0)

    def test_empty_route_does_not_reuse_old_coordinates(self):
        with self.assertRaises(ValueError):
            self.load(dict(waypoints=[]))

    def test_invalid_points(self):
        for changes in (dict(x=float('nan')), dict(y=float('inf')), dict(task='fake'),
                        dict(name='return_to_start'), dict(yaw='degrees')):
            with self.assertRaises(ValueError):
                self.load(dict(waypoints=[self.point(**changes)]))

    def test_duplicate_names(self):
        with self.assertRaises(ValueError):
            self.load(dict(waypoints=[self.point(), self.point()]))

    def test_boolean_home(self):
        with self.assertRaises(ValueError):
            self.load(dict(return_to_start='false', waypoints=[self.point()]))

    def test_recorded_route_order_and_coordinates(self):
        frame, append_home, locations, order, tasks = load_route_config(
            os.path.join(PACKAGE, 'config', 'position_nav_waypoints.yaml'))
        self.assertEqual(frame, 'map')
        self.assertFalse(append_home)
        self.assertEqual(order, ['Q', 'A', 'D', 'C', 'B', 'HOME'])
        expected = {
            'Q': (0.743333280087, -0.0833333730698, 0.0),
            'A': (1.23666679859, -1.12333333492, 0.0),
            'D': (2.55666661263, 0.0900000333786, 0.0),
            'C': (2.58333349228, -0.943333208561, 0.0),
            'B': (2.5366666317, -1.88333320618, 0.0),
            'HOME': (-0.0566666126251, 0.103333234787, 0.0),
        }
        for name, (x, y, yaw) in expected.items():
            pose = locations[name]
            self.assertAlmostEqual(pose.position.x, x, places=12)
            self.assertAlmostEqual(pose.position.y, y, places=12)
            self.assertAlmostEqual(pose.orientation.z, math.sin(yaw / 2.0), places=12)
            self.assertAlmostEqual(pose.orientation.w, math.cos(yaw / 2.0), places=12)

    def test_recorded_route_has_no_service_side_effects(self):
        config_path = os.path.join(PACKAGE, 'config', 'position_nav_waypoints.yaml')
        frame, append_home, locations, order, tasks = load_route_config(config_path)
        self.assertTrue(all(task == 'none' for task in tasks.values()))
        with io.open(config_path, encoding='utf-8') as stream:
            config = yaml.safe_load(stream)
        self.assertEqual(config['voice_goals'], {name: name for name in ['Q', 'A', 'D', 'C', 'B', 'HOME']})


class VoiceCommandParserTest(unittest.TestCase):
    def test_point_room_and_home_phrases(self):
        phrases = {
            u'前往A点': 'A', u'小车去B点': 'B', u'前往C点': 'C',
            u'小车前往D点': 'D', u'前往Q点': 'Q', u'前往客厅': 'A',
            u'小车前往书房': 'B', u'去厨房': 'C', u'小车去卧室': 'D',
            u'前往二维码点': 'Q', u'前往二维码': 'Q', u'返回起点': 'HOME',
            u'小车回到初始点': 'HOME', u'前往起点': 'HOME',
            u' 前往 a 点。 ': 'A', u'前往Ａ点': 'A',
        }
        for phrase, expected in phrases.items():
            self.assertEqual(parse_voice_goal(phrase), expected)
            self.assertEqual(parse_voice_goal(phrase.encode('utf-8')), expected)

    def test_non_navigation_and_legacy_phrases_are_not_duplicated(self):
        for phrase in (u'小车前进', u'小车唤醒', u'小车停止', u'不要前往A点',
                       u'前往E点', u'小车去I点', u'小车去J点', u'失败5次',
                       u'A点', b'\xff', None):
            self.assertIsNone(parse_voice_goal(phrase))

    def test_comprehensive_start_phrase(self):
        self.assertTrue(is_comprehensive_start(u'开启综合任务'))
        self.assertTrue(is_comprehensive_start(u'小车开启综合任务'))
        self.assertFalse(is_comprehensive_start(u'开启综合任务吗'))

    def test_aliases_reference_real_configured_points(self):
        locations = {'A': Pose(), 'HOME': Pose()}
        self.assertEqual(validate_voice_aliases({'I': 'A'}, locations), {'I': 'A'})
        for aliases in ({'A': 'missing'}, {'E': 'A'}, {'A': []}, []):
            with self.assertRaises(ValueError):
                validate_voice_aliases(aliases, locations)


class GeometryConfigTest(unittest.TestCase):
    def test_final_speed_profile_preserves_clearance(self):
        with io.open(os.path.join(PACKAGE, 'param', 'teb_local_planner_params.yaml'), encoding='utf-8') as stream:
            teb = yaml.safe_load(stream)['TebLocalPlannerROS']
        self.assertEqual(teb['max_vel_x'], 0.40)
        self.assertEqual(teb['max_vel_theta'], 1.20)
        self.assertEqual(teb['acc_lim_x'], 0.45)
        self.assertEqual(teb['acc_lim_theta'], 1.20)
        self.assertEqual(teb['max_vel_x_backwards'], 0.08)
        self.assertEqual(teb['min_obstacle_dist'], 0.06)
        self.assertTrue(teb['include_costmap_obstacles'])
        self.assertEqual(teb['xy_goal_tolerance'], 0.12)
        self.assertEqual(teb['yaw_goal_tolerance'], 0.12)

    def test_all_configured_stop_headings_match_home(self):
        path = os.path.join(PACKAGE, 'config', 'position_nav_waypoints.yaml')
        frame, append_home, locations, order, tasks = load_route_config(path)
        home_orientation = locations['HOME'].orientation
        for name in order:
            self.assertEqual(locations[name].orientation, home_orientation)
        self.assertEqual(home_orientation.z, 0.0)
        self.assertEqual(home_orientation.w, 1.0)

    def test_amcl_motion_update_thresholds(self):
        with io.open(os.path.join(PACKAGE, 'param', 'amcl_params.yaml'), encoding='utf-8') as stream:
            amcl = yaml.safe_load(stream)
        self.assertEqual(amcl['update_min_d'], 0.05)
        self.assertEqual(amcl['update_min_a'], 0.08)
        self.assertEqual(amcl['global_frame_id'], 'map')
        self.assertEqual(amcl['odom_frame_id'], 'odom')

    def test_rviz_shows_boundary_without_duplicate_overlay_clutter(self):
        with io.open(os.path.join(PACKAGE, 'rviz', 'view_navigation.rviz'), encoding='utf-8') as stream:
            view = yaml.safe_load(stream)['Visualization Manager']
        enabled = [item for item in view['Displays'] if item.get('Enabled')]
        topics = set(item.get('Topic', '') for item in enabled)
        self.assertIn('/map', topics)
        self.assertIn('/move_base/GlobalPlanner/plan', topics)
        self.assertIn('/move_base/TebLocalPlannerROS/local_plan', topics)
        self.assertIn('/move_base/global_costmap/costmap', topics)
        self.assertNotIn('/move_base/local_costmap/costmap', topics)
        self.assertFalse(any('DWAPlannerROS' in topic for topic in topics))
        self.assertEqual(view['Global Options']['Frame Rate'], 15)
        self.assertEqual(view['Global Options']['Fixed Frame'], 'map')
        self.assertFalse(any(item.get('Class') in ('rviz/TF', 'rviz/PointCloud2') for item in enabled))
        boundary = next(item for item in enabled if item.get('Topic') == '/move_base/global_costmap/costmap')
        self.assertEqual(boundary['Color Scheme'], 'costmap')

    def test_geometry_and_control(self):
        def params(name):
            with io.open(os.path.join(PACKAGE, 'param', name + '.yaml'), encoding='utf-8') as stream:
                return yaml.safe_load(stream)
        global_map = params('costmap_common_params_global')
        local_map = params('costmap_common_params_local')
        teb = params('teb_local_planner_params')['TebLocalPlannerROS']
        for costmap in (global_map, local_map):
            self.assertNotIn('footprint', costmap)
            self.assertEqual(costmap['footprint_padding'], 0.0)
            self.assertEqual(costmap['robot_radius'], .19)
            self.assertEqual(costmap['robot_radius'], teb['footprint_model']['radius'])
        self.assertEqual(params('local_costmap_params')['local_costmap']['global_frame'], 'odom')
        dwa = params('dwa_local_planner_params')['DWAPlannerROS']
        self.assertIn('vth_samples', dwa)
        self.assertNotIn('vtheta_samples', dwa)
        self.assertNotIn('controller_frequency', dwa)
        self.assertLess(dwa['min_trans_vel'], dwa['acc_lim_x'] / 20.0)
        self.assertLess(dwa['min_rot_vel'], dwa['acc_lim_theta'] / 20.0)
        self.assertEqual(teb['max_vel_y'], 0.0)


class VoiceGoalTest(unittest.TestCase):
    def setUp(self):
        module = imp.load_source('voice_navigation_goals_test', os.path.join(PACKAGE, 'nodes', 'voice_navigation_goals.py'))
        rospy.rostime.set_rostime_initialized(True)
        self.node = module.VoiceNavigationGoals.__new__(module.VoiceNavigationGoals)
        class Client(object):
            def __init__(self):
                self.sent, self.callbacks, self.cancelled = [], [], 0
            def send_goal(self, goal, done_cb=None):
                self.sent.append(goal)
                self.callbacks.append(done_cb)
            def cancel_goal(self):
                self.cancelled += 1
        self.node.client = Client()
        self.node.frame, self.node.goals = 'map', {1: 'room'}
        self.node.locations = {'room': Pose()}
        self.node.aliases = {'A': 'room'}
        self.node.lock = threading.RLock()
        self.node.ready = True
        self.node.pending_initial_stamp = None
        self.node.active_goal = False
        self.node.comprehensive_active = False
        self.node.generation = 0

    def test_named_goal_uses_common_action(self):
        self.node.receive(Float64(data=1.0))
        self.assertEqual(len(self.node.client.sent), 1)
        self.assertEqual(self.node.client.sent[0].target_pose.header.frame_id, 'map')

    def test_unknown_goal_not_sent(self):
        for value in (2.0, float('nan'), float('inf'), 1.2):
            self.node.receive(Float64(data=value))
        self.assertEqual(self.node.client.sent, [])

    def test_comprehensive_task_locks_standalone_goal(self):
        self.node.comprehensive_state(Bool(data=True))
        self.node.voice_command(String(data=u'前往A点'.encode('utf-8')))
        self.assertEqual(self.node.client.sent, [])

    def test_manual_stop_cancels_navigation(self):
        self.node.voice_command(String(data=u'前往A点'.encode('utf-8')))
        self.node.manual_command(String(data=u'小车停止'.encode('utf-8')))
        self.assertEqual(self.node.client.cancelled, 1)

    def test_real_route_voice_commands_preserve_all_coordinates(self):
        path = os.path.join(PACKAGE, 'config', 'position_nav_waypoints.yaml')
        frame, home, self.node.locations, order, tasks = load_route_config(path)
        with io.open(path, encoding='utf-8') as stream:
            self.node.aliases = validate_voice_aliases(yaml.safe_load(stream)['voice_goals'], self.node.locations)
        for name in ['Q', 'A', 'D', 'C', 'B', 'HOME']:
            phrase = u'返回起点' if name == 'HOME' else u'前往%s点' % name
            self.node.voice_command(String(data=phrase.encode('utf-8')))
            self.assertEqual(self.node.client.sent[-1].target_pose.pose, self.node.locations[name])
            self.assertEqual(self.node.client.sent[-1].target_pose.header.frame_id, 'map')
        self.assertEqual(len(self.node.client.sent), 6)

    def test_unlocalized_or_unconfigured_voice_target_not_sent(self):
        self.node.ready = False
        self.node.voice_command(String(data=u'前往A点'.encode('utf-8')))
        self.node.ready = True
        self.node.voice_command(String(data=u'前往B点'.encode('utf-8')))
        self.assertEqual(self.node.client.sent, [])

    def test_new_initial_pose_waits_for_matching_localization(self):
        self.node.voice_command(String(data=u'前往A点'.encode('utf-8')))
        initial = PoseWithCovarianceStamped()
        initial.header.frame_id, initial.header.stamp = 'map', rospy.Time(20)
        self.node.initial_pose(initial)
        self.assertFalse(self.node.ready)
        self.assertEqual(self.node.client.cancelled, 1)
        old = PoseWithCovarianceStamped()
        old.header.frame_id, old.header.stamp = 'map', rospy.Time(19)
        self.node.localization_ready(old)
        self.assertFalse(self.node.ready)
        self.node.localization_ready(initial)
        self.assertTrue(self.node.ready)

    def test_old_goal_completion_does_not_clear_new_active_goal(self):
        for unused in range(2):
            self.node.voice_command(String(data=u'前往A点'.encode('utf-8')))
        self.node.client.callbacks[0](GoalStatus.PREEMPTED, None)
        self.assertTrue(self.node.active_goal)
        self.node.client.callbacks[1](GoalStatus.SUCCEEDED, None)
        self.assertFalse(self.node.active_goal)
        self.node.manual_command(String(data=u'小车停止'.encode('utf-8')))
        self.assertEqual(self.node.client.cancelled, 0)


if __name__ == '__main__':
    unittest.main()
