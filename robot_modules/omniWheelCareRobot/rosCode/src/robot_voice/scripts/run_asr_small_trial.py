#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""限时启动独立采音和小模型，退出时释放麦克风；只观察，不执行命令。"""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--duration',type=int,default=90)
    args=parser.parse_args()
    if not 10<=args.duration<=300: parser.error('duration must be 10..300 seconds')
    package=Path(__file__).resolve().parents[1]
    base=Path.home()/'.local/share/smartpension-asr-small'
    base.mkdir(parents=True,exist_ok=True)
    pcm=base/'field-trial.pcm'
    capture_log=(base/'field-capture.log').open('w')
    capture=subprocess.Popen([sys.executable,'-u',str(package/'scripts/mic_capture_trial.py'),str(pcm),str(args.duration+10)],stdout=capture_log,stderr=capture_log)
    recognizer=None
    try:
        deadline=time.monotonic()+8
        while 'CAPTURE_READY' not in (base/'field-capture.log').read_text():
            if capture.poll() is not None or time.monotonic()>deadline:raise RuntimeError('Microphone unavailable; stop the previous voice task first')
            time.sleep(.05)
        recognizer=subprocess.Popen([sys.executable,'-u',str(package/'scripts/asr_small_trial.py'),'--hotwords',str(package/'config/asr_small_hotwords.txt'),'--tail',str(pcm),'--duration',str(args.duration)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
        with (base/'field-results.jsonl').open('w') as output:
            for line in recognizer.stdout:print(line.rstrip(),flush=True);output.write(line);output.flush()
        if recognizer.wait()!=0:raise RuntimeError('Recognizer failed')
    finally:
        if recognizer and recognizer.poll() is None:recognizer.terminate();recognizer.wait()
        if capture.poll() is None:capture.send_signal(signal.SIGINT)
        try:capture.wait(timeout=4)
        except subprocess.TimeoutExpired:capture.terminate();capture.wait()
        capture_log.close()
        print('TRIAL_STOPPED microphone released; no task commands published',flush=True)


if __name__=='__main__':main()
