from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
JAVA=(ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio/LocalLibraryBridge.java').read_text()
SERVER=(ROOT/'app/src/main/python/virtuoso_media_server.py').read_text()
APP=(ROOT/'app/src/main/python/fredplayer_beta510.py').read_text()

def test_saf_reuses_unchanged_rows():
    assert 'previous.optLong("size", -1L) == size' in JAVA
    assert 'previous.optLong("modified", -1L) == modified' in JAVA
    assert 'reusedSeen++' in JAVA

def test_saf_publishes_progressively_and_atomically():
    assert 'maybePublish(out, tmp, treeUriString, rows, publishState)' in JAVA
    assert 'StandardCopyOption.ATOMIC_MOVE' in JAVA
    assert 'result.put("scanning", !complete)' in JAVA

def test_media_server_uses_live_saf_catalogue_and_dynamic_update_id():
    assert 'bridge.getCatalogPath(uri)' in SERVER
    assert "_UPDATE_ID=(_UPDATE_ID+1)%4294967296" in SERVER
    assert "'<Id>%d</Id>'%_system_update_id()" in SERVER

def test_cached_local_library_rescans_in_background():
    assert "name='mp3f-local-rescan'" in APP
    assert 'def _local_progress_publisher' in APP
