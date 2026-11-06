package fr.fredbottaro.ultimateaudio;

import android.media.AudioFormat;
import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.os.Process;
import android.util.Base64;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/**
 * APK_053 — analyse silencieuse d'une piste pour piloter un vrai VU-mètre.
 *
 * La piste n'est jamais jouée par cette classe : MediaExtractor/MediaCodec la
 * décodent en PCM, puis une enveloppe RMS + peak L/R est échantillonnée à 20 Hz (une mesure toutes les 50 ms).
 * Les valeurs sont compactées sur 8 bits et renvoyées en Base64 (4 octets/point).
 */
public final class WaveformAnalyzer {
    private WaveformAnalyzer() {}

    public static String analyzeToJson(String source, int pointsPerSecond) throws Exception {
        if (source == null || source.trim().isEmpty()) throw new IllegalArgumentException("Source audio vide");
        final int hz = Math.max(4, Math.min(20, pointsPerSecond));
        try { Process.setThreadPriority(Process.THREAD_PRIORITY_BACKGROUND); } catch (Throwable ignored) {}

        MediaExtractor extractor = new MediaExtractor();
        MediaCodec codec = null;
        ByteArrayOutputStream packed = new ByteArrayOutputStream(64 * 1024);
        int sampleRate = 44100;
        int channels = 2;
        long durationUs = 0;
        String mime = "";

        try {
            extractor.setDataSource(source);
            int trackIndex = -1;
            MediaFormat inputFormat = null;
            for (int i = 0; i < extractor.getTrackCount(); i++) {
                MediaFormat f = extractor.getTrackFormat(i);
                String m = f.getString(MediaFormat.KEY_MIME);
                if (m != null && m.startsWith("audio/")) {
                    trackIndex = i;
                    inputFormat = f;
                    mime = m;
                    break;
                }
            }
            if (trackIndex < 0 || inputFormat == null) throw new IllegalArgumentException("Aucune piste audio décodable");
            extractor.selectTrack(trackIndex);
            if (inputFormat.containsKey(MediaFormat.KEY_SAMPLE_RATE)) sampleRate = inputFormat.getInteger(MediaFormat.KEY_SAMPLE_RATE);
            if (inputFormat.containsKey(MediaFormat.KEY_CHANNEL_COUNT)) channels = Math.max(1, inputFormat.getInteger(MediaFormat.KEY_CHANNEL_COUNT));
            if (inputFormat.containsKey(MediaFormat.KEY_DURATION)) durationUs = inputFormat.getLong(MediaFormat.KEY_DURATION);

            codec = MediaCodec.createDecoderByType(mime);
            codec.configure(inputFormat, null, null, 0);
            codec.start();

            boolean inputDone = false;
            boolean outputDone = false;
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            int pcmEncoding = AudioFormat.ENCODING_PCM_16BIT;
            int outRate = sampleRate;
            int outChannels = channels;

            long windowFrames = Math.max(1, outRate / hz);
            long inWindow = 0;
            double sumL = 0.0, sumR = 0.0;
            double peakL = 0.0, peakR = 0.0;
            long sampledFrames = 0;

            while (!outputDone) {
                if (!inputDone) {
                    int inIndex = codec.dequeueInputBuffer(10000);
                    if (inIndex >= 0) {
                        ByteBuffer in = codec.getInputBuffer(inIndex);
                        if (in != null) {
                            in.clear();
                            int size = extractor.readSampleData(in, 0);
                            if (size < 0) {
                                codec.queueInputBuffer(inIndex, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                                inputDone = true;
                            } else {
                                long pts = extractor.getSampleTime();
                                codec.queueInputBuffer(inIndex, 0, size, Math.max(0, pts), extractor.getSampleFlags());
                                extractor.advance();
                            }
                        }
                    }
                }

                int outIndex = codec.dequeueOutputBuffer(info, 10000);
                if (outIndex == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    MediaFormat of = codec.getOutputFormat();
                    if (of.containsKey(MediaFormat.KEY_SAMPLE_RATE)) outRate = of.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                    if (of.containsKey(MediaFormat.KEY_CHANNEL_COUNT)) outChannels = Math.max(1, of.getInteger(MediaFormat.KEY_CHANNEL_COUNT));
                    if (of.containsKey(MediaFormat.KEY_PCM_ENCODING)) pcmEncoding = of.getInteger(MediaFormat.KEY_PCM_ENCODING);
                    windowFrames = Math.max(1, outRate / hz);
                } else if (outIndex >= 0) {
                    ByteBuffer out = codec.getOutputBuffer(outIndex);
                    if (out != null && info.size > 0) {
                        out.position(info.offset);
                        out.limit(info.offset + info.size);
                        ByteBuffer b = out.slice().order(ByteOrder.LITTLE_ENDIAN);
                        int bytesPerSample = bytesPerSample(pcmEncoding);
                        int frameBytes = Math.max(bytesPerSample, bytesPerSample * outChannels);
                        int frames = b.remaining() / frameBytes;

                        // Une analyse exhaustive de chaque sample serait coûteuse en 24/96.
                        // 96 à 192 mesures par fenêtre suffisent largement à un VU analogique.
                        int stride = Math.max(1, outRate / (hz * 128));
                        for (int frame = 0; frame < frames; frame++) {
                            if ((frame % stride) == 0) {
                                int base = frame * frameBytes;
                                double l = Math.abs(readSample(b, base, pcmEncoding));
                                double r = outChannels > 1 ? Math.abs(readSample(b, base + bytesPerSample, pcmEncoding)) : l;
                                sumL += l * l; sumR += r * r;
                                if (l > peakL) peakL = l;
                                if (r > peakR) peakR = r;
                                sampledFrames++;
                            }
                            inWindow++;
                            if (inWindow >= windowFrames) {
                                emitPoint(packed, sumL, sumR, peakL, peakR, sampledFrames);
                                inWindow = 0; sumL = sumR = peakL = peakR = 0.0; sampledFrames = 0;
                            }
                        }
                    }
                    outputDone = (info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
                    codec.releaseOutputBuffer(outIndex, false);
                }
            }
            if (inWindow > 0 && sampledFrames > 0) emitPoint(packed, sumL, sumR, peakL, peakR, sampledFrames);

            JSONObject o = new JSONObject();
            o.put("ok", true);
            o.put("hz", hz);
            o.put("points", packed.size() / 4);
            o.put("duration", durationUs > 0 ? durationUs / 1_000_000.0 : (packed.size() / 4.0 / hz));
            o.put("sample_rate", outRate);
            o.put("channels", outChannels);
            o.put("mime", mime);
            o.put("data", Base64.encodeToString(packed.toByteArray(), Base64.NO_WRAP));
            return o.toString();
        } finally {
            try { if (codec != null) { codec.stop(); codec.release(); } } catch (Throwable ignored) {}
            try { extractor.release(); } catch (Throwable ignored) {}
        }
    }

    private static int bytesPerSample(int encoding) {
        if (encoding == AudioFormat.ENCODING_PCM_FLOAT || encoding == AudioFormat.ENCODING_PCM_32BIT) return 4;
        if (encoding == AudioFormat.ENCODING_PCM_24BIT_PACKED) return 3;
        if (encoding == AudioFormat.ENCODING_PCM_8BIT) return 1;
        return 2;
    }

    private static double readSample(ByteBuffer b, int p, int encoding) {
        try {
            if (encoding == AudioFormat.ENCODING_PCM_FLOAT) {
                float v = b.getFloat(p); return Math.max(-1.0, Math.min(1.0, v));
            }
            if (encoding == AudioFormat.ENCODING_PCM_32BIT) return b.getInt(p) / 2147483648.0;
            if (encoding == AudioFormat.ENCODING_PCM_24BIT_PACKED) {
                int x = (b.get(p) & 0xff) | ((b.get(p + 1) & 0xff) << 8) | ((b.get(p + 2) & 0xff) << 16);
                if ((x & 0x800000) != 0) x |= 0xff000000;
                return x / 8388608.0;
            }
            if (encoding == AudioFormat.ENCODING_PCM_8BIT) return ((b.get(p) & 0xff) - 128) / 128.0;
            return b.getShort(p) / 32768.0;
        } catch (Throwable e) { return 0.0; }
    }

    private static void emitPoint(ByteArrayOutputStream out, double sumL, double sumR,
                                  double peakL, double peakR, long n) {
        double rmsL = n > 0 ? Math.sqrt(sumL / n) : 0.0;
        double rmsR = n > 0 ? Math.sqrt(sumR / n) : 0.0;
        out.write(levelByte(rmsL)); out.write(levelByte(rmsR));
        out.write(levelByte(peakL)); out.write(levelByte(peakR));
    }

    /** Convertit une amplitude linéaire en 0..255 sur une plage -60..0 dBFS. */
    private static int levelByte(double amp) {
        double a = Math.max(1.0e-6, Math.min(1.0, amp));
        double db = 20.0 * Math.log10(a);
        double norm = (Math.max(-60.0, Math.min(0.0, db)) + 60.0) / 60.0;
        return (int)Math.round(norm * 255.0);
    }
}
