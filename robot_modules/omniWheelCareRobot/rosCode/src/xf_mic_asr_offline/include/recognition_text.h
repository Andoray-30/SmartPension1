#ifndef SMARTPENSION_RECOGNITION_TEXT_H
#define SMARTPENSION_RECOGNITION_TEXT_H
#include <cstdlib>
#include <string>

// 解析完整 XML 字段；拒绝缺失、超长和损坏结果，绝不越界拷贝。
namespace smartpension_asr {
inline bool field(const std::string& xml, const std::string& name, std::string& value) {
    const std::string open = "<" + name + ">", close = "</" + name + ">";
    const std::size_t begin = xml.find(open);
    if (begin == std::string::npos) return false;
    const std::size_t end = xml.find(close, begin + open.size());
    if (end == std::string::npos) return false;
    value = xml.substr(begin + open.size(), end - begin - open.size());
    return true;
}
inline bool parse(const char* xml, std::string& word, int& confidence, std::size_t capacity) {
    confidence = 0; word.clear();
    if (!xml) return false;
    std::string raw, score;
    if (!field(xml, "rawtext", raw) || !field(xml, "confidence", score) || score.empty()) return false;
    char* end = NULL;
    long parsed = std::strtol(score.c_str(), &end, 10);
    if (end == score.c_str() || *end != '\0' || parsed < 0 || parsed > 100) return false;
    if (raw.empty() || raw.size() >= capacity || raw.find('<') != std::string::npos) return false;
    confidence = static_cast<int>(parsed); word = raw;
    return true;
}
}
#endif
