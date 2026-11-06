package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Process;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStreamWriter;
import java.net.URLEncoder;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Properties;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Enumeration;
import java.util.List;
import java.util.Set;
import java.util.HashSet;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import jcifs.CIFSContext;
import jcifs.config.PropertyConfiguration;
import jcifs.context.BaseContext;
import jcifs.smb.NtlmPasswordAuthenticator;
import jcifs.smb.SmbFile;
import jcifs.smb.SmbFileInputStream;

/**
 * Pont SMB pour MP3F Android — découverte réseau ajoutée en APK_025.
 *
 * Le partage est parcouru directement avec jcifs-ng. Pour les FLAC, MP3F ne
 * télécharge pas le fichier : il ne lit que les blocs metadata placés en tête
 * (STREAMINFO/VORBIS_COMMENT/PICTURE), exactement comme le scanner local 012.
 */
public final class SmbLibraryBridge {
    private static final String PREFS = "mp3f-smb";
    private static Context appContext;
    private static volatile boolean scanning = false;
    private static volatile int filesSeen = 0;
    private static volatile int audioSeen = 0;
    private static volatile int errors = 0;
    private static volatile String currentName = "";
    private static volatile String lastError = "";
    // APK_043 — la lecture demandée par l'utilisateur a priorité sur le scan.
    // Le scan n'est jamais annulé : il se met brièvement en attente puis reprend.
    private static volatile boolean playbackPriority = false;
    private static volatile boolean playbackCopyActive = false;
    private static volatile long playbackBytes = 0L;
    private static volatile long playbackTotal = 0L;
    private static volatile String playbackName = "";
    // APK_054 — copie SMB progressive : le renderer peut commencer à lire
    // pendant que le fichier se remplit en arrière-plan.
    private static final Map<String, Thread> progressiveJobs = new ConcurrentHashMap<>();

    private SmbLibraryBridge() {}

    public static void initialize(Context context) {
        appContext = context.getApplicationContext();
    }

    public static String saveConfig(String server, String share, String folder, String domain,
                                    String user, String password, String name) throws Exception {
        if (appContext == null) throw new IllegalStateException("SmbLibraryBridge non initialisé");
        server = cleanHost(server); share = cleanPart(share); folder = cleanFolder(folder);
        if (server.isEmpty() || share.isEmpty()) throw new IllegalArgumentException("Serveur et partage SMB requis");
        String display = (name == null || name.trim().isEmpty()) ? (server + "/" + share) : name.trim();
        SharedPreferences prefs = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String cleanUser = safe(user).trim();
        String cleanPassword = safe(password);
        // APK_025: empty user means native GUEST authentication. For an authenticated
        // share, leaving the password field empty keeps the previously saved
        // password instead of accidentally erasing it when editing settings.
        if (!cleanUser.isEmpty() && cleanPassword.isEmpty()
                && cleanUser.equals(prefs.getString("user", ""))) {
            cleanPassword = prefs.getString("password", "");
        }
        if (cleanUser.isEmpty()) cleanPassword = "";
        prefs.edit()
                .putString("server", server).putString("share", share).putString("folder", folder)
                .putString("domain", safe(domain)).putString("user", cleanUser).putString("password", cleanPassword)
                .putString("name", display).apply();
        return getConfigJson();
    }

    public static String getConfigJson() {
        try {
            SharedPreferences p = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            JSONObject o = new JSONObject();
            o.put("server", p.getString("server", "")); o.put("share", p.getString("share", ""));
            o.put("folder", p.getString("folder", "")); o.put("domain", p.getString("domain", ""));
            String savedUser = p.getString("user", "");
            o.put("user", savedUser); o.put("name", p.getString("name", ""));
            o.put("guest", savedUser.isEmpty());
            o.put("has_password", !p.getString("password", "").isEmpty());
            o.put("configured", !p.getString("server", "").isEmpty() && !p.getString("share", "").isEmpty());
            return o.toString();
        } catch (Exception e) { return "{\"configured\":false}"; }
    }

