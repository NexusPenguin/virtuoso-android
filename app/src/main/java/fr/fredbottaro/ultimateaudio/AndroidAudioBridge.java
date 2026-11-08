package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import android.app.Activity;
import android.app.AlertDialog;
import java.lang.ref.WeakReference;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import android.media.AudioManager;
import android.media.AudioDeviceInfo;
import android.os.Build;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.os.PowerManager;
import android.os.Handler;
import android.os.Looper;
import java.util.ArrayList;
import android.net.Uri;
import org.json.JSONObject;

/** Android system audio output. No bit-perfect guarantee: MediaPlayer uses the Android mixer. */
public final class AndroidAudioBridge {
    private static Context context;
    private static WeakReference<Activity> activity = new WeakReference<>(null);
    public static void setActivity(Activity a) { activity = new WeakReference<>(a); }
    /** Pairing can only be approved by tapping on the renderer device itself. */
    public static boolean approveController(String name) {
        Activity a = activity.get();
        if (a == null || a.isFinishing()) return false;
        CountDownLatch latch = new CountDownLatch(1);
        AtomicBoolean approved = new AtomicBoolean(false);
        a.runOnUiThread(() -> {
            if (a.isFinishing()) { latch.countDown(); return; }
            new AlertDialog.Builder(a)
                .setTitle("Virtuoso — demande d’association")
                .setMessage("Autoriser « " + name + " » à piloter la file de lecture de cet appareil ?\n\nN’acceptez que si vous reconnaissez cet appareil.")
                .setPositiveButton("Autoriser", (d,w) -> {approved.set(true);latch.countDown();})
                .setNegativeButton("Refuser", (d,w) -> latch.countDown())
                .setOnCancelListener(d -> latch.countDown())
                .show();
        });
        try { if (!latch.await(60, TimeUnit.SECONDS)) return false; }
        catch (InterruptedException e) { Thread.currentThread().interrupt();return false; }
        return approved.get();
    }
    public static Context getContext() { return context; }
    private static MediaPlayer player;
    private static MediaPlayer queuedPlayer;
    private static long transitionCount = 0;
    private static long prepareCount = 0;
    private static long prepareFailureCount = 0;
    // A completed MediaPlayer may still share system audio resources with its
    // successor. Retire it after the handoff rather than in its completion callback.
    private static final Handler retirementHandler = new Handler(Looper.getMainLooper());
    private static final ArrayList<MediaPlayer> retiringPlayers = new ArrayList<>();
    private static long deferredReleaseCount = 0;
    private static void retireAfterHandoff(MediaPlayer previous) {
        retiringPlayers.add(previous);
        retirementHandler.postDelayed(() -> {
            synchronized (AndroidAudioBridge.class) {
                if (retiringPlayers.remove(previous)) {
                    try { previous.release(); } catch (Exception ignored) {}
                    deferredReleaseCount++;
                }
            }
        }, 1500);
    }

    private static void onFinished(MediaPlayer finished) {
        synchronized (AndroidAudioBridge.class) {
            // Ignore late callbacks after Stop, Seek/restart or manual navigation.
            if (player != finished) return;
            if (queuedPlayer != null) {
                MediaPlayer previous = player;
                player = queuedPlayer;
                queuedPlayer = null;
                transitionCount++;
                completed = false;
                error = "";
                // The next player was started by Android's setNextMediaPlayer().
                // Releasing previous synchronously here may disturb audio routing.
                retireAfterHandoff(previous);
            } else {
                completed = true;
            }
        }
    }

