#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轻量中文模型的只读试验：只打印结果，绝不发布任务或运动指令。"""
import argparse
import glob
import json
import os
import resource
import sys
import time
import wave

DEFAULT_ROOT = os.path.expanduser('~/.local/share/smartpension-asr-small')


def recognizer(args):
    sys.path.insert(0, args.libs)
    import sherpa_onnx
    def model_file(prefix):
        matches = glob.glob(os.path.join(args.model, prefix + '*.int8.onnx'))
        if len(matches) != 1: raise ValueError('Missing or ambiguous model: ' + prefix)
        return matches[0]
    bpe_vocab = os.path.join(args.model, 'bpe.vocab')
    modeling_unit = 'bpe' if os.path.isfile(bpe_vocab) else 'cjkchar'
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=os.path.join(args.model, 'tokens.txt'), encoder=model_file('encoder'),
        decoder=model_file('decoder'), joiner=model_file('joiner'), num_threads=1,
        sample_rate=16000, enable_endpoint_detection=True,
        rule1_min_trailing_silence=2.4, rule2_min_trailing_silence=getattr(args, 'endpoint_silence', .7),
        rule3_min_utterance_length=15, decoding_method='modified_beam_search',
        max_active_paths=4, hotwords_file=args.hotwords, hotwords_score=1.0,
        modeling_unit=modeling_unit, bpe_vocab=(bpe_vocab if modeling_unit == 'bpe' else ''),
        provider='cpu')


def emit(data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=DEFAULT_ROOT+'/model')
    parser.add_argument('--libs', default=DEFAULT_ROOT+'/libs')
    parser.add_argument('--hotwords', default='')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--wav', nargs='+')
    source.add_argument('--pcm')
    source.add_argument('--tail')
    parser.add_argument('--duration', type=float, default=60)
    args = parser.parse_args()
    import numpy as np
    loaded = time.monotonic()
    engine = recognizer(args)
    emit({'event':'ready','load_seconds':round(time.monotonic()-loaded,3),
          'threads':1,'mode':'observe_only','rss_mb':round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)})
    stream = engine.create_stream()
    decoder_seconds = 0.0
    samples_count = 0
    audio_seconds = 0.0
    segments = []
    began = time.monotonic()

    def decode(raw, rate=16000):
        nonlocal decoder_seconds, samples_count, audio_seconds, stream
        if not raw: return
        if len(raw) % 2: raise ValueError('Incomplete PCM sample')
        samples = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
        started = time.monotonic()
        stream.accept_waveform(rate, samples)
        while engine.is_ready(stream): engine.decode_stream(stream)
        decoder_seconds += time.monotonic()-started
        samples_count += len(samples)
        audio_seconds += len(samples)/rate
        if engine.is_endpoint(stream):
            text = engine.get_result(stream)
            if text:
                segments.append(text)
                emit({'event':'result','text':text,'audio_seconds':round(samples_count/rate,2),
                      'elapsed':round(time.monotonic()-began,3)})
            engine.reset(stream)

    if args.wav:
        for filename in args.wav:
            stream = engine.create_stream()
            first_segment = len(segments)
            with wave.open(filename,'rb') as audio:
                if audio.getnchannels()!=1 or audio.getsampwidth()!=2:
                    raise ValueError('Expected mono signed 16-bit wave')
                rate = audio.getframerate()
                while True:
                    raw = audio.readframes(3200)
                    if not raw: break
                    decode(raw,rate)
            decode(b'\0\0'*int(rate*1.0),rate)
            stream.input_finished()
            while engine.is_ready(stream): engine.decode_stream(stream)
            text = engine.get_result(stream)
            if text: segments.append(text)
            emit({'event':'file','file':os.path.basename(filename),'text':''.join(segments[first_segment:])})
    elif args.pcm:
        with open(args.pcm,'rb') as audio:
            while True:
                raw = audio.read(6400)
                if not raw: break
                decode(raw)
        decode(b'\0\0'*16000)
    else:
        audio = None
        deadline = time.monotonic()+args.duration
        try:
            while time.monotonic()<deadline:
                if not os.path.isfile(args.tail): time.sleep(.05);continue
                if audio is None:
                    audio=open(args.tail,'rb');audio.seek(0,2)
                stat=os.stat(args.tail)
                if stat.st_ino!=os.fstat(audio.fileno()).st_ino or stat.st_size<audio.tell():
                    audio.close();audio=open(args.tail,'rb');stream=engine.create_stream()
                raw=audio.read(6400)
                if raw: decode(raw[:len(raw)-(len(raw)%2)])
                else: time.sleep(.02)
        finally:
            if audio: audio.close()
        decode(b'\0\0'*16000)
    duration=audio_seconds
    emit({'event':'summary','segments':segments,'audio_seconds':round(duration,2),
          'decode_seconds':round(decoder_seconds,3),'rtf':round(decoder_seconds/duration,3) if duration else None,
          'rss_mb':round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)})


if __name__=='__main__': main()
