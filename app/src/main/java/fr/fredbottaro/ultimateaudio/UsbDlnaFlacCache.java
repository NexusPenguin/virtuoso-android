package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import java.io.*;
import java.net.*;

/** Download the original FLAC from a DLNA ContentDirectory resource to private cache.
 * No transcode, no resample. Temporary full-file staging is deliberately non-gapless.
 */
final class UsbDlnaFlacCache {
    interface Cancel { boolean requested(); }
    private static final long LIMIT_BYTES=2L*1024*1024*1024;
    private UsbDlnaFlacCache() {}

    /** USB Stitch only: producer downloads into a growing private FLAC.
        The marker is created even after error, so a blocked decoder exits. */
    static final class Growing implements AutoCloseable {
        final File source, completed;
        final Thread producer;
        volatile IOException error;
        volatile boolean cancelled;
        volatile long bytes;
        Growing(Context context,String url,Cancel external) throws IOException {
            source=File.createTempFile("virtuoso-stitch-growing-", ".flac",context.getCacheDir());
            completed=new File(source.getAbsolutePath()+".complete");
            producer=new Thread(()->{
                HttpURLConnection conn=null;
                try {
                    conn=(HttpURLConnection)new URL(url).openConnection();
                    conn.setConnectTimeout(8000);conn.setReadTimeout(15000);
                    conn.setInstanceFollowRedirects(false);
                    conn.setRequestProperty("Accept-Encoding","identity");
                    if(conn.getResponseCode()!=200)throw new IOException("Stitch HTTP "+conn.getResponseCode());
                    long advertised=conn.getContentLengthLong();
                    if(advertised>16L*1024*1024*1024)throw new IOException("Stitch USB >16 Gio (limite de sûreté)");
                    try(InputStream in=new BufferedInputStream(conn.getInputStream());
                        FileOutputStream out=new FileOutputStream(source)){
                        byte[] buffer=new byte[65536];int n;
                        while((n=in.read(buffer))!=-1){
                            if(cancelled||external.requested())throw new IOException("Stitch USB annulé");
                            if(n==0)continue;
                            bytes+=n;
                            if(bytes>16L*1024*1024*1024)throw new IOException("Stitch USB >16 Gio (limite de sûreté)");
                            out.write(buffer,0,n);out.flush();
                        }
                    }
                    if(bytes<42)throw new IOException("Stitch USB tronqué");
                    if(advertised>=0&&bytes!=advertised)throw new IOException("Stitch USB incomplet");
                } catch(Exception e) {
                    error=e instanceof IOException?(IOException)e:new IOException(e);
                } finally {
                    if(conn!=null)conn.disconnect();
                    try {completed.createNewFile();}catch(IOException e){if(error==null)error=e;}
                }
            },"Virtuoso-Stitch-Growing-Download");
            producer.setDaemon(true);producer.start();
        }
        void awaitHeader() throws IOException {
            long until=System.currentTimeMillis()+30000;
            while(source.length()<1024*1024&&producer.isAlive()&&System.currentTimeMillis()<until){
                try{Thread.sleep(20);}catch(InterruptedException e){Thread.currentThread().interrupt();throw new IOException(e);}
            }
            if(error!=null)throw error;
            if(source.length()<42)throw new IOException("En-tête Stitch indisponible");
        }
        @Override public void close(){
            cancelled=true;
            try{producer.join(20000);}catch(InterruptedException e){Thread.currentThread().interrupt();}
            if(!producer.isAlive()){source.delete();completed.delete();}
        }
    }
    static File fetch(Context context,String url,Cancel cancel) throws IOException {
        URL address=new URL(url);
        String scheme=address.getProtocol();
        if(!"http".equalsIgnoreCase(scheme)&&!"https".equalsIgnoreCase(scheme))
            throw new IOException("Seules les URL DLNA HTTP(S) sont prises en charge");
        File target=File.createTempFile("virtuoso-dlna-", ".flac", context.getCacheDir());
        boolean done=false;
        HttpURLConnection conn=null;
        try {
            conn=(HttpURLConnection)address.openConnection();
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(15000);
            conn.setInstanceFollowRedirects(false);
            conn.setRequestProperty("Accept-Encoding","identity");
            conn.setRequestProperty("User-Agent","Virtuoso/0.852");
            int status=conn.getResponseCode();
            if(status!=200)throw new IOException("Serveur DLNA : HTTP "+status);
            long advertised=conn.getContentLengthLong();
            if(advertised>LIMIT_BYTES)throw new IOException("FLAC DLNA trop volumineux");
            try(InputStream in=new BufferedInputStream(conn.getInputStream());
                OutputStream out=new BufferedOutputStream(new FileOutputStream(target))){
                byte[] buffer=new byte[65536];long total=0;int count;
                while((count=in.read(buffer))!=-1){
                    if(cancel.requested())throw new IOException("Chargement DLNA interrompu");
                    if(count==0)continue;
                    total+=count;
                    if(total>LIMIT_BYTES)throw new IOException("FLAC DLNA >2 Gio");
                    out.write(buffer,0,count);
                }
                if(total<42)throw new IOException("Réponse DLNA trop courte pour un FLAC");
            }
            try(InputStream in=new FileInputStream(target)){
                if(in.read()!='f'||in.read()!='L'||in.read()!='a'||in.read()!='C')
                    throw new IOException("Le serveur DLNA n'a pas fourni un FLAC natif");
            }
            done=true;
            return target;
        } finally {
            if(conn!=null)conn.disconnect();
            if(!done && target.exists())target.delete();
        }
    }
}
