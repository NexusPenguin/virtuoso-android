#include "../../app/src/main/cpp/pcm24_packer.h"
#include <cassert>
#include <cstdint>
#include <stdexcept>
#include <vector>
int main() {
    // 0, maximum positive, minimum negative, -1 (all values kept exactly).
    const uint8_t src[] = {0,0,0, 0xff,0xff,0x7f, 0,0,0x80, 0xff,0xff,0xff};
    const uint8_t want[] = {0,0,0,0, 0,0xff,0xff,0x7f, 0,0,0,0x80, 0,0xff,0xff,0xff};
    auto got=virtuoso::packPcm24ToUsb32(src,sizeof(src));
    assert(got == std::vector<uint8_t>(want,want+sizeof(want)));
    assert(virtuoso::packPcm24ToUsb32(nullptr,0).empty());
    bool bad=false;
    try {virtuoso::packPcm24ToUsb32(src,2);} catch(const std::invalid_argument&){bad=true;}
    assert(bad);
}
