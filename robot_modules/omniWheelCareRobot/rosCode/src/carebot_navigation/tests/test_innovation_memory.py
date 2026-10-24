#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""无需 ROS 和设备的记物语义、持久化与目标优先级测试。"""
from __future__ import unicode_literals
import os
import shutil
import sys
import tempfile
import threading
import unittest

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PACKAGE, 'src'))
from carebot_navigation.innovation_memory import (ITEMS, ROOMS, GoalMailbox, MemoryStore,
                                                  normalize, parse_command)


class CommandTest(unittest.TestCase):
    def test_every_item_and_room(self):
        for item in ITEMS:
            for room, point in ROOMS.items():
                for prefix in ('帮我记住', '请记住', '记住', '帮我记一下', ''):
                    result = parse_command(prefix + item + '放在' + room)
                    self.assertEqual((result.kind, result.item, result.point), ('remember', item, point))

    def test_queries(self):
        for item in ITEMS:
            for text in ('找'+item, '帮我找一下'+item, '我的'+item+'在哪里', item+'在哪儿'):
                result = parse_command(text)
                self.assertEqual((result.kind, result.item), ('find', item))

    def test_long_sentence(self):
        text = '小车帮我记住遥控器放到了书房'
        self.assertGreater(len(text.encode('utf-8')), 32)
        self.assertEqual(parse_command(text).point, 'B')

    def test_punctuation_and_utf8(self):
        self.assertEqual(parse_command('小易同学，帮我记住，眼镜放在书房。'.encode('utf-8')).item, '眼镜')
        self.assertEqual(parse_command('记住杯子在Ａ点').point, 'A')
        self.assertEqual(normalize(b'\xff'), '')

    def test_only_known_items_and_rooms(self):
        for text in ('钥匙放在厕所', '电脑放在书房', '书房', 'find key', '我的钥匙放在', '不要开灯', '厨房开灯'):
            self.assertIsNone(parse_command(text), text)

    def test_mode_keyword_and_stop_priority(self):
        for mode in ('创新任务', '创新功能', '创新模式'):
            for prefix in ('启动', '开启', '执行', '演示', ''):
                self.assertEqual(parse_command(prefix+mode).kind, 'start')
            for prefix in ('关闭', '退出', '结束', '停止'):
                self.assertEqual(parse_command(prefix+mode).kind, 'stop')
        for text in ('我想体验创新功能', '创新模式已经启动', '请帮我运行一下创新功能吧', '创新功能'):
            self.assertEqual(parse_command(text).kind, 'start')
        for text in ('请先关闭创新功能再启动综合任务', '请退出这个创新功能吧'):
            self.assertEqual(parse_command(text).kind, 'stop')
        self.assertIsNone(parse_command('已记住眼镜在书房'))

    def test_lights_and_patrol(self):
        self.assertTrue(parse_command('打开卧室电灯').value)
        self.assertFalse(parse_command('把灯关掉').value)
        self.assertEqual(parse_command('暂停巡检').kind, 'pause')
        self.assertEqual(parse_command('继续巡检').kind, 'resume')
        self.assertEqual(parse_command('返回起点').point, 'HOME')


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix='memory-unit-')
        self.path = os.path.join(self.directory, 'memory.sqlite3')
        self.store = MemoryStore(self.path, ('A','B','C','D','HOME'))

    def tearDown(self):
        self.store.close(); shutil.rmtree(self.directory)

    def test_persist_restart(self):
        self.store.remember('眼镜','B'); self.store.close()
        self.store=MemoryStore(self.path, ('A','B','C','D','HOME'))
        self.assertEqual(self.store.lookup('眼镜')['point'], 'B')

    def test_update_same_item(self):
        self.store.remember('眼镜','B'); self.store.remember('眼镜','D')
        self.assertEqual(self.store.lookup('眼镜')['point'], 'D')
        self.assertEqual(len(self.store.snapshot()), 1)

    def test_unknown_memory_does_not_invent_location(self):
        self.assertIsNone(self.store.lookup('钥匙'))
        self.assertRaises(ValueError, self.store.remember, '眼镜', 'MISSING')

    def test_alias(self):
        self.store.remember('杯子','A')
        self.assertEqual(self.store.lookup('水杯')['point'],'A')

    def test_threads(self):
        threads=[threading.Thread(target=self.store.remember,args=(item,'B')) for item in ITEMS]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(len(self.store.snapshot()),len(ITEMS))

    def test_memory_with_removed_point_not_used(self):
        self.store.remember('眼镜','D'); self.store.valid_points.remove('D')
        self.assertIsNone(self.store.lookup('眼镜'))


class MailboxTest(unittest.TestCase):
    def test_latest_goal_replaces_old_one(self):
        box=GoalMailbox(); old=box.replace('B','眼镜'); new=box.replace('D','钥匙')
        self.assertFalse(box.current(old)); self.assertTrue(box.current(new))
        self.assertEqual(box.take(),new); self.assertIsNone(box.take())

    def test_stop_invalidates_inflight_and_pending(self):
        box=GoalMailbox(); job=box.replace('B'); box.invalidate()
        self.assertFalse(box.current(job)); self.assertIsNone(box.pending)


if __name__ == '__main__': unittest.main()
