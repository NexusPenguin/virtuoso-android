package fr.fredbottaro.ultimateaudio;

import android.app.Activity;
import android.content.Intent;
import android.content.Context;
import android.net.Uri;
import android.database.Cursor;
import android.provider.OpenableColumns;
import java.io.*;
import java.nio.*;
import org.json.JSONObject;
import org.json.JSONArray;
import android.media.MediaMetadataRetriever;

public final class UsbMusicFile {
    public static final int PICK_WAV = 4834;
    public static final int PICK_ALBUM = 4839;
    private static volatile java.util.List<Uri> albumTracks = java.util.Collections.emptyList();
    private static volatile java.util.List<String> albumNames = java.util.Collections.emptyList();
    private static volatile Uri selected;
    private static final String PREFS="virtuoso_usb_diagnostic";
    private static final String LAST_ALBUM="last_album_tree";
    public static Uri selectedUri(){return selected;}
    public static boolean isFlac(Context c, Uri u){String n=name(c,u);return n!=null && n.toLowerCase(java.util.Locale.ROOT).endsWith(".flac");}
    private static volatile Activity activity;
    public static void initialize(Activity a){activity=a;restoreAlbum(a);}
    public static void restoreAlbum(Context context){
        String stored=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE).getString(LAST_ALBUM,"");
        if(stored.isEmpty())return;
        Uri tree=Uri.parse(stored);
        boolean granted=false;
        for(android.content.UriPermission p:context.getContentResolver().getPersistedUriPermissions()){
            if(tree.equals(p.getUri()) && p.isReadPermission()){granted=true;break;}
        }
        if(!granted){albumError="Autorisation du dossier expirée : choisis-le à nouveau";return;}
        indexAlbum(context,tree);
    }
    public static void choose(){Activity a=activity;if(a==null)throw new IllegalStateException("Activité Android indisponible");a.runOnUiThread(()->choose(a));}
    private UsbMusicFile() {}
    public static void choose(Activity activity) {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.setType("audio/*"); intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        activity.startActivityForResult(intent,PICK_WAV);
    }
    public static void chooseAlbum(){Activity a=activity;if(a==null)throw new IllegalStateException("Activité Android indisponible");a.runOnUiThread(()->{
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        a.startActivityForResult(i,PICK_ALBUM);
    });}
    public static void selectedAlbum(Context context,int result,Intent intent){
        if(result!=Activity.RESULT_OK || intent==null || intent.getData()==null)return;
        Uri tree=intent.getData();
        try{context.getContentResolver().takePersistableUriPermission(tree,Intent.FLAG_GRANT_READ_URI_PERMISSION);}catch(Exception ignored){}
        context.getSharedPreferences(PREFS,Context.MODE_PRIVATE).edit().putString(LAST_ALBUM,tree.toString()).apply();
        indexAlbum(context,tree);
    }
    private static void indexAlbum(Context context,Uri tree){
        java.util.ArrayList<String> names=new java.util.ArrayList<>();
        java.util.ArrayList<Uri> uris=new java.util.ArrayList<>();
        try{
            String parent=android.provider.DocumentsContract.getTreeDocumentId(tree);
            Uri children=android.provider.DocumentsContract.buildChildDocumentsUriUsingTree(tree,parent);
            String[] projection={android.provider.DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                android.provider.DocumentsContract.Document.COLUMN_MIME_TYPE};
            try(Cursor c=context.getContentResolver().query(children,projection,null,null,null)){
                if(c==null)throw new IOException("Dossier non accessible");
                while(c.moveToNext()){
                    String id=c.getString(0), label=c.getString(1), mime=c.getString(2);
                    if(label==null || id==null || android.provider.DocumentsContract.Document.MIME_TYPE_DIR.equals(mime))continue;
                    String lower=label.toLowerCase(java.util.Locale.ROOT);
                    if(!lower.endsWith(".flac") && !lower.endsWith(".wav"))continue;
                    names.add(label);
                    uris.add(android.provider.DocumentsContract.buildDocumentUriUsingTree(tree,id));
                }
            }
            java.util.ArrayList<Integer> order=new java.util.ArrayList<>();for(int k=0;k<names.size();k++)order.add(k);
            order.sort((a,b)->{int n=String.CASE_INSENSITIVE_ORDER.compare(names.get(a),names.get(b));return n!=0?n:names.get(a).compareTo(names.get(b));});
            java.util.ArrayList<String> sortedNames=new java.util.ArrayList<>();java.util.ArrayList<Uri> sortedUris=new java.util.ArrayList<>();
            for(Integer index:order){sortedNames.add(names.get(index));sortedUris.add(uris.get(index));}
            albumNames=java.util.Collections.unmodifiableList(sortedNames);
            albumTracks=java.util.Collections.unmodifiableList(sortedUris);
            albumError="";
        }catch(Exception e){albumTracks=java.util.Collections.emptyList();albumNames=java.util.Collections.emptyList();albumError=e.toString();}
    }
    private static volatile String albumError="";
    public static String albumFormats(Context context){
      try{
        JSONArray items=new JSONArray();
        java.util.List<Uri> tracks=albumTracks;
        java.util.List<String> names=albumNames;
        for(int i=0;i<tracks.size();i++){
            MediaMetadataRetriever mmr=new MediaMetadataRetriever();
            try{
                Uri u=tracks.get(i);mmr.setDataSource(context,u);
                String rate=mmr.extractMetadata(MediaMetadataRetriever.METADATA_KEY_SAMPLERATE);
                String bits=null;
                // Android's MediaMetadataRetriever does not reliably expose FLAC bit depth.
                // Read lossless FLAC STREAMINFO instead of inventing a 16/24-bit value.
                if(names.get(i).toLowerCase(java.util.Locale.ROOT).endsWith(".flac")){
                    try(InputStream input=context.getContentResolver().openInputStream(u)){
                        byte[] header=new byte[42];int off=0;
                        while(off<header.length){int n=input.read(header,off,header.length-off);if(n<0)break;off+=n;}
                        if(off>=42 && header[0]=='f'&&header[1]=='L'&&header[2]=='a'&&header[3]=='C'
                            && (header[4]&127)==0 && ((header[5]&255)<<16 | (header[6]&255)<<8 | (header[7]&255))==34){
                            long packed=0;for(int k=18;k<26;k++)packed=(packed<<8)|(header[k]&255L);
                            int flacRate=(int)((packed>>>44)&0xfffff);
                            int flacBits=(int)(((packed>>>36)&31)+1);
                            if(flacRate>0)rate=Integer.toString(flacRate);
                            bits=Integer.toString(flacBits);
                        }
                    }catch(Exception ignored){}
                }
                items.put(new JSONObject().put("name",names.get(i)).put("rate_hz",rate==null?JSONObject.NULL:Integer.parseInt(rate))
                    .put("bits",bits==null?JSONObject.NULL:Integer.parseInt(bits)));
            }catch(Exception ex){items.put(new JSONObject().put("name",names.get(i)).put("error","Format non lisible"));}
            finally{try{mmr.release();}catch(Exception ignored){}}
        }
        return new JSONObject().put("ok",true).put("count",tracks.size()).put("files",items).toString();
      }catch(Exception e){return "{\"ok\":false,\"error\":\"Analyse indisponible\"}";}
    }
    /** FLAC STREAMINFO source rate, bit depth and channels (no guesswork). */
    public static int[] inspectFlac(Context context, Uri uri) throws Exception {
        try(InputStream in=context.getContentResolver().openInputStream(uri)){
            if(in==null)throw new IOException("Fichier FLAC inaccessible");
            byte[] header=new byte[42];int read=0;
            while(read<header.length){int n=in.read(header,read,header.length-read);if(n<0)break;read+=n;}
            int blockLength=((header[5]&255)<<16)|((header[6]&255)<<8)|(header[7]&255);
            if(read!=42 || header[0]!='f'||header[1]!='L'||header[2]!='a'||header[3]!='C'
                || (header[4]&127)!=0 || blockLength!=34)
                throw new IOException("En-tête FLAC STREAMINFO absent");
            long packed=0;for(int k=18;k<26;k++)packed=(packed<<8)|(header[k]&255L);
            int rate=(int)((packed>>>44)&0xfffff);
            int channels=(int)(((packed>>>41)&7)+1);
            int bits=(int)(((packed>>>36)&31)+1);
            if(channels!=2 || (bits!=16&&bits!=24) ||
                (rate!=44100&&rate!=48000&&rate!=88200&&rate!=96000&&rate!=192000))
                throw new IOException("FLAC non pris en charge : "+channels+" canal(aux), "+bits+" bits, "+rate+" Hz");
            return new int[]{rate,bits,channels};
        }
    }
    public static java.util.List<Uri> albumTracks(){return albumTracks;}
    public static java.util.List<String> albumNames(){return albumNames;}
    public static String albumError(){return albumError;}
    public static String albumStatus(){
        try{return new JSONObject().put("ok",albumError.isEmpty()).put("count",albumTracks.size())
            .put("error",albumError).put("first",albumNames.isEmpty()?"":albumNames.get(0)).toString();}
        catch(Exception e){return "{\"ok\":false}";}
    }
    public static void selected(Context context,int result,Intent intent) {
        if(result!=Activity.RESULT_OK || intent==null || intent.getData()==null)return;
        Uri u=intent.getData();
        try {context.getContentResolver().takePersistableUriPermission(u,Intent.FLAG_GRANT_READ_URI_PERMISSION);}catch(Exception ignored){}
        selected=u;
    }
    private static String name(Context c, Uri uri) {
        try(Cursor q=c.getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)) {
            if(q!=null && q.moveToFirst())return q.getString(0);
        } catch(Exception ignored) {} return uri.getLastPathSegment();
    }
    public static String status(Context context) {
        try {return new JSONObject().put("ok",true).put("selected",selected!=null).put("name",selected==null?"":name(context,selected)).toString();}
        catch(Exception e){return "{\"ok\":false}";}
    }
    private static int le16(byte[] a,int n){return (a[n]&255)|((a[n+1]&255)<<8);}
    private static int le32(byte[] a,int n){return (a[n]&255)|((a[n+1]&255)<<8)|((a[n+2]&255)<<16)|((a[n+3]&255)<<24);}
    // Resolve the selected audio file: Android MediaCodec handles FLAC, while
    // the existing strict WAV parser remains unchanged.
    public static byte[] readMusicPcm16(Context context) throws Exception {
        return readMusicPcm16(context,selected);
    }
    public static byte[] readMusicPcm16(Context context,Uri u) throws Exception {return readMusicPcm16(context,u,44100);}
    public static byte[] readMusicPcm16(Context context,Uri u,int rate) throws Exception {
        if(u==null)throw new IOException("Aucun fichier choisi");
        String filename=name(context,u);
        if(filename!=null && filename.toLowerCase(java.util.Locale.ROOT).endsWith(".flac"))
            return UsbFlacDecoder.decode(context,u,rate);
        if(rate!=44100)throw new IOException("Album haute fréquence : choisir des FLAC (WAV haute fréquence non pris en charge)");
        return readPcm16(context,u);
    }
    public static String selectedFormat(Context context) {
        Uri u=selected;String n=u==null?"":name(context,u);
        return n!=null && n.toLowerCase(java.util.Locale.ROOT).endsWith(".flac")?"FLAC":"WAV";
    }
    // Full-length bounded WAV read. PCM signed 16-bit / stereo / 44.1 kHz only.
    // Reject anything uncertain rather than silently resample.
    public static byte[] readPcm16(Context context) throws Exception {return readPcm16(context,selected);}
    public static byte[] readPcm16(Context context,Uri u) throws Exception {
        if(u==null)throw new IOException("Aucun fichier choisi");
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        try(InputStream in=context.getContentResolver().openInputStream(u)) {
            if(in==null)throw new IOException("Impossible d'ouvrir le WAV");
            byte[] chunk=new byte[65536];int n;
            while((n=in.read(chunk))>=0){if(n==0)continue;if(out.size()+n>96*1024*1024)throw new IOException("Fichier >96 Mio : test refuse");out.write(chunk,0,n);}
        }
        byte[] src=out.toByteArray();
        if(src.length<44 || !match(src,0,"RIFF") || !match(src,8,"WAVE"))throw new IOException("Format WAV RIFF requis");
        int pos=12;boolean fmt=false;int dataOffset=-1,dataSize=0;
        while(pos+8<=src.length) {
            long len=Integer.toUnsignedLong(le32(src,pos+4));long end=(long)pos+8+len;
            if(end>src.length)throw new IOException("WAV tronqué");
            if(match(src,pos,"fmt ")){
                if(len<16 || le16(src,pos+8)!=1 || le16(src,pos+10)!=2 || le32(src,pos+12)!=44100 || le16(src,pos+22)!=16 || le16(src,pos+20)!=4)throw new IOException("Essai limité au WAV PCM 16 bits stéréo 44,1 kHz");
                fmt=true;
            } else if(match(src,pos,"data") && dataOffset<0){dataOffset=pos+8;dataSize=(int)len;}
            pos=(int)(end+(len&1));
        }
        if(!fmt || dataOffset<0 || dataSize<4 || (dataSize%4)!=0 || dataSize>96*1024*1024)throw new IOException("Données WAV invalides");
        byte[] pcm=new byte[dataSize];System.arraycopy(src,dataOffset,pcm,0,dataSize);return pcm;
    }
    private static boolean match(byte[] b,int at,String t){for(int i=0;i<t.length();i++)if(b[at+i]!=(byte)t.charAt(i))return false;return true;}
}
