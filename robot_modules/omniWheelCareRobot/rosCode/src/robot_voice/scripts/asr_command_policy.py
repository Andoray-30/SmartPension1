# -*- coding: utf-8 -*-
"""复用正式任务的指令解析；区分模型原文和有限的同音词纠正。"""
from __future__ import unicode_literals
import os
import re
import sys
from collections import deque

NAV_SOURCE = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../carebot_navigation/src'))
if NAV_SOURCE not in sys.path:
    sys.path.insert(0, NAV_SOURCE)
from carebot_navigation.innovation_memory import normalize, parse_command, ROOM_NAMES
from carebot_navigation.voice_commands import parse_voice_goal, is_comprehensive_start


def ros_text(value):
    """Kinetic 控制台会 str(unicode)，中文必须在 ROS 边界显式编码。"""
    if sys.version_info[0] < 3 and isinstance(value, unicode):
        return value.encode('utf-8')
    return value


def one_edit(left, right):
    """有限词表内允许一次增删改；不对开/关或房间坐标做任意近似。"""
    if abs(len(left)-len(right)) > 1: return False
    if len(left) == len(right): return sum(a != b for a, b in zip(left, right)) <= 1
    short, long = (left, right) if len(left) < len(right) else (right, left)
    return any(short == long[:i]+long[i+1:] for i in range(len(long)))


def fuzzy_task(text):
    prefixes = ('启动', '开启', '执行', '开始', '关闭', '退出', '结束', '停止', '')
    targets = ('综合任务', '创新功能', '创新任务', '创新模式')
    for prefix in prefixes:
        if not text.startswith(prefix): continue
        core = text[len(prefix):]
        core = {'综合人物':'综合任务', '总和任务':'综合任务', '总合任务':'综合任务',
                '总和人物':'综合任务', '综和人物':'综合任务'}.get(core, core)
        if not 3 <= len(core) <= 5: continue
        if not (core.startswith(('综', '总', '创')) or (prefix and core.endswith(('功能', '任务')))): continue
        nearest = [target for target in targets if one_edit(core, target)]
        if len(nearest) == 1: return prefix+nearest[0]
    return text


def command_text(raw):
    text = normalize(raw)
    if not text or re.search('(不要|不用|不想|不能|别启动|别开|别关|取消启动)', text.replace('能不能', '能否')):
        return None
    # 预录里可能带有“我在”和唤醒词尾音；它们本身绝不是任务指令。
    text = re.sub('^(?:我在|我再|我带|我来了|在呢|好的|收到)+', '', text)
    text = re.sub('^小[姨逸义于爷]同学', '', text)
    text = re.sub('^(?:在|再)(?=启动|开启|综合|创新|开灯|关灯|前往|钥匙|要是|眼镜|手机|遥控器|水杯|钱包|药盒|雨伞|书本|帽子|帮我|找|记住|暂停|继续)', '', text)
    text = re.sub('^(?:请你|麻烦你|麻烦|请)', '', text)
    text = re.sub('^帮我', '', text)
    text = re.sub('^记一下', '记住', text)
    text = re.sub('^找一下', '找', text)
    text = re.sub('(?:一下|吧|呀|啊|了)$', '', text)
    text = re.sub('^(?:我把|把|我的)(?=钥匙|要是|眼镜|眼睛|手机|遥控器|水杯|杯子|钱包|药盒|雨伞|书本|帽子)', '', text)
    text = re.sub('(客厅|卧室|书房|厨房)(?:里面的|里的|里了|里面|里|了|的)+$', r'\1', text)
    text = fuzzy_task(text)
    text = {'开一下灯':'开灯', '把灯开一下':'开灯', '把灯开':'开灯',
            '关一下灯':'关灯', '把灯关一下':'关灯', '把灯关':'关灯',
            '暂停寻检':'暂停巡检', '继续寻检':'继续巡检', '恢复寻检':'恢复巡检'}.get(text, text)
    # 记物/寻物句式中才应用物品、房间的同音词表。
    for alias, item in (('钥石','钥匙'), ('摇控器','遥控器'), ('药合','药盒')):
        text = re.sub('^(记住|记一下|找一下|寻找|找)?'+alias+'(?=放|在|哪|$)',
                      lambda m: (m.group(1) or '')+item, text)
    text = re.sub('(卧市|书坊|出房)$', lambda m: {'卧市':'卧室','书坊':'书房','出房':'厨房'}[m.group(1)], text)
    text = re.sub('^(钥匙|要是|眼镜|手机|遥控器|水杯|钱包|药盒|雨伞|书本|帽子)放(?=客厅|书房|厨房|卧室)', r'\1放在', text)
    # 只在完整的记物/寻物句式里纠正“要是”，不能将一般谈话改造成钥匙指令。
    if re.match('^(?:帮我记住|记住|帮我记一下)?要是(?:放在|放到了|放到|在)(?:卧室|客厅|厨房|书房)$', text):
        text = text.replace('要是', '钥匙', 1)
    elif re.match('^(?:帮我找一下|帮我寻找|帮我找|找|寻找)要是$', text):
        text = text.replace('要是', '钥匙', 1)
    command = parse_command(text)
    if command:
        if command.kind == 'start': return '创新功能'
        if command.kind == 'stop':
            return '关闭创新功能' if '创新' in text else ('小车休眠' if '休眠' in text else '小车停止')
        if command.kind == 'remember': return command.item + '放在' + ROOM_NAMES[command.point]
        if command.kind == 'find': return '帮我找' + command.item
        if command.kind == 'light': return '开灯' if command.value else '关灯'
        if command.kind == 'pause': return '暂停巡检'
        if command.kind == 'resume': return '继续巡检'
        if command.kind == 'navigate': return '返回起点'
    if re.search('(关闭|退出|结束|停止)(?:这个)?综合任务', text): return '小车停止'
    if is_comprehensive_start(text): return '综合任务'
    # 中文小模型读英文字母时的常见写法，仅在明确的点名句式中处理。
    match = re.match('^(前往|去)(诶|哎|A|B|C|D|Q|比|西|迪|丘)点$', text)
    if match:
        letter = {'诶':'A', '哎':'A', '比':'B', '西':'C', '迪':'D', '丘':'Q'}.get(match.group(2), match.group(2))
        return '前往' + letter + '点'
    point = parse_voice_goal(text)
    if point: return '返回起点' if point == 'HOME' else '前往' + point + '点'
    if text in ('前进', '后退', '左转', '右转', '停止', '休眠', '过来'):
        return '小车' + text
    if re.match('^去[IJK]点$', text): return '小车' + text
    return None


