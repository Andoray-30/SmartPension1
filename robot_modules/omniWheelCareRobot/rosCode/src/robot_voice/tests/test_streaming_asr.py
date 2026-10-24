#!/usr/bin/env python2.7
# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import os
import sys
import unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../scripts')))
from asr_command_policy import ListeningGate, GreetingPreroll, command_text, ros_text


class CommandTest(unittest.TestCase):
    def test_bounded_fuzzy_phrases_and_polite_commands(self):
        cases = {'启动综和任务':'综合任务', '启动综合人物':'综合任务',
                 '创新工能':'创新功能', '关闭创新公能':'关闭创新功能',
                 '停止综合人物':'小车停止', '不要开启综和任务':None,
                 '帮我开一下灯':'开灯', '帮我把灯关一下':'关灯',
                 '我在启动综合任务':'综合任务', '我再开灯':'开灯',
                 '在钥匙放在卧室':'钥匙放在卧室', '在要是放在卧室':'钥匙放在卧室',
                 '小姨同学开灯':'开灯', '在开灯':'开灯',
                 '钥匙放卧室':'钥匙放在卧室', '钥石放在卧市':'钥匙放在卧室',
                 '摇控器放在书坊':'遥控器放在书房',
                 '帮我找一下钥匙':'帮我找钥匙', '帮我记一下钥匙放在卧室':'钥匙放在卧室',
                 '暂停寻检':'暂停巡检', '继续寻检':'继续巡检',
                 '创新':None, '综合':None, '我在':None, '收到':None,
                 '开灯':'开灯', '关灯':'关灯'}
        for raw, expected in cases.items(): self.assertEqual(command_text(raw), expected, raw)
    def test_chinese_ros_boundary_is_explicit_utf8(self):
        text = '启动综合任务'
        result = ros_text(text)
        if sys.version_info[0] < 3:
            self.assertIsInstance(result, str)
            self.assertEqual(result.decode('utf-8'), text)
        else: self.assertEqual(result, text)

    def test_commands_use_existing_task_vocabulary(self):
        cases = {
            '启动综合任务':'综合任务', '请开启综合任务':'综合任务',
            '启动创新功能':'创新功能', '能不能开启创新模式':'创新功能',
            '关闭创新功能':'关闭创新功能', '退出创新模式':'关闭创新功能',
            '开灯':'开灯', '打开电灯':'开灯', '把灯关掉':'关灯',
            '钥匙放在卧室':'钥匙放在卧室', '帮我记住眼镜放到书房':'眼镜放在书房',
            '我把钥匙放在卧室了':'钥匙放在卧室', '把手机放在客厅里':'手机放在客厅',
            '要是放在卧室':'钥匙放在卧室', '帮我找要是':'帮我找钥匙',
            '我的钥匙在哪里':'帮我找钥匙', '眼睛放在客厅':'眼镜放在客厅',
            '暂停创新巡检':'暂停巡检', '恢复巡检':'继续巡检',
            '前往A点':'前往A点', '前往诶点':'前往A点', '去比点':'前往B点',
            '小车去书房':'前往B点', '回到初始点':'返回起点',
            '小车前进':'小车前进', '后退':'小车后退', '小车停止':'小车停止',
            '小车休眠':'小车休眠', '小车去I点':'小车去I点',
        }
        for raw, wanted in cases.items(): self.assertEqual(command_text(raw), wanted, raw)

    def test_unrelated_or_negated_text_does_not_become_command(self):
        for raw in ('今天天气很好', '要是明天下雨', '要是放在这里', '小易同学',
                    '不要启动创新功能', '不用开灯', '别启动综合任务', '钥匙放在阳台',
                    '找不存在的东西', '', '前往E点'):
            self.assertIsNone(command_text(raw), raw)


