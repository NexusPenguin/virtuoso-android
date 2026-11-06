package fr.fredbottaro.ultimateaudio;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.Build;
import org.json.JSONObject;

/** Opt-in USB device access only. No interface claim or audio transmission. */
public final class UsbPermissionBridge {
    static final String ACTION = "fr.fredbottaro.ultimateaudio.USB_PERMISSION_0818";
    private static String state = "idle";
    private static String detail = "";

    private UsbPermissionBridge() {}
    static synchronized void record(boolean granted) {
        state = granted ? "granted" : "denied";
        detail = granted ? "Accès USB autorisé" : "Accès USB refusé ou indisponible";
    }

    public static synchronized String status(Context context) {
        JSONObject obj = new JSONObject();
        try { obj.put("state", state); obj.put("detail", detail); }
        catch (Exception ignored) {}
        return obj.toString();
    }
    public static synchronized String requestByName(Context context, String deviceName) {
        JSONObject result = new JSONObject();
        try {
            Context app=context.getApplicationContext();
            UsbManager manager=(UsbManager)app.getSystemService(Context.USB_SERVICE);
            UsbDevice chosen=manager==null?null:manager.getDeviceList().get(deviceName);
            if(chosen==null) throw new IllegalArgumentException("Périphérique USB introuvable");
            boolean audio=false;
            for(int i=0;i<chosen.getInterfaceCount();i++)
                if(chosen.getInterface(i).getInterfaceClass()==android.hardware.usb.UsbConstants.USB_CLASS_AUDIO)audio=true;
            if(!audio)throw new IllegalArgumentException("Périphérique non audio");
            if(manager.hasPermission(chosen)) {
                state="granted";detail="Autorisation déjà accordée";
                result.put("ok",true);result.put("state",state);return result.toString();
            }
            Intent intent=new Intent(app,UsbPermissionReceiver.class).setAction(ACTION);
            PendingIntent pending=PendingIntent.getBroadcast(app,817,intent,
                    PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_MUTABLE);
            state="pending";detail="En attente de la décision Android";
            manager.requestPermission(chosen,pending);
            result.put("ok",true);result.put("state",state);
        }catch(Exception ex){
            state="error";detail=ex.toString();
            try {result.put("ok",false);result.put("error",detail);}catch(Exception ignored){}
        }
        return result.toString();
    }
    public static synchronized String request(Context context, int vendorId, int productId) {
        JSONObject result = new JSONObject();
        try {
            if (context == null) throw new IllegalStateException("Android indisponible");
            Context app = context.getApplicationContext();
            UsbManager manager = (UsbManager) app.getSystemService(Context.USB_SERVICE);
            if (manager == null) throw new IllegalStateException("UsbManager indisponible");
            UsbDevice chosen = null;
            for (UsbDevice dev : manager.getDeviceList().values()) {
                if (dev.getVendorId() == vendorId && dev.getProductId() == productId) {
                    chosen = dev; break;
                }
            }
            if (chosen == null) throw new IllegalArgumentException("DAC USB introuvable");
            if (manager.hasPermission(chosen)) {
                state = "granted"; detail = "Autorisation déjà accordée";
                result.put("ok", true); result.put("state", state); return result.toString();
            }
            Intent intent = new Intent(app, UsbPermissionReceiver.class).setAction(ACTION);
            PendingIntent pending = PendingIntent.getBroadcast(app, 817, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
            state = "pending"; detail = "En attente de la décision Android";
            manager.requestPermission(chosen, pending);
            result.put("ok", true); result.put("state", state);
        } catch (Exception error) {
            state = "error"; detail = error.toString();
            try { result.put("ok", false); result.put("error", detail); }
            catch (Exception ignored) {}
        }
        return result.toString();
    }
}
