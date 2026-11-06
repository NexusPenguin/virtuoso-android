package fr.fredbottaro.ultimateaudio;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.provider.DocumentsContract;
import org.json.JSONObject;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Scoped Storage access to user-selected Music/Support folder (SAF, persistent). */
public final class UsbReportStorage {
    public static final int REQUEST_FOLDER = 4830;
    private static final String PREFS = "virtuoso-usb-reports";
    private static final String KEY = "support_tree";
    private static volatile String last = "Sélectionne Music/Support pour autoriser les rapports.";
    private UsbReportStorage() {}
    private static volatile Activity currentActivity;
    public static void initialize(Activity activity) {currentActivity=activity;}
    public static void choose() {if(currentActivity==null)throw new IllegalStateException("Activité Android indisponible");choose(currentActivity);}
    public static void choose(Activity activity) {
        activity.runOnUiThread(() -> {
            try {
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                        | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                activity.startActivityForResult(i, REQUEST_FOLDER);
                last = "Sélection du dossier en cours";
            } catch (Exception e) {last = e.toString();}
        });
    }
    public static void selected(Activity activity, int resultCode, Intent data) {
        if (resultCode != Activity.RESULT_OK || data == null || data.getData() == null) {
            last = "Sélection annulée";return;
        }
        Uri uri = data.getData();
        try {
            // Refuse to write elsewhere: select the Support folder inside Music.
            String id = DocumentsContract.getTreeDocumentId(uri);
            String normalized = id.replace('\\','/');
            if (!normalized.endsWith("Music/Support") && !normalized.endsWith("music/Support")) {
                last = "Choisis précisément Music/Support (dossier Support dans Music).";return;
            }
            int flags = data.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            activity.getContentResolver().takePersistableUriPermission(uri, flags);
            activity.getSharedPreferences(PREFS,Context.MODE_PRIVATE).edit().putString(KEY,uri.toString()).apply();
            last = "Dossier Music/Support autorisé";
        } catch(Exception e) {last = "Autorisation du dossier refusée : " + e;}
    }
    public static String status(Context ctx) {
        JSONObject j = new JSONObject();
        try {j.put("configured", !ctx.getSharedPreferences(PREFS,0).getString(KEY,"").isEmpty());j.put("message",last);}
        catch(Exception ignored){}return j.toString();
    }
    public static String save(Context ctx, String content) {
        JSONObject j = new JSONObject();
        try {
            String value = ctx.getSharedPreferences(PREFS,0).getString(KEY,"");
            if (value.isEmpty())throw new IllegalStateException("Sélectionne d'abord Music/Support dans Diag & Dev");
            Uri tree = Uri.parse(value);
            Uri dir = DocumentsContract.buildDocumentUriUsingTree(tree,DocumentsContract.getTreeDocumentId(tree));
            String stamp = new SimpleDateFormat("yyyy-MM-dd_HH-mm-ss_SSS",Locale.ROOT).format(new Date());
            String name = "Virtuoso_USB_0.832_" + stamp + ".txt";
            Uri file = DocumentsContract.createDocument(ctx.getContentResolver(),dir,"text/plain",name);
            if (file==null)throw new IllegalStateException("Impossible de créer le rapport");
            try(OutputStream out=ctx.getContentResolver().openOutputStream(file,"w")) {
                if(out==null)throw new IllegalStateException("Impossible d'ouvrir le rapport");
                out.write(content.getBytes(StandardCharsets.UTF_8));
                out.flush();
            }
            j.put("ok",true);j.put("file",name);j.put("location","Music/Support");last="Rapport enregistré : "+name;
        } catch(Exception e) {
            last="Échec de sauvegarde : "+e;
            try { j.put("ok",false); j.put("error",last); }
            catch(org.json.JSONException jsonError) { android.util.Log.e("UsbReportStorage", "Rapport erreur JSON", jsonError); }
        }
        return j.toString();
    }
}
