package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.AudioFormat;
import android.net.Uri;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.File;
import java.io.InputStream;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.nio.ByteBuffer;

/** Decode FLAC through Android's decoder into stereo 16-bit PCM at 44.1 kHz.
 *  This is a deliberately bounded experimental path, not a bit-perfect claim.
 */
final class UsbFlacDecoder {
    private static final int MAX_PCM_BYTES = 96 * 1024 * 1024;
    private UsbFlacDecoder() {}
    static byte[] decode(Context context, Uri uri) throws Exception {return decode(context,uri,44100);}
    static byte[] decode(Context context, Uri uri, int expectedRate) throws Exception {
        if(expectedRate!=44100 && expectedRate!=48000 && expectedRate!=88200 && expectedRate!=96000 && expectedRate!=192000) throw new IOException("Fréquence non prise en charge: "+expectedRate);
        MediaExtractor extractor = new MediaExtractor();
        MediaCodec codec = null;
        File staging = null;
        try {
            // A Storage Access Framework content:// URI may not provide a seekable
            // descriptor to MediaExtractor. Stage compressed bytes privately first.
            staging = File.createTempFile("virtuoso-flac-", ".flac", context.getCacheDir());
            long copied = 0;
            byte[] head = new byte[4];
            int headCount = 0;
            try (InputStream in = context.getContentResolver().openInputStream(uri);
                 FileOutputStream out = new FileOutputStream(staging)) {
                if (in == null) throw new IOException("FLAC : impossible d'ouvrir l'URI Android");
                byte[] block = new byte[64 * 1024];
                int count;
                while ((count = in.read(block)) != -1) {
                    if (count == 0) continue;
                    for (int i = 0; i < count && headCount < 4; ++i) head[headCount++] = block[i];
                    copied += count;
                    if (copied > 96L * 1024 * 1024)
                        throw new IOException("FLAC compressé >96 Mio : limite du test");
                    out.write(block, 0, count);
                }
            }
            if (headCount < 4 || head[0] != 'f' || head[1] != 'L' || head[2] != 'a' || head[3] != 'C')
                throw new IOException("Fichier sélectionné sans signature FLAC (fLaC), taille=" + copied);
            extractor.setDataSource(staging.getAbsolutePath());
            int track = -1;
            boolean extractorAlreadyPcm = false;
            MediaFormat format = null;
            ArrayList<String> tracks = new ArrayList<>();
            for (int i=0;i<extractor.getTrackCount();i++) {
                MediaFormat candidate=extractor.getTrackFormat(i);
                String mime=candidate.containsKey(MediaFormat.KEY_MIME)
                    ? candidate.getString(MediaFormat.KEY_MIME) : "<absent>";
                tracks.add(i + ":" + mime);
                if (mime != null && (mime.equalsIgnoreCase("audio/flac") ||
                    mime.equalsIgnoreCase("audio/x-flac") || mime.equalsIgnoreCase("audio/raw"))) {
                    track=i;format=candidate;
                    extractorAlreadyPcm = mime.equalsIgnoreCase("audio/raw");
                    break;
                }
            }
            if(track<0 || format==null)
                throw new IOException("MediaExtractor ne reconnaît pas le flux FLAC; pistes=" + tracks
                    + ", fichier=" + copied + " octets, signature=fLaC");
            if (!format.containsKey(MediaFormat.KEY_SAMPLE_RATE) ||
                !format.containsKey(MediaFormat.KEY_CHANNEL_COUNT))
                throw new IOException("Format FLAC sans fréquence/canaux : " + format);
            if(format.getInteger(MediaFormat.KEY_SAMPLE_RATE)!=expectedRate ||
               format.getInteger(MediaFormat.KEY_CHANNEL_COUNT)!=2)
                throw new IOException("Test FLAC limité à fréquence demandée ("+expectedRate+") stéréo ; format=" + format);
            extractor.selectTrack(track);
            // Sur certaines versions d'Android, l'extracteur FLAC décode déjà
            // et expose audio/raw. Ne surtout pas soumettre ce PCM à MediaCodec FLAC.
            if (extractorAlreadyPcm) {
                int encoding = format.containsKey(MediaFormat.KEY_PCM_ENCODING)
                    ? format.getInteger(MediaFormat.KEY_PCM_ENCODING)
                    : AudioFormat.ENCODING_PCM_16BIT; // défaut de MediaFormat audio/raw
                if (encoding != AudioFormat.ENCODING_PCM_16BIT)
                    throw new IOException("FLAC audio/raw non PCM16 : " + format);
                ByteArrayOutputStream pcm = new ByteArrayOutputStream();
                int samples = 0;
                ByteBuffer sample = ByteBuffer.allocateDirect(256 * 1024);
                while (true) {
                    sample.clear();
                    int n = extractor.readSampleData(sample, 0);
                    if (n < 0) break;
                    if (n == 0) {
                        if (!extractor.advance()) break;
                        continue;
                    }
                    if ((long) pcm.size() + n > MAX_PCM_BYTES)
                        throw new IOException("PCM extrait >96 Mio : essai limité");
                    sample.position(0);
                    sample.limit(n);
                    byte[] block = new byte[n];
                    sample.get(block);
                    pcm.write(block);
                    samples++;
                    if (!extractor.advance()) break;
                }
                byte[] result = pcm.toByteArray();
                if (samples == 0 || result.length == 0 || (result.length % 4) != 0)
                    throw new IOException("FLAC audio/raw : PCM stéréo incomplet; octets=" + result.length
                        + ", échantillons=" + samples + ", format=" + format);
                return result;
            }
            codec=MediaCodec.createDecoderByType("audio/flac");
            // Configure from original format, so decoder gets all codec-specific metadata.
            format.setInteger(MediaFormat.KEY_PCM_ENCODING, AudioFormat.ENCODING_PCM_16BIT);
            codec.configure(format,null,null,0);
            codec.start();
            ByteArrayOutputStream pcm = new ByteArrayOutputStream();
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            boolean inputEnded=false,outputEnded=false;
            int idle=0;
            while(!outputEnded) {
                if(!inputEnded) {
                    int input=codec.dequeueInputBuffer(10000);
                    if(input>=0) {
                        ByteBuffer buffer=codec.getInputBuffer(input);
                        if(buffer==null)throw new IOException("Buffer FLAC indisponible");
                        buffer.clear();
                        int n=extractor.readSampleData(buffer,0);
                        if(n<0) {
                            codec.queueInputBuffer(input,0,0,0,MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                            inputEnded=true;
                        } else {
                            codec.queueInputBuffer(input,0,n,extractor.getSampleTime(),0);
                            extractor.advance();
                        }
                    }
                }
                int out=codec.dequeueOutputBuffer(info,10000);
                if(out==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    MediaFormat decoded=codec.getOutputFormat();
                    int encoding=decoded.containsKey(MediaFormat.KEY_PCM_ENCODING)
                        ? decoded.getInteger(MediaFormat.KEY_PCM_ENCODING):AudioFormat.ENCODING_PCM_16BIT;
                    if(decoded.getInteger(MediaFormat.KEY_SAMPLE_RATE)!=expectedRate ||
                       decoded.getInteger(MediaFormat.KEY_CHANNEL_COUNT)!=2 ||
                       encoding!=AudioFormat.ENCODING_PCM_16BIT)
                        throw new IOException("Sortie du décodeur non PCM16 stéréo fréquence demandée ("+expectedRate+") : "+decoded);
                } else if(out>=0) {
                    ByteBuffer decoded=codec.getOutputBuffer(out);
                    if(info.size>0) {
                        if(decoded==null)throw new IOException("Sortie FLAC vide");
                        if((long)pcm.size()+info.size>MAX_PCM_BYTES)
                            throw new IOException("FLAC décodé >96 Mio : essai limité, fichier trop long");
                        decoded.position(info.offset);decoded.limit(info.offset+info.size);
                        byte[] block=new byte[info.size];decoded.get(block);pcm.write(block);
                    }
                    outputEnded=(info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0;
                    codec.releaseOutputBuffer(out,false);
                    idle=0;
                } else if(++idle>3000)throw new IOException("Décodage FLAC bloqué (timeout)");
            }
            byte[] result=pcm.toByteArray();
            if(result.length==0 || (result.length%4)!=0)
                throw new IOException("FLAC décodé vide ou PCM stéréo incomplet");
            return result;
        } finally {
            if(codec!=null) {try{codec.stop();}catch(Exception ignored){} codec.release();}
            extractor.release();
            if (staging != null && staging.exists() && !staging.delete())
                android.util.Log.w("VirtuosoFLAC", "Fichier temporaire non supprimé : " + staging.getName());
        }
    }
    /** All FLAC 16-bit tracks use the same native dr_flac decoder as 24-bit tracks. */
    static File decodeToPcmFile(Context context, Uri uri, int expectedRate) throws Exception {
        return decodeNativeToPcmFile(context, uri, expectedRate, 16);
    }
    /** Native 24-bit FLAC path. Android MediaCodec cannot truncate these samples. */
    static File decodeToPcm24File(Context context, Uri uri, int expectedRate) throws Exception {
        return decodeNativeToPcmFile(context, uri, expectedRate, 24);
    }

    /** File-backed native decoding keeps memory bounded and SAF paths private. */
    private static File decodeNativeToPcmFile(Context context, Uri uri, int expectedRate, int bits) throws Exception {
        if(expectedRate!=44100 && expectedRate!=48000 && expectedRate!=88200 &&
           expectedRate!=96000 && expectedRate!=192000)
            throw new IOException("Fréquence non prise en charge : "+expectedRate);
        File source = File.createTempFile("virtuoso-native-flac-", ".flac", context.getCacheDir());
        File target = File.createTempFile("virtuoso-native-pcm-", ".raw", context.getCacheDir());
        boolean success=false;
        try {
            try(InputStream in=context.getContentResolver().openInputStream(uri);
                FileOutputStream out=new FileOutputStream(source)) {
                if(in==null) throw new IOException("Impossible d'ouvrir le fichier FLAC");
                byte[] buf=new byte[65536]; int n;
                while((n=in.read(buf))!=-1) if(n>0) out.write(buf,0,n);
            }
            int[] result=bits==24
                ? UsbNativePcm.decodeFlac24(source.getAbsolutePath(),target.getAbsolutePath(),expectedRate)
                : UsbNativePcm.decodeFlac16(source.getAbsolutePath(),target.getAbsolutePath(),expectedRate);
            if(result==null || result.length<4)
                throw new IOException("Décodeur FLAC natif indisponible");
            if(result[0]!=1)
                throw new IOException("FLAC natif : code="+result[0]+", fréquence="+result[1]
                    +", bits="+result[2]+", canaux="+result[3]);
            if(result[2]!=bits || result[3]!=2 || result[1]!=expectedRate)
                throw new IOException("Résolution FLAC non conforme à la lecture demandée");
            int frameBytes=(bits/8)*2;
            if(target.length()==0 || target.length()%frameBytes!=0)
                throw new IOException("PCM natif vide ou trames incomplètes");
            success=true;
            return target;
        } finally {
            if(!source.delete()) android.util.Log.w("VirtuosoFLAC", "Nettoyage FLAC temporaire différé");
            if(!success) target.delete();
        }
    }
    /** 0.855 experimental: producer writes PCM while the USB consumer reads it. */
    static final class ProgressivePcm implements AutoCloseable {
        final File source, pcm;
        final long totalFrames;
        final Thread producer;
        volatile int[] result;
        volatile Throwable error;
        ProgressivePcm(File source,File pcm,long totalFrames,int bits,int rate,File completed){
            this.source=source;this.pcm=pcm;this.totalFrames=totalFrames;
            producer=new Thread(()->{
                try {
                    result=UsbNativePcm.decodeFlacGrowing(source.getAbsolutePath(),pcm.getAbsolutePath(),
                        completed.getAbsolutePath(),rate,bits);
                    if(result==null||result.length<1||result[0]!=1)
                        error=new IOException("Décodage Stitch progressif échoué : "+java.util.Arrays.toString(result));
                }catch(Throwable t){error=t;}
            },"Virtuoso-Stitch-Decoder-0.961-4");
            producer.setDaemon(true);producer.start();
        }
        ProgressivePcm(File source,File pcm,long totalFrames,int bits,int rate){
            this.source=source;this.pcm=pcm;this.totalFrames=totalFrames;
            producer=new Thread(()->{
                try {
                    result=bits==24 ? UsbNativePcm.decodeFlac24(source.getAbsolutePath(),pcm.getAbsolutePath(),rate)
                                    : UsbNativePcm.decodeFlac16(source.getAbsolutePath(),pcm.getAbsolutePath(),rate);
                    if(result==null||result.length<1||result[0]!=1)
                        error=new IOException("Décodage progressif FLAC échoué : "+java.util.Arrays.toString(result));
                }catch(Throwable t){error=t;}
            },"Virtuoso-FLAC-0.855");
            producer.start();
        }
        void awaitPrebuffer(int rate,int bits) throws Exception {
            long need=(long)rate*2*(bits/8); // 1 second of decoded stereo PCM
            long deadline=System.currentTimeMillis()+20000;
            while(pcm.length()<need && producer.isAlive() && System.currentTimeMillis()<deadline)
                Thread.sleep(10);
            if(error!=null)throw new IOException("Producteur FLAC",error);
            if(pcm.length()<need && producer.isAlive())throw new IOException("Prébuffer FLAC : délai dépassé");
            if(!producer.isAlive() && (result==null||result[0]!=1))throw new IOException("FLAC incomplet",error);
        }
        void awaitCompletion() throws Exception {
            producer.join();
            if(error!=null)throw new IOException("FLAC non intégral",error);
        }
        @Override public void close(){
            // Never delete files still in use by a native decoder.
            try{producer.join(30000);}catch(InterruptedException e){Thread.currentThread().interrupt();}
            if(!producer.isAlive()){source.delete();pcm.delete();}
            else android.util.Log.e("VirtuosoFLAC","Producteur toujours actif ; fichiers conservés pour éviter une suppression dangereuse");
        }
    }
    static ProgressivePcm startProgressiveGrowing(Context context,File source,File completed,
                                                       int expectedRate,int bits) throws Exception {
        long[] info=UsbNativePcm.flacInfo(source.getAbsolutePath());
        if(info==null||info.length!=4||info[0]!=expectedRate||info[1]!=bits||
           info[2]!=2||info[3]<=0)
            throw new IOException("STREAMINFO Stitch incomplet ou format inattendu");
        File pcm=File.createTempFile("virtuoso-stitch-pcm-", ".raw",context.getCacheDir());
        ProgressivePcm progress=new ProgressivePcm(source,pcm,info[3],bits,expectedRate,completed);
        try{progress.awaitPrebuffer(expectedRate,bits);}
        catch(Exception e){progress.close();throw e;}
        return progress;
    }
    static ProgressivePcm startProgressive(Context context, Uri uri, int expectedRate, int bits) throws Exception {
        File source=File.createTempFile("virtuoso-flac-progressive-",".flac",context.getCacheDir());
        File target=File.createTempFile("virtuoso-pcm-progressive-",".raw",context.getCacheDir());
        try{
            // Remaining cost: full source staging for SAF/SMB/DLNA URIs.
            try(InputStream in=context.getContentResolver().openInputStream(uri);
                FileOutputStream out=new FileOutputStream(source)){
                if(in==null)throw new IOException("FLAC source indisponible");
                byte[] buffer=new byte[65536];int n;
                while((n=in.read(buffer))!=-1)if(n>0)out.write(buffer,0,n);
            }
            long[] info=UsbNativePcm.flacInfo(source.getAbsolutePath());
            if(info==null||info.length!=4||info[0]!=expectedRate||info[1]!=bits||info[2]!=2||info[3]<=0)
                throw new IOException("Métadonnées FLAC non compatibles ou durée inconnue");
            ProgressivePcm progress=new ProgressivePcm(source,target,info[3],bits,expectedRate);
            try { progress.awaitPrebuffer(expectedRate,bits); }
            catch(Exception e){progress.close();throw e;}
            return progress;
        }catch(Exception e){
            // The decoder may already be running. Do not unlink files used by native code.
            // In a failed prebuffer path, await the producer exit before cleanup.
            // startProgressive performs this final cleanup in its owning catch path.
            source.delete();target.delete();throw e;
        }
    }

}
