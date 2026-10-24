#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立试验采音器：复用厂家 USB 库，仅保存 PCM，不启动 ROS 或运动。"""
import ctypes as c
import os
import sys
import time
import threading
import signal
import fcntl


class Business(c.Structure):
    _pack_ = 1
    _fields_ = [('handle',c.c_uint),('version',c.c_ubyte),('opcode',c.c_ubyte),
                ('modId',c.c_ubyte),('msgId',c.c_ubyte),('data',c.POINTER(c.c_ubyte)),('length',c.c_uint)]


def main():
    path,seconds=sys.argv[1],float(sys.argv[2])
    base=os.path.expanduser('~/.local/share/smartpension-asr-small')
    os.makedirs(base,exist_ok=True)
    lock=open(base+'/capture.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stop_request=base+'/stop-trial'
    pid_file=base+'/capture.pid'
    if os.path.exists(stop_request):os.unlink(stop_request)
    library=os.path.expanduser('~/omniWheelCareRobot/rosCode/src/xf_mic_asr_offline/lib/x64/libhid_lib.so')
    sdk=c.CDLL(library)
    sdk.hid_open.restype=c.c_void_p
    sdk.hid_open.argtypes=[];sdk.hid_close.argtypes=[]
    if not sdk.hid_open(): raise RuntimeError('Microphone open failed')
    with open(pid_file,'w') as marker:marker.write(str(os.getpid()))
    ready=threading.Event();stopped=threading.Event();count=[0]
    signal.signal(signal.SIGINT,lambda *args:stopped.set())
    signal.signal(signal.SIGTERM,lambda *args:stopped.set())
    output=open(path,'wb',buffering=0)
    @c.CFUNCTYPE(c.c_int,Business)
    def message(msg):
        if msg.modId==3 and msg.msgId==1:
            if sdk.whether_set_succeed(msg.data,c.c_char_p(b'status'))==0:
                c.c_int.in_dll(sdk,'is_boot').value=1
                ready.set()
        elif msg.modId==2 and msg.msgId==1:
            mic=sdk.get_awake_mic_id(msg.data,c.c_char_p(b'beam'))
            if 0<=mic<6:
                sdk.set_major_mic_id(mic)
                print('WAKE beam=%d'%mic,flush=True)
        elif msg.modId==1 and msg.msgId==2 and msg.data:
            size=min(msg.length,1024);size-=size%2
            output.write(c.string_at(msg.data,size));count[0]+=size
        return 0
    @c.CFUNCTYPE(None)
    def error(): print('Microphone protocol error',file=sys.stderr,flush=True)
    sdk.protocol_proc_init.argtypes=[c.c_void_p,c.c_void_p,type(message),type(error)]
    sdk.protocol_proc_init(c.cast(sdk.send_to_usb_device,c.c_void_p),c.cast(sdk.recv_from_usb_device,c.c_void_p),message,error)
    try:
        sdk.get_system_status()
        if not ready.wait(5):raise RuntimeError('Microphone not ready')
        sdk.set_major_mic_id(0)
        if sdk.start_to_record_denoised_sound()!=0:raise RuntimeError('Record start failed')
        print('CAPTURE_READY seconds=%s'%seconds,flush=True)
        deadline=time.monotonic()+seconds
        while not stopped.is_set() and time.monotonic()<deadline:
            if os.path.exists(stop_request):break
            stopped.wait(.05)
    finally:
        sdk.finish_to_record_denoised_sound();time.sleep(.2);sdk.hid_close();output.close()
        if os.path.exists(pid_file):os.unlink(pid_file)
        if os.path.exists(stop_request):os.unlink(stop_request)
        lock.close()
        print('CAPTURE_DONE bytes=%s'%count[0],flush=True)


if __name__=='__main__':main()
