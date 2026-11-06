#ifndef VF_PCM_PACKETIZER_H
#define VF_PCM_PACKETIZER_H
#include <stdint.h>
/* Fractional-frame accumulator for periodic USB service intervals. This does NOT
 * handle async-feedback clocks, endpoint negotiation, or USB IO. */
static inline int vf_packet_frames(int sample_rate, int intervals_per_second, int64_t *accumulator) {
    if (sample_rate <= 0 || intervals_per_second <= 0 || !accumulator) return -1;
    *accumulator += sample_rate;
    int frames = (int)(*accumulator / intervals_per_second);
    *accumulator %= intervals_per_second;
    return frames;
}
#endif
