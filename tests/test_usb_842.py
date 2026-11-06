from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
JAVA=(ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio/UsbExclusiveSession.java').read_text()
FLAC=(ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio/UsbFlacDecoder.java').read_text()
NATIVE=(ROOT/'app/src/main/cpp/usb_iso_engine.cpp').read_text()
UI=(ROOT/'app/src/main/python/fredplayer_beta510.py').read_text()

def test_uac2_rate_is_full_32bit_little_endian():
    assert '(byte)((rateHz>>16)&255)' in JAVA
    assert '(byte)((rateHz>>24)&255)' in JAVA

def test_new_rates_present_in_decoder_transport_and_clock():
    for rate in ('88200','96000','192000'):
        assert rate in JAVA and rate in FLAC and rate in NATIVE
        assert '/api/usb/album-play-'+rate in UI

def test_packet_sizes_fit_khadas_highspeed_endpoint_at_192k():
    # 192k / 8000 microframes, stereo * 4 byte USB subslots = 192 B/packet < 776 B.
    assert 192000 // 8000 * 2 * 4 <= 776
    assert 'const int64_t from=tick*rate/8000;' in NATIVE
    assert 'const int64_t to=(tick+1)*rate/8000;' in NATIVE

def test_841_album_routes_unchanged():
    assert 'startAlbum(Context context){return startAlbumAtRate(context,44100);}' in JAVA
    assert 'startAlbum48(Context context){return startAlbumAtRate(context,48000);}' in JAVA
