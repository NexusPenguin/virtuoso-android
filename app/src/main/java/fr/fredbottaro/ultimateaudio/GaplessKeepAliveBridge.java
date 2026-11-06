package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import android.content.Intent;
import android.os.Build;

/** Small static bridge callable from Chaquopy/Python. */
public final class GaplessKeepAliveBridge {
    private static Context appContext;

    private GaplessKeepAliveBridge() {}

    public static synchronized void initialize(Context context) {
        appContext = context.getApplicationContext();
    }

    public static synchronized boolean start() {
        if (appContext == null) return false;
        Intent intent = new Intent(appContext, GaplessKeepAliveService.class);
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                appContext.startForegroundService(intent);
            } else {
                appContext.startService(intent);
            }
            return true;
        } catch (Throwable error) {
            error.printStackTrace();
            return false;
        }
    }

    public static synchronized void stop() {
        if (appContext == null) return;
        try {
            appContext.stopService(new Intent(appContext, GaplessKeepAliveService.class));
        } catch (Throwable error) {
            error.printStackTrace();
        }
    }
}
