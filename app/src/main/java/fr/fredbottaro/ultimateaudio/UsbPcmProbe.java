package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbEndpoint;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import org.json.JSONArray;
import org.json.JSONObject;

/** Read-only feasibility probe for a future USB PCM engine. No USB transfers are sent. */
public final class UsbPcmProbe {
    private UsbPcmProbe() {}
    private static final int RATE = 44100;
    private static final int CHANNELS = 2;
    private static final int BYTES_PER_SAMPLE = 2;
    /** Interleaved stereo signed little-endian PCM, 440 Hz at -12 dBFS, one second. */
    public static byte[] generateTone() {
        byte[] pcm = new byte[RATE * CHANNELS * BYTES_PER_SAMPLE];
        for (int n = 0; n < RATE; n++) {
            short sample = (short)Math.round(8191.0 * Math.sin(2.0 * Math.PI * 440.0 * n / RATE));
            int p = n * 4;
            pcm[p] = (byte)(sample & 255);
            pcm[p+1] = (byte)((sample >>> 8) & 255);
            pcm[p+2] = pcm[p];
            pcm[p+3] = pcm[p+1];
        }
        return pcm;
    }
    public static String inspect(Context context) {
        try {
            JSONObject result = new JSONObject();
            result.put("requested_sample_rate_hz", RATE);
            result.put("test_signal_hz", 440);
            result.put("channels", CHANNELS);
            result.put("pcm_format", "signed_16_le_interleaved");
            result.put("prepared_pcm_bytes", generateTone().length);
            result.put("usb_audio_transport", "native_packet_planner_only_no_isochronous_io");
            result.put("native_pcm_planner_loaded", UsbNativePcm.available());
            int[] plan=UsbNativePcm.plan(RATE, CHANNELS, BYTES_PER_SAMPLE, 1000);
            if (plan != null) {
                int total=0, min=Integer.MAX_VALUE, max=0;
                for (int packet:plan) {total+=packet;min=Math.min(min,packet);max=Math.max(max,packet);}
                result.put("native_plan_intervals_per_second", plan.length);
                result.put("native_plan_total_bytes", total);
                result.put("native_plan_min_bytes_per_interval", min);
                result.put("native_plan_max_bytes_per_interval", max);
                result.put("native_plan_note", "Mathematical 1 ms schedule only; actual USB high-speed service interval can be 125 us and feedback must be handled.");
            }
            result.put("usb_audio_transport", "not_implemented");
            result.put("sound_sent", false);
            result.put("bit_perfect_verified", false);
            result.put("reason", "Android UsbRequest does not support USB isochronous audio transfers; native isochronous transfers and UAC format/clock negotiation are still required.");
            UsbManager manager = (UsbManager)context.getSystemService(Context.USB_SERVICE);
            JSONArray devices = new JSONArray();
            if (manager != null) for (UsbDevice device : manager.getDeviceList().values()) {
                JSONArray endpoints = new JSONArray();
                for (int i=0; i<device.getInterfaceCount(); i++) {
                    UsbInterface iface = device.getInterface(i);
                    if (iface.getInterfaceClass() != UsbConstants.USB_CLASS_AUDIO || iface.getInterfaceSubclass()!=2) continue;
                    for (int j=0; j<iface.getEndpointCount(); j++) {
                        UsbEndpoint ep=iface.getEndpoint(j);
                        if (ep.getDirection()!=UsbConstants.USB_DIR_OUT || ep.getType()!=UsbConstants.USB_ENDPOINT_XFER_ISOC) continue;
                        JSONObject item = new JSONObject();
                        item.put("interface_id",iface.getId());
                        item.put("alternate_setting",iface.getAlternateSetting());
                        item.put("endpoint_address",ep.getAddress());
                        item.put("max_packet_size",ep.getMaxPacketSize());
                        endpoints.put(item);
                    }
                }
                if (endpoints.length()==0) continue;
                JSONObject item = new JSONObject();
                item.put("device_name",device.getDeviceName());
                item.put("vendor_id",device.getVendorId());
                item.put("product_id",device.getProductId());
                item.put("usb_permission",manager.hasPermission(device));
                item.put("isochronous_out_endpoints",endpoints);
                devices.put(item);
            }
            // Validate whether the native ISO URB layout can hold the prepared
            // PCM packets. This check is strictly read-only, no USB transfer.
            if (plan != null && devices.length() > 0) {
                JSONObject firstDevice = devices.getJSONObject(0);
                JSONArray outs = firstDevice.getJSONArray("isochronous_out_endpoints");
                if (outs.length() > 0) {
                    JSONObject firstEndpoint = outs.getJSONObject(0);
                    int[] preflight = UsbNativePcm.inspectIsoSchedule(
                        firstEndpoint.getInt("endpoint_address"),
                        firstEndpoint.getInt("max_packet_size"), plan, generateTone().length);
                    JSONObject status = new JSONObject();
                    status.put("validation_passed", preflight != null && preflight.length > 0 && preflight[0] == 1);
                    if (preflight != null && preflight.length == 6) {
                        status.put("planned_bytes", preflight[1]);
                        status.put("largest_packet_bytes", preflight[2]);
                        status.put("packets", preflight[3]);
                    }
                    status.put("usb_packets_sent", 0);
                    status.put("status", "native_iso_urb_preflight_only");
                    status.put("warning", "The USB clock, interface alternate setting and async feedback are NOT negotiated. Do not interpret this as audio transport.");
                    result.put("iso_urb_preflight", status);
                    // Native heap/URB allocation proof, first 32 ms only. No ioctl.
                    if (plan.length >= 32) {
                        int[] first=new int[32];int byteCount=0;
                        for(int k=0;k<32;++k){first[k]=plan[k];byteCount+=plan[k];}
                        byte[] tone=generateTone();
                        byte[] sample=new byte[byteCount];
                        System.arraycopy(tone,0,sample,0,byteCount);
                        int[] allocation=UsbNativePcm.inspectIsoAllocation(
                            firstEndpoint.getInt("endpoint_address"),
                            firstEndpoint.getInt("max_packet_size"),first,sample);
                        JSONObject alloc=new JSONObject();
                        alloc.put("success",allocation!=null && allocation.length==5 && allocation[0]==1);
                        if(allocation!=null && allocation.length==5) {
                            alloc.put("errno",allocation[1]);
                            alloc.put("packets_allocated",allocation[2]);
                            alloc.put("payload_bytes",allocation[3]);
                            alloc.put("first_packet_bytes",allocation[4]);
                        }
                        alloc.put("usb_submissions",0);
                        alloc.put("note","URB assembled in native memory; not submitted to USB. A negotiated UAC clock, altsetting, feedback and a multi-URB ring are still required.");
                        result.put("iso_urb_allocation",alloc);
                    }
                }
            }
            result.put("uac2_stream_readiness", UsbStreamReadiness.inspect(context));
            result.put("devices",devices);
            return result.toString();
        } catch (Exception ex) {
            return "{\"error\":\"pcm_probe_failed\"}";
        }
    }
}
