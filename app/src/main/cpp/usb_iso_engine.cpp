#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <jni.h>
#include <linux/usbdevice_fs.h>
#include <sys/ioctl.h>
#include <cerrno>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <algorithm>

/* Low-level usbfs ISO engine. NOT enabled for playback yet: the UAC clock,
 * sample format, alternate setting and asynchronous feedback must first be
 * negotiated. Never send to an endpoint simply because its address exists.
 * This function only validates an already-prepared PCM packet schedule; no IO.
 */
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_isoUrbPreflight(JNIEnv *env, jclass,
  jint endpoint, jint maxPacketBytes, jintArray packets, jint actualPcmBytes) {
    jint stats[6] = {0, 0, 0, 0, 0, 0};
    // status, total bytes, max bytes, packet count, errno, usbfs ISO type
    stats[5] = USBDEVFS_URB_TYPE_ISO;
    if (packets != nullptr && endpoint > 0 && endpoint < 128 && maxPacketBytes > 0 &&
        maxPacketBytes <= 3072 && actualPcmBytes > 0) {
        jsize n = env->GetArrayLength(packets);
        if (n > 0 && n <= 1024) {
            std::vector<jint> values(static_cast<size_t>(n));
            env->GetIntArrayRegion(packets, 0, n, values.data());
            int64_t total = 0;
            int maxSeen = 0;
            bool good = true;
            for (jint size : values) {
                if (size < 0 || size > maxPacketBytes) { good = false; break; }
                total += size;
                maxSeen = std::max(maxSeen, static_cast<int>(size));
            }
            if (good && total == actualPcmBytes) {
                stats[0]=1; stats[1]=static_cast<jint>(total);
                stats[2]=maxSeen; stats[3]=n;
            }
        }
    }
    jintArray out=env->NewIntArray(6);
    if (out) env->SetIntArrayRegion(out,0,6,stats);
    return out;
}

/* One URB's allocated layout for a future asynchronous transfer ring.
 * This is a native building block only, never invoked on a device here.
 */
struct IsoUrbOwner {
    usbdevfs_urb *urb = nullptr;
    unsigned char *pcm = nullptr;
    explicit IsoUrbOwner(unsigned count, unsigned payload) {
        if (!count || count > 1024 || !payload || payload > (1024u*1024u)) return;
        const size_t bytes = sizeof(usbdevfs_urb) + count*sizeof(usbdevfs_iso_packet_desc);
        urb=static_cast<usbdevfs_urb*>(std::calloc(1,bytes));
        pcm=static_cast<unsigned char*>(std::calloc(1,payload));
        if (!urb || !pcm) return;
        urb->type=USBDEVFS_URB_TYPE_ISO;
        urb->buffer=pcm;
        urb->buffer_length=payload;
        urb->number_of_packets=static_cast<int>(count);
    }
    ~IsoUrbOwner() {std::free(urb);std::free(pcm);}
    IsoUrbOwner(const IsoUrbOwner&)=delete;
    IsoUrbOwner& operator=(const IsoUrbOwner&)=delete;
};


/* Allocate, fill and validate a representative ISO URB in userspace only.
 * No ioctl, no kernel submission and no device interaction are performed.
 * Result [ok, errno, allocated_packets, total_bytes, first_packet_length]. */
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_isoUrbAllocationProbe(
    JNIEnv *env, jclass, jint endpoint, jint maxPacketBytes, jintArray schedule,
    jbyteArray audio) {
    jint result[5] = {0, 0, 0, 0, 0};
    if (!schedule || !audio || endpoint <= 0 || endpoint >= 128 ||
        maxPacketBytes <= 0 || maxPacketBytes > 3072) {
        result[1] = EINVAL;
    } else {
        const jsize n=env->GetArrayLength(schedule);
        const jsize available=env->GetArrayLength(audio);
        if (n < 1 || n > 64 || available <= 0 || available > 65536) {
            result[1] = E2BIG;
        } else {
            std::vector<jint> packetSizes(static_cast<size_t>(n));
            env->GetIntArrayRegion(schedule, 0, n, packetSizes.data());
            int total=0;
            bool valid=true;
            for (jint sz:packetSizes) {
                if (sz <= 0 || sz > maxPacketBytes || sz > available-total) {valid=false;break;}
                total+=sz;
            }
            if (!valid || total != available) result[1]=EINVAL;
            else {
                IsoUrbOwner owner(static_cast<unsigned>(n),static_cast<unsigned>(total));
                if (!owner.urb || !owner.pcm) result[1]=ENOMEM;
                else {
                    env->GetByteArrayRegion(audio,0,total,reinterpret_cast<jbyte*>(owner.pcm));
                    owner.urb->endpoint=static_cast<unsigned char>(endpoint);
                    for(int k=0;k<n;++k) owner.urb->iso_frame_desc[k].length=packetSizes[k];
                    bool matching=(owner.urb->type==USBDEVFS_URB_TYPE_ISO &&
                        owner.urb->number_of_packets==n && owner.urb->buffer_length==total &&
                        owner.urb->iso_frame_desc[0].length==packetSizes[0]);
                    if(matching) {
                        result[0]=1;result[2]=n;result[3]=total;result[4]=packetSizes[0];
                    } else result[1]=EINVAL;
                }
            }
        }
    }
    jintArray out=env->NewIntArray(5);
    if(out) env->SetIntArrayRegion(out,0,5,result);
    return out;
}


