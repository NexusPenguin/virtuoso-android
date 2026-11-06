#include "pcm24_packer.h"
#include <stdexcept>
namespace virtuoso {
std::vector<uint8_t> packPcm24ToUsb32(const uint8_t* input, size_t bytes) {
    if ((input == nullptr && bytes != 0) || bytes % 3 != 0)
        throw std::invalid_argument("PCM24: invalid input size or null buffer");
    std::vector<uint8_t> out;
    out.reserve((bytes / 3) * 4);
    for (size_t i = 0; i < bytes; i += 3) {
        // UAC2 signed 32-bit slot, 24 significant bits aligned to the MSB.
        out.push_back(0);
        out.push_back(input[i]);
        out.push_back(input[i + 1]);
        out.push_back(input[i + 2]);
    }
    return out;
}
}


#include <jni.h>
#include <array>
#include <algorithm>
#include <exception>
// Offline known-vector test: no USB access, no audio playback.
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_pcm24IntegritySelfTest(JNIEnv* env, jclass) {
    // Seven samples, covering sign boundaries and nonzero least significant bytes.
    constexpr std::array<uint8_t,21> source={
       0x01,0x00,0x00, 0xff,0xff,0x7f, 0x00,0x00,0x80,
       0xff,0xff,0xff, 0x34,0x12,0x00, 0xfe,0xdc,0xba, 0x00,0x00,0x00
    };
    jint results[5]={0,7,0,0,0}; // pass, tested samples, equal samples, low-bit samples, packed bytes
    try {
        auto output=virtuoso::packPcm24ToUsb32(source.data(),source.size());
        results[4]=static_cast<jint>(output.size());
        if(output.size()==28){
            for(size_t i=0;i<7;++i){
                bool equal=output[i*4]==0 && output[i*4+1]==source[i*3]
                    && output[i*4+2]==source[i*3+1] && output[i*4+3]==source[i*3+2];
                if(equal)++results[2];
                if((source[i*3]!=0) && equal)++results[3];
            }
            results[0]=(results[2]==7 && results[3]>=3)?1:0;
        }
    } catch(const std::exception&) { results[0]=0; }
    jintArray out=env->NewIntArray(5);
    if(out) env->SetIntArrayRegion(out,0,5,results);
    return out;
}
