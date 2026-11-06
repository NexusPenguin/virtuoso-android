package fr.fredbottaro.ultimateaudio;

import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbInterface;
import org.json.JSONArray;
import org.json.JSONObject;

/** UAC2 clock sample frequency read-only controls; never claims interfaces or changes DAC state. */
public final class UsbClockReader {
    private UsbClockReader() {}
    private static int u16(byte[] b,int i) {return (b[i]&255)|((b[i+1]&255)<<8);}
    private static long u32(byte[] b,int i) {return ((long)b[i]&255)|(((long)b[i+1]&255)<<8)|(((long)b[i+2]&255)<<16)|(((long)b[i+3]&255)<<24);}
    private static JSONObject error(String message,int returned) throws Exception {
        JSONObject o=new JSONObject();o.put("status",message);o.put("returned_bytes",returned);return o;
    }
    public static JSONObject inspect(UsbDeviceConnection connection,UsbDevice device,JSONObject decoded) {
        return inspect(connection, device, decoded, false);
    }
    /** Read using an interface already exclusively held by Virtuoso. Never release that claim here. */
    public static JSONObject inspectClaimed(UsbDeviceConnection connection, UsbDevice device, JSONObject decoded) {
        return inspect(connection, device, decoded, true);
    }
    private static JSONObject inspect(UsbDeviceConnection connection,UsbDevice device,JSONObject decoded, boolean alreadyClaimed) {
        JSONObject result=new JSONObject();
        try {
            result.put("read_only",true);
            result.put("get_cur_get_range_attempted_on_claim",true);
            result.put("device_clock_changed",false);
            result.put("set_cur_sent",false);
            result.put("request_type","0xA1 (class/interface/IN)");
            JSONArray clocks=new JSONArray(), entries=decoded.optJSONArray("uac2_descriptors");
            java.util.HashSet<String> seen=new java.util.HashSet<>();
            if(entries!=null) for(int i=0;i<entries.length();i++) {
                JSONObject entry=entries.optJSONObject(i);
                if(entry==null||!"clock_source".equals(entry.optString("kind")))continue;
                int id=entry.optInt("clock_id",-1), iface=entry.optInt("interface_id",-1);
                if(id<1||id>255||iface<0||iface>255)continue;
                if(!seen.add(id+":"+iface)) continue;
                JSONObject clock=new JSONObject(); clock.put("clock_id",id);clock.put("interface_id",iface);
                UsbInterface controlInterface=null;
                for(int j=0;j<device.getInterfaceCount();j++) {
                    UsbInterface candidate=device.getInterface(j);
                    if(candidate.getId()==iface && candidate.getInterfaceClass()==1 && candidate.getInterfaceSubclass()==1) {
                        controlInterface=candidate;break;
                    }
                }
                if(controlInterface==null){clock.put("interface_claimed",false);clock.put("status","UAC2 control interface not found");clocks.put(clock);continue;}
                // force=false must NOT disconnect the Android USB audio driver.
                boolean claimed=alreadyClaimed || connection.claimInterface(controlInterface,false);
                clock.put("interface_claimed",claimed);
                clock.put("claim_force",false);
                clock.put("existing_exclusive_session",alreadyClaimed);
                clock.put("set_cur_sent",false);
                if(!claimed){clock.put("status","Interface busy or owned by Android; no requests sent");clocks.put(clock);continue;}
                try {
                int wIndex=(id<<8)|iface;
                int wValue=0x0100; // CS_SAM_FREQ_CONTROL << 8
                byte[] current=new byte[4];
                int count=connection.controlTransfer(0xA1,0x01,wValue,wIndex,current,current.length,1500); // CUR
                if(count==4){clock.put("current_rate_hz",u32(current,0));clock.put("cur_status","ok");}
                else clock.put("cur",error("GET_CUR unavailable",count));
                byte[] header=new byte[2];
                int n=connection.controlTransfer(0xA1,0x02,wValue,wIndex,header,header.length,1500); // RANGE
                if(n==2){
                    int subranges=u16(header,0);clock.put("reported_subranges",subranges);
                    if(subranges>0&&subranges<=64){
                        int expected=2+12*subranges;
                        byte[] range=new byte[expected];
                        int got=connection.controlTransfer(0xA1,0x02,wValue,wIndex,range,expected,1500);
                        if(got>=2){
                            int complete=Math.min((got-2)/12,Math.min(subranges,u16(range,0)));
                            JSONArray rows=new JSONArray();
                            for(int k=0;k<complete;k++){
                                int pos=2+12*k;JSONObject r=new JSONObject();
                                r.put("minimum_hz",u32(range,pos));r.put("maximum_hz",u32(range,pos+4));r.put("resolution_hz",u32(range,pos+8));rows.put(r);
                            }
                            clock.put("ranges",rows); clock.put("range_status",complete==subranges?"ok":"partial");
                            clock.put("range_bytes_returned",got);
                        }else clock.put("range",error("GET_RANGE data unavailable",got));
                    }else clock.put("range",error("invalid or excessive subrange count",subranges));
                }else clock.put("range",error("GET_RANGE header unavailable",n));
                } finally {if(!alreadyClaimed)connection.releaseInterface(controlInterface);}
                clocks.put(clock);
            }
            result.put("clock_sources",clocks);
            if(clocks.length()==0)result.put("note","No UAC2 clock source found in descriptor tree");
            result.put("note_usb","Lecture seule ; tentative non forcée de réservation de l’interface contrôle. Aucun pilote Android déconnecté, aucun SET_CUR envoyé.");
        } catch(Exception ex){try{result.put("error",ex.toString());}catch(Exception ignored){}}
        return result;
    }
}
