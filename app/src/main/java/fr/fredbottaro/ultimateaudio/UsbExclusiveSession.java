package fr.fredbottaro.ultimateaudio;

import android.content.Context;
import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import org.json.JSONArray;
import org.json.JSONObject;

/** Explicit and reversible USB AudioControl interface claim.
 * No isochronous traffic, SET_CUR, audio playback, or bit-perfect claim.
 * This is a diagnostic bridge, not a USB Audio Class driver.
 */
public final class UsbExclusiveSession {
    private static UsbDeviceConnection connection;
    private static UsbInterface claimedInterface;
    private static String selectedDeviceName;
    private static String lastError = "";
    private static boolean androidAudioReconnectionMayBeRequired = false;
    private UsbExclusiveSession() {}

    private static JSONObject reply(boolean ok, String message) throws Exception {
        JSONObject out = new JSONObject();
        out.put("ok", ok); out.put("message", message);
        out.put("interface_claimed", connection != null && claimedInterface != null);
        out.put("device_name", selectedDeviceName == null ? JSONObject.NULL : selectedDeviceName);
        out.put("usb_pcm_engine", "not_implemented");
        out.put("bit_perfect_verified", false);
        out.put("android_audio_reconnection_may_be_required", androidAudioReconnectionMayBeRequired);
        out.put("android_audio_restored_verified", false);
        return out;
    }
    private static boolean audio(UsbDevice d) {
        for (int i=0; i<d.getInterfaceCount(); i++) {
            if (d.getInterface(i).getInterfaceClass() == UsbConstants.USB_CLASS_AUDIO) return true;
        }
        return false;
    }
    public static synchronized String devices(Context context) {
        try {
            UsbManager manager=(UsbManager)context.getSystemService(Context.USB_SERVICE);
            JSONArray list=new JSONArray();
            if(manager != null) for(UsbDevice d:manager.getDeviceList().values()) {
                if(!audio(d))continue;
                JSONObject obj=new JSONObject();
                obj.put("device_name",d.getDeviceName());
                obj.put("vendor_id",d.getVendorId());obj.put("product_id",d.getProductId());
                obj.put("has_permission",manager.hasPermission(d));
                list.put(obj);
            }
            JSONObject res=reply(true,"Périphériques USB Audio détectés");res.put("devices",list);
            return res.toString();
        } catch(Exception e){return "{\"ok\":false,\"error\":\"usb_list_failed\"}";}
    }
    /** Read-only native capability query on the captured USB file descriptor.
     * Only reports kernel usbfs support, not working isochronous playback. */
    public static synchronized String transportDiagnostics() {
        try {
            JSONObject out = reply(true, "Diagnostic usbfs natif (aucun transfert audio)");
            out.put("native_module_loaded", UsbNativePcm.available());
            out.put("usb_fd_available", connection != null);
            out.put("usb_isochronous_transport", "not_implemented");
            out.put("sound_sent", false);
            out.put("bit_perfect_verified", false);
            if (connection == null) {
                out.put("status", "not_claimed");
                out.put("note", "Réserver explicitement le DAC pour tester le descripteur USB natif; l'opération peut interrompre le son Android.");
            } else {
                int[] caps = UsbNativePcm.inspectUsbfs(connection.getFileDescriptor());
                if (caps == null || caps.length != 3) { out.put("status", "native_unavailable"); }
                else {
                    out.put("usbfs_query_success", caps[0] == 1);
                    out.put("usbfs_errno", caps[1]);
                    out.put("usbfs_capabilities_mask", caps[2] & 0xffffffffL);
                    out.put("status", caps[0] == 1 ? "usbfs_ioctl_ok" : "usbfs_ioctl_failed");
                    out.put("note", "La disponibilité de usbfs ne valide ni les transferts isochrones ni la prise en charge UAC du DAC.");
                }
            }
            return out.toString();
        } catch (Exception e) { return "{\"ok\":false,\"error\":\"usbfs_probe_failed\"}"; }
    }
    /** UAC2 clock read-only probe on the SAME connection already claimed by Virtuoso.
     * No second openDevice, no second claim, no SET_CUR and no USB audio submitted.
     */
    public static synchronized String clockDiagnostics(Context context) {
        try {
            if(connection==null || claimedInterface==null || selectedDeviceName==null)
                return "{\"ok\":false,\"error\":\"reserve_dac_first\"}";
            UsbManager manager=(UsbManager)context.getSystemService(Context.USB_SERVICE);
            if(manager==null)return "{\"ok\":false,\"error\":\"usb_manager_unavailable\"}";
            UsbDevice chosen=null;
            for(UsbDevice d:manager.getDeviceList().values())
                if(selectedDeviceName.equals(d.getDeviceName())) {chosen=d;break;}
            if(chosen==null)return "{\"ok\":false,\"error\":\"device_disconnected\"}";
            byte[] raw=connection.getRawDescriptors();
            if(raw==null || raw.length==0)return "{\"ok\":false,\"error\":\"no_usb_descriptors\"}";
            JSONObject result=reply(true,"Lecture de l'horloge sur la session USB déjà réservée");
            result.put("clock_frequency_probe",UsbClockReader.inspectClaimed(connection,chosen,UsbUac2Decoder.decode(raw)));
            result.put("set_cur_sent",false);
            result.put("usb_submissions",0);
            return result.toString();
        } catch(Exception e) {
            try {return new JSONObject().put("ok",false).put("error",e.toString()).toString();}
            catch(Exception ignored){return "{\"ok\":false}";}
        }
    }
    /** Explicit UAC2 clock change, available only during an existing exclusive session.
     * Reads the device's advertised RANGE, sends SET_CUR only for a supported rate,
     * then checks GET_CUR on that same session. Does not activate streaming or send PCM.
     */
    public static synchronized String setClock44100(Context context) {return setClockRate(context,44100);}
    public static synchronized String setClockRate(Context context,int rateHz) {
        if(rateHz!=44100 && rateHz!=48000 && rateHz!=88200 && rateHz!=96000 && rateHz!=192000)return "{\"ok\":false,\"error\":\"unsupported_rate\"}";
        try {
            if (connection == null || claimedInterface == null || selectedDeviceName == null)
                return new JSONObject().put("ok", false).put("error", "reserve_dac_first").toString();
            UsbManager manager=(UsbManager)context.getSystemService(Context.USB_SERVICE);
            UsbDevice device=manager==null?null:manager.getDeviceList().get(selectedDeviceName);
            if (device==null) return new JSONObject().put("ok",false).put("error","device_disconnected").toString();
            JSONObject decoded=UsbUac2Decoder.decode(connection.getRawDescriptors());
            JSONObject probe=UsbClockReader.inspectClaimed(connection, device, decoded);
            org.json.JSONArray clocks=probe.optJSONArray("clock_sources");
            if (clocks == null) return new JSONObject().put("ok",false).put("error","no_clock_sources").toString();
            for (int i=0;i<clocks.length();i++) {
                JSONObject clk=clocks.optJSONObject(i);
                if(clk==null || !"ok".equals(clk.optString("range_status"))) continue;
                int clockId=clk.optInt("clock_id",-1), interfaceId=clk.optInt("interface_id",-1);
                if(clockId<=0 || interfaceId!=claimedInterface.getId())continue;
                boolean supported=false;
                org.json.JSONArray ranges=clk.optJSONArray("ranges");
                if(ranges!=null)for(int r=0;r<ranges.length();r++){
                    JSONObject range=ranges.optJSONObject(r);
                    if(range!=null && range.optLong("minimum_hz")==rateHz && range.optLong("maximum_hz")==rateHz){supported=true;break;}
                }
                if(!supported)continue;
                byte[] rate=new byte[]{(byte)(rateHz&255),(byte)((rateHz>>8)&255),(byte)((rateHz>>16)&255),(byte)((rateHz>>24)&255)}; // frequency little-endian
                int index=(clockId<<8)|interfaceId;
                int written=connection.controlTransfer(0x21,0x01,0x0100,index,rate,4,1500);
                byte[] readback=new byte[4];
                int read=connection.controlTransfer(0xA1,0x01,0x0100,index,readback,4,1500);
                long hz=read==4 ? ((readback[0]&255L)|((readback[1]&255L)<<8)|((readback[2]&255L)<<16)|((readback[3]&255L)<<24)) : -1;
                JSONObject response=reply(written==4 && hz==rateHz, "SET_CUR "+rateHz+" Hz puis vérification GET_CUR");
                response.put("clock_id",clockId); response.put("interface_id",interfaceId);
                response.put("set_cur_bytes",written);response.put("get_cur_bytes",read);
                response.put("verified_rate_hz",hz);response.put("set_cur_sent",written==4);
                response.put("usb_submissions",0);
                return response.toString();
            }
            return new JSONObject().put("ok",false).put("error","no_verified_clock_range_"+rateHz).toString();
        } catch(Exception e) {
            try {return new JSONObject().put("ok",false).put("error",e.toString()).toString();}
            catch(Exception ignored) {return "{\"ok\":false}";}
        }
    }
    /** Single explicit experiment: only after a verified 44.1kHz clock.
     * Claims the AS interface and switches its altsetting, then submits a bounded
     * low-level 32-bit stereo 440Hz PCM tone. No feedback loop or continuous music.
     */
    public static synchronized String testTone833(Context context) {
        UsbInterface streaming = null;
        try {
            if(connection==null || claimedInterface==null || selectedDeviceName==null)
                return new JSONObject().put("ok",false).put("error","reserve_dac_first").toString();
            UsbManager manager=(UsbManager)context.getSystemService(Context.USB_SERVICE);
            UsbDevice device=manager==null?null:manager.getDeviceList().get(selectedDeviceName);
            if(device==null)return new JSONObject().put("ok",false).put("error","device_disconnected").toString();
            JSONObject clock=UsbClockReader.inspectClaimed(connection,device,UsbUac2Decoder.decode(connection.getRawDescriptors()));
            boolean atRate=false;
            JSONArray sources=clock.optJSONArray("clock_sources");
            if(sources!=null)for(int i=0;i<sources.length();i++){
                JSONObject c=sources.optJSONObject(i);
                if(c!=null && c.optInt("interface_id",-1)==claimedInterface.getId()
                    && "ok".equals(c.optString("cur_status")) && c.optLong("current_rate_hz")==44100)
                    atRate=true;
            }
            if(!atRate)return new JSONObject().put("ok",false).put("error","clock_not_verified_at_44100").toString();
            int endpoint=0, packet=0, interval=0;
            for(int i=0;i<device.getInterfaceCount();i++){
                UsbInterface candidate=device.getInterface(i);
                if(candidate.getInterfaceClass()!=UsbConstants.USB_CLASS_AUDIO || candidate.getInterfaceSubclass()!=2)continue;
                if(candidate.getAlternateSetting()!=1 && candidate.getAlternateSetting()!=2)continue;
                // The descriptor analysis from 0.827 establishes that alt 1 and 2
                // on this device expose PCM stereo with 4-byte 32-bit subslots.
                // Do not select unsupported devices based on endpoint alone.
                JSONObject inventory=UsbStreamReadiness.inspect(context);
                JSONArray candidates=null;
                JSONArray listed=inventory.optJSONArray("devices");
                if(listed!=null)for(int q=0;q<listed.length();q++){
                    JSONObject item=listed.optJSONObject(q);
                    if(item!=null && selectedDeviceName.equals(item.optString("device_name")))
                        {candidates=item.optJSONArray("stream_candidates");break;}
                }
                boolean matched=false;
                if(candidates!=null)for(int k=0;k<candidates.length();k++){
                    JSONObject obj=candidates.optJSONObject(k);
                    if(obj==null || obj.optInt("interface_id",-1)!=candidate.getId() ||
                       obj.optInt("alternate_setting",-1)!=candidate.getAlternateSetting())continue;
                    JSONObject format=obj.optJSONObject("descriptor_format");
                    if(format!=null && format.optBoolean("pcm") && format.optInt("channels")==2
                       && format.optInt("subslot_bytes")==4 && format.optInt("bit_resolution")==32)
                       matched=true;
                }
                if(!matched)continue;
                for(int e=0;e<candidate.getEndpointCount();e++){
                    android.hardware.usb.UsbEndpoint ep=candidate.getEndpoint(e);
                    if(ep.getDirection()!=UsbConstants.USB_DIR_OUT || ep.getType()!=UsbConstants.USB_ENDPOINT_XFER_ISOC)continue;
                    if(ep.getInterval()!=1 || ep.getMaxPacketSize()<48)continue;
                    streaming=candidate;endpoint=ep.getAddress();packet=ep.getMaxPacketSize();interval=ep.getInterval();break;
                }
                if(streaming!=null)break;
            }
            if(streaming==null)return new JSONObject().put("ok",false).put("error","no_verified_pcm32_iso_stream").toString();
            if(!connection.claimInterface(streaming,true))
                return new JSONObject().put("ok",false).put("error","cannot_claim_streaming_interface").toString();
            try {
                if(!connection.setInterface(streaming))
                    return new JSONObject().put("ok",false).put("error","cannot_activate_pcm_altsetting").toString();
                int[] r=UsbNativePcm.experimentalTone(connection.getFileDescriptor(),endpoint,packet,interval);
                JSONObject result=reply(r!=null && r.length==7 && r[3]==0 && r[0]==750 && r[1]==750 && r[2]==24000 && r[4]==0 && r[6]==1058400,
                    "Test de stabilité USB native 440 Hz sur 3 secondes (audibilité à confirmer)");
                result.put("stream_interface",streaming.getId());result.put("alternate_setting",streaming.getAlternateSetting());
                result.put("endpoint",endpoint);result.put("endpoint_max_packet",packet);
                if(r!=null && r.length==7){
                    result.put("submitted_urbs",r[0]);result.put("completed_urbs",r[1]);
                    result.put("successful_packets",r[2]);result.put("native_errno",r[3]);
                    result.put("failed_packets",r[4]);result.put("elapsed_ms",r[5]);
                    result.put("completed_payload_bytes",r[6]);
                    result.put("expected_test_duration_ms",3000);
                    result.put("complete_three_second_test",r[0]==750 && r[1]==750 && r[2]==24000 && r[4]==0 && r[3]==0 && r[6]==1058400);
                }else result.put("error","native_tone_engine_unavailable");
                result.put("audible_sound_verified",false);
                result.put("bit_perfect_verified",false);
                return result.toString();
            }finally {try {connection.releaseInterface(streaming);}catch(Exception ignored){}}
        } catch(Exception e) {
            try{return new JSONObject().put("ok",false).put("error",e.toString()).toString();}
            catch(Exception ignored){return "{\"ok\":false}";}
        }
    }
    public static void stopMusic834(){UsbNativePcm.stopWav();}
    public static synchronized String testMusic834(Context context) {
        if(libraryQueueRunning)return "{\"ok\":false,\"error\":\"Lecture Virtuoso active : arrête-la avant le diagnostic\"}";
        return testMusicUri(context,null);
    }
    private static String testMusicUri(Context context,android.net.Uri uri) {return testMusicUri(context,uri,44100);}
    private static String testMusicUri(Context context,android.net.Uri uri,int rateHz) {return testMusicUri(context,uri,rateHz,false);}
    private static String testMusicUri(Context context,android.net.Uri uri,int rateHz,boolean pcm24) {
        return testMusicUri(context,uri,rateHz,pcm24,null);
    }
    private static String testMusicUri(Context context,android.net.Uri uri,int rateHz,boolean pcm24,
                                       UsbDlnaFlacCache.Growing growing) {
        UsbInterface streaming = null;
        try {
            if(connection==null || claimedInterface==null || selectedDeviceName==null)
                return new JSONObject().put("ok",false).put("error","reserve_dac_first").toString();
            UsbManager manager=(UsbManager)context.getSystemService(Context.USB_SERVICE);
            UsbDevice device=manager==null?null:manager.getDeviceList().get(selectedDeviceName);
            if(device==null)return new JSONObject().put("ok",false).put("error","device_disconnected").toString();
            JSONObject clock=UsbClockReader.inspectClaimed(connection,device,UsbUac2Decoder.decode(connection.getRawDescriptors()));
            boolean atRate=false;
            JSONArray sources=clock.optJSONArray("clock_sources");
            if(sources!=null)for(int i=0;i<sources.length();i++){
                JSONObject c=sources.optJSONObject(i);
                if(c!=null && c.optInt("interface_id",-1)==claimedInterface.getId()
                    && "ok".equals(c.optString("cur_status")) && c.optLong("current_rate_hz")==rateHz)
                    atRate=true;
            }
            if(!atRate)return new JSONObject().put("ok",false).put("error","clock_not_verified_at_"+rateHz).toString();
            android.net.Uri chosen=uri==null?UsbMusicFile.selectedUri():uri;
            // Production library has already checked FLAC STREAMINFO on this URI.
            // SAF providers may expose opaque document IDs without an extension.
            boolean flac=chosen!=null && (libraryQueueRunning || UsbMusicFile.isFlac(context,chosen));
            if(pcm24 && !flac) return new JSONObject().put("ok",false).put("error","PCM24 strict: sélectionne un FLAC 24 bits, pas un WAV").toString();
            java.io.File pcmFile=null;
            UsbFlacDecoder.ProgressivePcm progressive=null;
            byte[] wav=null;
            int endpoint=0, packet=0, interval=0;
            for(int i=0;i<device.getInterfaceCount();i++){
                UsbInterface candidate=device.getInterface(i);
                if(candidate.getInterfaceClass()!=UsbConstants.USB_CLASS_AUDIO || candidate.getInterfaceSubclass()!=2)continue;
                if(candidate.getAlternateSetting()!=1 && candidate.getAlternateSetting()!=2)continue;
                // The descriptor analysis from 0.827 establishes that alt 1 and 2
                // on this device expose PCM stereo with 4-byte 32-bit subslots.
                // Do not select unsupported devices based on endpoint alone.
                JSONObject inventory=UsbStreamReadiness.inspect(context);
                JSONArray candidates=null;
                JSONArray listed=inventory.optJSONArray("devices");
                if(listed!=null)for(int q=0;q<listed.length();q++){
                    JSONObject item=listed.optJSONObject(q);
                    if(item!=null && selectedDeviceName.equals(item.optString("device_name")))
                        {candidates=item.optJSONArray("stream_candidates");break;}
                }
                boolean matched=false;
                if(candidates!=null)for(int k=0;k<candidates.length();k++){
                    JSONObject obj=candidates.optJSONObject(k);
                    if(obj==null || obj.optInt("interface_id",-1)!=candidate.getId() ||
                       obj.optInt("alternate_setting",-1)!=candidate.getAlternateSetting())continue;
                    JSONObject format=obj.optJSONObject("descriptor_format");
                    if(format!=null && format.optBoolean("pcm") && format.optInt("channels")==2
                       && format.optInt("subslot_bytes")==4 && format.optInt("bit_resolution")==32)
                       matched=true;
                }
                if(!matched)continue;
                for(int e=0;e<candidate.getEndpointCount();e++){
                    android.hardware.usb.UsbEndpoint ep=candidate.getEndpoint(e);
                    if(ep.getDirection()!=UsbConstants.USB_DIR_OUT || ep.getType()!=UsbConstants.USB_ENDPOINT_XFER_ISOC)continue;
                    if(ep.getInterval()!=1 || ep.getMaxPacketSize()<48)continue;
                    streaming=candidate;endpoint=ep.getAddress();packet=ep.getMaxPacketSize();interval=ep.getInterval();break;
                }
                if(streaming!=null)break;
            }
            if(streaming==null)return new JSONObject().put("ok",false).put("error","no_verified_pcm32_iso_stream").toString();
            if(!connection.claimInterface(streaming,true))
                return new JSONObject().put("ok",false).put("error","cannot_claim_streaming_interface").toString();
            try {
                if(!connection.setInterface(streaming))
                    return new JSONObject().put("ok",false).put("error","cannot_activate_pcm_altsetting").toString();
                if(flac){
                    libraryQueueMessage=growing!=null?"Décodage Stitch progressif":"Décodage FLAC";
                    progressive=growing!=null
                        ? UsbFlacDecoder.startProgressiveGrowing(context,growing.source,growing.completed,rateHz,pcm24?24:16)
                        : UsbFlacDecoder.startProgressive(context,chosen,rateHz,pcm24?24:16);
                    pcmFile=progressive.pcm;
                }
                else wav=uri==null?UsbMusicFile.readMusicPcm16(context):UsbMusicFile.readMusicPcm16(context,uri,rateHz);
                if(libraryQueueRunning){
                    while(libraryQueuePaused && !libraryQueueStop && libraryJumpTo<0){
                        try{Thread.sleep(25);}catch(InterruptedException e){Thread.currentThread().interrupt();break;}
                    }
                    if(libraryQueueStop || libraryJumpTo>=0)
                        return new JSONObject().put("ok",false).put("error","player_skip_or_stop_during_decode").toString();
                }
                libraryQueueMessage=growing!=null?"Lecture USB · Stitch progressif":"PLAYING";
                int[] r=flac ? (pcm24 ? UsbNativePcm.playPcm24File(connection.getFileDescriptor(),endpoint,packet,interval,pcmFile.getAbsolutePath(),rateHz,progressive.totalFrames) : UsbNativePcm.playPcmFile(connection.getFileDescriptor(),endpoint,packet,interval,pcmFile.getAbsolutePath(),rateHz,progressive.totalFrames))
                             : UsbNativePcm.playWavRate(connection.getFileDescriptor(),endpoint,packet,interval,wav,rateHz);
                if(progressive!=null)progressive.awaitCompletion();
                if(growing!=null && growing.error!=null)
                    throw new java.io.IOException("Source Stitch incomplète",growing.error);
                boolean complete=r!=null && r.length==8 && r[3]==0 && r[4]==0 && (r[7]&2)!=0;
                JSONObject result=reply(complete,"Lecture musicale USB native : résultat transport, audibilité à confirmer");
                result.put("stream_interface",streaming.getId());result.put("alternate_setting",streaming.getAlternateSetting());
                result.put("endpoint",endpoint);result.put("endpoint_max_packet",packet);
                result.put("format",(uri==null?UsbMusicFile.selectedFormat(context):"FLAC/WAV")+" décodé "+(pcm24?"PCM24":"PCM16")+" stéréo "+rateHz+" Hz → USB PCM32");
                result.put("source_bits_preserved",pcm24);result.put("pcm_encoding",pcm24?"s24_packed":"s16");result.put("sample_rate_hz",rateHz);result.put("attenuation_db",flac?0:-12);result.put("bit_perfect_verified",false);
                result.put("wav_bytes",flac?pcmFile.length():wav.length);result.put("audio_duration_ms",(flac?pcmFile.length():wav.length)*1000L/(rateHz*(pcm24?6L:4L)));
                result.put("pcm_disk_spooled",flac);
                if(r!=null && r.length==8){
                  result.put("submitted_urbs",r[0]);result.put("completed_urbs",r[1]);
                  result.put("successful_packets",r[2]);result.put("native_errno",r[3]);
                  result.put("failed_packets",r[4]);result.put("elapsed_ms",r[5]);
                  result.put("completed_payload_bytes",r[6]);result.put("stopped_by_user",(r[7]&1)!=0);
                  result.put("complete_file_test",complete);
                } else result.put("error","native_music_engine_unavailable");
                result.put("audible_sound_verified",false);
                return result.toString();
            }finally {try {connection.releaseInterface(streaming);}catch(Exception ignored){} if(progressive!=null)progressive.close(); else if(pcmFile!=null)pcmFile.delete();}
        } catch(Exception e) {
            try{return new JSONObject().put("ok",false).put("error",e.toString()).toString();}
            catch(Exception ignored){return "{\"ok\":false}";}
        }
    }
    // 0.850: production library queue. The Diag & Dev albumTracks remain separate.
    // The same previously-tested USB transfer functions are used for each track.
    private static volatile boolean libraryQueueRunning=false;
    private static volatile boolean libraryQueueStop=false;
    private static volatile boolean libraryQueuePaused=false;
    private static volatile int libraryQueueIndex=0,libraryQueueCount=0,libraryJumpTo=-1;
    private static volatile int libraryRate=0,libraryBits=0;
    private static volatile String libraryQueueTitle="",libraryQueueMessage="Arrêté",libraryQueueError="";
    private static volatile long libraryTrackStartMs=0,libraryPauseStartMs=0,libraryAccumulatedPauseMs=0;

