#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""Check recorded goals against the real map; publishes no ROS messages."""
from __future__ import print_function
import argparse
import json
import math
import os
from collections import deque
import cv2
import numpy as np
from PIL import Image
import yaml


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--map', default='/home/ub/mymap.yaml')
    args = parser.parse_args()
    package = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(args.map) as stream:
        config = yaml.safe_load(stream)
    with open(os.path.join(package, 'config', 'position_nav_waypoints.yaml')) as stream:
        route = yaml.safe_load(stream)['waypoints']
    with open(os.path.join(package, 'param', 'costmap_common_params_global.yaml')) as stream:
        radius = yaml.safe_load(stream)['robot_radius']
    path = os.path.join(os.path.dirname(args.map), config['image'])
    pixels = np.flipud(np.asarray(Image.open(path).convert('L')))
    probability = pixels / 255.0 if config.get('negate', 0) else (255.0 - pixels) / 255.0
    free = probability < config['free_thresh']
    resolution = config['resolution']
    clearance = cv2.distanceTransform(free.astype('uint8'), 2, 5) * resolution
    passable = clearance > radius
    connected = np.zeros(free.shape, dtype='uint8')
    ox, oy, yaw = config['origin']
    result, cells = [], []
    for point in route:
        dx, dy = point['x'] - ox, point['y'] - oy
        i = int(math.floor((math.cos(yaw) * dx + math.sin(yaw) * dy) / resolution))
        j = int(math.floor((-math.sin(yaw) * dx + math.cos(yaw) * dy) / resolution))
        assert 0 <= j < pixels.shape[0] and 0 <= i < pixels.shape[1], 'Waypoint outside map'
        cells.append((j, i))
        result.append(dict(name=point['name'], free=bool(free[j, i]),
                           clearance_m=round(float(clearance[j, i]), 3)))
    start = cells[0]
    pending = deque([start] if passable[start] else [])
    if pending:
        connected[start] = 1
    while pending:
        j, i = pending.popleft()
        for nj, ni in ((j - 1, i), (j + 1, i), (j, i - 1), (j, i + 1)):
            if (0 <= nj < free.shape[0] and 0 <= ni < free.shape[1] and
                    passable[nj, ni] and not connected[nj, ni]):
                connected[nj, ni] = 1
                pending.append((nj, ni))
    for point, cell in zip(result, cells):
        point['connected_region'] = int(connected[cell])
    regions = set(point['connected_region'] for point in result)
    print(json.dumps(dict(waypoints=result, robot_radius_m=radius,
                          static_route_connected=len(regions) == 1 and 0 not in regions)))
    assert len(regions) == 1 and 0 not in regions, 'Recorded goals are blocked or disconnected in the static map'


if __name__ == '__main__':
    main()