    public static String getScanStatusJson() {
        try {
            JSONObject o = new JSONObject();
            o.put("scanning", scanning); o.put("files_seen", filesSeen); o.put("audio_seen", audioSeen);
            o.put("errors", errors); o.put("current", currentName); o.put("error", lastError);
            o.put("playback_priority", playbackPriority); o.put("playback_copy_active", playbackCopyActive);
            o.put("playback_bytes", playbackBytes); o.put("playback_total", playbackTotal); o.put("playback_name", playbackName);
            return o.toString();
        } catch (Exception e) { return "{\"scanning\":false}"; }
    }


    /**
     * APK_025: découverte SMB du réseau local.
     *
     * 1. Repère les hôtes du /24 local qui acceptent une connexion TCP/445.
     * 2. Tente ensuite d'énumérer leurs partages avec plusieurs contextes Guest/
     *    anonymous. Un hôte reste retourné même si l'énumération des partages est
     *    refusée : l'utilisateur peut alors le sélectionner et saisir le nom du
     *    partage manuellement.
     */
    public static String discoverNetworkJson() throws Exception {
        if (appContext == null) throw new IllegalStateException("SmbLibraryBridge non initialisé");
        String localIp = localIpv4();
        JSONObject out = new JSONObject();
        out.put("local_ip", localIp);
        JSONArray hosts = new JSONArray();
        if (localIp.isEmpty() || localIp.indexOf('.') < 0) {
            out.put("hosts", hosts);
            out.put("error", "Adresse IPv4 locale introuvable");
            return out.toString();
        }
        String[] parts = localIp.split("\\.");
        if (parts.length != 4) {
            out.put("hosts", hosts);
            out.put("error", "Sous-réseau IPv4 non reconnu : " + localIp);
            return out.toString();
        }
        final String prefix = parts[0] + "." + parts[1] + "." + parts[2] + ".";
        ConcurrentLinkedQueue<String> alive = new ConcurrentLinkedQueue<>();
        ExecutorService pool = Executors.newFixedThreadPool(48);
        for (int i = 1; i <= 254; i++) {
            final String ip = prefix + i;
            if (ip.equals(localIp)) continue;
            pool.submit(() -> {
                try (Socket socket = new Socket()) {
                    socket.connect(new InetSocketAddress(ip, 445), 180);
                    alive.add(ip);
                } catch (Exception ignored) {}
            });
        }
        pool.shutdown();
        pool.awaitTermination(8, TimeUnit.SECONDS);

        List<String> found = new ArrayList<>(alive);
        Collections.sort(found, (a,b) -> Integer.compare(lastOctet(a), lastOctet(b)));
        for (String ip : found) {
            JSONObject h = new JSONObject();
            h.put("ip", ip);
            String hostName = "";
            try {
                String n = InetAddress.getByName(ip).getCanonicalHostName();
                if (n != null && !n.equals(ip)) hostName = n;
            } catch (Exception ignored) {}
            h.put("name", hostName);
            JSONArray shares = new JSONArray();
            String enumError = "";
            try {
                Set<String> uniq = new HashSet<>();
                for (CIFSContext ctx : discoveryContexts()) {
                    try (SmbFile root = new SmbFile("smb://" + ip + "/", ctx)) {
                        SmbFile[] rows = root.listFiles();
                        if (rows != null) for (SmbFile f : rows) {
                            String n = trimSlash(f.getName());
                            if (n.isEmpty() || n.endsWith("$")) continue;
                            if (uniq.add(n)) shares.put(n);
                        }
                        if (shares.length() > 0) break;
                    } catch (Exception e) { enumError = e.toString(); }
                }
            } catch (Exception e) { enumError = e.toString(); }
            h.put("shares", shares);
            if (shares.length() == 0 && !enumError.isEmpty()) h.put("share_error", enumError);
            hosts.put(h);
        }
        out.put("hosts", hosts);
        out.put("count", hosts.length());
        return out.toString();
    }

    private static List<CIFSContext> discoveryContexts() throws Exception {
        List<CIFSContext> list = new ArrayList<>();
        Properties props = new Properties();
        props.setProperty("jcifs.smb.client.enableSMB2", "true");
        props.setProperty("jcifs.smb.client.disableSMB1", "false");
        props.setProperty("jcifs.smb.client.allowGuestFallback", "true");
        CIFSContext base = new BaseContext(new PropertyConfiguration(props));
        // D'abord une vraie session anonyme, comme smbclient -N.
        list.add(base.withCredentials(new NtlmPasswordAuthenticator()));
        // Puis le mode GUEST natif de jcifs-ng pour les serveurs qui le réclament.
        list.add(base.withCredentials(new NtlmPasswordAuthenticator(NtlmPasswordAuthenticator.AuthenticationType.GUEST)));
        return list;
    }

