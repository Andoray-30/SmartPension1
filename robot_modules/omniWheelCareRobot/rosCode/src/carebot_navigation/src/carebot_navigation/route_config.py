# -*- coding: utf-8 -*-
import io
import math
import yaml
from geometry_msgs.msg import Pose, Point, Quaternion


def load_route_config(config_path):
    with io.open(config_path, 'r', encoding='utf-8') as route_file:
        config = yaml.safe_load(route_file)
    if not isinstance(config, dict):
        raise ValueError('route configuration must be a YAML mapping')
    map_frame = str(config.get('map_frame', 'map')).strip()
    if not map_frame:
        raise ValueError('map_frame must not be empty')
    return_to_start = config.get('return_to_start', True)
    if not isinstance(return_to_start, bool):
        raise ValueError('return_to_start must be true or false')
    waypoints = config.get('waypoints', [])
    if not isinstance(waypoints, list) or not waypoints:
        raise ValueError('no waypoints configured; add key points from the rebuilt map')
    locations, waypoint_tasks, sequence = {}, {}, []
    for waypoint in waypoints:
        if not isinstance(waypoint, dict):
            raise ValueError('each waypoint must be a YAML mapping')
        name = str(waypoint.get('name', '')).strip()
        if not name or name == 'return_to_start' or name in locations:
            raise ValueError('waypoint names must be non-empty, unique, and not return_to_start')
        try:
            x, y, yaw = [float(waypoint[key]) for key in ('x', 'y', 'yaw')]
        except (KeyError, TypeError, ValueError):
            raise ValueError('waypoint %s requires numeric x, y, and yaw (radians)' % name)
        if any(math.isnan(value) or math.isinf(value) for value in (x, y, yaw)):
            raise ValueError('waypoint %s contains a non-finite coordinate' % name)
        task = str(waypoint.get('task', 'none')).strip().lower()
        if task not in ('none', 'sensors', 'light', 'smoke'):
            raise ValueError('waypoint %s has unsupported task %s' % (name, task))
        locations[name] = Pose(Point(x, y, 0.0),
                               Quaternion(0.0, 0.0, math.sin(yaw / 2.0), math.cos(yaw / 2.0)))
        waypoint_tasks[name] = task
        sequence.append(name)
    return map_frame, return_to_start, locations, sequence, waypoint_tasks
