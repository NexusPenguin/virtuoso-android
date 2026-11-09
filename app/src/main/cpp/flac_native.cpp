#include <jni.h>
#include <cstdint>
#include <cstdio>
#include <vector>
#define DR_FLAC_IMPLEMENTATION
#include "dr_flac.h"

// Return [status, actual rate, source bits, channels]. Status 1 = decoded;
// negative status denotes explicit failure (never silently truncate).
static jintArray decodeFlacNative(JNIEnv* env, jstring input, jstring output, jint expectedRate, unsigned requiredBits) {
    jint result[4] = {-1,0,0,0};
    if (!input || !output) return nullptr;
    const char* in=env->GetStringUTFChars(input,nullptr);
    const char* out=env->GetStringUTFChars(output,nullptr);
    drflac* dec=drflac_open_file(in,nullptr);
    FILE* pcm=nullptr;
    if (dec) {
        result[1]=static_cast<jint>(dec->sampleRate);
        result[2]=static_cast<jint>(dec->bitsPerSample);
        result[3]=static_cast<jint>(dec->channels);
        if(dec->sampleRate != static_cast<unsigned>(expectedRate)) result[0]=-2;
        else if(dec->bitsPerSample!=requiredBits || dec->channels!=2) result[0]=-3;
        else if(!(pcm=fopen(out,"wb"))) result[0]=-4;
        else {
            constexpr drflac_uint64 frames=4096;
            std::vector<drflac_int32> samples(frames*2);
            const size_t sampleBytes=requiredBits/8;
            std::vector<uint8_t> packed(frames*2*sampleBytes);
            drflac_uint64 total=0,got=0;
            bool ok=true;
            while((got=drflac_read_pcm_frames_s32(dec,frames,samples.data()))>0) {
                for(size_t i=0;i<static_cast<size_t>(got)*2;i++) {
                    // dr_flac s32 output is MSB-aligned. Retain all source bits.
                    const uint32_t v=static_cast<uint32_t>(samples[i]);
                    for(size_t b=0;b<sampleBytes;b++)
                        packed[sampleBytes*i+b]=static_cast<uint8_t>(v>>(32-requiredBits+8*b));
                }
                const size_t n=static_cast<size_t>(got)*2*sampleBytes;
                if(fwrite(packed.data(),1,n,pcm)!=n || fflush(pcm)!=0){ok=false;break;}
                total+=got;
            }
            if(fflush(pcm)!=0)ok=false;
            result[0]=(ok && total>0 && (!dec->totalPCMFrameCount || total==dec->totalPCMFrameCount))?1:-5;
        }
    }
    if(pcm && fclose(pcm)!=0)result[0]=-5;
    if(dec) drflac_close(dec);
    env->ReleaseStringUTFChars(input,in);
    env->ReleaseStringUTFChars(output,out);
    jintArray answer=env->NewIntArray(4);
    if(answer)env->SetIntArrayRegion(answer,0,4,result);
    return answer;
}

extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_decodeFlac24Native(JNIEnv* env,jclass,jstring in,jstring out,jint rate) {
    return decodeFlacNative(env,in,out,rate,24);
}
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_decodeFlac16Native(JNIEnv* env,jclass,jstring in,jstring out,jint rate) {
    return decodeFlacNative(env,in,out,rate,16);
}

// 0.855: metadata for a streaming transport, without decoding the complete FLAC.
extern "C" JNIEXPORT jlongArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_flacInfoNative(JNIEnv* env,jclass,jstring input) {
    if(!input)return nullptr;
    const char* path=env->GetStringUTFChars(input,nullptr);
    if(!path)return nullptr;
    drflac* dec=drflac_open_file(path,nullptr);
    env->ReleaseStringUTFChars(input,path);
    if(!dec)return nullptr;
    jlong fields[4]={static_cast<jlong>(dec->sampleRate),static_cast<jlong>(dec->bitsPerSample),
        static_cast<jlong>(dec->channels),static_cast<jlong>(dec->totalPCMFrameCount)};
    drflac_close(dec);
    jlongArray arr=env->NewLongArray(4);
    if(arr)env->SetLongArrayRegion(arr,0,4,fields);
    return arr;
}

/* 0.961-4 experimental growing FLAC source, Stitch USB only.
   EOF is temporary until the producer creates the completion marker.
   The exact source frame count is checked before reporting success. */
