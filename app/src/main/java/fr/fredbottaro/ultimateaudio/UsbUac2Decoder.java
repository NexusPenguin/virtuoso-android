package fr.fredbottaro.ultimateaudio;

import org.json.JSONArray;
import org.json.JSONObject;

/** Informational UAC2 descriptor decoder. No interface is claimed and no PCM is transmitted. */
public final class UsbUac2Decoder {
    private UsbUac2Decoder() {}
    private static int u8(byte[] b, int p) { return b[p] & 255; }
    private static int u16(byte[] b, int p) { return u8(b,p) | (u8(b,p+1)<<8); }
    private static long u32(byte[] b, int p) { return ((long)u8(b,p)) | ((long)u8(b,p+1)<<8) | ((long)u8(b,p+2)<<16) | ((long)u8(b,p+3)<<24); }
    private static String clockKind(int n) { switch(n) {case 1:return "internal_fixed";case 2:return "internal_variable";case 3:return "external";default:return "reserved";} }
    public static JSONObject decode(byte[] raw) {
        JSONObject out = new JSONObject(); JSONArray entries = new JSONArray(); JSONArray errors = new JSONArray();
        try {
            int pos=0, iface=-1, alternate=-1, subclass=-1, protocol=-1;
            int limit=0;
            while (raw!=null && pos+2<=raw.length && limit++<1024) {
                int len=u8(raw,pos), type=u8(raw,pos+1);
                if(len<2 || pos+len>raw.length) { errors.put("Descripteur tronqué ou longueur invalide à l'offset " + pos); break; }
                JSONObject d = new JSONObject(); d.put("offset",pos); d.put("length",len); d.put("descriptor_type",type);
                if(type==4 && len>=9) { iface=u8(raw,pos+2);alternate=u8(raw,pos+3);subclass=u8(raw,pos+6);protocol=u8(raw,pos+7); }
                if(type==36 && len>=3 && protocol==32 && subclass==1) {
                    int sub=u8(raw,pos+2); d.put("subtype",sub);d.put("interface_id",iface);d.put("alternate_setting",alternate);
                    if(sub==1 && len>=9) {d.put("kind","ac_header");d.put("bcd_adc",u16(raw,pos+3)); d.put("total_length",u16(raw,pos+6));}
                    else if(sub==10 && len>=8) {d.put("kind","clock_source");d.put("clock_id",u8(raw,pos+3));int attrs=u8(raw,pos+4);d.put("clock_type",clockKind(attrs&3));d.put("synchronized_to_sof",(attrs&4)!=0);d.put("controls",u8(raw,pos+5));d.put("associated_terminal",u8(raw,pos+6));}
                    else if(sub==11 && len>=7) {d.put("kind","clock_selector");d.put("clock_id",u8(raw,pos+3));int count=u8(raw,pos+4);JSONArray ids=new JSONArray();for(int i=0;i<count && pos+5+i<pos+len;i++)ids.put(u8(raw,pos+5+i));d.put("source_clock_ids",ids);}
                    else if(sub==12 && len>=7) {d.put("kind","clock_multiplier");d.put("clock_id",u8(raw,pos+3));d.put("source_clock_id",u8(raw,pos+4));}
                    else if(sub==2 && len>=8) {d.put("kind","input_terminal");d.put("terminal_id",u8(raw,pos+3));d.put("terminal_type",u16(raw,pos+4));if(len>=9)d.put("clock_source_id",u8(raw,pos+7));}
                    else if(sub==3 && len>=9) {d.put("kind","output_terminal");d.put("terminal_id",u8(raw,pos+3));d.put("terminal_type",u16(raw,pos+4));d.put("source_id",u8(raw,pos+7));d.put("clock_source_id",u8(raw,pos+8));}
                    else d.put("kind","ac_subtype_"+sub);
                    entries.put(d);
                } else if(type==36 && len>=3 && protocol==32 && subclass==2) {
                    int sub=u8(raw,pos+2);d.put("subtype",sub);d.put("interface_id",iface);d.put("alternate_setting",alternate);
                    if(sub==1 && len>=16) {d.put("kind","as_general");d.put("terminal_link",u8(raw,pos+3));d.put("format_type",u8(raw,pos+5));long mask=u32(raw,pos+6);d.put("bm_formats",String.format(java.util.Locale.ROOT,"0x%08X",mask));d.put("pcm_supported",(mask&1)!=0);d.put("pcm8_supported",(mask&2)!=0);d.put("ieee_float_supported",(mask&4)!=0);d.put("channels",u8(raw,pos+10));d.put("channel_config",String.format(java.util.Locale.ROOT,"0x%08X",u32(raw,pos+11)));}
                    else if(sub==2 && len>=6) {d.put("kind","format_type");d.put("format_type",u8(raw,pos+3));d.put("subslot_bytes",u8(raw,pos+4));d.put("bit_resolution",u8(raw,pos+5));}
                    else d.put("kind","as_subtype_"+sub);
                    entries.put(d);
                } else if(type==37 && len>=4 && protocol==32 && subclass==2) {
                    d.put("kind","cs_endpoint");d.put("subtype",u8(raw,pos+2));d.put("interface_id",iface);d.put("alternate_setting",alternate);entries.put(d);
                }
                pos+=len;
            }
            out.put("uac2_descriptors",entries);out.put("parse_errors",errors);
            out.put("rates_hz",JSONObject.NULL);
            out.put("rates_note","Fréquences non déductibles des seuls descripteurs : requêtes UAC2 CLOCK_SOURCE GET_RANGE/GET_CUR nécessaires.");
            out.put("read_only",true);
        } catch(Exception e){try{out.put("decoder_error",e.toString());}catch(Exception ignored){}}
        return out;
    }
}
