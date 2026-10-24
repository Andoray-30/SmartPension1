#!/usr/bin/python2.7
# -*- coding: utf-8 -*-
"""只调用本车 SDK 编译离线语法，不打开麦克风、不发布 ROS 消息。"""
from __future__ import print_function
import ctypes
import argparse
import hashlib
import io
import json
import os
import shutil
import tempfile
import threading
import yaml


def main():
    package = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), 'xf_mic_asr_offline')
    parser = argparse.ArgumentParser()
    parser.add_argument('--package', default=package)
    parser.add_argument('--grammar', default=None)
    args = parser.parse_args()
    package = os.path.abspath(args.package)
    # 正式宿主是 C++ 可执行文件；Python 检查器需显式提供同一 C++ 运行库符号。
    cpp_runtime = ctypes.CDLL('libstdc++.so.6', mode=ctypes.RTLD_GLOBAL)
    lib = ctypes.CDLL(os.path.join(package, 'lib', 'x64', 'libmsc.so'))
    callback_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p)
    lib.MSPLogin.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
    lib.MSPLogin.restype = ctypes.c_int
    lib.MSPLogout.argtypes, lib.MSPLogout.restype = [], ctypes.c_int
    lib.QISRBuildGrammar.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint,
                                    ctypes.c_char_p, callback_type, ctypes.c_void_p]
    lib.QISRBuildGrammar.restype = ctypes.c_int
    with io.open(os.path.join(package, 'config', 'appid_params.yaml'), encoding='utf-8') as stream:
        appid = str(yaml.safe_load(stream)['appid'])
    grammar_path = args.grammar or os.path.join(package, 'config', 'call.bnf')
    with io.open(grammar_path, encoding='utf-8-sig') as stream:
        grammar = stream.read().encode('utf-8')
    temp = tempfile.mkdtemp(prefix='smartpension-grammar-test-')
    previous = os.getcwd()
    logged_in = False
    done, result = threading.Event(), {}

    @callback_type
    def completed(code, info, unused):
        result.update(error_code=code, grammar_id=info.decode('utf-8') if info else '')
        done.set()
        return 0

    try:
        os.chdir(temp)
        login = ('appid=%s,work_dir=%s' % (appid, temp)).encode('utf-8')
        code = lib.MSPLogin(None, None, login)
        assert code == 0, 'MSPLogin failed: %s' % code
        logged_in = True
        output = os.path.join(temp, 'grammar')
        os.mkdir(output)
        resource = os.path.join(package, 'config', 'msc', 'res', 'asr', 'common.jet')
        params = ('engine_type=local,asr_res_path=fo|%s,sample_rate=16000,grm_build_path=%s'
                  % (resource, output)).encode('utf-8')
        code = lib.QISRBuildGrammar(b'bnf', grammar, len(grammar), params, completed, None)
        assert code == 0, 'QISRBuildGrammar failed: %s' % code
        assert done.wait(20), 'Offline grammar build callback timed out'
        assert result['error_code'] == 0, result
        assert result['grammar_id'], 'Offline grammar ID is empty'
        result.update(result='PASS', microphone_opened=False,
                      grammar_sha256=hashlib.sha256(open(grammar_path, 'rb').read()).hexdigest())
        print(json.dumps(result, sort_keys=True))
    finally:
        if logged_in:
            lib.MSPLogout()
        os.chdir(previous)
        shutil.rmtree(temp)


if __name__ == '__main__':
    main()