    private static String localIpv4() {
        try {
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface ni = ifaces.nextElement();
                if (!ni.isUp() || ni.isLoopback()) continue;
                Enumeration<InetAddress> addrs = ni.getInetAddresses();
                while (addrs.hasMoreElements()) {
                    InetAddress a = addrs.nextElement();
                    if (a instanceof Inet4Address && !a.isLoopbackAddress() && a.isSiteLocalAddress()) {
                        return a.getHostAddress();
                    }
                }
            }
        } catch (Exception ignored) {}
        return "";
    }

    private static int lastOctet(String ip) {
        try { return Integer.parseInt(ip.substring(ip.lastIndexOf('.') + 1)); }
        catch (Exception e) { return 999; }
    }

    public static String scanSavedConfigToFile() throws Exception {
        SharedPreferences p = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        return scanToFile(p.getString("server", ""), p.getString("share", ""), p.getString("folder", ""),
                p.getString("domain", ""), p.getString("user", ""), p.getString("password", ""),
                p.getString("name", "Bibliothèque SMB"));
    }

    public static String scanToFile(String server, String share, String folder, String domain,
                                    String user, String password, String name) throws Exception {
        if (appContext == null) throw new IllegalStateException("SmbLibraryBridge non initialisé");
        server = cleanHost(server); share = cleanPart(share); folder = cleanFolder(folder);
        if (server.isEmpty() || share.isEmpty()) throw new IllegalArgumentException("Serveur et partage SMB requis");
        scanning = true; filesSeen = 0; audioSeen = 0; errors = 0; currentName = ""; lastError = "";
        // SMB indexing must never compete with the UI thread. This method is called
        // from MP3F's worker thread; lower that thread's Linux scheduling priority.
        try { Process.setThreadPriority(Process.THREAD_PRIORITY_BACKGROUND); } catch (Throwable ignored) {}
        JSONArray tracks = new JSONArray();
        File base = new File(appContext.getFilesDir(), "smb_library");
        File covers = new File(base, "covers");
        if (!covers.exists() && !covers.mkdirs()) throw new IllegalStateException("Cache SMB indisponible");
        try {
            CIFSContext ctx = context(domain, user, password);
            String rootUrl = rootUrl(server, share, folder);
            try (SmbFile root = new SmbFile(rootUrl, ctx)) {
                if (!root.exists()) throw new IllegalArgumentException("Partage SMB introuvable : " + rootUrl);
                walk(root, "", tracks, covers);
            }
            JSONObject result = new JSONObject();
            result.put("smb_root", rootUrl(server, share, folder)); result.put("name", safe(name));
            result.put("tracks", tracks); result.put("audio_files", audioSeen); result.put("errors", errors);
            result.put("scanned_at", System.currentTimeMillis() / 1000.0);
            String key = sha1(rootUrl(server, share, folder) + "\n" + safe(user)).substring(0, 20);
            File out = new File(base, "catalog_" + key + ".json");
            File tmp = new File(base, "catalog_" + key + ".json.part");
            try (OutputStreamWriter w = new OutputStreamWriter(new FileOutputStream(tmp), StandardCharsets.UTF_8)) {
                w.write(result.toString());
            }
            if (out.exists()) out.delete();
            if (!tmp.renameTo(out)) throw new IllegalStateException("Impossible de finaliser le catalogue SMB");
            return out.getAbsolutePath();
        } catch (Exception e) {
            lastError = e.toString(); throw e;
        } finally { scanning = false; currentName = ""; }
    }

    /** Copie seulement le début d’un fichier SMB pour lire rapidement les métadonnées FLAC. */
    public static String materializeSmbPrefix(String smbUrl, int maxBytes) throws Exception {
        if (appContext == null) throw new IllegalStateException("SmbLibraryBridge non initialisé");
        SharedPreferences p = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        CIFSContext ctx = context(p.getString("domain", ""), p.getString("user", ""), p.getString("password", ""));
        int limit = Math.max(64 * 1024, Math.min(maxBytes, 8 * 1024 * 1024));
        File dir = new File(appContext.getCacheDir(), "mp3f_smb_meta");
        if (!dir.exists() && !dir.mkdirs()) throw new IllegalStateException("Cache metadata SMB indisponible");
        File out = new File(dir, sha1(smbUrl).substring(0,24) + ".flac");
        try (SmbFile f = new SmbFile(smbUrl, ctx);
             InputStream in = new BufferedInputStream(new SmbFileInputStream(f), 128 * 1024);
             FileOutputStream fos = new FileOutputStream(out)) {
            byte[] buf = new byte[128 * 1024];
            int left = limit;
            while (left > 0) {
                int n = in.read(buf, 0, Math.min(buf.length, left));
                if (n < 0) break;
                fos.write(buf, 0, n);
                left -= n;
            }
        }
        return out.getAbsolutePath();
    }

    /** Copie à la demande une piste SMB dans le cache privé avant de la servir au renderer. */
    public static String materializeSmbUrl(String smbUrl, String fileName) throws Exception {
        return materializeSmbUrlInternal(smbUrl, fileName, false);
    }

    /**
     * APK_043 : copie prioritaire pour la piste explicitement demandée.
     * Le scanner SMB cède l'I/O pendant cette copie, puis reprend automatiquement.
     */
    public static String materializeSmbUrlPriority(String smbUrl, String fileName) throws Exception {
        return materializeSmbUrlInternal(smbUrl, fileName, true);
    }

    private static String materializeSmbUrlInternal(String smbUrl, String fileName, boolean priority) throws Exception {
        if (!priority) waitForPlaybackPriority();
        SharedPreferences p = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        CIFSContext ctx = context(p.getString("domain", ""), p.getString("user", ""), p.getString("password", ""));
        String ext = extensionOf(fileName);
        File dir = new File(appContext.getCacheDir(), "mp3f_smb_stream");
        if (!dir.exists() && !dir.mkdirs()) throw new IllegalStateException("Cache stream SMB indisponible");
        File out = new File(dir, sha1(smbUrl).substring(0, 28) + (ext.isEmpty() ? "" : "." + ext));
        if (out.exists() && out.length() > 0) return out.getAbsolutePath();
        File tmp = new File(out.getAbsolutePath() + ".part");
        if (priority) {
            playbackPriority = true; playbackCopyActive = true; playbackBytes = 0L; playbackTotal = 0L;
            playbackName = safe(fileName);
        }
        try (SmbFile sf = new SmbFile(smbUrl, ctx);
             InputStream in = new BufferedInputStream(new SmbFileInputStream(sf), 512 * 1024);
             FileOutputStream fos = new FileOutputStream(tmp)) {
            if (priority) playbackTotal = Math.max(0L, sf.length());
            byte[] buf = new byte[1024 * 1024]; int n;
            while ((n = in.read(buf)) > 0) {
                fos.write(buf, 0, n);
                if (priority) playbackBytes += n;
            }
            fos.getFD().sync();
        } finally {
            if (priority) {
                playbackCopyActive = false; playbackPriority = false; playbackName = "";
            }
        }
        if (out.exists()) out.delete();
        if (!tmp.renameTo(out)) throw new IllegalStateException("Impossible de préparer la piste SMB");
        return out.getAbsolutePath();
    }

    /**
     * APK_054 : démarre une copie progressive SMB sans attendre la fin du fichier.
     * Le chemin retourné est stable et peut être servi immédiatement par le mini
     * serveur HTTP de MPF3 pendant que le fichier continue de grossir.
     * Retour JSON : {path,size,complete}.
     */
    public static String startSmbProgressiveStream(String smbUrl, String fileName) throws Exception {
        SharedPreferences p = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        CIFSContext ctx = context(p.getString("domain", ""), p.getString("user", ""), p.getString("password", ""));
        String ext = extensionOf(fileName);
        File dir = new File(appContext.getCacheDir(), "mp3f_smb_stream");
        if (!dir.exists() && !dir.mkdirs()) throw new IllegalStateException("Cache stream SMB indisponible");
        String base = sha1(smbUrl).substring(0, 28) + (ext.isEmpty() ? "" : "." + ext);
        File out = new File(dir, base);
        long total;
        try (SmbFile sf = new SmbFile(smbUrl, ctx)) { total = Math.max(0L, sf.length()); }
        if (out.exists() && total > 0 && out.length() == total) {
            JSONObject done = new JSONObject(); done.put("path", out.getAbsolutePath()); done.put("size", total); done.put("complete", true);
            return done.toString();
        }
        String jobKey = out.getAbsolutePath();
        Thread running = progressiveJobs.get(jobKey);
        if (running == null || !running.isAlive()) {
            if (out.exists()) out.delete();
            Thread t = new Thread(() -> {
                playbackPriority = true; playbackCopyActive = true; playbackBytes = 0L; playbackTotal = total; playbackName = safe(fileName);
                try (SmbFile sf = new SmbFile(smbUrl, ctx);
                     InputStream in = new BufferedInputStream(new SmbFileInputStream(sf), 512 * 1024);
                     FileOutputStream fos = new FileOutputStream(out)) {
                    byte[] buf = new byte[256 * 1024]; int n;
                    while ((n = in.read(buf)) > 0) {
                        fos.write(buf, 0, n);
                        fos.flush();
                        playbackBytes += n;
                    }
                    fos.getFD().sync();
                } catch (Exception e) {
                    lastError = "Lecture SMB progressive: " + e;
                } finally {
                    playbackCopyActive = false; playbackPriority = false; playbackName = "";
                    progressiveJobs.remove(jobKey);
                }
            }, "MP3F-SMB-progressive");
            t.setDaemon(true);
            progressiveJobs.put(jobKey, t);
            t.start();
        }
        JSONObject o = new JSONObject(); o.put("path", out.getAbsolutePath()); o.put("size", total); o.put("complete", false);
        return o.toString();
    }

    /** APK_045: cooperative priority gate. Background SMB indexing must yield
     * before starting any new network operation requested by the scanner. */
    private static void waitForPlaybackPriority() throws InterruptedException {
        while (playbackPriority) {
            Thread.sleep(20L);
        }
    }

    private static void walk(SmbFile dir, String relative, JSONArray tracks, File covers) throws Exception {
        waitForPlaybackPriority();
        SmbFile[] children = dir.listFiles();
        if (children == null) return;
        for (SmbFile f : children) {
            waitForPlaybackPriority();
            filesSeen++; String name = trimSlash(f.getName()); currentName = name;
            // Be deliberately polite to Android/UI/network. A few milliseconds every
            // dozen entries has negligible impact on total scan time but prevents a
            // large NAS/library scan from monopolising the process.
            if ((filesSeen % 12) == 0) {
                try { Thread.sleep(4L); } catch (InterruptedException ie) { Thread.currentThread().interrupt(); }
            }
            try {
                if (f.isDirectory()) {
                    walk(f, relative + name + "/", tracks, covers);
                } else if (isAudio(name)) {
                    audioSeen++;
                    JSONObject row;
                    if (name.toLowerCase(Locale.ROOT).endsWith(".flac")) row = readFlac(f, name, relative + name, covers);
                    else row = fallbackRow(f, name, relative + name);
                    tracks.put(row);
                }
            } catch (Exception e) { errors++; if (errors < 20) lastError = e.toString(); }
        }
    }

    private static JSONObject readFlac(SmbFile f, String fileName, String relPath, File covers) throws Exception {
        waitForPlaybackPriority();
        long size = f.length(); waitForPlaybackPriority(); long modified = f.lastModified();
        Map<String,String> tags = new HashMap<>(), fullTags = new HashMap<>(); long totalSamples = 0; int sampleRate = 0; int bits = 0;
        // First pass: lightweight metadata only. Do NOT deserialize embedded artwork
        // for every track: on SMB this was the main source of needless network/I/O load.
        waitForPlaybackPriority();
        try (InputStream raw = new BufferedInputStream(new SmbFileInputStream(f), 128 * 1024)) {
            byte[] sig = readExact(raw, 4);
            if (sig[0] != 'f' || sig[1] != 'L' || sig[2] != 'a' || sig[3] != 'C') throw new IllegalArgumentException("FLAC invalide");
            boolean last = false;
            while (!last) {
                int h = raw.read(); if (h < 0) break; last = (h & 0x80) != 0; int type = h & 0x7f;
                byte[] lb = readExact(raw, 3); int len = ((lb[0]&255)<<16)|((lb[1]&255)<<8)|(lb[2]&255);
                if (type == 0 && len >= 34) {
                    byte[] b = readExact(raw, len); long x = 0; for (int i=10;i<18;i++) x=(x<<8)|(b[i]&255L);
                    sampleRate=(int)((x>>44)&0xfffff); bits=(int)(((x>>36)&0x1f)+1); totalSamples=x&0xfffffffffL;
                } else if (type == 4 && len <= 4*1024*1024) {byte[] comments=readExact(raw,len);parseVorbisComments(comments,tags);parseAllVorbisComments(comments,fullTags);}
                else skipFully(raw,len);
            }
        }
        String title=tag(tags,"TITLE"), album=tag(tags,"ALBUM");
        java.util.List<String> artists=tagValues(tags,"ARTIST");
        java.util.List<String> albumArtists=mergeTagValues(tags,"ALBUMARTIST","ALBUM ARTIST");
        String artist=artists.isEmpty()?"":artists.get(0), aa=albumArtists.isEmpty()?"":albumArtists.get(0);
        String year=firstNonEmpty(tag(tags,"DATE"),tag(tags,"YEAR")), genre=tag(tags,"GENRE");
        String track=tag(tags,"TRACKNUMBER"), disc=tag(tags,"DISCNUMBER");
        if (title.isEmpty()) title=stripExtension(fileName);
        if (albumArtists.isEmpty()&&!artists.isEmpty()) albumArtists.addAll(artists);
        if (aa.isEmpty()&&!albumArtists.isEmpty()) aa=albumArtists.get(0);
        if (album.isEmpty()) album="(sans album)";
        if (artists.isEmpty()&&!albumArtists.isEmpty()) artists.addAll(albumArtists);
        if (artist.isEmpty()&&!artists.isEmpty()) artist=artists.get(0);
        if (artist.isEmpty()){artist="(artiste inconnu)";artists.add(artist);}
        if (albumArtists.isEmpty()) albumArtists.add(artist);
        if (aa.isEmpty()) aa=albumArtists.get(0);
        String coverKey=sha1(String.join("\u001f",albumArtists)+"\0"+album+"\0"+year).substring(0,24); File cover=new File(covers,coverKey+".jpg");
        // Only one track per album needs to pay the artwork cost. If the album cover
        // is already cached, later tracks never read their PICTURE block over SMB.
        if (!cover.exists()) {
            waitForPlaybackPriority();
            byte[] picture = readFirstFlacPicture(f);
            if (picture != null && picture.length > 0) {
                try(FileOutputStream o=new FileOutputStream(cover)){o.write(picture);} catch(Exception ignored){}
            }
        }
        long durationMs=sampleRate>0&&totalSamples>0?(totalSamples*1000L)/sampleRate:0L;
        long bitrate=durationMs>0&&size>0?Math.round((size*8.0)/durationMs):0L;
        JSONObject row=row(f.getURL().toString(),fileName,relPath,title,artist,aa,album,year,genre,track,disc,durationMs,String.valueOf(bitrate),String.valueOf(sampleRate),String.valueOf(bits),size,modified,cover);
        row.put("tags", new JSONObject(fullTags));
        row.put("artists",new org.json.JSONArray(artists)); row.put("albumartists",new org.json.JSONArray(albumArtists));
        return row;
    }

    private static byte[] readFirstFlacPicture(SmbFile f) {
        try { waitForPlaybackPriority(); } catch (InterruptedException ie) { Thread.currentThread().interrupt(); return null; }
        try (InputStream raw = new BufferedInputStream(new SmbFileInputStream(f), 128 * 1024)) {
            byte[] sig = readExact(raw, 4);
            if (sig[0] != 'f' || sig[1] != 'L' || sig[2] != 'a' || sig[3] != 'C') return null;
            boolean last = false;
            while (!last) {
                if (playbackPriority) return null;
                int h = raw.read(); if (h < 0) break;
                last = (h & 0x80) != 0; int type = h & 0x7f;
                byte[] lb = readExact(raw, 3); int len = ((lb[0]&255)<<16)|((lb[1]&255)<<8)|(lb[2]&255);
                if (type == 6 && len <= 16*1024*1024) return parseFlacPicture(readExact(raw,len));
                skipFully(raw,len);
            }
        } catch (Exception ignored) {}
        return null;
    }

    private static JSONObject fallbackRow(SmbFile f,String fileName,String relPath) throws Exception {
        waitForPlaybackPriority();
        long size=f.length(); waitForPlaybackPriority(); long modified=f.lastModified();
        return row(f.getURL().toString(),fileName,relPath,stripExtension(fileName),"(artiste inconnu)","(artiste inconnu)","(sans album)","","","","",0,"","","",size,modified,new File(""));
    }

    private static JSONObject row(String url,String fileName,String relPath,String title,String artist,String aa,String album,String year,String genre,String track,String disc,long durationMs,String bitrate,String sr,String bits,long size,long modified,File cover) throws Exception {
        JSONObject o=new JSONObject(); o.put("id","smb-track:"+sha1(url).substring(0,24)); o.put("uri",url); o.put("url",url);
        o.put("file_name",fileName); o.put("relative_path",relPath); o.put("title",title); o.put("artist",artist); o.put("albumartist",aa); o.put("album",album);
        org.json.JSONArray artists=new org.json.JSONArray(); artists.put(artist); org.json.JSONArray albumArtists=new org.json.JSONArray(); albumArtists.put(aa); o.put("artists",artists); o.put("albumartists",albumArtists);
        o.put("date",year); o.put("genre",genre); o.put("track",track); o.put("disc",disc); o.put("duration_ms",durationMs); o.put("bitrate",bitrate);
        o.put("sample_frequency",sr); o.put("bits_per_sample",bits); o.put("mime",fileName.toLowerCase(Locale.ROOT).endsWith(".flac")?"audio/flac":"application/octet-stream");
        o.put("size",size); o.put("modified",modified); o.put("cover_path",cover != null && cover.isFile()?cover.getAbsolutePath():""); return o;
    }

    private static CIFSContext context(String domain,String user,String password) throws Exception {
        Properties props=new Properties(); props.setProperty("jcifs.smb.client.enableSMB2","true"); props.setProperty("jcifs.smb.client.disableSMB1","false");
        CIFSContext base=new BaseContext(new PropertyConfiguration(props));
        // APK_025: an empty user means jcifs-ng native GUEST authentication.
        // This is deliberately different from both a normal USER named "GUEST"
        // and a NULL/anonymous session.  jcifs-ng handles guest NTLM specially
        // (including Samba guest mapping semantics).
        if (user == null || user.trim().isEmpty()) {
            props.setProperty("jcifs.smb.client.guestUsername", "GUEST");
            props.setProperty("jcifs.smb.client.guestPassword", "");
            props.setProperty("jcifs.smb.client.allowGuestFallback", "true");
            // Rebuild the context because guest-related properties belong to the configuration.
            base = new BaseContext(new PropertyConfiguration(props));
            return base.withCredentials(new NtlmPasswordAuthenticator(NtlmPasswordAuthenticator.AuthenticationType.GUEST));
        }
        return base.withCredentials(new NtlmPasswordAuthenticator(safe(domain),safe(user).trim(),safe(password)));
    }
    private static String rootUrl(String server,String share,String folder) {
        StringBuilder b=new StringBuilder("smb://").append(server).append('/').append(enc(share)).append('/');
        if (!folder.isEmpty()) for(String s:folder.split("/")) if(!s.isEmpty()) b.append(enc(s)).append('/'); return b.toString();
    }
    private static String enc(String s){try{return URLEncoder.encode(s,StandardCharsets.UTF_8.name()).replace("+","%20");}catch(Exception e){return s;}}
    private static String cleanHost(String s){s=safe(s).trim();s=s.replaceFirst("(?i)^smb://","");while(s.endsWith("/"))s=s.substring(0,s.length()-1);return s;}
    private static String cleanPart(String s){s=safe(s).trim();while(s.startsWith("/"))s=s.substring(1);while(s.endsWith("/"))s=s.substring(0,s.length()-1);return s;}
    private static String cleanFolder(String s){return cleanPart(s).replace('\\','/');}
    private static String trimSlash(String s){s=safe(s);while(s.endsWith("/"))s=s.substring(0,s.length()-1);return s;}
    private static boolean isAudio(String s){String n=safe(s).toLowerCase(Locale.ROOT);return n.endsWith(".flac")||n.endsWith(".mp3")||n.endsWith(".m4a")||n.endsWith(".aac")||n.endsWith(".ogg")||n.endsWith(".opus")||n.endsWith(".wav")||n.endsWith(".aiff")||n.endsWith(".ape")||n.endsWith(".wv");}
    private static String extensionOf(String s){String n=safe(s).toLowerCase(Locale.ROOT);int p=n.lastIndexOf('.');return p>=0?n.substring(p+1).replaceAll("[^a-z0-9]",""):"";}
    private static String stripExtension(String s){int p=safe(s).lastIndexOf('.');return p>0?s.substring(0,p):safe(s);}
    private static String safe(String s){return s==null?"":s;}
    private static String sha1(String text)throws Exception{MessageDigest md=MessageDigest.getInstance("SHA-1");byte[] b=md.digest(text.getBytes(StandardCharsets.UTF_8));StringBuilder sb=new StringBuilder();for(byte x:b)sb.append(String.format(Locale.ROOT,"%02x",x&255));return sb.toString();}
    private static String tag(Map<String,String> t,String k){String v=t.get(k);return v==null?"":v.trim();}
    private static java.util.List<String> tagValues(Map<String,String> t,String k){java.util.ArrayList<String> out=new java.util.ArrayList<>();String raw=tag(t,k);if(raw.isEmpty())return out;for(String part:raw.split("\u001f",-1)){String v=part.trim();if(!v.isEmpty()&&out.stream().noneMatch(x->x.equalsIgnoreCase(v)))out.add(v);}return out;}
    private static java.util.List<String> mergeTagValues(Map<String,String> t,String... keys){java.util.ArrayList<String> out=new java.util.ArrayList<>();for(String k:keys)for(String v:tagValues(t,k))if(out.stream().noneMatch(x->x.equalsIgnoreCase(v)))out.add(v);return out;}
    private static boolean containsTagValue(String raw,String value){for(String part:raw.split("\u001f",-1))if(part.trim().equalsIgnoreCase(value.trim()))return true;return false;}
    private static String firstNonEmpty(String a,String b){return a!=null&&!a.trim().isEmpty()?a.trim():(b==null?"":b.trim());}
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

    private static void parseVorbisComments(byte[] b,Map<String,String> out){try{int p=0,v=le32(b,p);p+=4+v;if(p+4>b.length)return;int c=le32(b,p);p+=4;for(int i=0;i<c&&p+4<=b.length;i++){int n=le32(b,p);p+=4;if(n<0||p+n>b.length)break;String s=new String(b,p,n,StandardCharsets.UTF_8);p+=n;int e=s.indexOf('=');if(e>0){String k=s.substring(0,e).trim().toUpperCase(Locale.ROOT),v2=s.substring(e+1).trim();if(!v2.isEmpty()){String prev=out.get(k);if(prev==null||prev.isEmpty())out.put(k,v2);else if((k.equals("ARTIST")||k.equals("ALBUMARTIST")||k.equals("ALBUM ARTIST"))&&!containsTagValue(prev,v2))out.put(k,prev+"\u001f"+v2);}}}}catch(Exception ignored){}}
    private static byte[] parseFlacPicture(byte[] b){try{int p=4;if(b.length<32)return null;int ml=be32(b,p);p+=4+ml;int dl=be32(b,p);p+=4+dl;p+=16;int n=be32(b,p);p+=4;if(n<=0||p+n>b.length)return null;byte[] o=new byte[n];System.arraycopy(b,p,o,0,n);return o;}catch(Exception e){return null;}}
    private static int le32(byte[] b,int p){return(b[p]&255)|((b[p+1]&255)<<8)|((b[p+2]&255)<<16)|((b[p+3]&255)<<24);}
    private static int be32(byte[] b,int p){return((b[p]&255)<<24)|((b[p+1]&255)<<16)|((b[p+2]&255)<<8)|(b[p+3]&255);}
    private static byte[] readExact(InputStream in,int n)throws Exception{byte[] b=new byte[n];int p=0;while(p<n){int r=in.read(b,p,n-p);if(r<0)throw new IllegalArgumentException("EOF");p+=r;}return b;}
    private static void skipFully(InputStream in,long n)throws Exception{long l=n;while(l>0){long s=in.skip(l);if(s>0){l-=s;continue;}if(in.read()<0)throw new IllegalArgumentException("EOF");l--;}}
}