/* 0.833: bounded experimental usbfs ISO transfer of a low-amplitude 440Hz tone.
 * The caller MUST have claimed the streaming interface, selected its PCM 32-bit
 * alternate setting and verified 44.1kHz clock on the same UsbDeviceConnection.
 * No feedback endpoint handling yet; not for normal playback/bit-perfect claims.
 * Returns [submitted_urbs, completed_urbs, successful_packets, errno,
 *          failed_packets, elapsed_ms, completed_payload_bytes]. Every submitted URB is reaped or discarded
 * before its buffers are freed. */
#include <cmath>
#include <ctime>
#include <unistd.h>
#include <sys/time.h>
static int64_t isoNowMs() {
    timeval t{}; gettimeofday(&t,nullptr);
    return static_cast<int64_t>(t.tv_sec)*1000+t.tv_usec/1000;
}
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_sendIsoTone833(
    JNIEnv *env,jclass,jint fd,jint endpoint,jint maxPacket,jint interval) {
    jint stats[7]={0,0,0,0,0,0,0};
    const int64_t start=isoNowMs();
    if(fd<0 || endpoint<=0 || endpoint>=128 || maxPacket<48 || interval!=1){stats[3]=EINVAL;goto done833;}
    {
      constexpr int ringSize=8, packets=32, totalUrbs=750;
      struct Slot { IsoUrbOwner allocation; bool pending=false;
          Slot():allocation(packets,packets*48){} };
      std::vector<Slot*> ring;
      for(int i=0;i<ringSize;i++)ring.push_back(new Slot());
      int64_t sampleCount=0;
      int next=0, completed=0;
      auto prepare=[&](Slot *slot) {
          auto *u=slot->allocation.urb;
          memset(slot->allocation.pcm,0,packets*48);
          u->type=USBDEVFS_URB_TYPE_ISO;
          u->endpoint=static_cast<unsigned char>(endpoint);
          u->flags=USBDEVFS_URB_ISO_ASAP;
          u->number_of_packets=packets;
          int offset=0;
          for(int p=0;p<packets;p++) {
              // 44100 samples/sec on a high-speed 8000-microframe/sec bus.
              int samples=static_cast<int>(((sampleCount+1)*44100)/8000-(sampleCount*44100)/8000);
              // sampleCount counts microframes, not samples.
              if(samples<5 || samples>6)return false;
              int bytes=samples*8;
              if(bytes>maxPacket)return false;
              u->iso_frame_desc[p].length=bytes;
              u->iso_frame_desc[p].actual_length=0;
              u->iso_frame_desc[p].status=0;
              for(int s=0;s<samples;s++){
                  double position=static_cast<double>((sampleCount*44100)/8000+s);
                  double a=std::sin(2.0*3.14159265358979323846*440.0*position/44100.0);
                  int32_t v=static_cast<int32_t>(a*0.025*2147483647.0);
                  for(int ch=0;ch<2;ch++){
                      for(int b=0;b<4;b++)slot->allocation.pcm[offset++]=static_cast<unsigned char>((static_cast<uint32_t>(v)>>(8*b))&255u);
                  }
              }
              sampleCount++;
          }
          u->buffer_length=offset;
          return true;
      };
      bool failed=false;
      while((next<totalUrbs || completed<stats[0]) && isoNowMs()-start<6500) {
          for(Slot *s:ring) {
              if(next>=totalUrbs || s->pending || failed)continue;
              if(!s->allocation.urb || !s->allocation.pcm || !prepare(s)) {stats[3]=EINVAL;failed=true;break;}
              if(ioctl(fd,USBDEVFS_SUBMITURB,s->allocation.urb)<0){stats[3]=errno;failed=true;break;}
              s->pending=true;stats[0]++;next++;
          }
          if(completed>=stats[0]) {if(failed)break;continue;}
          usbdevfs_urb *got=nullptr;
          if(ioctl(fd,USBDEVFS_REAPURBNDELAY,&got)<0) {
              if(errno==EAGAIN || errno==EINTR){usleep(400);continue;}
              stats[3]=errno;failed=true;break;
          }
          if(!got)continue;
          for(Slot *s:ring)if(s->allocation.urb==got){s->pending=false;break;}
          completed++;stats[1]++;
          if(got->status!=0)stats[4]++;
          for(int j=0;j<got->number_of_packets;j++){
              if(got->iso_frame_desc[j].status==0){stats[2]++;stats[6]+=got->iso_frame_desc[j].actual_length;}
              else stats[4]++;
          }
      }
      // Never free buffers still owned by the kernel.
      for(Slot *s:ring)if(s->pending)ioctl(fd,USBDEVFS_DISCARDURB,s->allocation.urb);
      int pending=0;for(Slot *s:ring)if(s->pending)pending++;
      const int64_t cleanupDeadline=isoNowMs()+1500;
      while(pending && isoNowMs()<cleanupDeadline){
          usbdevfs_urb *got=nullptr;
          if(ioctl(fd,USBDEVFS_REAPURBNDELAY,&got)==0 && got){
              for(Slot *s:ring)if(s->pending && s->allocation.urb==got){s->pending=false;pending--;break;}
          } else usleep(1000);
      }
      // If kernel cannot reap after discard, keep buffers alive rather than use-after-free.
      for(Slot *s:ring)if(!s->pending)delete s;
      if(pending && !stats[3])stats[3]=ETIMEDOUT;
      if(isoNowMs()-start>=6500 && next<totalUrbs && !stats[3])stats[3]=ETIMEDOUT;
    }
    done833:
    stats[5]=static_cast<jint>(isoNowMs()-start);
    jintArray out=env->NewIntArray(7);
    if(out)env->SetIntArrayRegion(out,0,7,stats);
    return out;
}


