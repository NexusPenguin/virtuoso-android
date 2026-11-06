package fr.fredbottaro.ultimateaudio;

import android.content.ContentResolver;
import android.content.Context;
import android.database.Cursor;
import android.media.MediaMetadataRetriever;
import android.net.Uri;
import android.os.Build;
import android.provider.DocumentsContract;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;

/**
 * Scanner SAF pour les bibliothèques locales de MP3F.
 *
 * APK_012 : les FLAC sont analysés directement (STREAMINFO + VORBIS_COMMENT +
 * PICTURE) au lieu de passer par MediaMetadataRetriever. Cela évite d'initialiser
 * un extracteur Android complet pour chaque piste. Les autres formats conservent
 * MediaMetadataRetriever comme repli.
 */
public final class LocalLibraryBridge {
    private static Context appContext;
    private static volatile boolean scanning = false;
    private static volatile int filesSeen = 0;
    private static volatile int audioSeen = 0;
    private static volatile int errors = 0;
    private static volatile int traversalErrors = 0;
    private static volatile String currentName = "";
    private static volatile String lastError = "";
    private static volatile int reusedSeen = 0;
    private static volatile int publishedTracks = 0;

    private static final Set<String> AUDIO_EXT = new HashSet<>();
    static {
        String[] ext = {"flac", "mp3", "m4a", "aac", "ogg", "oga", "opus", "wav", "wave", "aif", "aiff", "alac", "ape", "wv"};
        for (String e : ext) AUDIO_EXT.add(e);
    }

    private LocalLibraryBridge() {}

    public static void initialize(Context context) {
        appContext = context.getApplicationContext();
    }

    public static String getScanStatusJson() {
        try {
            JSONObject o = new JSONObject();
            o.put("scanning", scanning);
            o.put("files_seen", filesSeen);
            o.put("audio_seen", audioSeen);
            o.put("errors", errors);
            o.put("current", currentName);
            o.put("error", lastError);
            o.put("reused", reusedSeen);
            o.put("published", publishedTracks);
            return o.toString();
        } catch (Exception e) {
            return "{\"scanning\":false}";
        }
    }

    public static String getCatalogPath(String treeUriString) {
        try {
            if (appContext == null) return "";
            File base = new File(appContext.getFilesDir(), "local_library");
            String key = sha1(treeUriString).substring(0, 20);
            return new File(base, "catalog_" + key + ".json").getAbsolutePath();
        } catch (Exception e) {
            return "";
        }
    }

    public static String scanTreeToFile(String treeUriString) throws Exception {
        if (appContext == null) throw new IllegalStateException("LocalLibraryBridge non initialisé");
        Uri treeUri = Uri.parse(treeUriString);
        ContentResolver resolver = appContext.getContentResolver();

        scanning = true;
        filesSeen = 0;
        audioSeen = 0;
        errors = 0;
        traversalErrors = 0;
        reusedSeen = 0;
        publishedTracks = 0;
        currentName = "";
        lastError = "";

        File base = new File(appContext.getFilesDir(), "local_library");
        File covers = new File(base, "covers");
        if (!covers.exists() && !covers.mkdirs()) {
            throw new IllegalStateException("Impossible de créer le cache local");
        }
        String key = sha1(treeUriString).substring(0, 20);
        File out = new File(base, "catalog_" + key + ".json");
        File tmp = new File(base, "catalog_" + key + ".json.part");

        // Même principe que le serveur Linux : le catalogue précédent reste
        // immédiatement disponible et les métadonnées inchangées sont réutilisées.
        Map<String, JSONObject> oldRows = loadRows(out);
        Map<String, JSONObject> rows = new LinkedHashMap<>(oldRows);
        Set<String> seenUris = new HashSet<>();
        long[] publishState = new long[]{0L, 0L}; // dernier timestamp, dernier compteur audio

        try {
            // Publie immédiatement le catalogue existant : Browse UPnP ne doit jamais
            // attendre la fin d'un rescan SAF.
            if (!rows.isEmpty()) publishCatalog(out, tmp, treeUriString, rows, false);

            String rootId = DocumentsContract.getTreeDocumentId(treeUri);
            walk(resolver, treeUri, rootId, "", rows, oldRows, seenUris, covers, out, tmp, treeUriString, publishState);

            // Les erreurs de lecture de métadonnées ne doivent pas empêcher la disparition
            // des fichiers réellement supprimés : leur URI a tout de même été vue. En revanche,
            // si un dossier SAF n'a pas pu être parcouru, on conserve le cache pour éviter une
            // purge accidentelle d'un sous-arbre momentanément inaccessible.
            if (traversalErrors == 0) {
                Iterator<String> it = rows.keySet().iterator();
                while (it.hasNext()) if (!seenUris.contains(it.next())) it.remove();
            }
            publishCatalog(out, tmp, treeUriString, rows, traversalErrors == 0);
            return out.getAbsolutePath();
        } catch (Exception e) {
            lastError = e.toString();
            throw e;
        } finally {
            scanning = false;
            currentName = "";
        }
    }

