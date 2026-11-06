from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "app/src/main/java/fr/fredbottaro/ultimateaudio/UsbExclusiveSession.java"

def test_both_album_rates_reconfigure_clock():
    src = SRC.read_text()
    assert 'JSONObject clockResult=new JSONObject(setClockRate(context,albumRate));' in src
    assert 'if(albumRate==48000){JSONObject clockResult=' not in src
    assert 'clock_diagnostic' in src
    assert 'testMusicUri(app,queue.get(i),albumRate)' in src

def test_clock_check_precedes_thread_start():
    src = SRC.read_text()
    pos = src.index('private static synchronized String startAlbumAtRate(')
    start = src.index('JSONObject clockResult=new JSONObject(setClockRate(context,albumRate));', pos)
    run = src.index('Thread worker=new Thread(', pos)
    assert start < run
