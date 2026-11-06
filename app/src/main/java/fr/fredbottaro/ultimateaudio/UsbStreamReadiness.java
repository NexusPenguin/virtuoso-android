package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbEndpoint;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.HashMap;
import java.util.Map;

/** Read-only UAC2 descriptor inventory. Permission is required to read the raw
 * descriptors, but this code never claims an interface or submits a transfer. */
public final class UsbStreamReadiness {
    private UsbStreamReadiness() {}
    private static int u8(byte[] b,int p){return b[p]&0xff;}
    private static long u32(byte[] b,int p){return (u8(b,p)&255L)|((u8(b,p+1)&255L)<<8)|((u8(b,p+2)&255L)<<16)|((u8(b,p+3)&255L)<<24);}

    private static JSONObject parseDescriptors(byte[] raw,Map<String,JSONObject> formats) throws Exception {
        JSONObject summary = new JSONObject();
        JSONArray clocks = new JSONArray();
        JSONArray terminals = new JSONArray();
        JSONArray streaming = new JSONArray();
        int pos=0, iface=-1, alt=-1, sub=-1, protocol=-1, parsed=0, malformed=0;
        while(raw!=null && pos+2<=raw.length){
            int length=u8(raw,pos), type=u8(raw,pos+1);
            if(length<2 || pos+length>raw.length){malformed++;break;}
            parsed++;
            if(type==4 && length>=9){
                iface=u8(raw,pos+2); alt=u8(raw,pos+3);
                sub=u8(raw,pos+6); protocol=u8(raw,pos+7);
            } else if(type==36 && length>=3 && protocol==32 && sub==2 && iface>=0){
                int subtype=u8(raw,pos+2);
                String key=iface+":"+alt;
                JSONObject f=formats.get(key);
                if(f==null){f=new JSONObject();formats.put(key,f);}
                if(subtype==1 && length>=16){ // UAC2 AS_GENERAL
                    f.put("terminal_link",u8(raw,pos+3));
                    f.put("controls",u8(raw,pos+4));
                    f.put("format_type",u8(raw,pos+5));
                    long bm=u32(raw,pos+6);
                    f.put("bm_formats",bm);
                    f.put("pcm",(bm&1L)!=0);
                    f.put("channels",u8(raw,pos+10));
                    f.put("channel_config",u32(raw,pos+11));
                    f.put("as_general_seen",true);
                } else if(subtype==2 && length>=6){ // UAC2 FORMAT_TYPE
                    f.put("format_type_descriptor",u8(raw,pos+3));
                    f.put("subslot_bytes",u8(raw,pos+4));
                    f.put("bit_resolution",u8(raw,pos+5));
                    f.put("format_type_seen",true);
                }
            } else if(type==36 && length>=4 && protocol==32 && sub==1){
                int subtype=u8(raw,pos+2);
                if(subtype==10 && length>=8){ // CLOCK_SOURCE
                    JSONObject c=new JSONObject();
                    c.put("id",u8(raw,pos+3));
                    c.put("attributes",u8(raw,pos+4));
                    c.put("controls",u8(raw,pos+5));
                    c.put("interface_id",iface);clocks.put(c);
                } else if(subtype==11 && length>=7){ // CLOCK_SELECTOR
                    JSONObject c=new JSONObject();
                    int pins=u8(raw,pos+4);
                    c.put("id",u8(raw,pos+3));c.put("kind","selector");
                    JSONArray inputs=new JSONArray();
                    for(int k=0;k<pins && pos+5+k<pos+length;k++)inputs.put(u8(raw,pos+5+k));
                    c.put("sources",inputs);clocks.put(c);
                } else if(subtype==2 && length>=8){ // INPUT_TERMINAL: clock source at offset 7
                    JSONObject t=new JSONObject();
                    t.put("id",u8(raw,pos+3));t.put("kind","input");
                    t.put("clock_id",u8(raw,pos+7));terminals.put(t);
                } else if(subtype==3 && length>=9){ // OUTPUT_TERMINAL: source and clock at 7,8
                    JSONObject t=new JSONObject();
                    t.put("id",u8(raw,pos+3));t.put("kind","output");
                    t.put("source_id",u8(raw,pos+7));t.put("clock_id",u8(raw,pos+8));terminals.put(t);
                }
            }
            pos+=length;
        }
        summary.put("raw_descriptor_bytes",raw==null?0:raw.length);
        summary.put("descriptors_parsed",parsed);
        summary.put("malformed_descriptors",malformed);
        summary.put("audio_clocks",clocks);
        summary.put("audio_terminals",terminals);
        summary.put("audio_stream_formats_found",formats.size());
        return summary;
    }

