from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
JAVA=ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio'
PY=ROOT/'app/src/main/python/fredplayer_beta510.py'

def test_album_folder_picker_and_result():
    x=(JAVA/'UsbMusicFile.java').read_text()
    assert 'ACTION_OPEN_DOCUMENT_TREE' in x
    assert 'buildChildDocumentsUriUsingTree' in x
    assert 'selectedAlbum(Context' in x
    assert 'order.sort' in x

def test_album_is_sequential_in_worker():
    x=(JAVA/'UsbExclusiveSession.java').read_text()
    assert 'for(int i=0;i<queue.size();i++)' in x
    assert 'String raw=testMusicUri(app,queue.get(i),albumRate)' in x
    assert 'if(!r.optBoolean("ok",false))' in x
    assert 'albumRunning=false' in x

def test_selection_activity_wired():
    x=(JAVA/'MainActivity.java').read_text()
    assert 'PICK_ALBUM' in x and 'UsbMusicFile.selectedAlbum(this,resultCode,data)' in x

def test_ui_and_endpoint_wiring():
    x=PY.read_text()
    for route in ('/api/usb/album-select','/api/usb/album-play','/api/usb/album-stop','/api/usb/album-selection','/api/usb/album-status'):
        assert route in x
    assert 'usbPlayAlbum()' in x