class GreetingPreroll(object):
    """只保留“我在”末尾的有界音频；普通任务播报不进入回放缓冲。"""
    def __init__(self, seconds=1.2):
        self.limit = max(0, int(seconds*32000))
        self.limit -= self.limit % 2
        self.frames = deque()
        self.size = 0
        self.collecting = self.pending = False
        self.ended_at = 0.0

    def clear(self):
        self.frames.clear(); self.size = 0
        self.collecting = self.pending = False

    def response(self, active, now):
        if active:
            self.clear(); self.collecting = True
        elif self.collecting:
            self.collecting = False; self.pending = True; self.ended_at = now

    def feed(self, data, now, allowed):
        if self.pending and now-self.ended_at > 2: self.clear()
        if self.collecting or self.pending:
            self.frames.append(data); self.size += len(data)
            while self.frames and self.size > self.limit:
                excess = self.size-self.limit
                if len(self.frames[0]) <= excess: self.size -= len(self.frames.popleft())
                else:
                    self.frames[0] = self.frames[0][excess:]; self.size -= excess
            if not self.collecting and allowed:
                payload = b''.join(self.frames)
                self.clear()
                return payload
            return None
        return data if allowed else None


class ListeningGate(object):
    """调用方持锁；以代次丢弃播报前、旧唤醒以及积压音频的结果。"""
    def __init__(self, window=20.0, wake_delay=1.0, speech_gap=.25):
        self.window, self.wake_delay, self.speech_gap = window, wake_delay, speech_gap
        self.epoch = 0
        self.ready = self.awake = self.innovation = self.listening = self.speaking = False
        self.ready_at = self.expires = 0.0
        self.was_allowed = False

    def change(self, event, value, now):
        value = bool(value)
        old = getattr(self, event)
        setattr(self, event, value)
        if event == 'awake' and value:
            self.epoch += 1
            self.ready_at = now + self.wake_delay
            self.expires = now + self.window
        elif event == 'speaking' and old != value:
            self.epoch += 1
            self.ready_at = now + self.speech_gap
            if not value and self.awake: self.expires = now + self.window
        elif old != value:
            self.epoch += 1
            if event == 'innovation' and not value: self.awake = False
            if event == 'listening' and value: self.ready_at = max(self.ready_at, now + self.speech_gap)

    def allowed(self, now):
        if not self.ready or self.speaking or now < self.ready_at:
            return False
        # 创新模式由 innovation_memory_task 持续发布 listening=true。
        # 只要该标志存在就保持连续拾音，不依赖每次硬件唤醒或 20 秒窗口。
        if self.listening:
            return True
        return self.awake and now < self.expires

    def session(self, now):
        allowed = self.allowed(now)
        if allowed != self.was_allowed:
            self.epoch += 1
            self.was_allowed = allowed
        return self.epoch if allowed else None

    def accepts(self, epoch, now):
        return epoch is not None and self.session(now) == epoch