/* 0.834: experimental bounded full-file WAV PCM16 to USB 32-bit stereo.
 * The output is deliberately attenuated 12 dB for headphone safety: NOT bit-perfect.
 * Single reader, cancellable, pre-validated host sample clock 44.1 kHz.
 */
#include <atomic>
static std::atomic<bool> wavStop834{false};
static std::atomic<bool> wavPause850{false};
extern "C" JNIEXPORT void JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_pauseIso850(JNIEnv*,jclass,jboolean paused){wavPause850.store(paused==JNI_TRUE);}
extern "C" JNIEXPORT void JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_stopIsoWav834(JNIEnv*,jclass){wavStop834.store(true);wavPause850.store(false);}
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_sendIsoWav834(JNIEnv *env,jclass,jint fd,jint endpoint,jint maxPacket,jint interval,jbyteArray pcmArray,jint rate){
    jint stats[8]={0,0,0,0,0,0,0,0};
    const int64_t start=isoNowMs();
    if((rate!=44100 && rate!=48000 && rate!=88200 && rate!=96000 && rate!=192000) || fd<0 || endpoint<=0 || endpoint>=128 || maxPacket<48 || interval!=1 || !pcmArray){stats[3]=EINVAL;goto done834;}
    {
      jsize n=env->GetArrayLength(pcmArray);
      if(n<4 || n%4!=0 || n>96*1024*1024){stats[3]=EINVAL;goto done834;}
      std::vector<unsigned char> input(static_cast<size_t>(n));
      env->GetByteArrayRegion(pcmArray,0,n,reinterpret_cast<jbyte*>(input.data()));
      if(env->ExceptionCheck()){env->ExceptionClear();stats[3]=ENOMEM;goto done834;}
      wavStop834.store(false);
      constexpr int ringSize=8, packets=32;
      // High-speed USB uses 8000 microframes/s. A stereo PCM32 frame is 8 bytes.
      // Size URBs for the requested rate, not the legacy 44.1/48 kHz ceiling.
      const int maxFramesPerMicroframe=(rate+7999)/8000;
      const int bytesPerMicroframe=maxFramesPerMicroframe*8;
      if(bytesPerMicroframe>maxPacket){stats[3]=EMSGSIZE;goto done834;}
      struct Slot{IsoUrbOwner allocation;bool pending=false;explicit Slot(int bytes):allocation(packets,packets*bytes){}};
      std::vector<Slot*> ring;
      for(int k=0;k<ringSize;k++)ring.push_back(new Slot(bytesPerMicroframe));
      const int64_t totalFrames=n/4;
      const int64_t totalTicks=(totalFrames*8000+rate-1)/rate;
      const int64_t totalUrbs=(totalTicks+packets-1)/packets;
      int64_t tick=0, next=0;
      bool failed=false;
      auto prepare=[&](Slot*slot){
        auto*u=slot->allocation.urb;
        if(!u || !slot->allocation.pcm)return false;
        u->type=USBDEVFS_URB_TYPE_ISO;u->endpoint=static_cast<unsigned char>(endpoint);
        u->flags=USBDEVFS_URB_ISO_ASAP;u->number_of_packets=packets;
        int offset=0;
        for(int k=0;k<packets;k++,tick++){
          const int64_t from=tick*rate/8000;
          const int64_t to=(tick+1)*rate/8000;
          int samples=static_cast<int>(to-from);
          if(samples<0||samples>maxFramesPerMicroframe||samples*8>maxPacket)return false;
          u->iso_frame_desc[k].length=samples*8;
          u->iso_frame_desc[k].actual_length=0;u->iso_frame_desc[k].status=0;
          for(int z=0;z<samples;z++)for(int ch=0;ch<2;ch++){
            int32_t v=0;
            if(from+z<totalFrames){
              size_t at=static_cast<size_t>((from+z)*4+ch*2);
              int16_t sample=static_cast<int16_t>(static_cast<uint16_t>(input[at]) | (static_cast<uint16_t>(input[at+1])<<8));
              // Headphone-safe 12 dB attenuation. 16 -> 32-bit sign-extended.
              v=static_cast<int32_t>(sample)*16384;
            }
            uint32_t raw=static_cast<uint32_t>(v);
            for(int b=0;b<4;b++)slot->allocation.pcm[offset++]=static_cast<unsigned char>((raw>>(b*8))&255);
          }
        }
        u->buffer_length=offset;return true;
      };
      while((next<totalUrbs || stats[1]<stats[0]) && isoNowMs()-start<900000 && !wavStop834.load()){
        for(Slot*slot:ring){
          if(next>=totalUrbs || slot->pending || failed)continue;
          if(!prepare(slot)){stats[3]=EINVAL;failed=true;break;}
          if(ioctl(fd,USBDEVFS_SUBMITURB,slot->allocation.urb)<0){stats[3]=errno;failed=true;break;}
          slot->pending=true;stats[0]++;next++;
        }
        if(stats[1]>=stats[0]){if(failed)break;continue;}
        usbdevfs_urb*got=nullptr;
        if(ioctl(fd,USBDEVFS_REAPURBNDELAY,&got)<0){
          if(errno==EAGAIN||errno==EINTR){usleep(400);continue;}
          stats[3]=errno;failed=true;break;
        }
        if(!got)continue;
        for(Slot*slot:ring)if(slot->allocation.urb==got){slot->pending=false;break;}
        stats[1]++;if(got->status)stats[4]++;
        for(int q=0;q<got->number_of_packets;q++){
          if(!got->iso_frame_desc[q].status){stats[2]++;stats[6]+=got->iso_frame_desc[q].actual_length;}
          else stats[4]++;
        }
        if(failed)break;
      }
      stats[7]=wavStop834.load()?1:0;
      if(isoNowMs()-start>=900000 && next<totalUrbs && !stats[3])stats[3]=ETIMEDOUT;
      for(Slot*slot:ring)if(slot->pending)ioctl(fd,USBDEVFS_DISCARDURB,slot->allocation.urb);
      int pending=0;for(Slot*slot:ring)if(slot->pending)pending++;
      const int64_t deadline=isoNowMs()+3000;
      while(pending && isoNowMs()<deadline){
        usbdevfs_urb*got=nullptr;
        if(ioctl(fd,USBDEVFS_REAPURBNDELAY,&got)==0&&got){
          for(Slot*slot:ring)if(slot->pending&&slot->allocation.urb==got){slot->pending=false;pending--;break;}
        }else usleep(1000);
      }
      for(Slot*slot:ring)if(!slot->pending)delete slot;
      if(pending && !stats[3])stats[3]=ETIMEDOUT;
      stats[7]|=(next==totalUrbs && stats[1]==stats[0] && stats[4]==0 && stats[3]==0)?2:0;
    }
    done834:stats[5]=static_cast<jint>(isoNowMs()-start);
    jintArray out=env->NewIntArray(8);if(out)env->SetIntArrayRegion(out,0,8,stats);return out;
}


