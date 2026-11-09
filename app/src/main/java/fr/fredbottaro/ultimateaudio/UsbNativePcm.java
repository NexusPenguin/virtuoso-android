package fr.fredbottaro.ultimateaudio;
/** Native packetization feasibility probe. Absolutely no USB packets are sent. */
public final class UsbNativePcm {
    private static final boolean LOADED;
    static { boolean loaded=false; try {System.loadLibrary("virtuoso_usb"); loaded=true;} catch(Throwable ignored) {} LOADED=loaded; }
    private UsbNativePcm() {}
    private static native long[] flacInfoNative(String inputPath);
    public static long[] flacInfo(String path){return LOADED ? flacInfoNative(path) : null;}
    private static native int[] decodeFlacGrowingNative(String inputPath,String outputPath,String completionMarker,int expectedRate,int bits);
    public static int[] decodeFlacGrowing(String input,String output,String marker,int rate,int bits){
        return LOADED ? decodeFlacGrowingNative(input,output,marker,rate,bits) : null;
    }
    private static native int[] decodeFlac24Native(String inputPath, String outputPath, int expectedRate);
    private static native int[] decodeFlac16Native(String inputPath, String outputPath, int expectedRate);
    public static int[] decodeFlac16(String inputPath, String outputPath, int expectedRate) {
        return LOADED ? decodeFlac16Native(inputPath, outputPath, expectedRate) : null;
    }
    public static int[] decodeFlac24(String inputPath, String outputPath, int expectedRate) {
        return LOADED ? decodeFlac24Native(inputPath, outputPath, expectedRate) : null;
    }
    private static native int[] packetPlan(int rate, int channels, int bytesPerSample, int intervalsPerSecond);
    private static native int[] usbfsCapabilities(int fd);
    private static native int[] isoUrbAllocationProbe(int endpoint, int maxPacketBytes, int[] packets, byte[] audio);
    private static native int[] isoUrbPreflight(int endpoint, int maxPacketBytes, int[] packets, int actualPcmBytes);
    private static native int[] sendIsoTone833(int fd, int endpoint, int maxPacket, int interval);
    private static native int[] sendIsoWav834(int fd,int endpoint,int maxPacket,int interval,byte[] pcm16,int rate);
    private static native void stopIsoWav834();
    private static native void pauseIso850(boolean paused);
    public static void pausePlayback(boolean paused){if(LOADED)pauseIso850(paused);}
    private static native int[] sendIsoFile844(int fd,int endpoint,int maxPacket,int interval,String pcmPath,int rate,long expectedFrames);
    private static native int[] sendIsoFile846Pcm24(int fd,int endpoint,int maxPacket,int interval,String pcmPath,int rate,long expectedFrames);
    public static int[] playPcm24File(int fd,int endpoint,int maxPacket,int interval,String path,int rate,long totalFrames){return LOADED ? sendIsoFile846Pcm24(fd,endpoint,maxPacket,interval,path,rate,totalFrames) : null;}
    public static int[] playPcmFile(int fd,int endpoint,int maxPacket,int interval,String path,int rate,long totalFrames){return LOADED ? sendIsoFile844(fd,endpoint,maxPacket,interval,path,rate,totalFrames) : null;}
    public static int[] playWav(int fd,int endpoint,int maxPacket,int interval,byte[] pcm) {
        return playWavRate(fd,endpoint,maxPacket,interval,pcm,44100);
    }
    public static int[] playWavRate(int fd,int endpoint,int maxPacket,int interval,byte[] pcm,int rate) {
        return LOADED ? sendIsoWav834(fd,endpoint,maxPacket,interval,pcm,rate) : null;
    }
    public static void stopWav(){if(LOADED)stopIsoWav834();}
    public static int[] experimentalTone(int fd, int endpoint, int maxPacket, int interval) {
        return LOADED ? sendIsoTone833(fd,endpoint,maxPacket,interval) : null;
    }
    public static int[] inspectIsoSchedule(int endpoint, int maxPacketBytes, int[] packets, int bytes) {
        return LOADED ? isoUrbPreflight(endpoint, maxPacketBytes, packets, bytes) : null;
    }
    public static int[] inspectIsoAllocation(int endpoint, int maxPacketBytes, int[] packets, byte[] audio) {
        return LOADED ? isoUrbAllocationProbe(endpoint, maxPacketBytes, packets, audio) : null;
    }
    public static int[] inspectUsbfs(int fd) { return LOADED ? usbfsCapabilities(fd) : null; }
    private static native int[] pcm24IntegritySelfTest();
    /** Known-vector native packer test; not a test of the music decoder or USB DAC. */
    public static int[] verifyPcm24Packing() { return LOADED ? pcm24IntegritySelfTest() : null; }
    public static boolean available() { return LOADED; }
    public static int[] plan(int rate, int channels, int sampleBytes, int intervals) {
        return LOADED ? packetPlan(rate,channels,sampleBytes,intervals) : null;
    }
}
