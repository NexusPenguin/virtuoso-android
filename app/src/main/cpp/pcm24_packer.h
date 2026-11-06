#pragma once
#include <cstddef>
#include <cstdint>
#include <vector>
namespace virtuoso {
// Converts interleaved little-endian signed PCM to USB 32-bit slots.
// No DSP, volume attenuation, dithering, or resampling.
// 24-bit input samples are left-aligned in 32-bit containers.
std::vector<uint8_t> packPcm24ToUsb32(const uint8_t* input, size_t bytes);
}
