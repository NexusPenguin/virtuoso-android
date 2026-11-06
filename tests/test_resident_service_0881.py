from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
JAVA=ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio'

def test_service_present_and_promoted_before_locks():
    code=(JAVA/'VirtuosoResidentService.java').read_text()
    assert 'START_STICKY' in code
    assert '.setOngoing(true)' in code
    assert 'PARTIAL_WAKE_LOCK' in code
    assert code.index('startForeground(') < code.index('acquireLocks();')

def test_manifest_and_main_start():
    manifest=(ROOT/'app/src/main/AndroidManifest.xml').read_text()
    main=(JAVA/'MainActivity.java').read_text()
    assert 'android:name=".VirtuosoResidentService"' in manifest
    assert 'android:stopWithTask="false"' in manifest
    assert 'startResidentService();' in main
    assert 'startForegroundService(intent);' in main

def test_no_competing_backend_start_or_usb_reset():
    resident=(JAVA/'VirtuosoResidentService.java').read_text()
    assert 'start_server' not in resident
    assert 'UsbExclusiveSession.release' not in resident