class GateTest(unittest.TestCase):
    def test_zero_delay_backend_opens_on_response_end(self):
        g = ListeningGate(wake_delay=0, speech_gap=0)
        g.change('ready', True, 0)
        g.change('awake', True, 1)
        self.assertIsNotNone(g.session(1))
        g.change('speaking', True, 1.01)
        self.assertIsNone(g.session(1.02))
        g.change('speaking', False, 2)
        self.assertIsNotNone(g.session(2))

    def gate(self):
        gate = ListeningGate(window=20, wake_delay=1, speech_gap=.25)
        gate.change('ready', True, 0)
        return gate

    def test_requires_wake_and_response_gap(self):
        g = self.gate()
        self.assertIsNone(g.session(1))
        g.change('awake', True, 1)
        self.assertIsNone(g.session(1.5))
        self.assertIsNotNone(g.session(2.1))
        self.assertIsNone(g.session(22))

    def test_tts_invalidates_old_result(self):
        g = self.gate(); g.change('awake', True, 1)
        epoch = g.session(2.1)
        g.change('speaking', True, 3)
        self.assertFalse(g.accepts(epoch, 3.1))
        g.change('speaking', False, 4)
        self.assertIsNone(g.session(4.1))
        self.assertNotEqual(epoch, g.session(4.3))
        self.assertFalse(g.accepts(epoch, 4.4))

    def test_repeated_wake_restarts_utterance(self):
        g = self.gate(); g.change('awake', True, 1)
        epoch = g.session(2.1)
        g.change('awake', True, 3)
        self.assertFalse(g.accepts(epoch, 4.1))

    def test_continuous_innovation_obeys_listening_and_tts(self):
        g = self.gate(); g.change('innovation', True, 1)
        self.assertIsNone(g.session(2))
        g.change('listening', True, 2)
        epoch = g.session(3)
        self.assertIsNotNone(epoch)
        self.assertTrue(g.accepts(epoch, 100))
        g.change('listening', False, 101)
        self.assertFalse(g.accepts(epoch, 102))
        g.change('innovation', False, 103)
        self.assertIsNone(g.session(104))

    def test_no_missing_generation_acceptance(self):
        self.assertFalse(self.gate().accepts(None, 1))

    def test_new_model_must_be_ready(self):
        g = ListeningGate(); g.change('awake', True, 1)
        self.assertIsNone(g.session(3))


class PrerollTest(unittest.TestCase):
    def test_preserves_early_command_prefix_once(self):
        p = GreetingPreroll()
        p.response(True, 1)
        self.assertIsNone(p.feed(b'\x01\x02', 1.1, False))
        self.assertIsNone(p.feed(b'\x03\x04', 1.2, False))
        p.response(False, 1.3)
        self.assertEqual(p.feed(b'\x05\x06',1.3,True), b'\x01\x02\x03\x04\x05\x06')
        self.assertEqual(p.feed(b'\x07\x08',1.4,True), b'\x07\x08')

    def test_ordinary_tts_is_not_recorded(self):
        p = GreetingPreroll()
        self.assertIsNone(p.feed(b'\x01\x02',1,False))
        self.assertEqual(p.feed(b'\x03\x04',2,True), b'\x03\x04')

    def test_buffer_is_bounded_and_stale_audio_expires(self):
        p = GreetingPreroll(seconds=4/32000.0)
        p.response(True,1)
        p.feed(b'\x01\x02\x03\x04\x05\x06',1.1,False)
        self.assertEqual(p.size,4)
        p.response(False,2)
        self.assertEqual(p.feed(b'\x07\x08',2.1,True),b'\x05\x06\x07\x08')
        p.response(True,3)
        p.feed(b'\x01\x02',3.1,False)
        p.response(False,3.2)
        self.assertEqual(p.feed(b'\x03\x04',6,True),b'\x03\x04')

    def test_a_new_response_discards_previous_audio(self):
        p = GreetingPreroll()
        p.response(True,1);p.feed(b'\x01\x02',1.1,False)
        p.response(True,1.2);p.response(False,1.3)
        self.assertEqual(p.feed(b'\x03\x04',1.4,True),b'\x03\x04')


if __name__ == '__main__': unittest.main()