/* 0.844: disk-spooled PCM16, bounded heap USB transmission at original rate. */
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_sendIsoFile844(JNIEnv *env,jclass,jint fd,jint endpoint,jint maxPacket,jint interval,jstring pcmPath,jint rate,jlong expectedFrames){
    jint stats[8]={0,0,0,0,0,0,0,0};
    const int64_t start=isoNowMs();
    if((rate!=44100 && rate!=48000 && rate!=88200 && rate!=96000 && rate!=192000) || fd<0 || endpoint<=0 || endpoint>=128 || maxPacket<48 || interval!=1 || !pcmPath){stats[3]=EINVAL;goto done834;}
    {
      const char* path=env->GetStringUTFChars(pcmPath,nullptr);
      if(!path){stats[3]=ENOMEM;goto done834;}
      int pcmFd=open(path,O_RDONLY|O_CLOEXEC);
      env->ReleaseStringUTFChars(pcmPath,path);
      if(pcmFd<0){stats[3]=errno;goto done834;}
      struct stat st{};
      if(fstat(pcmFd,&st)<0 || (expectedFrames<=0 && (st.st_size<4 || st.st_size%4))){stats[3]=EINVAL;close(pcmFd);goto done834;}
      const int64_t n=st.st_size;
      wavStop834.store(false);wavPause850.store(false);
      constexpr int ringSize=8, packets=32;
      // High-speed USB uses 8000 microframes/s. A stereo PCM32 frame is 8 bytes.
      // Size URBs for the requested rate, not the legacy 44.1/48 kHz ceiling.
      const int maxFramesPerMicroframe=(rate+7999)/8000;
      const int bytesPerMicroframe=maxFramesPerMicroframe*8;
      if(bytesPerMicroframe>maxPacket){stats[3]=EMSGSIZE;goto done834;}
      struct Slot{IsoUrbOwner allocation;bool pending=false;explicit Slot(int bytes):allocation(packets,packets*bytes){}};
      std::vector<Slot*> ring;
      for(int k=0;k<ringSize;k++)ring.push_back(new Slot(bytesPerMicroframe));
      const int64_t totalFrames=expectedFrames>0 ? static_cast<int64_t>(expectedFrames) : n/4;
      const int64_t totalTicks=(totalFrames*8000+rate-1)/rate;
      const int64_t totalUrbs=(totalTicks+packets-1)/packets;
      int64_t tick=0, next=0;
      const int64_t maxPlaybackMs=std::max<int64_t>(900000,totalFrames*1000/rate+60000);
      bool failed=false;int64_t pausedTimeMs=0;
      auto prepare=[&](Slot*slot){
        auto*u=slot->allocation.urb;
        if(!u || !slot->allocation.pcm)return false;
        u->type=USBDEVFS_URB_TYPE_ISO;u->endpoint=static_cast<unsigned char>(endpoint);
        u->flags=USBDEVFS_URB_ISO_ASAP;u->number_of_packets=packets;
        int offset=0;
        const int64_t firstFrame=tick*rate/8000;
        const int64_t afterFrame=(tick+packets)*rate/8000;
        const int64_t readFrames=std::max<int64_t>(0,std::min<int64_t>(totalFrames,afterFrame)-firstFrame);
        std::vector<unsigned char> chunk(static_cast<size_t>(readFrames*4));
        size_t loaded=0;const int64_t waitStart=isoNowMs();
        while(loaded<chunk.size()){
          ssize_t got=pread(pcmFd,chunk.data()+loaded,chunk.size()-loaded,firstFrame*4+loaded);
          if(got<=0){
            if(expectedFrames<=0 || wavStop834.load())return false;
            if(errno!=0 && got<0 && errno!=EINTR)return false;
            // A producer is appending decoded PCM. Never send zeros for missing data.
            if(isoNowMs()-waitStart>15000)return false;
            usleep(2000);continue;
          }
          loaded+=static_cast<size_t>(got);
        }
        for(int k=0;k<packets;k++,tick++){
          const int64_t from=tick*rate/8000;
          const int64_t to=(tick+1)*rate/8000;
          int samples=static_cast<int>(to-from);
          if(samples<0||samples>maxFramesPerMicroframe||samples*8>maxPacket)return false;
          u->iso_frame_desc[k].length=samples*8;
          u->iso_frame_desc[k].actual_length=0;u->iso_frame_desc[k].status=0;
          for(int z=0;z<samples;z++)for(int ch=0;ch<2;ch++){
            int32_t v=0;
            if(from+z<totalFrames){
              size_t at=static_cast<size_t>((from+z-firstFrame)*4+ch*2);
              int16_t sample=static_cast<int16_t>(static_cast<uint16_t>(chunk[at]) | (static_cast<uint16_t>(chunk[at+1])<<8));
              // Unity gain 0 dB: PCM16 samples aligned to signed PCM32. Not source-bit-perfect.
              v=static_cast<int32_t>(sample)*65536;
            }
            uint32_t raw=static_cast<uint32_t>(v);
            for(int b=0;b<4;b++)slot->allocation.pcm[offset++]=static_cast<unsigned char>((raw>>(b*8))&255);
          }
        }
        u->buffer_length=offset;return true;
      };
      while((next<totalUrbs || stats[1]<stats[0]) && isoNowMs()-start-pausedTimeMs<maxPlaybackMs && !wavStop834.load()){
        if(!wavPause850.load())for(Slot*slot:ring){
          if(next>=totalUrbs || slot->pending || failed)continue;
          if(!prepare(slot)){stats[3]=EINVAL;failed=true;break;}
          if(ioctl(fd,USBDEVFS_SUBMITURB,slot->allocation.urb)<0){stats[3]=errno;failed=true;break;}
          slot->pending=true;stats[0]++;next++;
        }
        if(stats[1]>=stats[0]){if(failed)break;if(wavPause850.load()){const int64_t at=isoNowMs();usleep(2500);pausedTimeMs+=isoNowMs()-at;}else usleep(300);continue;}
        usbdevfs_urb*got=nullptr;
        if(ioctl(fd,USBDEVFS_REAPURBNDELAY,&got)<0){
          if(errno==EAGAIN||errno==EINTR){usleep(400);continue;}
          stats[3]=errno;failed=true;break;
        }
        if(!got)continue;
        for(Slot*slot:ring)if(slot->allocation.urb==got){slot->pending=false;break;}
        stats[1]++;if(got->status)stats[4]++;
        for(int q=0;q<got->number_of_packets;q++){
          if(!got->iso_frame_desc[q].status){stats[2]++;stats[6]+=got->iso_frame_desc[q].actual_length;}
          else stats[4]++;
        }
        if(failed)break;
      }
      close(pcmFd);
      stats[7]=wavStop834.load()?1:0;
      if(isoNowMs()-start-pausedTimeMs>=maxPlaybackMs && next<totalUrbs && !stats[3])stats[3]=ETIMEDOUT;
      for(Slot*slot:ring)if(slot->pending)ioctl(fd,USBDEVFS_DISCARDURB,slot->allocation.urb);
      int pending=0;for(Slot*slot:ring)if(slot->pending)pending++;
      const int64_t deadline=isoNowMs()+3000;
      while(pending && isoNowMs()<deadline){
        usbdevfs_urb*got=nullptr;
        if(ioctl(fd,USBDEVFS_REAPURBNDELAY,&got)==0&&got){
          for(Slot*slot:ring)if(slot->pending&&slot->allocation.urb==got){slot->pending=false;pending--;break;}
        }else usleep(1000);
      }
      for(Slot*slot:ring)if(!slot->pending)delete slot;
      if(pending && !stats[3])stats[3]=ETIMEDOUT;
      stats[7]|=(next==totalUrbs && stats[1]==stats[0] && stats[4]==0 && stats[3]==0)?2:0;
    }
    done834:stats[5]=static_cast<jint>(isoNowMs()-start);
    jintArray out=env->NewIntArray(8);if(out)env->SetIntArrayRegion(out,0,8,stats);return out;
}


