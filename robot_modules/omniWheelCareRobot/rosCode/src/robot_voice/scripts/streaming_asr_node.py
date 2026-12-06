#!/usr/bin/env python2.7
# -*- coding: utf-8 -*-
"""ROS Kinetic 适配：原驱动采音，Python 3 子进程解码，沿用 /voice_words。"""
from __future__ import unicode_literals
import json
import os
import struct
import subprocess
import sys
import threading
import time
import traceback
try:
    import Queue as queue
except ImportError:
    import queue
import rospy
from std_msgs.msg import String, Bool, Int8
from xf_mic_asr_offline.msg import Pcm_Msg
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asr_command_policy import ListeningGate, GreetingPreroll, command_text, ros_text


class StreamingASR(object):
    def __init__(self):
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.audio = queue.Queue(maxsize=24)
        self.gate = ListeningGate(float(rospy.get_param('/seconds_per_order', 20)),
                                  float(rospy.get_param('~wake_response_delay', rospy.get_param('/wake_response_delay', 1))),
                                  float(rospy.get_param('~speech_resume_delay', rospy.get_param('/speech_resume_delay', .25))))
        self.preroll = GreetingPreroll(float(rospy.get_param('~response_preroll_seconds', 1.2)))
        self.words = rospy.Publisher('/voice_words', String, queue_size=10)
        self.ack = rospy.Publisher('/voice_command/ack', String, queue_size=10)
        self.raw = rospy.Publisher('/voice_recognition/raw', String, queue_size=10)
        self.state = rospy.Publisher('/voice_recognition/state', String, queue_size=1, latch=True)
        self.backend = rospy.Publisher('/voice_recognition/backend', String, queue_size=1, latch=True)
        self.backend.publish('sherpa_onnx_loading')
        router_value = rospy.get_param('~llm_router', False)
        if isinstance(router_value, bool):
            self.llm_router = router_value
        else:
            self.llm_router = str(router_value).lower() in ('1', 'true', 'yes', 'on')
        rospy.loginfo('[asr] llm_router=%s', self.llm_router)
        self.last_audio = self.last_report = time.time()
        self.frames = self.dropped = 0
        self.closed = False
        self.command_id = 0
        self.pending = None
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'asr_stream_worker.py')
        root = os.path.expanduser('~/.local/share/smartpension-asr-small')
        hotwords = os.path.abspath(os.path.join(os.path.dirname(script), '../config/asr_small_hotwords.txt'))
        args = [rospy.get_param('~model_python', '/home/ub/anaconda3/bin/python'), script,
                '--model', rospy.get_param('~model_path', root+'/model'),
                '--libs', root+'/libs', '--hotwords', rospy.get_param('~hotwords_file', hotwords),
                '--endpoint-silence', str(rospy.get_param('~endpoint_silence', 0.8))]
        env = os.environ.copy()
        env['PYTHONNOUSERSITE'] = '1'
        # ROS 的 Python 2 路径不能注入模型的 Python 3 解释器。
        env.pop('PYTHONPATH', None)
        self.worker = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=None, bufsize=0, env=env, close_fds=True)
        rospy.on_shutdown(self.close)
        self.subs = [rospy.Subscriber('/mic/pcm/deno', Pcm_Msg, self.on_audio, queue_size=20,
                                      buff_size=262144, tcp_nodelay=True)]
        for topic, event, cls in [('/awake_flag','awake',Int8), ('/voice_speaking','speaking',Bool),
                                  ('/innovation/active','innovation',Bool), ('/innovation/listening','listening',Bool)]:
            self.subs.append(rospy.Subscriber(topic, cls, self.on_event, callback_args=event, queue_size=20))
        self.subs.append(rospy.Subscriber('/voice_command/ack_done', String, self.on_ack_done, queue_size=10))
        self.subs.append(rospy.Subscriber('/voice_response/active', Bool, self.on_response, queue_size=10))
        self.threads = []
        for target in (self.write_audio, self.read_results):
            thread = threading.Thread(target=target); thread.daemon = True; thread.start()
            self.threads.append(thread)
        self.timer = rospy.Timer(rospy.Duration(.1), self.health)

    def on_event(self, msg, event):
        with self.lock:
            if event == 'awake' and msg.data:
                self.pending = None
                self.preroll.clear()
                rospy.loginfo('[asr] hardware wake received; opening a fresh command window')
            if event == 'speaking' and msg.data and self.preroll.pending:
                self.preroll.clear()
            self.gate.change(event, msg.data, time.time())

    def on_response(self, msg):
        with self.lock: self.preroll.response(bool(msg.data), time.time())

    def dispatch(self, command):
        self.gate.expires = time.time() + self.gate.window
        if command == '小车休眠': self.gate.change('awake', False, time.time())
        self.words.publish(ros_text(command))
        rospy.loginfo(ros_text('[asr] dispatched: %s' % command))

    def accept_command(self, command, now):
        """持锁调用；应答结束后派发，避免任务把应答误认成自己的长播报。"""
        self.command_id += 1
        ident = '%d-%d' % (os.getpid(), self.command_id)
        immediate = command in ('小车停止', '小车休眠', '暂停巡检', '关闭创新功能')
        if immediate or not self.ack.get_num_connections():
            self.dispatch(command)
        else:
            self.pending = dict(ident=ident, command=command, deadline=now+4.0)
        self.ack.publish(ros_text(ident + '\t收到。'))

    def on_ack_done(self, msg):
        with self.lock:
            if self.pending and msg.data == self.pending['ident']:
                command = self.pending['command']
                self.pending = None
                self.dispatch(command)

    def on_audio(self, msg):
        now = time.time()
        with self.lock:
            self.last_audio = now
            self.frames += 1
            epoch = self.gate.session(now)
            data = bytes(bytearray(msg.pcm_buf[:msg.length]))
            if not data or len(data) % 2: return
            original_size = len(data)
            data = self.preroll.feed(data, now, epoch is not None)
            if data is None or epoch is None: return
            if len(data) > original_size:
                rospy.loginfo('[asr] released %.3fs wake-response preroll', (len(data)-original_size)/32000.0)
            try: self.audio.put_nowait((epoch, data, now))
            except queue.Full:
                self.gate.epoch += 1
                self.dropped += 1
                while True:
                    try: self.audio.get_nowait()
                    except queue.Empty: break
                rospy.logwarn_throttle(5, '[asr] discarded delayed audio; starting a fresh utterance')

    def write_audio(self):
        try:
            while not self.stop.is_set():
                try: epoch, data, stamp = self.audio.get(timeout=.1)
                except queue.Empty: continue
                with self.lock:
                    if not self.gate.accepts(epoch, time.time()): continue
                    if time.time()-stamp > .6:
                        self.gate.epoch += 1; self.dropped += 1; continue
                payload = struct.pack('!cII', b'A', epoch, len(data)) + data
                # 无缓冲管道 write 可能部分写入，必须写完整帧。
                while payload:
                    count = os.write(self.worker.stdin.fileno(), payload)
                    if not count: raise IOError('ASR worker pipe closed')
                    payload = payload[count:]
        except (IOError, OSError) as error:
            if not self.stop.is_set():
                rospy.logerr('[asr] audio transport failed: %s', error)
                rospy.signal_shutdown('ASR audio transport failed')

    def read_results(self):
        try:
            for line in iter(self.worker.stdout.readline, b''):
                if self.stop.is_set(): break
                result = json.loads(line.decode('utf-8'))
                now = time.time()
                if result.get('event') == 'ready':
                    with self.lock: self.gate.change('ready', True, now)
                    self.backend.publish('sherpa_onnx')
                    rospy.loginfo('[asr] sherpa_onnx READY: live PCM -> Chinese model -> /voice_words; load %.2fs', result['load_seconds'])
                elif result.get('event') == 'result':
                    command = command_text(result.get('text', ''))
                    with self.lock:
                        accepted = bool(command and not self.pending and self.gate.accepts(result.get('epoch'), now))
                        result.update(command=command, accepted=accepted)
                        self.raw.publish(ros_text(json.dumps(result, ensure_ascii=False)))
                        if self.llm_router:
                            # 统一路由模式下由 voice_llm_router 决策；仅安全命令本地直通。
                            if command in ('小车停止', '小车休眠'):
                                self.accept_command(command, now)
                        elif accepted:
                            self.accept_command(command, now)
                    rospy.loginfo(ros_text('[asr] raw=%s command=%s accepted=%s' % (result.get('text'), command, accepted)))
                elif result.get('event') == 'error':
                    rospy.logerr(ros_text('[asr] model error: %s' % result.get('detail')))
            if not self.stop.is_set(): rospy.signal_shutdown('ASR model process exited')
        except Exception as error:
            if not self.stop.is_set():
                detail = traceback.format_exc()
                if isinstance(detail, bytes): detail = detail.decode('utf-8', 'replace')
                rospy.logerr(ros_text('[asr] result transport failed: %s' % detail))
                rospy.signal_shutdown('ASR result transport failed')

    def health(self, _event):
        with self.lock:
            now = time.time()
            epoch = self.gate.session(now)
            if self.pending and now >= self.pending['deadline']:
                command = self.pending['command']
                self.pending = None
                rospy.logwarn_throttle(5, '[asr] acknowledgement unavailable; dispatching accepted command without waiting')
                self.dispatch(command)
            value = 'model_loading' if not self.gate.ready else ('listening' if epoch is not None else 'idle')
            if self.gate.ready and now-self.last_audio > 3:
                value = 'audio_missing'
                rospy.logwarn_throttle(10, '[asr] no live PCM from microphone for %.1fs' % (now-self.last_audio))
            self.state.publish(value)
            if now-self.last_report > 30:
                rospy.loginfo('[asr] audio_frames=%d dropped=%d backend=sherpa_onnx', self.frames, self.dropped)
                self.last_report = now

    def close(self):
        with self.lock:
            if self.closed: return
            self.closed = True
            self.stop.set()
            self.gate.ready = False
        if self.worker.poll() is None: self.worker.terminate()
        deadline = time.time()+2
        while self.worker.poll() is None and time.time() < deadline: time.sleep(.02)
        if self.worker.poll() is None: self.worker.kill()
        self.worker.wait()
        for pipe in (self.worker.stdin, self.worker.stdout):
            try: pipe.close()
            except IOError: pass
        # Python 2 退出时会清空模块全局；先收尾线程，不能留录音线程访问已清空的 Queue。
        for thread in self.threads:
            if thread is not threading.current_thread(): thread.join(1.0)


if __name__ == '__main__':
    rospy.init_node('streaming_asr')
    node = StreamingASR()
    try: rospy.spin()
    finally: node.close()
