#!/usr/bin/env python2.7
# -*- coding: utf-8 -*-
"""真实模型 + ROS 适配层，内存替身替代 ROS；不连接任何 master/设备/任务。"""
from __future__ import unicode_literals
import json
from contextlib import closing
import os
import sys
import threading
import time
import types
import wave
import runpy
import logging
import io
import hashlib
import subprocess

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../scripts')))
# 使用真实 Kinetic 日志处理和 String 序列化；仅替换网络连接，不能再漏测中文输出。
sys.path.insert(0, '/opt/ros/kinetic/lib/python2.7/dist-packages')
from std_msgs.msg import String as WireString
from rosgraph.roslogging import RosStreamHandler
published = {}
shutdown = []
bridge = [None]
deferred_acks = []
handler = RosStreamHandler(colorize=False)


def log_info(msg, *args):
    handler.emit(logging.LogRecord(str('asr-test'), logging.INFO, __file__, 1, msg, args, None))


class Message(object):
    def __init__(self, data=None): self.data = data


class Publisher(object):
    def __init__(self, name, *args, **kwargs):
        self.name = name
        published[name] = []
    def get_num_connections(self): return 1
    def publish(self, msg):
        data = getattr(msg, 'data', msg)
        encoded = io.BytesIO()
        WireString(data=data).serialize(encoded)
        if isinstance(data, bytes): data = data.decode('utf-8')
        published[self.name].append(data)
        if self.name == '/voice_command/ack':
            # 模拟应答播放结束。不能在 publish 里同步回调，避免掩盖派发顺序问题。
            deferred_acks.append(data.split('\t', 1)[0])


fake = types.ModuleType(str('rospy'))
fake.Publisher = Publisher
fake.Subscriber = lambda *args, **kwargs: None
fake.Timer = lambda *args, **kwargs: None
fake.Duration = lambda n: n
fake.get_param = lambda name, default=None: {'/wake_response_delay':0, '/speech_resume_delay':0}.get(name, default)
fake.on_shutdown = lambda f: None
fake.signal_shutdown = lambda text: shutdown.append(text)
fake.loginfo = log_info
fake.logwarn_throttle = lambda period, msg: log_info(msg)
fake.logerr = lambda *args: shutdown.append(repr(args))
sys.modules['rospy'] = fake
for module, names in [('std_msgs.msg', ['String','Bool','Int8']), ('xf_mic_asr_offline.msg',['Pcm_Msg'])]:
    parent = types.ModuleType(str(module.split('.')[0]))
    child = types.ModuleType(str(module))
    for name in names: setattr(child, str(name), Message)
    parent.msg = child
    sys.modules[module.split('.')[0]] = parent
    sys.modules[module] = child

from streaming_asr_node import StreamingASR


def wait_for(condition, seconds=10):
    until = time.time()+seconds
    while time.time() < until:
        if condition(): return
        if shutdown: raise AssertionError(shutdown)
        time.sleep(.02)
    raise AssertionError('Timed out waiting for model result')


def feed(node, raw):
    for offset in range(0, len(raw), 3200):
        msg = Message(); msg.pcm_buf = bytearray(raw[offset:offset+3200]); msg.length = len(msg.pcm_buf)
        node.on_audio(msg)
        time.sleep(.02)


