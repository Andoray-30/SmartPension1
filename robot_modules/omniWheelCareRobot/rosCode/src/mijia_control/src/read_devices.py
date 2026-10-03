#!/usr/bin/python2
# -*- coding: utf-8 -*-
"""Read configured HA entities without ROS, speech, or service calls."""
from __future__ import print_function
import json
import os
import sys
import requests
import yaml


def main():
    default = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           'config', 'home_assistant.yaml')
    with open(sys.argv[1] if len(sys.argv) > 1 else default) as stream:
        config = yaml.safe_load(stream)
    token = os.environ.get('HA_TOKEN', config.get('token', '')).strip()
    if not token:
        print('ERROR: missing token', file=sys.stderr)
        return 1
    session = requests.Session()
    session.trust_env = False
    session.headers['Authorization'] = token if token.startswith('Bearer ') else 'Bearer ' + token
    base = 'http://' + config['home_ip'].rstrip('/') + '/api/states/'
    failed = False
    for key in ('temperature_id', 'humidity_id', 'illuminance_id', 'occupancy_id',
                'smoke_id', 'smoke_alarm_id', 'light_id'):
        entity = config.get(key)
        if not entity:
            continue
        try:
            response = session.get(base + entity, timeout=(3, 8))
            response.raise_for_status()
            data = response.json()
            result = {'entity_id': entity, 'state': data['state'],
                      'unit': data.get('attributes', {}).get('unit_of_measurement'),
                      'last_updated': data.get('last_updated')}
            print(json.dumps(result, ensure_ascii=True))
            if data['state'] in ('unknown', 'unavailable'):
                failed = True
        except (requests.RequestException, ValueError, KeyError):
            print(json.dumps({'entity_id': entity, 'error': 'read failed'}))
            failed = True
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
