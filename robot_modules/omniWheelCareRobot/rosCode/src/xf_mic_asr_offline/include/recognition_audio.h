#ifndef SMARTPENSION_RECOGNITION_AUDIO_H
#define SMARTPENSION_RECOGNITION_AUDIO_H
#include <cstddef>
#include <mutex>

namespace smartpension_asr {
// 引擎销毁前先 stop，保证没有旧尾帧仍在调用 SDK。
class SessionAudio {
    std::mutex mutex_;
    bool enabled_ = false;
    unsigned long generation_ = 0;
    std::size_t frames_ = 0;
public:
    void begin(unsigned long generation) {
        std::lock_guard<std::mutex> lock(mutex_);
        enabled_ = true; generation_ = generation; frames_ = 0;
    }
    void stop() { std::lock_guard<std::mutex> lock(mutex_); enabled_ = false; }
    std::size_t frames() { std::lock_guard<std::mutex> lock(mutex_); return frames_; }
    template<class Writer>
    int feed(char* data, std::size_t length, unsigned long generation, bool quiet, Writer writer) {
        if (!data || !length || (length & 1)) return 0;
        std::lock_guard<std::mutex> lock(mutex_);
        if (!enabled_ || generation != generation_ || !quiet) return 0;
        const bool first = frames_ == 0;
        writer(data, length, first ? 1 : 2);
        ++frames_;
        return first ? 1 : 2;
    }
};
}
#endif