if __name__ == '__main__':
    node = StreamingASR()
    bridge[0] = node
    try:
        wait_for(lambda: node.gate.ready)
        expected = ['综合任务','创新功能','开灯','关灯','钥匙放在卧室','帮我找钥匙','眼镜放在书房','继续巡检']
        root = os.path.expanduser('~/.local/share/smartpension-asr-small/synthetic')
        for index, wanted in enumerate(expected):
            with closing(wave.open(root+'/'+str(index)+'.wav','rb')) as stream:
                raw = stream.readframes(stream.getnframes())
            before = len(published['/voice_words'])
            before_ack = len(published['/voice_command/ack'])
            node.on_event(Message(True),'awake')
            # 同一段有效语音在 TTS 播报状态下不能进入模型。
            node.on_event(Message(True),'speaking')
            feed(node, raw)
            assert len(published['/voice_words']) == before
            node.on_event(Message(False),'speaking')
            feed(node, raw + b'\0\0'*16000)
            wait_for(lambda: len(deferred_acks) > 0)
            assert len(published['/voice_words']) == before, 'Command ran before spoken acknowledgement'
            ident = deferred_acks.pop(0)
            node.on_event(Message(True),'speaking')
            node.on_event(Message(False),'speaking')
            node.on_ack_done(Message(ident))
            assert len(published['/voice_command/ack']) == before_ack+1
            assert published['/voice_command/ack'][-1].split('\t',1)[1] == '收到。'
            node.on_ack_done(Message(ident))  # 重复完成通知不得重复派发。
            wait_for(lambda: len(published['/voice_words']) > before)
            assert published['/voice_words'][before:] == [wanted], repr(published['/voice_words'][before:])
            print(json.dumps({'raw':json.loads(published['/voice_recognition/raw'][-1])['text'],
                              'command':wanted, 'passed':True},ensure_ascii=False).encode('utf-8'))
        # 把真实“我在”的尾音和指令前 0.3 秒放进关闭的窗口，再测试补录恢复。
        helper=os.path.abspath(os.path.join(os.path.dirname(__file__),'../scripts_female_tts.py'))
        subprocess.check_call(['/home/ub/anaconda3/bin/python',helper,'--prepare-response'])
        key=hashlib.sha256(('zh-CN-XiaoxiaoNeural|+8%|+0%|我在').encode('utf-8')).hexdigest()
        cached=os.path.expanduser('~/.cache/carebot-speech/'+key+'.mp3')
        greeting=subprocess.check_output(['sox',cached,'-t','raw','-r','16000','-c','1','-b','16','-e','signed-integer','-L','-'])
        for index in (0,2,4):
            with closing(wave.open(root+'/'+str(index)+'.wav','rb')) as stream:
                raw=stream.readframes(stream.getnframes())
            before=len(published['/voice_words'])
            node.on_event(Message(True),'awake')
            node.on_response(Message(True))
            node.on_event(Message(True),'speaking')
            feed(node,greeting+raw[:9600])
            assert len(published['/voice_words'])==before
            node.on_event(Message(False),'speaking')
            node.on_response(Message(False))
            feed(node,raw[9600:]+b'\0\0'*16000)
            wait_for(lambda: len(deferred_acks)>0)
            node.on_ack_done(Message(deferred_acks.pop(0)))
            assert published['/voice_words'][before:]==[expected[index]], repr(published['/voice_recognition/raw'][-1])
            print(('PASS wake-tail + early-prefix preroll: '+expected[index]).encode('utf-8'))
        assert node.dropped == 0, node.dropped
        before = len(published['/voice_words'])
        with node.lock: node.accept_command('小车停止', time.time())
        assert published['/voice_words'][before:] == ['小车停止'], 'Stop must not wait for acknowledgement'
        deferred_acks[:] = []
        with node.lock: node.accept_command('综合任务', time.time())
        ident = deferred_acks.pop(0)
        node.on_ack_done(Message('stale-id'))
        assert len(published['/voice_words']) == before+1
        node.on_event(Message(True),'awake')
        node.on_ack_done(Message(ident))
        assert len(published['/voice_words']) == before+1, 'Wake must cancel an older pending command'
        with node.lock:
            node.accept_command('开灯', time.time()-5)
        node.health(None)
        assert published['/voice_words'][-1] == '开灯', 'Missing TTS must not hold a command forever'
        node.last_audio = time.time()-4
        node.health(None)  # 实际 Kinetic 节流日志只有两个参数。
        print('PASS: 8 real-model cases; actual ROS Chinese logging/serialization; one spoken acknowledgement before one dispatch; no master or hardware opened')
    finally: node.close()
    assert node.worker.poll() is not None
    assert all(not thread.is_alive() for thread in node.threads), 'ASR thread survived shutdown'
    entry = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../devel/lib/robot_voice/streaming_asr_node.py'))
    assert os.path.isfile(entry) and os.access(entry, os.X_OK), 'Missing executable devel entry'
    fake.init_node = lambda *args: None
    fake.spin = lambda: wait_for(lambda: published['/voice_recognition/backend'][-1] == 'sherpa_onnx')
    runpy.run_path(entry, run_name=str('__main__'))
    assert not shutdown, shutdown
    print('PASS generated devel entry starts model and closes it using in-memory ROS substitutes')
