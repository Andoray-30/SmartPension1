#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Python 3 模型进程。通过带长度和代次的管道收 PCM；不访问 ROS 或 USB。"""
import argparse
import json
import os
import resource
import struct
import sys
import time
from asr_small_trial import recognizer, DEFAULT_ROOT

HEADER = struct.Struct('!cII')


def exact(stream, size):
    data = bytearray()
    while len(data) < size:
        chunk = stream.read(size-len(data))
        if not chunk:
            if data: raise EOFError('Truncated audio frame')
            return None
        data.extend(chunk)
    return bytes(data)


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=DEFAULT_ROOT+'/model')
    parser.add_argument('--libs', default=DEFAULT_ROOT+'/libs')
    parser.add_argument('--hotwords', required=True)
    parser.add_argument('--endpoint-silence', type=float, default=.5)
    args = parser.parse_args()
    import numpy as np
    began = time.monotonic()
    engine = recognizer(args)
    emit(dict(event='ready', backend='sherpa_onnx', load_seconds=round(time.monotonic()-began,3),
              threads=1, rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)))
    epoch, stream, samples, compute = None, None, 0, 0.0

    def decode(raw, final=False):
        nonlocal stream, samples, compute
        audio = np.frombuffer(raw, dtype='<i2').astype(np.float32)/32768.0
        start = time.monotonic()
        stream.accept_waveform(16000, audio)
        if final: stream.input_finished()
        while engine.is_ready(stream): engine.decode_stream(stream)
        compute += time.monotonic()-start
        samples += len(audio)
        if engine.is_endpoint(stream) or final:
            text = engine.get_result(stream)
            if text:
                emit(dict(event='result', epoch=epoch, text=text, audio_seconds=round(samples/16000,3),
                          decode_seconds=round(compute,3)))
            engine.reset(stream)
            samples, compute = 0, 0.0

    while True:
        header = exact(sys.stdin.buffer, HEADER.size)
        if header is None: break
        kind, incoming, size = HEADER.unpack(header)
        if size > 64000 or size % 2: raise ValueError('Invalid PCM frame size')
        raw = exact(sys.stdin.buffer, size) if size else b''
        if raw is None: raise EOFError('Missing PCM payload')
        if incoming != epoch or kind == b'R':
            epoch, stream, samples, compute = incoming, engine.create_stream(), 0, 0.0
        if kind == b'A': decode(raw)
        elif kind == b'F': decode(b'\0\0'*16000, final=True)
        elif kind != b'R': raise ValueError('Unknown PCM frame type')


if __name__ == '__main__':
    try: main()
    except KeyboardInterrupt: pass
    except Exception as error:
        emit(dict(event='error', detail=str(error)))
        raise