    private static MediaPlayer makePlayer(String uri) throws Exception {
        MediaPlayer p = new MediaPlayer();
        try {
            p.setWakeMode(context, PowerManager.PARTIAL_WAKE_LOCK);
            p.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build());
            p.setOnCompletionListener(AndroidAudioBridge::onFinished);
            p.setOnErrorListener((mp, what, extra) -> {
                synchronized(AndroidAudioBridge.class) {
                    if (player == mp) {
                        error = "MediaPlayer " + what + "/" + extra;
                        completed = true;
                    }
                }
                return true;
            });
            if (uri.startsWith("content://")) p.setDataSource(context, Uri.parse(uri));
            else p.setDataSource(uri);
            p.prepare();
            return p;
        } catch (Exception e) {
            p.release();
            throw e;
        }
    }
    private static boolean prepared;
    private static boolean completed;
    private static String error = "";
    private AndroidAudioBridge() {}
    public static synchronized void initialize(Context c) { context = c.getApplicationContext(); }
    public static synchronized void play(String uri) throws Exception {
        stop();
        if (context == null) throw new IllegalStateException("AndroidAudioBridge non initialisé");
        player = makePlayer(uri);
        prepared = true;
        completed = false;
        error = "";
        player.start();
    }
    /** Experimental native handoff: never reset or close the active output between tracks. */
    public static synchronized boolean prepareNext(String uri) {
        if (context == null || !prepared || completed || player == null || queuedPlayer != null)
            return false;
        MediaPlayer candidate = null;
        try {
            candidate = makePlayer(uri);
            player.setNextMediaPlayer(candidate);
            queuedPlayer = candidate;
            prepareCount++;
            return true;
        } catch (Exception e) {
            prepareFailureCount++;
            android.util.Log.w("VirtuosoNativeGapless", "Native MediaPlayer queue unavailable", e);
            if (candidate != null) { try { candidate.release(); } catch (Exception ignored) {} }
            return false;
        }
    }
    public static synchronized void stop() {
        if (player != null) { try { player.reset(); } catch (Exception ignored) {} player.release(); }
        if (queuedPlayer != null) { try { queuedPlayer.release(); } catch (Exception ignored) {} }
        player = null; queuedPlayer = null;
        for (MediaPlayer old : retiringPlayers) {
            try { old.release(); } catch (Exception ignored) {}
        }
        retiringPlayers.clear();
        prepared = false; completed = false; error = "";
    }
    public static synchronized int getVolumePercent() {
        if (context == null) throw new IllegalStateException("Pont audio non initialisé");
        AudioManager am=(AudioManager)context.getSystemService(Context.AUDIO_SERVICE);
        int max=am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        return max>0?Math.round(am.getStreamVolume(AudioManager.STREAM_MUSIC)*100f/max):0;
    }
    public static synchronized void setVolumePercent(int value) {
        if (context == null) throw new IllegalStateException("Pont audio non initialisé");
        AudioManager am=(AudioManager)context.getSystemService(Context.AUDIO_SERVICE);
        int max=am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        am.setStreamVolume(AudioManager.STREAM_MUSIC,Math.round(Math.max(0,Math.min(100,value))*max/100f),0);
    }
    public static synchronized void pauseResume() {
        if (!prepared || player == null || completed) return;
        if (player.isPlaying()) player.pause(); else player.start();
    }
    public static synchronized void seek(int milliseconds) {
        if (prepared && player != null) player.seekTo(Math.max(0, milliseconds));
    }
    /** Diagnostics only. Reported system mixer rate is NOT proof of bit-perfect output. */
    public static synchronized String outputDiagnosticsJson() {
        JSONObject j = new JSONObject();
        try {
            j.put("engine", "Android MediaPlayer");
            j.put("usb_audio_inspection", new JSONObject(UsbAudioInspector.snapshot(context)));
            j.put("bit_perfect_verified", false);
            j.put("exclusive_output", false);
            if (context == null) { j.put("error", "Pont audio non initialisé"); return j.toString(); }
            AudioManager manager = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
            String mixerRate = manager.getProperty(AudioManager.PROPERTY_OUTPUT_SAMPLE_RATE);
            if (mixerRate != null) j.put("system_nominal_sample_rate_hz", mixerRate);
            AudioDeviceInfo active = player == null ? null : player.getRoutedDevice();
            if (active != null) {
                j.put("active_device_name", String.valueOf(active.getProductName()));
                j.put("active_device_type", active.getType());
                j.put("active_device_id", active.getId());
                org.json.JSONArray rates = new org.json.JSONArray();
                for (int rate : active.getSampleRates()) rates.put(rate);
                j.put("device_advertised_sample_rates_hz", rates);
            } else {
                j.put("active_device_name", "Indisponible (aucune lecture active ou route inconnue)");
            }
            j.put("warning", "Fréquence nominale du système et fréquences annoncées par le périphérique : ni la fréquence réelle du flux, ni une preuve bit-perfect.");
        } catch (Exception e) {
            try { j.put("error", e.toString()); } catch (Exception ignored) {}
        }
        return j.toString();
    }
    public static synchronized String statusJson() {
        JSONObject j = new JSONObject();
        try {
            boolean playing = prepared && player != null && !completed && player.isPlaying();
            j.put("state", !prepared || completed ? "STOPPED" : playing ? "PLAYING" : "PAUSED_PLAYBACK");
            j.put("completed", completed);
            j.put("transition_count", transitionCount);
            j.put("prepare_count", prepareCount);
            j.put("prepare_failure_count", prepareFailureCount);
            j.put("deferred_release_count", deferredReleaseCount);
            j.put("position_ms", prepared && player != null ? player.getCurrentPosition() : 0);
            j.put("duration_ms", prepared && player != null ? player.getDuration() : 0);
            j.put("error", error);
        } catch(Exception e) { try { j.put("error", e.toString()); } catch(Exception ignored) {} }
        return j.toString();
    }
}
