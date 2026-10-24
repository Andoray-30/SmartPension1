#!/home/ub/anaconda3/bin/python
# -*- coding: utf-8 -*-
import asyncio
import argparse
import hashlib
import os
import signal
import sys
import tempfile
import subprocess

import edge_tts

# Microsoft Mandarin neural female voice.
VOICE = "zh-CN-XiaoxiaoNeural"

async def synthesize(text, output):
    communicate = edge_tts.Communicate(text, VOICE, rate="+8%", volume="+0%")
    await communicate.save(output)

def main():
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(143))
    parser = argparse.ArgumentParser()
    parser.add_argument('--gain', type=float, default=1.0)
    parser.add_argument('--prepare-response', action='store_true')
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('text', nargs='*')
    args = parser.parse_args()
    text = '我在' if args.prepare_response else ' '.join(args.text).strip()
    if not text:
        return 0
    cache = os.path.expanduser('~/.cache/carebot-speech')
    os.makedirs(cache, exist_ok=True)
    key = hashlib.sha256((VOICE + '|+8%|+0%|' + text).encode('utf-8')).hexdigest()
    cached = os.path.join(cache, key + '.mp3')
    gain = max(0.0, min(1.0, args.gain))
    fd, output = tempfile.mkstemp(prefix='.synth-', suffix='.mp3', dir=cache)
    os.close(fd)
    try:
        if not os.path.exists(cached) or os.path.getsize(cached) == 0:
            try:
                asyncio.run(asyncio.wait_for(synthesize(text, output), timeout=10))
                if os.path.getsize(output) == 0:
                    raise ValueError('empty audio output')
                os.replace(output, cached)
            except Exception as error:
                sys.stderr.write('Microsoft Xiaoxiao TTS failed: %s\n' % error)
                if args.prepare_response or args.prepare_only: return 2
                return subprocess.call(['espeak', '-v', 'zh', '-s', '150', '-a', str(int(100 * gain)), text])
        if args.prepare_response or args.prepare_only: return 0
        return subprocess.call(['play', '-q', '-v', str(gain), cached])
    finally:
        try:
            os.unlink(output)
        except OSError:
            pass

if __name__ == "__main__":
    sys.exit(main())
