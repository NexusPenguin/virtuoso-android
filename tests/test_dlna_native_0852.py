from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PY_SOURCE=(ROOT/'app/src/main/python/fredplayer_beta510.py').read_text()
JAVA=(ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio/UsbExclusiveSession.java').read_text()
CACHE=(ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio/UsbDlnaFlacCache.java').read_text()
def test_dlna_supported_with_local():
    assert "STATE.get('source_type') not in ('local','upnp')" in PY_SOURCE
    assert "uri.startswith(('content://','http://','https://'))" in PY_SOURCE
    assert 'raw.startsWith("http://")' in JAVA
    assert 'raw.startsWith("https://")' in JAVA
def test_no_usb_decoder_rewrite():
    assert 'UsbMusicFile.inspectFlac(app,trackUri)' in JAVA
    assert 'testMusicUri(app,trackUri,format[0],format[1]==24)' in JAVA
    assert 'UsbDlnaFlacCache.fetch' in JAVA
    assert 'remoteCopy.delete()' in JAVA
def test_network_download_restricts_and_cleans():
    assert 'setConnectTimeout(8000)' in CACHE
    assert 'setReadTimeout(15000)' in CACHE
    assert 'setInstanceFollowRedirects(false)' in CACHE
    assert 'if(status!=200)' in CACHE
    assert 'if(!done && target.exists())target.delete()' in CACHE