    private static Map<String, JSONObject> loadRows(File file) {
        Map<String, JSONObject> out = new LinkedHashMap<>();
        if (!file.isFile()) return out;
        try {
            String json = new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8);
            JSONArray tracks = new JSONObject(json).optJSONArray("tracks");
            if (tracks == null) return out;
            for (int i = 0; i < tracks.length(); i++) {
                JSONObject row = tracks.optJSONObject(i);
                if (row == null) continue;
                String uri = row.optString("uri", row.optString("url", ""));
                if (!uri.isEmpty()) out.put(uri, row);
            }
        } catch (Exception e) {
            android.util.Log.w("VirtuosoLocal", "Ancien catalogue ignoré", e);
        }
        return out;
    }

    private static void publishCatalog(File out, File tmp, String treeUriString,
                                       Map<String, JSONObject> rows, boolean complete) throws Exception {
        JSONArray tracks = new JSONArray();
        for (JSONObject row : rows.values()) tracks.put(row);
        JSONObject result = new JSONObject();
        result.put("tree_uri", treeUriString);
        result.put("tracks", tracks);
        result.put("audio_files", rows.size());
        result.put("errors", errors);
        result.put("scanning", !complete);
        result.put("complete", complete);
        result.put("files_seen", filesSeen);
        result.put("reused", reusedSeen);
        result.put("scanned_at", System.currentTimeMillis() / 1000.0);
        try (OutputStreamWriter writer = new OutputStreamWriter(new FileOutputStream(tmp), StandardCharsets.UTF_8)) {
            writer.write(result.toString());
        }
        try {
            Files.move(tmp.toPath(), out.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (Exception atomicNotSupported) {
            Files.move(tmp.toPath(), out.toPath(), StandardCopyOption.REPLACE_EXISTING);
        }
        publishedTracks = rows.size();
    }

    private static void maybePublish(File out, File tmp, String treeUriString,
                                     Map<String, JSONObject> rows, long[] state) {
        long now = System.currentTimeMillis();
        long lastTime = state[0], lastAudio = state[1];
        boolean first = lastAudio == 0 && audioSeen >= 8;
        boolean batch = audioSeen - lastAudio >= 128;
        boolean elapsed = audioSeen > lastAudio && now - lastTime >= 2000;
        if (!(first || batch || elapsed)) return;
        try {
            publishCatalog(out, tmp, treeUriString, rows, false);
            state[0] = now;
            state[1] = audioSeen;
        } catch (Exception e) {
            android.util.Log.w("VirtuosoLocal", "Publication intermédiaire impossible", e);
        }
    }

    /** Copie à la demande un content:// dans le cache privé pour le serveur HTTP MP3F. */
    public static String materializeContentUri(String uriString, String fileName) throws Exception {
        if (appContext == null) throw new IllegalStateException("LocalLibraryBridge non initialisé");
        Uri uri = Uri.parse(uriString);
        String ext = extensionOf(fileName);
        File dir = new File(appContext.getCacheDir(), "mp3f_local_stream");
        if (!dir.exists() && !dir.mkdirs()) throw new IllegalStateException("Cache stream local indisponible");
        File out = new File(dir, sha1(uriString).substring(0, 28) + (ext.isEmpty() ? "" : "." + ext));
        if (out.exists() && out.length() > 0) return out.getAbsolutePath();
        File tmp = new File(out.getAbsolutePath() + ".part");
        try (InputStream in = new BufferedInputStream(appContext.getContentResolver().openInputStream(uri), 256 * 1024);
             FileOutputStream fos = new FileOutputStream(tmp)) {
            byte[] buf = new byte[512 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
            fos.getFD().sync();
        }
        if (out.exists()) out.delete();
        if (!tmp.renameTo(out)) throw new IllegalStateException("Impossible de préparer la piste locale");
        return out.getAbsolutePath();
    }

    private static void walk(ContentResolver resolver, Uri treeUri, String parentDocId,
                             String relativePath, Map<String, JSONObject> rows,
                             Map<String, JSONObject> oldRows, Set<String> seenUris,
                             File covers, File out, File tmp, String treeUriString, long[] publishState) {
        Uri childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, parentDocId);
        String[] projection = {
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE,
                DocumentsContract.Document.COLUMN_SIZE,
                DocumentsContract.Document.COLUMN_LAST_MODIFIED
        };
        try (Cursor c = resolver.query(childrenUri, projection, null, null, null)) {
            if (c == null) {
                errors++;
                traversalErrors++;
                lastError = "SAF: requête renvoyant null pour " + relativePath;
                android.util.Log.w("VirtuosoLocal", lastError);
                return;
            }
            int idCol = c.getColumnIndex(DocumentsContract.Document.COLUMN_DOCUMENT_ID);
            int nameCol = c.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME);
            int mimeCol = c.getColumnIndex(DocumentsContract.Document.COLUMN_MIME_TYPE);
            int sizeCol = c.getColumnIndex(DocumentsContract.Document.COLUMN_SIZE);
            int modCol = c.getColumnIndex(DocumentsContract.Document.COLUMN_LAST_MODIFIED);
            while (c.moveToNext()) {
                String docId = c.getString(idCol);
                String name = nameCol >= 0 ? c.getString(nameCol) : docId;
                String mime = mimeCol >= 0 ? c.getString(mimeCol) : "";
                long size = sizeCol >= 0 && !c.isNull(sizeCol) ? c.getLong(sizeCol) : 0L;
                long modified = modCol >= 0 && !c.isNull(modCol) ? c.getLong(modCol) : 0L;
                filesSeen++;
                currentName = name == null ? "" : name;
                String childPath = relativePath.isEmpty() ? safe(name) : relativePath + "/" + safe(name);
                if (DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)) {
                    walk(resolver, treeUri, docId, childPath, rows, oldRows, seenUris, covers, out, tmp, treeUriString, publishState);
                } else if (isAudio(name, mime)) {
                    Uri docUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, docId);
                    String uriKey = docUri.toString();
                    seenUris.add(uriKey);
                    try {
                        JSONObject previous = oldRows.get(uriKey);
                        JSONObject row;
                        long previousModified = previous == null ? -1L : previous.optLong("modified", -1L);
                        // Certains providers SAF renvoient LAST_MODIFIED=0. Dans ce cas, 0==0
                        // n'est pas une preuve que les tags sont inchangés : relire les métadonnées.
                        if (previous != null && modified > 0L && previousModified > 0L
                                && previous.optLong("size", -1L) == size
                                && previous.optLong("modified", -1L) == modified) {
                            row = previous;
                            reusedSeen++;
                        } else {
                            row = readMetadata(resolver, docUri, name, mime, size, modified, childPath, covers);
                        }
                        rows.put(uriKey, row);
                        audioSeen++;
                        maybePublish(out, tmp, treeUriString, rows, publishState);
                    } catch (Exception e) {
                        errors++;
                        lastError = "SAF lecture " + childPath + ": " + e;
                        android.util.Log.w("VirtuosoLocal", lastError, e);
                    }
                }
            }
        } catch (Exception e) {
            errors++;
            traversalErrors++;
            lastError = "SAF parcours " + relativePath + ": " + e;
            android.util.Log.w("VirtuosoLocal", lastError, e);
        }
    }

    private static JSONObject readMetadata(ContentResolver resolver, Uri uri, String fileName,
                                           String mime, long size, long modified, String relPath,
                                           File covers) throws Exception {
        String lower = safe(fileName).toLowerCase(Locale.ROOT);
        if (lower.endsWith(".flac")) {
            try { return readFlacMetadata(resolver, uri, fileName, mime, size, modified, relPath, covers); }
            catch (Exception ignored) { /* fallback Android ci-dessous */ }
        }
        return readMetadataAndroid(uri, fileName, mime, size, modified, relPath, covers);
    }

    private static JSONObject readFlacMetadata(ContentResolver resolver, Uri uri, String fileName,
                                               String mime, long size, long modified, String relPath,
                                               File covers) throws Exception {
        Map<String,String> tags = new HashMap<>(), fullTags = new HashMap<>();
        long totalSamples = 0;
        int sampleRate = 0;
        int bits = 0;
        byte[] picture = null;

        try (InputStream raw = resolver.openInputStream(uri);
             BufferedInputStream in = new BufferedInputStream(raw, 128 * 1024)) {
            byte[] magic = readExact(in, 4);
            if (magic[0] != 'f' || magic[1] != 'L' || magic[2] != 'a' || magic[3] != 'C')
                throw new IllegalArgumentException("FLAC invalide");
            boolean last = false;
            while (!last) {
                byte[] h = readExact(in, 4);
                last = (h[0] & 0x80) != 0;
                int type = h[0] & 0x7f;
                int len = ((h[1] & 0xff) << 16) | ((h[2] & 0xff) << 8) | (h[3] & 0xff);
                if (len < 0 || len > 64 * 1024 * 1024) throw new IllegalArgumentException("Bloc FLAC anormal");
                if (type == 0 && len >= 34) {
                    byte[] b = readExact(in, len);
                    long x = 0;
                    for (int i = 10; i < 18; i++) x = (x << 8) | (b[i] & 0xffL);
                    sampleRate = (int)((x >> 44) & 0xfffffL);
                    bits = (int)(((x >> 36) & 0x1fL) + 1);
                    totalSamples = x & 0xfffffffffL;
                } else if (type == 4 && len <= 4 * 1024 * 1024) {
                    byte[] comments = readExact(in, len); parseVorbisComments(comments, tags); parseAllVorbisComments(comments, fullTags);
                } else if (type == 6 && picture == null && len <= 16 * 1024 * 1024) {
                    picture = parseFlacPicture(readExact(in, len));
                } else {
                    skipFully(in, len);
                }
            }
        }

        String title = tag(tags, "TITLE");
        java.util.List<String> artists = tagValues(tags, "ARTIST");
        java.util.List<String> albumArtists = mergeTagValues(tags, "ALBUMARTIST", "ALBUM ARTIST");
        String artist = artists.isEmpty() ? "" : artists.get(0);
        String album = tag(tags, "ALBUM");
        String albumArtist = albumArtists.isEmpty() ? "" : albumArtists.get(0);
        String year = firstNonEmpty(tag(tags, "DATE"), tag(tags, "YEAR"));
        String genre = tag(tags, "GENRE");
        String track = tag(tags, "TRACKNUMBER");
        String disc = tag(tags, "DISCNUMBER");

        if (title.isEmpty()) title = stripExtension(fileName);
        if (albumArtists.isEmpty() && !artists.isEmpty()) albumArtists.addAll(artists);
        if (albumArtist.isEmpty() && !albumArtists.isEmpty()) albumArtist = albumArtists.get(0);
        if (album.isEmpty()) album = "(sans album)";
        if (artists.isEmpty() && !albumArtists.isEmpty()) artists.addAll(albumArtists);
        if (artist.isEmpty() && !artists.isEmpty()) artist = artists.get(0);
        if (artist.isEmpty()) { artist = "(artiste inconnu)"; artists.add(artist); }
        if (albumArtists.isEmpty()) albumArtists.add(artist);
        if (albumArtist.isEmpty()) albumArtist = albumArtists.get(0);

        String albumSeed = String.join("\u001f", albumArtists) + "\u0000" + album + "\u0000" + year;
        String coverKey = sha1(albumSeed).substring(0, 24);
        File cover = new File(covers, coverKey + ".jpg");
        if (!cover.exists() && picture != null && picture.length > 0) {
            try (FileOutputStream out = new FileOutputStream(cover)) { out.write(picture); }
            catch (Exception ignored) { if (cover.exists()) cover.delete(); }
        }

        long durationMs = sampleRate > 0 && totalSamples > 0 ? (totalSamples * 1000L) / sampleRate : 0L;
        long bitrate = durationMs > 0 && size > 0 ? Math.round((size * 8.0) / durationMs) : 0L; // kbit/s numériquement
        JSONObject row = makeRow(uri, fileName, mime, size, modified, relPath, title, artist, albumArtist, album,
                year, genre, track, disc, durationMs, String.valueOf(bitrate), String.valueOf(sampleRate),
                String.valueOf(bits), cover);
        row.put("tags", new JSONObject(fullTags));
        row.put("artists", new org.json.JSONArray(artists));
        row.put("albumartists", new org.json.JSONArray(albumArtists));
        return row;
    }

    private static JSONObject readMetadataAndroid(Uri uri, String fileName, String mime, long size,
                                                  long modified, String relPath, File covers) throws Exception {
        MediaMetadataRetriever mmr = new MediaMetadataRetriever();
        try {
            mmr.setDataSource(appContext, uri);
            String title = value(mmr, MediaMetadataRetriever.METADATA_KEY_TITLE);
            String artist = value(mmr, MediaMetadataRetriever.METADATA_KEY_ARTIST);
            String album = value(mmr, MediaMetadataRetriever.METADATA_KEY_ALBUM);
            String albumArtist = value(mmr, MediaMetadataRetriever.METADATA_KEY_ALBUMARTIST);
            String year = value(mmr, MediaMetadataRetriever.METADATA_KEY_YEAR);
            String genre = value(mmr, MediaMetadataRetriever.METADATA_KEY_GENRE);
            String track = value(mmr, MediaMetadataRetriever.METADATA_KEY_CD_TRACK_NUMBER);
            String disc = value(mmr, MediaMetadataRetriever.METADATA_KEY_DISC_NUMBER);
            String duration = value(mmr, MediaMetadataRetriever.METADATA_KEY_DURATION);
            String bitrate = value(mmr, MediaMetadataRetriever.METADATA_KEY_BITRATE);
            String sampleRate = "";
            String bits = "";
            if (Build.VERSION.SDK_INT >= 31) {
                sampleRate = value(mmr, MediaMetadataRetriever.METADATA_KEY_SAMPLERATE);
                bits = value(mmr, MediaMetadataRetriever.METADATA_KEY_BITS_PER_SAMPLE);
            }
            if (title.isEmpty()) title = stripExtension(fileName);
            if (albumArtist.isEmpty()) albumArtist = artist;
            if (album.isEmpty()) album = "(sans album)";
            if (artist.isEmpty()) artist = albumArtist.isEmpty() ? "(artiste inconnu)" : albumArtist;
            if (albumArtist.isEmpty()) albumArtist = artist;

            String albumSeed = albumArtist + "\u0000" + album + "\u0000" + year;
            String coverKey = sha1(albumSeed).substring(0, 24);
            File cover = new File(covers, coverKey + ".jpg");
            if (!cover.exists()) {
                byte[] picture = mmr.getEmbeddedPicture();
                if (picture != null && picture.length > 0) {
                    try (FileOutputStream out = new FileOutputStream(cover)) { out.write(picture); }
                    catch (Exception ignored) { if (cover.exists()) cover.delete(); }
                }
            }
            JSONObject row = makeRow(uri, fileName, mime, size, modified, relPath, title, artist, albumArtist, album,
                    year, genre, track, disc, parseLong(duration), bitrate, sampleRate, bits, cover);
            org.json.JSONArray artists = new org.json.JSONArray(); artists.put(artist);
            org.json.JSONArray albumArtists = new org.json.JSONArray(); albumArtists.put(albumArtist);
            row.put("artists", artists); row.put("albumartists", albumArtists);
            return row;
        } finally {
            try { mmr.release(); } catch (Exception ignored) {}
        }
    }

    private static JSONObject makeRow(Uri uri, String fileName, String mime, long size, long modified,
                                      String relPath, String title, String artist, String albumArtist,
                                      String album, String year, String genre, String track, String disc,
                                      long durationMs, String bitrate, String sampleRate, String bits,
                                      File cover) throws Exception {
        JSONObject o = new JSONObject();
        o.put("id", "local-track:" + sha1(uri.toString()).substring(0, 24));
        o.put("uri", uri.toString());
        o.put("url", uri.toString());
        o.put("file_name", safe(fileName));
        o.put("relative_path", relPath);
        o.put("title", title);
        o.put("artist", artist);
        o.put("albumartist", albumArtist);
        o.put("album", album);
        o.put("date", year);
        o.put("genre", genre);
        o.put("track", track);
        o.put("disc", disc);
        o.put("duration_ms", durationMs);
        o.put("bitrate", bitrate);
        o.put("sample_frequency", sampleRate);
        o.put("bits_per_sample", bits);
        o.put("mime", mime == null ? "" : mime);
        o.put("size", size);
        o.put("modified", modified);
        o.put("cover_path", cover.exists() ? cover.getAbsolutePath() : "");
        return o;
    }

    // Tags complets : préserve aussi les champs répétés, sans changer les
    // tags normalisés utilisés par l’indexation de la bibliothèque.
    private static void parseAllVorbisComments(byte[] b, Map<String,String> out) {
        try {
            int p=0, vendor=le32(b,p); p+=4+vendor;
            if(p+4>b.length)return;
            int count=le32(b,p);p+=4;
            for(int i=0;i<count&&p+4<=b.length;i++) {
                int n=le32(b,p);p+=4;
                if(n<0||p+n>b.length)break;
                String s=new String(b,p,n,StandardCharsets.UTF_8);p+=n;
                int sep=s.indexOf('=');if(sep<=0)continue;
                String key=s.substring(0,sep).trim().toUpperCase(Locale.ROOT);
                String value=s.substring(sep+1).trim();
                if(key.isEmpty()||value.isEmpty())continue;
                String prev=out.get(key);
                out.put(key,prev==null?value:prev+"\u001f"+value);
            }
        } catch(Exception ignored) { }
    }

    private static void parseVorbisComments(byte[] b, Map<String,String> out) {
        try {
            int p = 0;
            int vendorLen = le32(b, p); p += 4 + vendorLen;
            if (p + 4 > b.length) return;
            int count = le32(b, p); p += 4;
            for (int i = 0; i < count && p + 4 <= b.length; i++) {
                int n = le32(b, p); p += 4;
                if (n < 0 || p + n > b.length) break;
                String s = new String(b, p, n, StandardCharsets.UTF_8); p += n;
                int eq = s.indexOf('=');
                if (eq > 0) {
                    String k = s.substring(0, eq).trim().toUpperCase(Locale.ROOT);
                    String v = s.substring(eq + 1).trim();
                    if (!v.isEmpty()) {
                        String prev = out.get(k);
                        if (prev == null || prev.isEmpty()) out.put(k, v);
                        else if ((k.equals("ARTIST") || k.equals("ALBUMARTIST") || k.equals("ALBUM ARTIST")) && !containsTagValue(prev, v))
                            out.put(k, prev + "\u001f" + v);
                    }
                }
            }
        } catch (Exception ignored) {}
    }

    private static byte[] parseFlacPicture(byte[] b) {
        try {
            int p = 0;
            if (b.length < 32) return null;
            p += 4; // picture type
            int mimeLen = be32(b, p); p += 4 + mimeLen;
            int descLen = be32(b, p); p += 4 + descLen;
            p += 16; // width height depth colours
            int dataLen = be32(b, p); p += 4;
            if (dataLen <= 0 || p < 0 || p + dataLen > b.length) return null;
            byte[] out = new byte[dataLen];
            System.arraycopy(b, p, out, 0, dataLen);
            return out;
        } catch (Exception e) { return null; }
    }

    private static int le32(byte[] b, int p) {
        if (p < 0 || p + 4 > b.length) throw new IllegalArgumentException();
        return (b[p] & 0xff) | ((b[p+1] & 0xff) << 8) | ((b[p+2] & 0xff) << 16) | ((b[p+3] & 0xff) << 24);
    }
    private static int be32(byte[] b, int p) {
        if (p < 0 || p + 4 > b.length) throw new IllegalArgumentException();
        return ((b[p] & 0xff) << 24) | ((b[p+1] & 0xff) << 16) | ((b[p+2] & 0xff) << 8) | (b[p+3] & 0xff);
    }
    private static byte[] readExact(InputStream in, int n) throws Exception {
        byte[] b = new byte[n]; int p = 0;
        while (p < n) { int r = in.read(b, p, n - p); if (r < 0) throw new IllegalArgumentException("EOF FLAC"); p += r; }
        return b;
    }
    private static void skipFully(InputStream in, long n) throws Exception {
        long left = n;
        while (left > 0) {
            long s = in.skip(left);
            if (s > 0) { left -= s; continue; }
            if (in.read() < 0) throw new IllegalArgumentException("EOF FLAC");
            left--;
        }
    }

    private static String tag(Map<String,String> tags, String key) {
        String v = tags.get(key); return v == null ? "" : v.trim();
    }
    private static java.util.List<String> tagValues(Map<String,String> tags, String key) {
        java.util.ArrayList<String> out = new java.util.ArrayList<>();
        String raw = tag(tags, key);
        if (raw.isEmpty()) return out;
        for (String part : raw.split("\u001f", -1)) {
            String v = part.trim();
            if (!v.isEmpty() && out.stream().noneMatch(x -> x.equalsIgnoreCase(v))) out.add(v);
        }
        return out;
    }
    private static java.util.List<String> mergeTagValues(Map<String,String> tags, String... keys) {
        java.util.ArrayList<String> out = new java.util.ArrayList<>();
        for (String key : keys) for (String v : tagValues(tags, key))
            if (out.stream().noneMatch(x -> x.equalsIgnoreCase(v))) out.add(v);
        return out;
    }
    private static boolean containsTagValue(String raw, String value) {
        for (String part : raw.split("\u001f", -1)) if (part.trim().equalsIgnoreCase(value.trim())) return true;
        return false;
    }
    private static String firstNonEmpty(String a, String b) { return a != null && !a.trim().isEmpty() ? a.trim() : (b == null ? "" : b.trim()); }

    private static String value(MediaMetadataRetriever mmr, int key) {
        try {
            String v = mmr.extractMetadata(key);
            return v == null ? "" : v.trim();
        } catch (Exception e) { return ""; }
    }

    private static long parseLong(String s) {
        try { return Long.parseLong(s == null ? "0" : s.trim()); }
        catch (Exception e) { return 0L; }
    }

    private static boolean isAudio(String name, String mime) {
        if (mime != null && mime.toLowerCase(Locale.ROOT).startsWith("audio/")) return true;
        String n = name == null ? "" : name.toLowerCase(Locale.ROOT);
        int dot = n.lastIndexOf('.');
        return dot >= 0 && AUDIO_EXT.contains(n.substring(dot + 1));
    }

    private static String extensionOf(String s) {
        String n = safe(s).toLowerCase(Locale.ROOT); int p = n.lastIndexOf('.');
        return p >= 0 && p + 1 < n.length() ? n.substring(p + 1).replaceAll("[^a-z0-9]", "") : "";
    }

    private static String stripExtension(String s) {
        if (s == null) return "(sans titre)";
        int p = s.lastIndexOf('.');
        return p > 0 ? s.substring(0, p) : s;
    }

    private static String safe(String s) { return s == null ? "" : s; }

    private static String sha1(String text) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-1");
        byte[] b = md.digest(text.getBytes(StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder();
        for (byte x : b) sb.append(String.format(Locale.ROOT, "%02x", x & 0xff));
        return sb.toString();
    }
}