#include <sys/stat.h>
#include <unistd.h>
#include <cerrno>
#include <chrono>
#include <thread>
struct GrowingFlacReader {
    FILE* file;
    const char* marker;
    bool failed=false;
};
static bool growingDone(const char* marker) {
    struct stat st{};
    return marker && stat(marker,&st)==0;
}
static size_t growingRead(void* user,void* destination,size_t bytes) {
    auto* g=static_cast<GrowingFlacReader*>(user);
    unsigned char* dest=static_cast<unsigned char*>(destination);
    size_t have=0;
    auto lastProgress=std::chrono::steady_clock::now();
    while(have<bytes) {
        size_t n=fread(dest+have,1,bytes-have,g->file);
        if(n>0){have+=n;lastProgress=std::chrono::steady_clock::now();continue;}
        if(ferror(g->file)){g->failed=true;return have;}
        if(growingDone(g->marker))return have;
        if(std::chrono::steady_clock::now()-lastProgress>std::chrono::seconds(40)){
            g->failed=true;return have;
        }
        clearerr(g->file);
        std::this_thread::sleep_for(std::chrono::milliseconds(15));
    }
    return have;
}
static drflac_bool32 growingSeek(void* user,int offset,drflac_seek_origin origin) {
    auto* g=static_cast<GrowingFlacReader*>(user);
    int whence=origin==DRFLAC_SEEK_SET?SEEK_SET:(origin==DRFLAC_SEEK_CUR?SEEK_CUR:-1);
    if(whence<0)return DRFLAC_FALSE;
    return fseeko(g->file,offset,whence)==0?DRFLAC_TRUE:DRFLAC_FALSE;
}
static drflac_bool32 growingTell(void* user,drflac_int64* cursor) {
    auto* g=static_cast<GrowingFlacReader*>(user);
    auto p=ftello(g->file);
    if(p<0)return DRFLAC_FALSE;
    *cursor=static_cast<drflac_int64>(p);
    return DRFLAC_TRUE;
}
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_decodeFlacGrowingNative(
    JNIEnv* env,jclass,jstring input,jstring output,jstring completed,jint expectedRate,jint requiredBits) {
    jint result[4]={-1,0,0,0};
    if(!input||!output||!completed)return nullptr;
    const char* in=env->GetStringUTFChars(input,nullptr);
    const char* out=env->GetStringUTFChars(output,nullptr);
    const char* marker=env->GetStringUTFChars(completed,nullptr);
    FILE* source=fopen(in,"rb");
    FILE* pcm=nullptr;
    drflac* dec=nullptr;
    GrowingFlacReader reader{source,marker};
    if(source)dec=drflac_open(growingRead,growingSeek,growingTell,&reader,nullptr);
    if(dec){
        result[1]=dec->sampleRate;result[2]=dec->bitsPerSample;result[3]=dec->channels;
        if(dec->sampleRate!=static_cast<unsigned>(expectedRate) ||
           dec->bitsPerSample!=static_cast<unsigned>(requiredBits) || dec->channels!=2)result[0]=-3;
        else if(!(pcm=fopen(out,"wb")))result[0]=-4;
        else {
            const size_t sampleBytes=static_cast<size_t>(requiredBits)/8;
            std::vector<drflac_int32> samples(4096*2);
            std::vector<uint8_t> packed(4096*2*sampleBytes);
            drflac_uint64 count=0,got=0;bool ok=true;
            while((got=drflac_read_pcm_frames_s32(dec,4096,samples.data()))>0){
                for(size_t i=0;i<static_cast<size_t>(got)*2;i++){
                    const uint32_t v=static_cast<uint32_t>(samples[i]);
                    for(size_t b=0;b<sampleBytes;b++)
                        packed[i*sampleBytes+b]=static_cast<uint8_t>(v>>(32-requiredBits+8*b));
                }
                if(fwrite(packed.data(),1,static_cast<size_t>(got)*2*sampleBytes,pcm)!=static_cast<size_t>(got)*2*sampleBytes ||
                   fflush(pcm)!=0){ok=false;break;}
                count+=got;
            }
            result[0]=(ok&&!reader.failed&&growingDone(marker)&&count>0&&
                dec->totalPCMFrameCount>0&&count==dec->totalPCMFrameCount)?1:-5;
        }
    }
    if(pcm&&fclose(pcm)!=0)result[0]=-5;
    if(dec)drflac_close(dec);
    if(source)fclose(source);
    env->ReleaseStringUTFChars(input,in);env->ReleaseStringUTFChars(output,out);
    env->ReleaseStringUTFChars(completed,marker);
    jintArray answer=env->NewIntArray(4);
    if(answer)env->SetIntArrayRegion(answer,0,4,result);
    return answer;
}
