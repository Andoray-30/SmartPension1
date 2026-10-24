#include "../include/recognition_text.h"
#include <cassert>
#include <iostream>
int main() {
    std::string word; int score = 0;
    const char* long_text = "<rawtext>小车帮我记住遥控器放到了书房</rawtext><confidence>100</confidence>";
    assert(smartpension_asr::parse(long_text, word, score, 256));
    assert(word.size() > 32 && score == 100);
    assert(!smartpension_asr::parse(long_text, word, score, 32));
    assert(!smartpension_asr::parse(NULL, word, score, 256));
    assert(!smartpension_asr::parse("<rawtext>找眼镜</rawtext>", word, score, 256));
    assert(!smartpension_asr::parse("<confidence>x</confidence><rawtext>开灯</rawtext>", word, score, 256));
    assert(!smartpension_asr::parse("<confidence>101</confidence><rawtext>开灯</rawtext>", word, score, 256));
    assert(smartpension_asr::parse("<confidence>12</confidence><rawtext>开灯</rawtext>", word, score, 256));
    assert(score == 12 && word == "开灯");
    std::cout << "ASR text bounds tests PASS\n";
}
