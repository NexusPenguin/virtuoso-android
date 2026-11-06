from pathlib import Path
R=Path(__file__).resolve().parents[1]
J=R/'app/src/main/java/fr/fredbottaro/ultimateaudio'

def test_48_clock_checked():
    s=(J/'UsbExclusiveSession.java').read_text()
    assert 'setClockRate(context,albumRate)' in s  # 0.841: both 44.1 and 48 kHz
    assert 'verified_rate_hz' in s
    assert 'hz==rateHz' in s
    assert 'clock_not_verified_at_'+chr(34)+'+rateHz' in s

def test_decoder_bound_to_48():
    s=(J/'UsbFlacDecoder.java').read_text()
    assert 'expectedRate' in s
    assert 'format.getInteger(MediaFormat.KEY_SAMPLE_RATE)!=expectedRate' in s
    assert 'decoded.getInteger(MediaFormat.KEY_SAMPLE_RATE)!=expectedRate' in s

def test_native_usb_timing_48000():
    s=(R/'app/src/main/cpp/usb_iso_engine.cpp').read_text()
    a=s.split('Java_fr_fredbottaro_ultimateaudio_UsbNativePcm_sendIsoWav834',1)[1]
    assert 'tick*rate/8000' in a
    assert '(tick+1)*rate/8000' in a
    assert 'totalFrames*8000+rate-1' in a

def test_album_48_route():
    s=(R/'app/src/main/python/fredplayer_beta510.py').read_text()
    assert '/api/usb/album-play-48000' in s
    assert 'usbPlayAlbum48()' in s
    assert 'startAlbum48(ctx)' in s