    public static JSONObject inspect(Context context){
        JSONObject out=new JSONObject();
        try {
            out.put("target_rate_hz",44100);
            out.put("target_channels",2);
            out.put("target_bits_per_sample",16);
            out.put("read_only",true);
            out.put("usb_submissions",0);
            out.put("clock_negotiated",false);
            out.put("alternate_setting_activated",false);
            out.put("feedback_configured",false);
            out.put("ready_to_submit",false);
            out.put("reason","UAC2 clock, streaming alternate setting and feedback are not negotiated. No URBs are submitted.");
            JSONArray devices=new JSONArray();
            UsbManager manager=(UsbManager)context.getSystemService(Context.USB_SERVICE);
            if(manager!=null)for(UsbDevice device:manager.getDeviceList().values()){
                JSONArray candidates=new JSONArray();
                Map<String,JSONObject> formats=new HashMap<>();
                boolean granted=manager.hasPermission(device);
                JSONObject d=new JSONObject();
                d.put("device_name",device.getDeviceName());
                d.put("vendor_id",device.getVendorId());
                d.put("product_id",device.getProductId());
                d.put("usb_permission",granted);
                d.put("descriptor_read_attempted",granted);
                d.put("action_required",granted?"none":"Open /usb-audio and tap Demander l'autorisation, then refresh /api/usb/pcm-probe; do NOT reserve the DAC.");
                if(granted){
                    UsbDeviceConnection conn=null;
                    try {
                        conn=manager.openDevice(device);
                        if(conn==null){d.put("descriptor_read_status","open_device_failed");}
                        else {
                            byte[] raw=conn.getRawDescriptors();
                            if(raw==null || raw.length==0)d.put("descriptor_read_status","raw_descriptors_empty");
                            else {
                                d.put("descriptor_read_status","ok");
                                d.put("descriptor_inventory",parseDescriptors(raw,formats));
                                // Live USB UAC2 GET_CUR/GET_RANGE with a non-forced claim.
                                // If Android owns the control interface, report busy; NEVER detach it.
                                JSONObject decoded=UsbUac2Decoder.decode(raw);
                                JSONObject query=UsbClockReader.inspect(conn,device,decoded);
                                d.put("clock_frequency_probe",query);
                                d.put("clock_probe_read_only",true);
                            }
                        }
                    }catch(Exception ex){d.put("descriptor_read_status","error");d.put("descriptor_error",ex.getClass().getSimpleName());}
                    finally{if(conn!=null)conn.close();}
                }else d.put("descriptor_read_status","permission_required");
                for(int i=0;i<device.getInterfaceCount();i++){
                    UsbInterface in=device.getInterface(i);
                    if(in.getInterfaceClass()!=UsbConstants.USB_CLASS_AUDIO || in.getInterfaceSubclass()!=2)continue;
                    for(int j=0;j<in.getEndpointCount();j++){
                        UsbEndpoint ep=in.getEndpoint(j);
                        if(ep.getType()!=UsbConstants.USB_ENDPOINT_XFER_ISOC || ep.getDirection()!=UsbConstants.USB_DIR_OUT)continue;
                        JSONObject entry=new JSONObject();
                        entry.put("interface_id",in.getId());
                        entry.put("alternate_setting",in.getAlternateSetting());
                        entry.put("endpoint_address",ep.getAddress());
                        entry.put("endpoint_max_packet_size",ep.getMaxPacketSize());
                        entry.put("endpoint_interval",ep.getInterval());
                        JSONObject f=formats.get(in.getId()+":"+in.getAlternateSetting());
                        if(f!=null){
                            entry.put("descriptor_format",f);
                            boolean match=f.optBoolean("pcm",false) && f.optInt("channels",-1)==2
                                && f.optInt("format_type",-1)==1 && f.optInt("format_type_descriptor",-1)==1
                                && f.optInt("subslot_bytes",-1)==2 && f.optInt("bit_resolution",-1)==16;
                            entry.put("pcm_stereo_s16_descriptor_match",match);
                        }else{
                            entry.put("pcm_stereo_s16_descriptor_match",JSONObject.NULL);
                            entry.put("note",granted?"Class-specific AS descriptors unavailable or unparsed; compatibility unknown.":"USB permission required for raw UAC2 descriptors.");
                        }
                        // Frequency is *not* established from descriptors alone.
                        // A successful GET_RANGE yields capability evidence, not a negotiated SET_CUR.
                        entry.put("rate_44100_verified",false);
                        entry.put("rate_44100_note","Clock capability is in clock_frequency_probe; no clock setting changed.");
                        entry.put("ready_to_submit",false);
                        candidates.put(entry);
                    }
                }
                if(candidates.length()>0){d.put("stream_candidates",candidates);devices.put(d);}
            }
            out.put("devices",devices);
            out.put("status",devices.length()==0?"no_audio_stream_device":"clock_capability_probe_nonforced");
        }catch(Exception ex){try{out.put("error",ex.toString());}catch(Exception ignored){}}
        return out;
    }
}
