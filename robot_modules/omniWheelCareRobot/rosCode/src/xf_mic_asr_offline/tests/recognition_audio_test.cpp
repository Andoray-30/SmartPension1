#include "recognition_audio.h"
#include <cassert>
#include <vector>
#include <thread>
#include <atomic>
int main() {
    smartpension_asr::SessionAudio gate;
    char pcm[8] = {};
    std::vector<int> flags;
    auto write = [&](char*,std::size_t,int flag) { flags.push_back(flag); };
    assert(gate.feed(pcm,8,1,true,write)==0);
    gate.begin(1);
    assert(gate.feed(pcm,8,1,false,write)==0);
    assert(gate.feed(nullptr,8,1,true,write)==0);
    assert(gate.feed(pcm,7,1,true,write)==0);
    assert(gate.feed(pcm,8,1,true,write)==1);
    assert(gate.feed(pcm,8,1,true,write)==2);
    assert(gate.frames()==2);
    gate.stop();
    assert(gate.feed(pcm,8,1,true,write)==0);
    gate.begin(2);
    assert(gate.feed(pcm,8,1,true,write)==0);
    assert(gate.feed(pcm,8,2,true,write)==1);
    assert((flags==std::vector<int>{1,2,1}));
    // stop 与正在写入的回调互斥，返回后不会再写入已经销毁的引擎。
    std::atomic<bool> entered(false),release(false),stopped(false);
    std::thread feed([&] { gate.feed(pcm,8,2,true,[&](char*,std::size_t,int) {
        entered=true; while (!release.load()) std::this_thread::yield();
    }); });
    while (!entered.load()) std::this_thread::yield();
    std::thread stop([&] { gate.stop(); stopped=true; });
    assert(!stopped.load()); release=true;
    feed.join();stop.join();
    assert(stopped.load());
    assert(gate.feed(pcm,8,2,true,write)==0);
}
