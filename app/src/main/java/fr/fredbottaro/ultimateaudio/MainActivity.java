package fr.fredbottaro.ultimateaudio;

import android.app.Activity;
import android.content.pm.ApplicationInfo;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Insets;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.text.method.ScrollingMovementMethod;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.JavascriptInterface;
import android.widget.FrameLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Android shell for the frozen MP3F Beta5.10 Python/Web application. */
public final class MainActivity extends Activity {
    private static final int PICK_LOCAL_LIBRARY = 4101;
    private static final String PREFS = "mp3f-local-library";
    private static final String PREF_TREE_URI = "tree_uri";
    private static final String PREF_TREE_NAME = "tree_name";
    private static final ExecutorService PYTHON_EXECUTOR =
            Executors.newSingleThreadExecutor();

    private WebView webView;
    private WifiManager.MulticastLock multicastLock;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.BLACK);
        getWindow().setNavigationBarColor(Color.BLACK);
        applyVirtuosoImmersiveMode();
        acquireMulticastLock();
        LocalLibraryBridge.initialize(getApplicationContext());
        AndroidAudioBridge.initialize(getApplicationContext());
        AndroidAudioBridge.setActivity(this);
        UsbReportStorage.initialize(this);
        UsbMusicFile.initialize(this);
        SmbLibraryBridge.initialize(getApplicationContext());
        GaplessKeepAliveBridge.initialize(getApplicationContext());
        startResidentService();
        showLoading();
        startMp3f();
    }

    /** 0.961: immersive only in landscape; portrait remains unchanged for later design. */
    private void applyVirtuosoImmersiveMode() {
        boolean landscape = getResources().getConfiguration().orientation
                == Configuration.ORIENTATION_LANDSCAPE;
        View decor = getWindow().getDecorView();
        // Immersive mode must expose the actual screen, not merely hide the bars.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            getWindow().setDecorFitsSystemWindows(!landscape);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            android.view.WindowManager.LayoutParams attrs = getWindow().getAttributes();
            attrs.layoutInDisplayCutoutMode = landscape
                    ? android.view.WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
                    : android.view.WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT;
            getWindow().setAttributes(attrs);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowInsetsController controller = getWindow().getInsetsController();
            if (controller != null) {
                controller.setSystemBarsBehavior(
                        WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                if (landscape) {
                    controller.hide(WindowInsets.Type.statusBars()
                            | WindowInsets.Type.navigationBars());
                } else {
                    controller.show(WindowInsets.Type.statusBars()
                            | WindowInsets.Type.navigationBars());
                }
            }
        } else {
            int flags = View.SYSTEM_UI_FLAG_LAYOUT_STABLE;
            if (landscape) {
                flags |= View.SYSTEM_UI_FLAG_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY;
            }
            decor.setSystemUiVisibility(flags);
        }
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        applyVirtuosoImmersiveMode();
        getWindow().getDecorView().requestApplyInsets();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) applyVirtuosoImmersiveMode();
    }

    @Override
    protected void onResume() {
        super.onResume();
        applyVirtuosoImmersiveMode();
    }

    private void startResidentService() {
        Intent intent = new Intent(getApplicationContext(), VirtuosoResidentService.class);
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                getApplicationContext().startForegroundService(intent);
            } else {
                getApplicationContext().startService(intent);
            }
        } catch (Throwable error) {
            android.util.Log.e("VirtuosoResident", "Unable to start resident service", error);
        }
    }

    private void acquireMulticastLock() {
        WifiManager wifi = (WifiManager) getApplicationContext()
                .getSystemService(WIFI_SERVICE);
        if (wifi != null) {
            multicastLock = wifi.createMulticastLock("mp3f-ssdp");
            multicastLock.setReferenceCounted(false);
            multicastLock.acquire();
        }
    }

    private String getPackageVersion() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Exception e) {
            return "Version indisponible";
        }
    }

    private void showLoading() {
        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(Color.rgb(11, 12, 14));

        ProgressBar spinner = new ProgressBar(this);
        FrameLayout.LayoutParams spinnerParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.CENTER);
        spinnerParams.bottomMargin = dp(42);
        frame.addView(spinner, spinnerParams);

        TextView label = new TextView(this);
        label.setText("MP3F " + getPackageVersion() + "\nDémarrage du moteur…");
        label.setTextColor(Color.WHITE);
        label.setTextSize(17);
        label.setGravity(Gravity.CENTER);
        FrameLayout.LayoutParams labelParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.CENTER);
        labelParams.topMargin = dp(88);
        labelParams.leftMargin = dp(24);
        labelParams.rightMargin = dp(24);
        frame.addView(label, labelParams);
        setContentView(frame);
        applySafeInsets(frame);
    }

    private void startMp3f() {
        PYTHON_EXECUTOR.execute(() -> {
            try {
                Python python = Python.getInstance();
                PyObject bridge = python.getModule("android_bridge");
                String url = bridge.callAttr("start_server").toString();
                runOnUiThread(() -> showWebView(url));
            } catch (Throwable error) {
                runOnUiThread(() -> showError(error));
            }
        });
    }

    private void showWebView(String url) {
        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(11, 12, 14));
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String targetUrl) {
                if (targetUrl != null && (targetUrl.startsWith("http://127.0.0.1")
                        || targetUrl.startsWith("http://localhost"))) {
                    return false;
                }
                if (targetUrl != null && (targetUrl.startsWith("http://")
                        || targetUrl.startsWith("https://"))) {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(targetUrl)));
                    return true;
                }
                return false;
            }
        });
        webView.setWebChromeClient(new WebChromeClient());
        webView.addJavascriptInterface(new LocalPickerJs(), "AndroidLocal");
        if ((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0) {
            WebView.setWebContentsDebuggingEnabled(true);
        }
        // Do not apply the safe area as WebView padding: CSS elements using
        // position:fixed can still use the full WebView viewport and end up
        // underneath the Android status bar/cutout. Instead, physically shrink
        // the WebView with Android layout margins.
        FrameLayout host = new FrameLayout(this);
        host.setBackgroundColor(Color.BLACK);
        FrameLayout.LayoutParams webParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT);
        host.addView(webView, webParams);
        setContentView(host);
        applySafeMargins(host, webView);
        webView.loadUrl(url);
    }

    /**
     * Physically inset the WebView itself. This is intentionally different
     * from padding the WebView: a CSS fixed header/footer then sees a viewport
     * which already excludes Android system bars and display cutouts.
     */
    private void applySafeMargins(View insetSource, View content) {
        insetSource.setOnApplyWindowInsetsListener((target, insets) -> {
            int safeLeft;
            int safeTop;
            int safeRight;
            int safeBottom;

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                Insets safe = insets.getInsets(
                        WindowInsets.Type.statusBars()
                                | WindowInsets.Type.navigationBars()
                                | WindowInsets.Type.systemGestures()
                                | WindowInsets.Type.displayCutout());
                safeLeft = safe.left;
                safeTop = safe.top;
                safeRight = safe.right;
                safeBottom = safe.bottom;
            } else {
                safeLeft = insets.getSystemWindowInsetLeft();
                safeTop = insets.getSystemWindowInsetTop();
                safeRight = insets.getSystemWindowInsetRight();
                safeBottom = insets.getSystemWindowInsetBottom();
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                        && insets.getDisplayCutout() != null) {
                    safeLeft = Math.max(safeLeft, insets.getDisplayCutout().getSafeInsetLeft());
                    safeTop = Math.max(safeTop, insets.getDisplayCutout().getSafeInsetTop());
                    safeRight = Math.max(safeRight, insets.getDisplayCutout().getSafeInsetRight());
                    safeBottom = Math.max(safeBottom, insets.getDisplayCutout().getSafeInsetBottom());
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    Insets gestures = insets.getSystemGestureInsets();
                    safeLeft = Math.max(safeLeft, gestures.left);
                    safeTop = Math.max(safeTop, gestures.top);
                    safeRight = Math.max(safeRight, gestures.right);
                    safeBottom = Math.max(safeBottom, gestures.bottom);
                }
            }

            final boolean immersiveLandscape = getResources().getConfiguration().orientation
                    == Configuration.ORIENTATION_LANDSCAPE;
            if (immersiveLandscape) {
                // Never reserve space for hidden system bars. Only protect a
                // real camera cutout at the left or right edge of the device.
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                        && insets.getDisplayCutout() != null) {
                    safeLeft = insets.getDisplayCutout().getSafeInsetLeft();
                    safeRight = insets.getDisplayCutout().getSafeInsetRight();
                } else {
                    safeLeft = 0;
                    safeRight = 0;
                }
                safeTop = 0;
                safeBottom = 0;
            }
            FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) content.getLayoutParams();
            lp.setMargins(safeLeft, safeTop, safeRight,
                    immersiveLandscape ? 0 : safeBottom + dp(2));
            content.setLayoutParams(lp);
            return insets;
        });
        insetSource.requestApplyInsets();
    }

    /**
     * Android 15+ draws application content edge-to-edge by default. Keep the
     * MP3F content clear of status/navigation bars, gesture zones and display
     * cutouts. This also keeps the fixed playback strip fully visible after a
     * rotation to landscape.
     */
    private void applySafeInsets(View view) {
        final int baseLeft = view.getPaddingLeft();
        final int baseTop = view.getPaddingTop();
        final int baseRight = view.getPaddingRight();
        final int baseBottom = view.getPaddingBottom();
        view.setOnApplyWindowInsetsListener((target, insets) -> {
            int safeLeft = 0;
            int safeTop = 0;
            int safeRight = 0;
            int safeBottom = 0;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                Insets safe = insets.getInsets(
                        WindowInsets.Type.statusBars()
                                | WindowInsets.Type.navigationBars()
                                | WindowInsets.Type.systemGestures()
                                | WindowInsets.Type.displayCutout());
                safeLeft = safe.left;
                safeTop = safe.top;
                safeRight = safe.right;
                safeBottom = safe.bottom;
            } else {
                safeLeft = insets.getSystemWindowInsetLeft();
                safeTop = insets.getSystemWindowInsetTop();
                safeRight = insets.getSystemWindowInsetRight();
                safeBottom = insets.getSystemWindowInsetBottom();
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                        && insets.getDisplayCutout() != null) {
                    safeLeft = Math.max(
                            safeLeft,
                            insets.getDisplayCutout().getSafeInsetLeft());
                    safeTop = Math.max(
                            safeTop,
                            insets.getDisplayCutout().getSafeInsetTop());
                    safeRight = Math.max(
                            safeRight,
                            insets.getDisplayCutout().getSafeInsetRight());
                    safeBottom = Math.max(
                            safeBottom,
                            insets.getDisplayCutout().getSafeInsetBottom());
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    Insets gestures = insets.getSystemGestureInsets();
                    safeLeft = Math.max(safeLeft, gestures.left);
                    safeTop = Math.max(safeTop, gestures.top);
                    safeRight = Math.max(safeRight, gestures.right);
                    safeBottom = Math.max(safeBottom, gestures.bottom);
                }
            }
            target.setPadding(
                    baseLeft + safeLeft,
                    baseTop + safeTop + dp(6),
                    baseRight + safeRight,
                    baseBottom + safeBottom + dp(6));
            return insets;
        });
        view.requestApplyInsets();
    }

    private void showError(Throwable error) {
        TextView message = new TextView(this);
        message.setBackgroundColor(Color.rgb(24, 25, 29));
        message.setTextColor(Color.WHITE);
        message.setTextSize(15);
        message.setPadding(dp(22), dp(22), dp(22), dp(22));
        message.setMovementMethod(new ScrollingMovementMethod());
        message.setText("MP3F n’a pas pu démarrer.\n\n" + error);
        setContentView(message);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        try { UsbExclusiveSession.release(); } catch (Throwable ignored) {}
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        if (multicastLock != null && multicastLock.isHeld()) {
            multicastLock.release();
        }
        super.onDestroy();
    }

    private final class LocalPickerJs {
        @JavascriptInterface
        public void chooseLibrary() {
            runOnUiThread(() -> {
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                        | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                        | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
                startActivityForResult(intent, PICK_LOCAL_LIBRARY);
            });
        }

        @JavascriptInterface
        public String selectedLibrary() {
            SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
            String uri = prefs.getString(PREF_TREE_URI, "");
            String name = prefs.getString(PREF_TREE_NAME, "");
            return uri + "\n" + name;
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == UsbMusicFile.PICK_ALBUM) {
            UsbMusicFile.selectedAlbum(this,resultCode,data);
            return;
        }
        if (requestCode == UsbMusicFile.PICK_WAV) {
            UsbMusicFile.selected(this,resultCode,data);
            return;
        }
        if (requestCode == UsbReportStorage.REQUEST_FOLDER) {
            UsbReportStorage.selected(this, resultCode, data);
            return;
        }
        if (requestCode != PICK_LOCAL_LIBRARY || resultCode != RESULT_OK || data == null) {
            return;
        }
        Uri uri = data.getData();
        if (uri == null) return;
        try {
            getContentResolver().takePersistableUriPermission(
                    uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } catch (SecurityException ignored) {
            // Certains fournisseurs conservent l'autorisation sans exposer le flag persistant.
        }
        String name = localTreeDisplayName(uri);
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putString(PREF_TREE_URI, uri.toString())
                .putString(PREF_TREE_NAME, name)
                .apply();

        PYTHON_EXECUTOR.execute(() -> {
            try {
                Python python = Python.getInstance();
                PyObject bridge = python.getModule("android_bridge");
                bridge.callAttr("set_local_library", uri.toString(), name);
                runOnUiThread(() -> {
                    if (webView != null) webView.loadUrl("http://127.0.0.1:8765/upnp");
                });
            } catch (Throwable error) {
                runOnUiThread(() -> showError(error));
            }
        });
    }

    private String localTreeDisplayName(Uri treeUri) {
        try {
            Uri docUri = android.provider.DocumentsContract.buildDocumentUriUsingTree(
                    treeUri, android.provider.DocumentsContract.getTreeDocumentId(treeUri));
            try (android.database.Cursor c = getContentResolver().query(
                    docUri,
                    new String[]{android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME},
                    null, null, null)) {
                if (c != null && c.moveToFirst()) {
                    String name = c.getString(0);
                    if (name != null && !name.trim().isEmpty()) return name.trim();
                }
            }
        } catch (Exception ignored) {}
        String last = treeUri.getLastPathSegment();
        return (last == null || last.isEmpty()) ? "Bibliothèque locale" : last;
    }

}
