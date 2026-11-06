from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
JAVA=(ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio/LocalLibraryBridge.java').read_text(encoding='utf-8')
PY=(ROOT/'app/src/main/python/fredplayer_beta510.py').read_text(encoding='utf-8')

def test_zero_modified_forces_metadata_refresh():
    assert 'modified > 0L && previousModified > 0L' in JAVA

def test_traversal_errors_separate_from_metadata_errors():
    assert 'traversalErrors == 0' in JAVA
    assert 'traversalErrors++;' in JAVA

def test_refresh_while_scanning_is_queued():
    assert "STATE['local_rescan_pending']=True" in PY
    assert "mp3f-local-rescan-pending" in PY

def test_progress_can_publish_same_track_count_for_tag_changes():
    assert 'count==last_count:continue' not in PY
    assert 'abs(count-last_count)<512' in PY

def test_version_0879():
    props=(ROOT/'version.properties').read_text()
    assert 'androidVersion=0.881' in props
    assert 'versionCode=51130' in props
    assert 'APK_0.881' in PY