/* Strict PCM24 packed input path, exact 24-to-32-bit sign-preserving alignment. */
extern "C" JNIEXPORT jintArray JNICALL
Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_sendIsoFile846Pcm24(JNIEnv *env,jclass,jint fd,jint endpoint,jint maxPacket,jint interval,jstring pcmPath,jint rate,jlong expectedFrames){
    jint stats[8]={0,0,0,0,0,0,0,0};
    const int64_t start=isoNowMs();
    if((rate!=44100 && rate!=48000 && rate!=88200 && rate!=96000 && rate!=192000) || fd<0 || endpoint<=0 || endpoint>=128 || maxPacket<48 || interval!=1 || !pcmPath){stats[3]=EINVAL;goto done834;}
    {
      const char* path=env->GetStringUTFChars(pcmPath,nullptr);
      if(!path){stats[3]=ENOMEM;goto done834;}
      int pcmFd=open(path,O_RDONLY|O_CLOEXEC);
      env->ReleaseStringUTFChars(pcmPath,path);
      if(pcmFd<0){stats[3]=errno;goto done834;}
      struct stat st{};
      if(fstat(pcmFd,&st)<0 || (expectedFrames<=0 && (st.st_size<6 || st.st_size%6))){stats[3]=EINVAL;close(pcmFd);goto done834;}
      const int64_t n=st.st_size;
      wavStop834.store(false);wavPause850.store(false);
      constexpr int ringSize=8, packets=32;
      // High-speed USB uses 8000 microframes/s. A stereo PCM32 frame is 8 bytes.
      // Size URBs for the requested rate, not the legacy 44.1/48 kHz ceiling.
      const int maxFramesPerMicroframe=(rate+7999)/8000;
      const int bytesPerMicroframe=maxFramesPerMicroframe*8;
      if(bytesPerMicroframe>maxPacket){stats[3]=EMSGSIZE;goto done834;}
      struct Slot{IsoUrbOwner allocation;bool pending=false;explicit Slot(int bytes):allocation(packets,packets*bytes){}};
      std::vector<Slot*> ring;
      for(int k=0;k<ringSize;k++)ring.push_back(new Slot(bytesPerMicroframe));
      const int64_t totalFrames=expectedFrames>0 ? static_cast<int64_t>(expectedFrames) : n/6;
      const int64_t totalTicks=(totalFrames*8000+rate-1)/rate;
      const int64_t totalUrbs=(totalTicks+packets-1)/packets;
      int64_t tick=0, next=0;
      const int64_t maxPlaybackMs=std::max<int64_t>(900000,totalFrames*1000/rate+60000);
      bool failed=false;int64_t pausedTimeMs=0;
      auto prepare=[&](Slot*slot){
        auto*u=slot->allocation.urb;
        if(!u || !slot->allocation.pcm)return false;
        u->type=USBDEVFS_URB_TYPE_ISO;u->endpoint=static_cast<unsigned char>(endpoint);
        u->flags=USBDEVFS_URB_ISO_ASAP;u->number_of_packets=packets;
        int offset=0;
        const int64_t firstFrame=tick*rate/8000;
        const int64_t afterFrame=(tick+packets)*rate/8000;
        const int64_t readFrames=std::max<int64_t>(0,std::min<int64_t>(totalFrames,afterFrame)-firstFrame);
        std::vector<unsigned char> chunk(static_cast<size_t>(readFrames*6));
        size_t loaded=0;const int64_t waitStart=isoNowMs();
        while(loaded<chunk.size()){
          ssize_t got=pread(pcmFd,chunk.data()+loaded,chunk.size()-loaded,firstFrame*6+loaded);
          if(got<=0){
            if(expectedFrames<=0 || wavStop834.load())return false;
            if(errno!=0 && got<0 && errno!=EINTR)return false;
            // A producer is appending decoded PCM. Never send zeros for missing data.
            if(isoNowMs()-waitStart>15000)return false;
            usleep(2000);continue;
          }
          loaded+=static_cast<size_t>(got);
        }
        for(int k=0;k<packets;k++,tick++){
          const int64_t from=tick*rate/8000;
          const int64_t to=(tick+1)*rate/8000;
          int samples=static_cast<int>(to-from);
          if(samples<0||samples>maxFramesPerMicroframe||samples*8>maxPacket)return false;
          u->iso_frame_desc[k].length=samples*8;
          u->iso_frame_desc[k].actual_length=0;u->iso_frame_desc[k].status=0;
          for(int z=0;z<samples;z++)for(int ch=0;ch<2;ch++){
            int32_t v=0;
            if(from+z<totalFrames){
              size_t at=static_cast<size_t>((from+z-firstFrame)*6+ch*3);
              const uint32_t bits24=static_cast<uint32_t>(chunk[at]) | (static_cast<uint32_t>(chunk[at+1])<<8) | (static_cast<uint32_t>(chunk[at+2])<<16);
              // 24 signed significant bits stored left-aligned in 32-bit USB subslot.
              // Preserve all source bits without scaling, clipping or volume gain.
              v=static_cast<int32_t>(bits24<<8);
            }
            uint32_t raw=static_cast<uint32_t>(v);
            for(int b=0;b<4;b++)slot->allocation.pcm[offset++]=static_cast<unsigned char>((raw>>(b*8))&255);
          }
        }
        u->buffer_length=offset;return true;
      };
      while((next<totalUrbs || stats[1]<stats[0]) && isoNowMs()-start-pausedTimeMs<maxPlaybackMs && !wavStop834.load()){
        if(!wavPause850.load())for(Slot*slot:ring){
          if(next>=totalUrbs || slot->pending || failed)continue;
          if(!prepare(slot)){stats[3]=EINVAL;failed=true;break;}
          if(ioctl(fd,USBDEVFS_SUBMITURB,slot->allocation.urb)<0){stats[3]=errno;failed=true;break;}
          slot->pending=true;stats[0]++;next++;
        }
        if(stats[1]>=stats[0]){if(failed)break;if(wavPause850.load()){const int64_t at=isoNowMs();usleep(2500);pausedTimeMs+=isoNowMs()-at;}else usleep(300);continue;}
        usbdevfs_urb*got=nullptr;
        if(ioctl(fd,USBDEVFS_REAPURBNDELAY,&got)<0){
          if(errno==EAGAIN||errno==EINTR){usleep(400);continue;}
          stats[3]=errno;failed=true;break;
        }
        if(!got)continue;
        for(Slot*slot:ring)if(slot->allocation.urb==got){slot->pending=false;break;}
        stats[1]++;if(got->status)stats[4]++;
        for(int q=0;q<got->number_of_packets;q++){
          if(!got->iso_frame_desc[q].status){stats[2]++;stats[6]+=got->iso_frame_desc[q].actual_length;}
          else stats[4]++;
        }
        if(failed)break;
      }
      close(pcmFd);
      stats[7]=wavStop834.load()?1:0;
      if(isoNowMs()-start-pausedTimeMs>=maxPlaybackMs && next<totalUrbs && !stats[3])stats[3]=ETIMEDOUT;
      for(Slot*slot:ring)if(slot->pending)ioctl(fd,USBDEVFS_DISCARDURB,slot->allocation.urb);
      int pending=0;for(Slot*slot:ring)if(slot->pending)pending++;
      const int64_t deadline=isoNowMs()+3000;
      while(pending && isoNowMs()<deadline){
        usbdevfs_urb*got=nullptr;
        if(ioctl(fd,USBDEVFS_REAPURBNDELAY,&got)==0&&got){
          for(Slot*slot:ring)if(slot->pending&&slot->allocation.urb==got){slot->pending=false;pending--;break;}
        }else usleep(1000);
      }
      for(Slot*slot:ring)if(!slot->pending)delete slot;
      if(pending && !stats[3])stats[3]=ETIMEDOUT;
      stats[7]|=(next==totalUrbs && stats[1]==stats[0] && stats[4]==0 && stats[3]==0)?2:0;
    }
    done834:stats[5]=static_cast<jint>(isoNowMs()-start);
    jintArray out=env->NewIntArray(8);if(out)env->SetIntArrayRegion(out,0,8,stats);return out;
}
