package fr.fredbottaro.ultimateaudio;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.Build;

public final class UsbPermissionReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        if (!UsbPermissionBridge.ACTION.equals(intent.getAction())) return;
        UsbDevice device;
        if (Build.VERSION.SDK_INT >= 33) device = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE, UsbDevice.class);
        else device = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
        UsbManager manager = (UsbManager) context.getSystemService(Context.USB_SERVICE);
        UsbPermissionBridge.record(device != null && manager != null && manager.hasPermission(device));
    }
}
