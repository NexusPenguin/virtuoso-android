"""Remote engine selection: simulated USB only, no claim of DAC verification."""
import json
import unittest
from test_renderer_queue_v1 import r, FakeBridge


class Native:
    def __init__(self):
        self.starts=[]; self.stops=0; self.fail=False
        self.status={'ok':True,'running':False,'index':0,'message':'','paused':False}
    def libraryQueueStatus(self):return json.dumps(self.status)
    def startLibraryQueue(self,ctx,rows,index):
        self.starts.append((ctx,json.loads(rows),index))
        if self.fail:return json.dumps({'ok':False,'error':'DAC absent'})
        self.status.update(running=True,index=index,message='Préparation',paused=False)
        return self.libraryQueueStatus()
    def stopLibraryQueue(self):
        self.stops+=1;self.status.update(running=False,message='Arrêt demandé',paused=False)
    def pauseResumeLibraryQueue(self):
        self.status['paused']=not self.status['paused']
        return self.libraryQueueStatus()
    def navigateLibraryQueue(self,delta):
        self.status['index']+=delta
        return self.libraryQueueStatus()


class RemoteBitPerfect(unittest.TestCase):
    def setUp(self):
        self.bridge=FakeBridge(); self.bridge.getContext=lambda:'context'
        self.native=Native(); self.takeovers=[];self.selected=True
        r._BRIDGE=self.bridge;r._QUEUE=r.QueueState();r._PAIRS=r.PairingRegistry()
        r._USB_REMOTE=False;r._USB_FULL_QUEUE=False;r._QUEUE_ACTIVE=False
        r._URI=r._META=r._NEXT_URI=r._NEXT_META=''
        r.configure_usb_transport(lambda:self.selected,lambda:self.native,lambda:self.takeovers.append(True))
        self.token=r._PAIRS.approve(r._PAIRS.request('phone','Phone'))
        self.tracks=[{'uri':f'http://server/{i}.flac','title':f'Track {i}','duration':'60'} for i in range(3)]
    def tearDown(self):
        r.forget_remote_usb();r.configure_usb_transport(lambda:False,None,lambda:None)
    def cmd(self,action,**kw):
        return r._queue_dispatch({'action':action,**kw},'phone',self.token)
    def soap(self,action,**kw):return r._action('AVTransport',action,kw)
    def playing(self):
        self.native.status.update(message='PLAYING',rate_hz=44100,bits=16,pos=5.0)
    def test_native_full_queue_and_autonext(self):
        self.cmd('queue.replace',tracks=self.tracks,index=1)
        self.assertEqual(self.native.starts[0][2],1)
        self.assertEqual(len(self.native.starts[0][1]),3)
        self.assertEqual(self.cmd('queue.state')['transport'],'TRANSITIONING')
        self.playing()
        self.assertEqual(self.cmd('queue.state')['native_rate_hz'],44100)
        self.native.status['index']=2
        q=self.cmd('queue.state')
        self.assertEqual((q['index'],q['current_uri'],q['duration_ms']),(2,self.tracks[2]['uri'],60000))
        self.assertEqual(r.now_playing()['title'],'Track 2')
        self.assertEqual(len(self.native.starts),1)
        self.assertFalse(any(isinstance(c,tuple) and c[0]=='play' for c in self.bridge.calls))
    def test_pause_resume_previous_and_stop(self):
        self.cmd('queue.replace',tracks=self.tracks,index=1);self.playing()
        self.cmd('transport.pause')
        self.assertEqual(self.cmd('queue.state')['transport'],'PAUSED_PLAYBACK')
        self.cmd('transport.play')
        self.assertEqual(self.cmd('queue.state')['transport'],'PLAYING')
        self.cmd('queue.previous')
        self.assertEqual(self.cmd('queue.state')['index'],0)
        self.soap('Stop')
        self.assertFalse(self.native.status['running'])
        self.assertEqual(len(self.native.starts),1)
    def test_standard_upnp_respects_bitperfect(self):
        self.soap('SetAVTransportURI',CurrentURI=self.tracks[0]['uri'])
        self.soap('Play')
        self.playing()
        self.assertEqual(self.soap('GetTransportInfo')['CurrentTransportState'],'PLAYING')
        self.soap('SetNextAVTransportURI',NextURI=self.tracks[1]['uri'])
        self.soap('Next')
        self.assertEqual(self.native.starts[-1][1][0]['uri'],self.tracks[1]['uri'])
        with self.assertRaises(RuntimeError):self.soap('Seek',Unit='REL_TIME',Target='00:00:10')
        self.soap('Stop')
        self.assertEqual(self.bridge.uri,'')
    def test_android_selection_unchanged(self):
        self.selected=False
        self.cmd('queue.replace',tracks=self.tracks,index=0)
        self.assertEqual(self.bridge.uri,self.tracks[0]['uri'])
        self.assertEqual(self.native.starts,[])
    def test_no_dac_does_not_fallback(self):
        self.native.fail=True
        with self.assertRaisesRegex(RuntimeError,'DAC absent'):
            self.cmd('queue.replace',tracks=self.tracks,index=0)
        self.assertEqual(self.bridge.uri,'')
        self.assertFalse(r.remote_usb_owned())
    def test_local_takes_back_ownership(self):
        self.cmd('queue.replace',tracks=self.tracks,index=0)
        r.forget_remote_usb()
        self.assertFalse(r.remote_usb_owned())
        self.assertIsNone(r.now_playing())
        self.assertFalse(r._QUEUE_ACTIVE)
    def test_remote_stitch_not_silently_routed_to_android(self):
        self.soap('SetAVTransportURI',CurrentURI='http://phone:8765/album.flac?g=1')
        with self.assertRaisesRegex(RuntimeError,'Stitch'):
            self.soap('Play')
        self.assertEqual(self.bridge.uri,'')
        self.assertEqual(self.native.starts,[])
    def test_empty_queue_stops_native(self):
        self.cmd('queue.replace',tracks=self.tracks,index=0)
        self.cmd('queue.replace',tracks=[],index=-1)
        self.assertFalse(self.native.status['running'])
        self.assertFalse(r._QUEUE_ACTIVE)
    def test_async_usb_error_state(self):
        self.cmd('queue.replace',tracks=self.tracks,index=0)
        self.native.status.update(running=False,message='Erreur de lecture',error='FLAC invalide')
        state=self.cmd('queue.state')
        self.assertEqual(state['transport'],'STOPPED')
        self.assertEqual(state['usb_error'],'FLAC invalide')
        self.assertEqual(self.bridge.uri,'')

if __name__=='__main__':unittest.main()
