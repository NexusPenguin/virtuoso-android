from pathlib import Path
import fredplayer_beta510 as app


def test_dlna_opaque_url_protocol_info():
    assert app._is_flac_item({'url':'http://192.168.1.2:9200/music/17233','protocol_info':'http-get:*:audio/flac:*'})
    assert app._is_flac_item({'url':'http://192.168.1.2/music?id=4','mime':'audio/x-flac'})
    assert not app._is_flac_item({'url':'http://192.168.1.2/mp3/3','protocol_info':'http-get:*:audio/mpeg:*'})


def test_external_txt_and_lrc(tmp_path):
    music=tmp_path/'Song.flac';music.write_bytes(b'fLaC')
    (tmp_path/'Song.txt').write_text('hello world',encoding='utf8')
    assert app._read_external_lyrics({'url':music.as_uri()})['lyrics']=='hello world'
    (tmp_path/'Song.lrc').write_text('[00:01.00]first',encoding='utf8')
    assert app._read_external_lyrics({'url':music.as_uri()})['tag']=='.lrc'


def test_js_request_guards():
    src=Path(app.__file__).read_text()
    assert 'requestId!==lyricsAvailabilitySequence' in src
    assert 'requestId!==lyricsDisplaySequence' in src
    assert "if result.get('status')=='ok':" in src
