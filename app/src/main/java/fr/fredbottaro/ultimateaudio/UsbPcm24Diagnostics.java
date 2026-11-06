package fr.fredbottaro.ultimateaudio;

import org.json.JSONObject;

/** Offline PCM24 packer self-test. Never reports actual device bit-perfect status. */
public final class UsbPcm24Diagnostics {
    private UsbPcm24Diagnostics() {}
    public static String run() {
        JSONObject o = new JSONObject();
        try {
            int[] v=UsbNativePcm.verifyPcm24Packing();
            if (v==null || v.length<5) {
                o.put("ok", false).put("reason", "native_module_unavailable");
            } else {
                o.put("ok", v[0]==1)
                 .put("samples_tested", v[1]).put("samples_equal", v[2])
                 .put("nonzero_low_bytes_preserved", v[3])
                 .put("packed_bytes", v[4]);
            }
            o.put("test_scope", "synthetic_pcm24_to_pcm32_native_packer_only")
             .put("real_flac_decoder_verified", false)
             .put("real_usb_payload_verified", false)
             .put("bit_perfect_verified", false)
             .put("message", "Test interne de conversion PCM24. Ne certifie ni le décodeur musical ni le flux reçu par le DAC.");
        } catch (Exception e) {
            try { o.put("ok",false).put("error",e.toString()); } catch(Exception ignored) {}
        }
        return o.toString();
    }
}
