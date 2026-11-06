"""Renderer integration tests with an AndroidAudioBridge fake."""
import importlib.util
import sys
import unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'app/src/main/python'
sys.path.insert(0,str(root))
spec=importlib.util.spec_from_file_location('renderer_for_test',root/'virtuoso_media_renderer.py')
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)

class FakeBridge:
    def __init__(self):self.uri='';self.calls=[];self.state='STOPPED'
    def stop(self):self.calls.append('stop');self.state='STOPPED'
    def play(self,uri):self.uri=uri;self.calls.append(('play',uri));self.state='PLAYING'
    def pauseResume(self):self.state='PAUSED_PLAYBACK' if self.state=='PLAYING' else 'PLAYING'
    def statusJson(self):
        import json
        return json.dumps({'state':self.state,'position_ms':10,'duration_ms':100000})

class RendererIntegration(unittest.TestCase):
    def setUp(self):
        self.bridge=FakeBridge();r._BRIDGE=self.bridge
        r._QUEUE=r.QueueState();r._PAIRS=r.PairingRegistry()
        r._QUEUE_ACTIVE=False;r._URI='';r._META='';r._NEXT_URI='';r._NEXT_META=''
        self.tracks=[{'uri':'http://server/1.flac','title':'Un','artist':'Artist'},
                     {'uri':'http://server/2.flac','title':'Deux','artist':'Artist'},
                     {'uri':'http://server/3.flac','title':'Trois','artist':'Artist'}]
        self.request=r._PAIRS.request('my-phone','Phone')
        self.token=r._PAIRS.approve(self.request)
    def cmd(self,action,**kw):
        return r._queue_dispatch({'action':action,**kw},'my-phone',self.token)
    def test_full_queue_local_navigation_and_metadata(self):
        self.cmd('queue.replace',tracks=self.tracks,index=0)
        self.assertEqual(self.bridge.uri,'http://server/1.flac')
        self.assertEqual(r.now_playing()['title'],'Un')
        r.local_control('nav',1)
        self.assertEqual(self.bridge.uri,'http://server/2.flac')
        r.local_control('nav',-1)
        self.assertEqual(self.bridge.uri,'http://server/1.flac')
        self.assertEqual(self.cmd('queue.state')['count'],3)
    def test_remote_pause_resume_keeps_track_visible(self):
        self.cmd('queue.replace',tracks=self.tracks,index=0)
        self.assertEqual(r.now_playing()['title'],'Un')
        self.assertEqual(r.now_playing()['transport'],'PLAYING')
        r.local_control('playpause')
        self.assertEqual(r.now_playing()['transport'],'PAUSED_PLAYBACK')
        self.assertEqual(r.now_playing()['title'],'Un')
        r.local_control('playpause')
        self.assertEqual(r.now_playing()['transport'],'PLAYING')

    def test_upnp_controller_track_and_local_pause(self):
        import html
        didl='<DIDL-Lite xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/"><item><dc:title>Symphonie numéro 4</dc:title><upnp:artist>Compositeur</upnp:artist><upnp:album>Intégrale</upnp:album></item></DIDL-Lite>'
        r._action('AVTransport','SetAVTransportURI',{'InstanceID':'0','CurrentURI':'http://server/beethoven.flac','CurrentURIMetaData':didl})
        r._action('AVTransport','Play',{'InstanceID':'0'})
        current=r.now_playing()
        self.assertEqual(current['title'],'Symphonie numéro 4')
        self.assertEqual(current['artist'],'Compositeur')
        r.local_control('playpause')
        self.assertEqual(r.now_playing()['transport'],'PAUSED_PLAYBACK')

    def test_revocation_immediate(self):
        self.cmd('queue.replace',tracks=self.tracks,index=0)
        r._PAIRS.revoke('my-phone')
        with self.assertRaises(PermissionError):self.cmd('queue.next')
    def test_upnp_takeover_ends_private_queue(self):
        self.cmd('queue.replace',tracks=self.tracks,index=0)
        r._action('AVTransport','SetAVTransportURI',{'InstanceID':'0','CurrentURI':'http://example/other.mp3'})
        self.assertFalse(r._QUEUE_ACTIVE)
        self.assertEqual(r._URI,'http://example/other.mp3')
    def test_upnp_next_previous_with_queue(self):
        self.cmd('queue.replace',tracks=self.tracks,index=1)
        r._action('AVTransport','Next',{'InstanceID':'0'})
        self.assertEqual(self.bridge.uri,'http://server/3.flac')
        r._action('AVTransport','Previous',{'InstanceID':'0'})
        self.assertEqual(self.bridge.uri,'http://server/2.flac')
    def test_no_unauthorized_queue_commands(self):
        with self.assertRaises(PermissionError):
            r._queue_dispatch({'action':'queue.replace','tracks':self.tracks,'index':0},'attacker','wrong')
        self.assertFalse(r._QUEUE_ACTIVE)

if __name__=='__main__':unittest.main()
