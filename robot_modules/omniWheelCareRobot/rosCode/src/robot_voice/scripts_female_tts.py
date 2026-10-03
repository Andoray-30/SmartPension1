#!/home/ub/anaconda3/bin/python
# -*- coding: utf-8 -*-
import asyncio
import os
import shlex
import sys
import tempfile

import edge_tts

VOICE = "zh-CN-XiaoxiaoNeural"

async def synthesize(text, output):
    communicate = edge_tts.Communicate(text, VOICE, rate="+0%", volume="+0%")
    await communicate.save(output)

def main():
    text = " ".join(sys.argv[1:]).strip()
    if not text:
        return 0
    fd, output = tempfile.mkstemp(prefix="carebot_xiaoxiao_", suffix=".mp3")
    os.close(fd)
    try:
        asyncio.run(synthesize(text, output))
        return os.system("play -q " + shlex.quote(output))
    finally:
        try:
            os.unlink(output)
        except OSError:
            pass

if __name__ == "__main__":
    sys.exit(main())