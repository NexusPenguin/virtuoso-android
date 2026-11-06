#include <jni.h>
#include <cstdint>
#include <cerrno>
#include <sys/ioctl.h>
#include <linux/ioctl.h>
#ifndef USBDEVFS_GET_CAPABILITIES
#define USBDEVFS_GET_CAPABILITIES _IOR('U', 26, uint32_t)
#endif
#include "pcm_packetizer.h"
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_packetPlan(JNIEnv *env, jclass,
  jint sampleRate, jint channels, jint bytesPerSample, jint intervalsPerSecond) {
    if (sampleRate < 8000 || sampleRate > 768000 || channels < 1 || channels > 32 ||
        bytesPerSample < 1 || bytesPerSample > 8 ||
        (intervalsPerSecond != 1000 && intervalsPerSecond != 8000)) return nullptr;
    jintArray arr = env->NewIntArray(intervalsPerSecond);
    if (!arr) return nullptr;
    jint *values = env->GetIntArrayElements(arr, nullptr);
    if (!values) return nullptr;
    int64_t accumulator = 0;
    for (int i=0; i<intervalsPerSecond; ++i) {
        int frames = vf_packet_frames(sampleRate, intervalsPerSecond, &accumulator);
        values[i] = frames * channels * bytesPerSample;
    }
    env->ReleaseIntArrayElements(arr, values, 0);
    return arr;
}

/* Read-only Linux usbfs capability query on an fd already opened by Android.
 * Does NOT claim an interface, issue URBs or change the audio route.
 * Result: [status, errno, capability_mask]; status=1 on success. */
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_usbfsCapabilities(JNIEnv *env, jclass, jint fd) {
    jint result[3] = {0, 0, 0};
    if (fd < 0) { result[1] = EBADF; }
    else {
        uint32_t caps = 0;
        int rc = ioctl(fd, USBDEVFS_GET_CAPABILITIES, &caps);
        if (rc == 0) { result[0] = 1; result[2] = static_cast<jint>(caps); }
        else { result[1] = errno; }
    }
    jintArray out = env->NewIntArray(3);
    if (out) env->SetIntArrayRegion(out, 0, 3, result);
    return out;
}
