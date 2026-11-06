package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbEndpoint;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import android.hardware.usb.UsbDeviceConnection;
import org.json.JSONArray;
import org.json.JSONObject;

/** Read-only USB Audio Class inspection. No endpoint claim, no audio sent, no bit-perfect claim. */
public final class UsbAudioInspector {
    private UsbAudioInspector() {}
    public static String snapshot(Context context) {
        JSONObject result = new JSONObject();
        try {
            result.put("usb_audio_engine", "not_implemented");
            result.put("usb_exclusive", false);
            result.put("bit_perfect_verified", false);
            result.put("warning", "Inventaire USB uniquement : aucun pilote USB Audio Class ni sortie PCM directe n'est active.");
            JSONArray devices = new JSONArray();
            if (context == null) { result.put("error", "Contexte Android indisponible"); return result.toString(); }
            UsbManager manager = (UsbManager) context.getSystemService(Context.USB_SERVICE);
            if (manager == null) { result.put("error", "UsbManager indisponible"); return result.toString(); }
            for (UsbDevice device : manager.getDeviceList().values()) {
                JSONArray interfaces = new JSONArray();
                boolean audioDevice = device.getDeviceClass() == UsbConstants.USB_CLASS_AUDIO;
                for (int i = 0; i < device.getInterfaceCount(); i++) {
                    UsbInterface iface = device.getInterface(i);
                    if (iface.getInterfaceClass() != UsbConstants.USB_CLASS_AUDIO) continue;
                    audioDevice = true;
                    JSONObject entry = new JSONObject();
                    entry.put("interface_id", iface.getId());
                    entry.put("alternate_setting", iface.getAlternateSetting());
                    entry.put("subclass", iface.getInterfaceSubclass());
                    entry.put("protocol", iface.getInterfaceProtocol());
                    JSONArray endpoints = new JSONArray();
                    for (int n = 0; n < iface.getEndpointCount(); n++) {
                        UsbEndpoint ep = iface.getEndpoint(n);
                        JSONObject e = new JSONObject();
                        e.put("address", ep.getAddress());
                        e.put("direction", ep.getDirection() == UsbConstants.USB_DIR_OUT ? "OUT" : "IN");
                        e.put("type", ep.getType() == UsbConstants.USB_ENDPOINT_XFER_ISOC ? "ISOCHRONOUS" :
                            ep.getType() == UsbConstants.USB_ENDPOINT_XFER_BULK ? "BULK" :
                            ep.getType() == UsbConstants.USB_ENDPOINT_XFER_INT ? "INTERRUPT" : "CONTROL");
                        e.put("max_packet_size", ep.getMaxPacketSize());
                        endpoints.put(e);
                    }
                    entry.put("endpoints", endpoints);
                    interfaces.put(entry);
                }
                if (!audioDevice) continue;
                JSONObject d = new JSONObject();
                d.put("vendor_id", device.getVendorId());
                d.put("product_id", device.getProductId());
                d.put("device_id", device.getDeviceId());
                d.put("device_name", device.getDeviceName());
                d.put("has_usb_permission", manager.hasPermission(device));
                d.put("audio_interfaces", interfaces);
                if (manager.hasPermission(device)) {
                    UsbDeviceConnection connection = null;
                    try {
                        connection = manager.openDevice(device);
                        if (connection != null) {
                            byte[] raw = connection.getRawDescriptors();
                            if (raw != null) {
                                JSONArray descriptors = new JSONArray();
                                int pos = 0;
                                while (pos + 2 <= raw.length && descriptors.length() < 512) {
                                    int len = raw[pos] & 255;
                                    if (len < 2 || pos + len > raw.length) break;
                                    int type = raw[pos+1] & 255;
                                    JSONObject item = new JSONObject();
                                    item.put("offset", pos); item.put("length", len); item.put("type", type);
                                    if ((type == 36 || type == 37) && len > 2) item.put("subtype", raw[pos+2] & 255);
                                    StringBuilder hex = new StringBuilder();
                                    for (int b=pos; b<pos+len; b++) hex.append(String.format(java.util.Locale.ROOT, "%02X", raw[b]&255));
                                    item.put("hex",hex.toString());
                                    descriptors.put(item); pos += len;
                                }
                                JSONObject decoded = UsbUac2Decoder.decode(raw);
                                d.put("uac2_decoded", decoded);
                                d.put("uac2_clock_queries", UsbClockReader.inspect(connection, device, decoded));
                                d.put("raw_descriptor_length", raw.length);
                                d.put("descriptors", descriptors);
                            }
                        } else d.put("descriptor_error", "Impossible d'ouvrir le DAC");
                    } catch (Exception e) { d.put("descriptor_error", e.toString()); }
                    finally { if (connection != null) connection.close(); }
                }
                devices.put(d);
            }
            result.put("audio_usb_devices", devices);
            result.put("device_count", devices.length());
            result.put("permission_request", new JSONObject(UsbPermissionBridge.status(context)));
            result.put("note", "Les fréquences prises en charge ne sont pas déterminées par cette seule énumération.");
        } catch (Exception e) { try { result.put("error", e.toString()); } catch (Exception ignored) {} }
        return result.toString();
    }
}
