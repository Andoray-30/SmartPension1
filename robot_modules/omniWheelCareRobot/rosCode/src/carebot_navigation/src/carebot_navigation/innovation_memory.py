# -*- coding: utf-8 -*-
"""创新任务的中文指令与持久记忆；不依赖 ROS，不保存导航坐标副本。"""
from __future__ import unicode_literals

import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
from collections import namedtuple

try:
    text_type = unicode
except NameError:
    text_type = str

ITEMS = ('眼镜', '钥匙', '手机', '遥控器', '水杯', '钱包', '药盒', '雨伞', '书本', '帽子')
ITEM_ALIASES = {'眼睛': '眼镜', '杯子': '水杯', '书': '书本'}
ROOMS = {'客厅': 'A', '书房': 'B', '厨房': 'C', '卧室': 'D',
         'A点': 'A', 'B点': 'B', 'C点': 'C', 'D点': 'D',
         '起点': 'HOME', '初始点': 'HOME'}
ROOM_NAMES = {'A': '客厅', 'B': '书房', 'C': '厨房', 'D': '卧室', 'HOME': '起点'}
Command = namedtuple('Command', 'kind item point value')


def normalize(text):
    if isinstance(text, bytes):
        try:
            text = text.decode('utf-8')
        except UnicodeDecodeError:
            return ''
    if not isinstance(text, text_type):
        return ''
    text = unicodedata.normalize('NFKC', text).upper()
    text = ''.join(c for c in text if not c.isspace() and not unicodedata.category(c).startswith('P'))
    for prefix in ('小易同学', '小车'):
        if text.startswith(prefix):
            text = text[len(prefix):]
    return text


def canonical_item(text):
    """物品是通用标签，不再受固定清单限制；只排除空值、房间和命令词。"""
    text = ITEM_ALIASES.get(text, text).strip()
    # 记物语境里 ASR 常把“我把/借入”听成“介入”等前缀，只清洗已知物品前的误字。
    text = re.sub('^(?:介入|借入|进入|我在)(?=钥匙|要是|眼镜|眼睛|手机|遥控器|水杯|杯子|钱包|药盒|雨伞|书本|帽子)',
                  '', text)
    if not text or len(text) > 20:
        return None
    if text in ROOMS or text in (u'帮我找', u'找一下', u'寻找', u'记住', u'放在', u'在'):
        return None
    return text


def parse_command(text):
    text = normalize(text)
    # 与综合任务一致按关键词触发；关闭语义优先，避免把退出请求当成启动。
    if re.search('(关闭|退出|结束|停止)(?:这个)?创新(功能|任务|模式)', text):
        return Command('stop', None, None, None)
    if any(keyword in text for keyword in ('创新功能', '创新任务', '创新模式')):
        return Command('start', None, None, None)
    if text in ('小车停止', '停止', '停', '休眠'):
        return Command('stop', None, None, None)
    if text in ('暂停巡检', '暂停创新巡检'):
        return Command('pause', None, None, None)
    if text in ('继续巡检', '恢复巡检', '开始巡检'):
        return Command('resume', None, None, None)
    if text in ('返回起点', '回到起点', '返回初始点', '回到初始点'):
        return Command('navigate', None, 'HOME', None)
    if text in ('开灯', '打开灯', '打开电灯', '把灯打开', '卧室开灯', '打开卧室灯', '打开卧室电灯'):
        return Command('light', None, None, True)
    if text in ('关灯', '关闭灯', '关闭电灯', '把灯关掉', '卧室关灯', '关闭卧室灯', '关闭卧室电灯'):
        return Command('light', None, None, False)
    remember = re.match('^(?:帮我记住|请记住|记住|帮我记一下)?(.+?)(?:放在|放到了|放到|在)(.+)$', text)
    if remember:
        item = canonical_item(remember.group(1))
        point = ROOMS.get(remember.group(2))
        if item and point:
            return Command('remember', item, point, None)
    found = re.match('^(?:帮我找一下|帮我看看|帮我寻找|帮我找|请找|看看|寻找|找)(.+)$', text)
    if not found:
        found = re.match('^(?:我的)?(.+?)(?:在哪里|在哪儿|在哪)$', text)
    if found:
        item_text = re.sub('(?:在哪里|在哪儿|在哪)$', '', found.group(1).strip())
        item = canonical_item(item_text)
        if item:
            return Command('find', item, None, None)
    return None


class MemoryStore(object):
    """事务提交物品位置；重启保留，只引用正式点位名称。"""
    def __init__(self, path, valid_points):
        self.valid_points = set(valid_points)
        self.lock = threading.RLock()
        path = os.path.abspath(os.path.expanduser(path))
        parent = os.path.dirname(path)
        if not os.path.isdir(parent):
            os.makedirs(parent)
        self.db = sqlite3.connect(path, timeout=3, check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS item_memory '
                        '(item TEXT PRIMARY KEY, point TEXT NOT NULL, updated REAL NOT NULL)')
        self.db.commit()

    def remember(self, item, point):
        item = canonical_item(item)
        if not item or point not in self.valid_points:
            raise ValueError('物品或点位不在配置中')
        with self.lock, self.db:
            self.db.execute('INSERT OR REPLACE INTO item_memory VALUES (?, ?, ?)',
                            (item, point, time.time()))
        return self.lookup(item)

    def lookup(self, item):
        item = canonical_item(item)
        with self.lock:
            row = self.db.execute('SELECT item,point,updated FROM item_memory WHERE item=?', (item,)).fetchone()
        if row is None or row[1] not in self.valid_points:
            return None
        return dict(item=row[0], point=row[1], updated=row[2], source='voice_record')

    def snapshot(self):
        with self.lock:
            rows = self.db.execute('SELECT item,point,updated FROM item_memory ORDER BY updated DESC').fetchall()
        return [dict(item=r[0], point=r[1], updated=r[2], source='voice_record')
                for r in rows if r[1] in self.valid_points]

    def close(self):
        with self.lock:
            self.db.close()


class GoalMailbox(object):
    """最新寻物目标优先；记物和灯控不会生成或撤销运动目标。"""
    def __init__(self):
        self.revision = 0
        self.pending = None

    def replace(self, point, item=None, kind='find'):
        self.revision += 1
        self.pending = dict(point=point, item=item, kind=kind, revision=self.revision)
        return self.pending

    def invalidate(self):
        self.revision += 1
        self.pending = None

    def take(self):
        value, self.pending = self.pending, None
        return value

    def current(self, job):
        return job['revision'] == self.revision


class InspectionTour(object):
    """有序巡检进度；临时寻物不消耗巡检站点，结束后仍需归位。"""
    def __init__(self, points):
        self.points = tuple(points)
        if not self.points or any(p not in ('A', 'B', 'C', 'D') for p in self.points):
            raise ValueError('巡检路线必须包含有效房间点位')
        self.restart()

    def restart(self):
        self.index = 0
        self.home = False

    def next_job(self, revision):
        if self.index < len(self.points):
            return dict(point=self.points[self.index], item=None, kind='patrol',
                        revision=revision, tour_index=self.index)
        if not self.home:
            return dict(point='HOME', item=None, kind='tour_return', revision=revision)
        return None

    def arrived(self, job):
        if job['kind'] == 'patrol':
            if job.get('tour_index') != self.index or job['point'] != self.points[self.index]:
                raise ValueError('巡检进度与完成目标不一致')
            self.index += 1
            self.home = False
        elif job['kind'] == 'tour_return':
            self.home = True

    def detour(self):
        self.home = False

    def finish_at_home(self):
        self.index = len(self.points)
        self.home = True