    public static synchronized String startLibraryQueue(Context context,String tracksJson,int startIndex) {
        try {
            if(libraryQueueRunning||albumRunning)
                return new JSONObject().put("ok",false).put("error","Lecture USB déjà en cours").toString();
            JSONArray input=new JSONArray(tracksJson);
            if(input.length()==0 || startIndex<0 || startIndex>=input.length())
                return new JSONObject().put("ok",false).put("error","File de lecture invalide").toString();
            java.util.ArrayList<android.net.Uri> tracks=new java.util.ArrayList<>();
            java.util.ArrayList<String> names=new java.util.ArrayList<>();
            java.util.ArrayList<Boolean> growingFlags=new java.util.ArrayList<>();
            for(int i=0;i<input.length();i++){
                JSONObject item=input.getJSONObject(i);
                String raw=item.optString("uri", "");
                String title=item.optString("title", "Piste "+(i+1));
                if(!raw.startsWith("content://") && !raw.startsWith("http://") && !raw.startsWith("https://"))
                    return new JSONObject().put("ok",false).put("error","Piste non compatible : FLAC local ou URL HTTP(S) DLNA requis").toString();
                android.net.Uri uri=android.net.Uri.parse(raw);
                tracks.add(uri);names.add(title);
                growingFlags.add(item.optBoolean("progressive_stitch",false) &&
                                 raw.startsWith("http://127.0.0.1:"));
            }
            // Claim a connected DAC only when the user has explicitly selected
            // Virtuoso. Android's USB permission must already have been granted.
            if(connection==null || claimedInterface==null){
                UsbManager mgr=(UsbManager)context.getSystemService(Context.USB_SERVICE);
                UsbDevice device=null;int authorized=0;
                if(mgr!=null)for(UsbDevice d:mgr.getDeviceList().values())
                    if(audio(d)&&mgr.hasPermission(d)){device=d;authorized++;}
                if(authorized>1)return new JSONObject().put("ok",false)
                    .put("error","Plusieurs DAC USB autorisés : sélectionne le bon appareil dans le test DAC avant de lancer la lecture").toString();
                if(device==null)return new JSONObject().put("ok",false)
                    .put("error","DAC USB absent ou non autorisé. Ouvre Réglages > Diag & Dev / Test DAC USB pour l'autoriser.").toString();
                JSONObject claimResult=new JSONObject(claim(context,device.getDeviceName()));
                if(!claimResult.optBoolean("ok",false))return claimResult.toString();
            }
            final Context app=context.getApplicationContext();
            libraryQueueStop=false;libraryQueuePaused=false;libraryJumpTo=-1;
            libraryQueueRunning=true;libraryQueueCount=tracks.size();libraryQueueIndex=startIndex;
            libraryQueueError="";libraryQueueMessage="Préparation";libraryQueueTitle=names.get(startIndex);
            Thread worker=new Thread(()->{
                int index=startIndex;
                try{
                    while(index>=0 && index<tracks.size() && !libraryQueueStop){
                        libraryQueueIndex=index;libraryQueueTitle=names.get(index);
                        libraryQueueMessage="Préparation du FLAC";libraryRate=0;libraryBits=0;
                        android.net.Uri trackUri=tracks.get(index);
                        java.io.File remoteCopy=null;
                        UsbDlnaFlacCache.Growing growing=null;
                        try {
                            String scheme=trackUri.getScheme();
                            if("http".equalsIgnoreCase(scheme)||"https".equalsIgnoreCase(scheme)){
                                libraryQueueMessage="Téléchargement FLAC DLNA";
                                if(growingFlags.get(index)){
                                    libraryQueueMessage="Réception Stitch progressif";
                                    growing=new UsbDlnaFlacCache.Growing(app,trackUri.toString(),
                                        ()->libraryQueueStop||libraryJumpTo>=0);
                                    growing.awaitHeader();
                                    trackUri=android.net.Uri.fromFile(growing.source);
                                } else {
                                    remoteCopy=UsbDlnaFlacCache.fetch(app,trackUri.toString(),()->libraryQueueStop||libraryJumpTo>=0);
                                    trackUri=android.net.Uri.fromFile(remoteCopy);
                                }
                            }
                            int[] format=UsbMusicFile.inspectFlac(app,trackUri);
                        libraryRate=format[0];libraryBits=format[1];
                        if(libraryQueueStop)break;
                        if(libraryJumpTo>=0){index=libraryJumpTo;libraryJumpTo=-1;continue;}
                        JSONObject clock=new JSONObject(setClockRate(app,format[0]));
                        if(!clock.optBoolean("ok",false)){
                            libraryQueueError="Horloge USB : "+clock.optString("error",clock.toString());break;
                        }
                        if(libraryQueueStop)break;
                        if(libraryJumpTo>=0){index=libraryJumpTo;libraryJumpTo=-1;continue;}
                        libraryAccumulatedPauseMs=0;libraryPauseStartMs=0;
                        libraryTrackStartMs=android.os.SystemClock.elapsedRealtime();
                        libraryQueueMessage=growing!=null?"Initialisation DAC · Stitch":"PLAYING";
                        String raw=testMusicUri(app,trackUri,format[0],format[1]==24,growing);
                        JSONObject result=new JSONObject(raw);
                        if(libraryQueueStop)break;
                        if(libraryJumpTo>=0){index=libraryJumpTo;libraryJumpTo=-1;continue;}
                        if(!result.optBoolean("ok",false)){
                            libraryQueueError="Piste "+(index+1)+" : "+result.optString("error","Échec du transport USB");break;
                        }
                        index++;
                        } finally {
                            if(growing!=null)growing.close();
                            if(remoteCopy!=null && remoteCopy.exists() && !remoteCopy.delete())
                                android.util.Log.w("VirtuosoDLNA","Temporaire conservé : "+remoteCopy.getName());
                        }
                    }
                    if(libraryQueueStop)libraryQueueMessage="Arrêt demandé";
                    else if(!libraryQueueError.isEmpty())libraryQueueMessage="Erreur de lecture";
                    else libraryQueueMessage="File terminée";
                }catch(Exception e){
                    if(!libraryQueueStop)libraryQueueError=e.toString();
                    libraryQueueMessage=libraryQueueStop?"Arrêt demandé":"Erreur de lecture";
                }
                finally{
                    libraryQueuePaused=false;
                    try{release();}catch(Exception ignored){}
                    libraryQueueRunning=false;
                }
            },"Virtuoso-USB-Library");worker.setDaemon(true);worker.start();
            return libraryQueueStatus();
        }catch(Exception e){
            try{return new JSONObject().put("ok",false).put("error",e.toString()).toString();}
            catch(Exception ignored){return "{\"ok\":false}";}
        }
    }
    public static void stopLibraryQueue(){libraryQueueStop=true;libraryQueuePaused=false;UsbNativePcm.stopWav();}
    public static String pauseResumeLibraryQueue(){
        try{
            if(!libraryQueueRunning)return new JSONObject().put("ok",false).put("error","Aucune lecture USB active").toString();
            libraryQueuePaused=!libraryQueuePaused;
            long now=android.os.SystemClock.elapsedRealtime();
            if(libraryQueuePaused)libraryPauseStartMs=now;
            else if(libraryPauseStartMs>0){libraryAccumulatedPauseMs+=now-libraryPauseStartMs;libraryPauseStartMs=0;}
            UsbNativePcm.pausePlayback(libraryQueuePaused);
            return libraryQueueStatus();
        }catch(Exception e){return "{\"ok\":false,\"error\":\"usb_pause_failed\"}";}
    }
    public static String navigateLibraryQueue(int delta){
        try{
            if(!libraryQueueRunning)return new JSONObject().put("ok",false).put("error","Aucune lecture USB active").toString();
            int target=libraryQueueIndex+delta;
            if(target<0||target>=libraryQueueCount)
                return new JSONObject().put("ok",false).put("error","Piste hors de la file").toString();
            libraryJumpTo=target;libraryQueuePaused=false;UsbNativePcm.stopWav();
            return libraryQueueStatus();
        }catch(Exception e){return "{\"ok\":false}";}
    }
    public static String libraryQueueStatus(){
        try{
            long now=android.os.SystemClock.elapsedRealtime();
            long until=libraryQueuePaused&&libraryPauseStartMs>0?libraryPauseStartMs:now;
            double pos=libraryQueueRunning&&libraryTrackStartMs>0?Math.max(0,(until-libraryTrackStartMs-libraryAccumulatedPauseMs)/1000.0):0;
            return new JSONObject().put("ok",true).put("running",libraryQueueRunning)
                .put("paused",libraryQueuePaused).put("index",libraryQueueIndex).put("count",libraryQueueCount)
                .put("title",libraryQueueTitle).put("message",libraryQueueMessage)
                .put("rate_hz",libraryRate).put("bits",libraryBits).put("pos",pos)
                .put("error",libraryQueueError).toString();
        }catch(Exception e){return "{\"ok\":false}";}
    }
    // Album worker is independent of HTTP request lifetime and survives page refresh.
    private static volatile boolean albumRunning=false, albumStop=false;
    private static volatile int albumIndex=0, albumCount=0;
    private static volatile String albumTitle="",albumMessage="Aucun album lancé";
    private static volatile String albumLastResult="";
    public static synchronized String startAlbum(Context context){return startAlbumAtRate(context,44100);}
    public static synchronized String startAlbum48(Context context){return startAlbumAtRate(context,48000);}
    public static synchronized String startAlbum88(Context context){return startAlbumAtRate(context,88200);}
    public static synchronized String startAlbum96(Context context){return startAlbumAtRate(context,96000);}
    public static synchronized String startAlbum192(Context context){return startAlbumAtRate(context,192000);}
    public static synchronized String startAlbum24_48(Context context){return startAlbumAtRate(context,48000,true);}
    public static synchronized String startAlbum24_88(Context context){return startAlbumAtRate(context,88200,true);}
    public static synchronized String startAlbum24_96(Context context){return startAlbumAtRate(context,96000,true);}
    public static synchronized String startAlbum24_192(Context context){return startAlbumAtRate(context,192000,true);}
    private static synchronized String startAlbumAtRate(Context context,int albumRate){return startAlbumAtRate(context,albumRate,false);}
    private static synchronized String startAlbumAtRate(Context context,int albumRate,boolean pcm24){
        try{
            if(albumRunning || libraryQueueRunning)return new JSONObject().put("ok",false).put("error","album_already_running").toString();
            java.util.List<android.net.Uri> tracks=UsbMusicFile.albumTracks();
            java.util.List<String> names=UsbMusicFile.albumNames();
            if(tracks.isEmpty())return new JSONObject().put("ok",false).put("error","Aucun FLAC/WAV dans le dossier (ou sélection manquante) : "+UsbMusicFile.albumError()).toString();
            if(tracks.size()>100)return new JSONObject().put("ok",false).put("error","Dossier limité à 100 pistes pour ce test").toString();
            if(connection==null || claimedInterface==null)return new JSONObject().put("ok",false).put("error","Réserve le DAC avant de lancer l’album").toString();
            // Always negotiate the requested album clock, in BOTH directions.
            // 0.840 set it only for 48 kHz; a later 44.1 kHz album therefore
            // failed with clock_not_verified_at_44100 until DAC release/reclaim.
            JSONObject clockResult=new JSONObject(setClockRate(context,albumRate));
            if(!clockResult.optBoolean("ok",false)){
                return new JSONObject().put("ok",false)
                    .put("error","album_clock_change_failed")
                    .put("requested_rate_hz",albumRate)
                    .put("clock_diagnostic",clockResult).toString();
            }
            final java.util.ArrayList<android.net.Uri> queue=new java.util.ArrayList<>(tracks);
            final java.util.ArrayList<String> titles=new java.util.ArrayList<>(names);
            final Context app=context.getApplicationContext();
            albumRunning=true;albumStop=false;albumIndex=0;albumCount=queue.size();albumLastResult="";
            albumTitle="";albumMessage="File prête ("+albumRate+" Hz)";
            Thread worker=new Thread(()->{
                try{
                    for(int i=0;i<queue.size();i++){
                        if(albumStop){albumMessage="Arrêt demandé";break;}
                        albumIndex=i+1;albumTitle=titles.get(i);albumMessage="Lecture en cours";
                        String raw=testMusicUri(app,queue.get(i),albumRate,pcm24);albumLastResult=raw;
                        JSONObject r=new JSONObject(raw);
                        if(!r.optBoolean("ok",false)){
                            albumMessage="Échec piste "+(i+1)+" : "+r.optString("error","transport USB incomplet");break;
                        }
                        if(albumStop){albumMessage="Arrêt demandé";break;}
                        albumMessage="Piste "+(i+1)+" terminée";
                    }
                    if(!albumStop && albumIndex==albumCount && albumMessage.startsWith("Piste "))albumMessage="Album terminé";
                }catch(Exception e){albumMessage="Erreur album : "+e.toString();}
                finally{albumRunning=false;}
            },"Virtuoso-USB-Album");worker.setDaemon(true);worker.start();
            return albumStatus();
        }catch(Exception e){albumRunning=false;return "{\"ok\":false,\"error\":\"album_start_failed\"}";}
    }
    public static String albumStatus(){
        try{return new JSONObject().put("ok",true).put("running",albumRunning)
          .put("index",albumIndex).put("count",albumCount).put("title",albumTitle)
          .put("message",albumMessage).put("last_result",albumLastResult).toString();}
        catch(Exception e){return "{\"ok\":false}";}
    }
    public static void stopAlbum(){albumStop=true;UsbNativePcm.stopWav();}
    public static synchronized String status() {
        try {JSONObject res=reply(true,"État de la session USB");res.put("last_error",lastError);return res.toString();}
        catch(Exception e){return "{\"ok\":false}";}
    }
    private static void close() {
        if(connection != null) {
            try {if(claimedInterface != null) connection.releaseInterface(claimedInterface);} catch(Exception ignored){}
            try {connection.close();} catch(Exception ignored){}
        }
        connection=null;claimedInterface=null;selectedDeviceName=null;
    }
    public static synchronized String release() {
        boolean wasClaimed = connection != null && claimedInterface != null;
        close();
        if (wasClaimed) androidAudioReconnectionMayBeRequired = true;
        try {return reply(true,wasClaimed
          ? "Virtuoso a fermé sa connexion. Le retour du son Android n'est pas vérifiable : débranche puis rebranche le DAC si nécessaire."
          : "Aucune interface réservée par Virtuoso.").toString();}
        catch(Exception e){return "{\"ok\":false}";}
    }
    public static synchronized String claim(Context context, String deviceName) {
        try {
            if(connection!=null) return reply(false,"Une interface est déjà réservée. Libère-la avant de changer de DAC.").toString();
            UsbManager manager=(UsbManager)context.getSystemService(Context.USB_SERVICE);
            UsbDevice chosen=manager==null?null:manager.getDeviceList().get(deviceName);
            if(chosen==null || !audio(chosen)) return reply(false,"DAC USB Audio introuvable").toString();
            if(!manager.hasPermission(chosen)) return reply(false,"Autorisation Android requise d'abord").toString();
            UsbInterface control=null;
            for(int i=0;i<chosen.getInterfaceCount();i++){
                UsbInterface candidate=chosen.getInterface(i);
                if(candidate.getInterfaceClass()==UsbConstants.USB_CLASS_AUDIO && candidate.getInterfaceSubclass()==1){control=candidate;break;}
            }
            if(control==null)return reply(false,"Interface de contrôle USB Audio absente").toString();
            UsbDeviceConnection handle=manager.openDevice(chosen);
            if(handle==null)return reply(false,"Impossible d'ouvrir le périphérique USB").toString();
            boolean success=false;
            try {success=handle.claimInterface(control,true);} catch(Exception e){lastError=e.toString();}
            if(!success){handle.close();return reply(false,"Réservation impossible, aucune connexion maintenue").toString();}
            connection=handle;claimedInterface=control;selectedDeviceName=chosen.getDeviceName();lastError="";
            androidAudioReconnectionMayBeRequired = true;
            return reply(true,"Interface AudioControl réservée (sans sortie audio USB directe)").toString();
        } catch(Exception e){close();lastError=e.toString();
            try {return reply(false,"Erreur de réservation USB : "+e).toString();}
            catch(Exception ignored){return "{\"ok\":false}";}
        }
    }
}
