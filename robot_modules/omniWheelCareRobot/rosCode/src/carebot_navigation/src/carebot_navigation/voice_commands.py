# -*- coding: utf-8 -*-
"""语音点名解析；坐标只从正式路线配置读取，不在这里硬编码。"""
import unicodedata

try:
    text_type = unicode
except NameError:
    text_type = str

POINT_ALIASES = ('A', 'B', 'C', 'D', 'Q', 'HOME')
LEGACY_ALIASES = ('I', 'J', 'K')
COMPREHENSIVE_START = u'综合任务'
# 唤醒词现在只负责播放“我在”并打开一次识别窗口，不再直接发车。
WAKE_START_EVENTS = (u'小车唤醒', u'小易同学')
INNOVATION_STARTS = (u'创新功能', u'创新任务', u'创新模式')
ROOM_ALIASES = {
    u'客厅': 'A', u'书房': 'B', u'厨房': 'C', u'卧室': 'D',
    u'二维码点': 'Q', u'二维码': 'Q', u'起点': 'HOME', u'初始点': 'HOME',
}


def normalize_voice_text(text):
    try:
        if isinstance(text, bytes):
            text = text.decode('utf-8')
    except UnicodeDecodeError:
        return u''
    if not isinstance(text, text_type):
        return u''
    text = unicodedata.normalize('NFKC', text)
    return u''.join(text.split()).strip(u'。.!！?？,，').upper()


def parse_voice_goal(text):
    text = normalize_voice_text(text)
    if text.startswith(u'小车'):
        text = text[2:]
    if text in (u'返回起点', u'返回初始点', u'回到起点', u'回到初始点'):
        return 'HOME'
    for prefix in (u'前往', u'去'):
        if not text.startswith(prefix):
            continue
        target = text[len(prefix):]
        if target in ROOM_ALIASES:
            return ROOM_ALIASES[target]
        if target.endswith(u'点'):
            target = target[:-1]
        if target in POINT_ALIASES:
            return str(target)
    # I/J/K 由原命令节点转换成 /move_instruction，避免同一指令重复发送。
    return None


def is_comprehensive_start(text):
    text = normalize_voice_text(text)
    # 两步唤醒：先说唤醒词，听到“我在”之后再读入一条离线识别结果；
    # 只有这条结果里出现“综合任务”（如“启动综合任务”）才会启动路线。
    # 唤醒事件本身（/voice_words 上的“小车唤醒”）不再触发导航。
    return COMPREHENSIVE_START in text


def is_innovation_start(text):
    text = normalize_voice_text(text)
    return any(alias in text for alias in INNOVATION_STARTS)


def validate_voice_aliases(aliases, locations):
    if not isinstance(aliases, dict):
        raise ValueError('voice_goals must map point aliases to configured waypoint names')
    for alias, name in aliases.items():
        if alias not in POINT_ALIASES + LEGACY_ALIASES:
            raise ValueError('unsupported voice goal alias %s' % alias)
        if not isinstance(name, (str, text_type)) or name not in locations:
            raise ValueError('voice goal %s references an unknown waypoint' % alias)
    return dict(aliases)
