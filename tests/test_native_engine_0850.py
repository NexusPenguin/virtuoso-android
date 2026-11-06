"""Transport routing smoke tests; no fabricated DAC/hardware results."""
import json, unittest
from unittest.mock import patch
import fredplayer_beta510 as app

class FakeUsb:
    def __init__(self): self.calls=[]
    def startLibraryQueue(self, ctx, rows, index):
        self.calls.append((ctx,json.loads(rows),index))
        return json.dumps({'ok':True,'running':True,'index':index})

class TestNativeRouting850(unittest.TestCase):
    def setUp(self):
        self.original=dict(app.STATE)
        self.usb=FakeUsb()
    def tearDown(self):
        app.STATE.clear();app.STATE.update(self.original)
    def test_engine_rejects_remote_cast(self):
        app.STATE.update({'audio_output':'renderer','source_type':'local','audio_engine':'android'})
        with self.assertRaisesRegex(RuntimeError,'destination locale'):
            app.choose_audio_engine('virtuoso')
    def test_engine_rejects_network_catalog(self):
        app.STATE.update({'audio_output':'android','source_type':'smb','audio_engine':'android'})
        with self.assertRaisesRegex(RuntimeError,'bibliothèque Locale'):
            app.choose_audio_engine('virtuoso')
    def test_native_queue_uses_selected_catalog_and_start_index(self):
        app.STATE.update({'audio_output':'android','source_type':'local','audio_engine':'virtuoso',
            'items':[{'uri':'content://provider/document/1','file_name':'1.flac','title':'One'},
                     {'uri':'content://provider/document/2','file_name':'2.flac','title':'Two'}]})
        with patch.object(app,'_android_audio_bridge',return_value=None),\
             patch.object(app,'_usb_engine_class',return_value=self.usb),\
             patch.object(app,'_android_audio_bridge_context_0815',return_value='context'),\
             patch.object(app,'_usb_engine_status',return_value={'running':False}):
            res=app._start_usb_library(1)
        self.assertTrue(res['preparing'])
        self.assertEqual(self.usb.calls[0][2],1)
        self.assertEqual([x['title'] for x in self.usb.calls[0][1]],['One','Two'])
    def test_native_mode_refuses_unsupported_format_without_playing(self):
        app.STATE.update({'audio_output':'android','source_type':'local','audio_engine':'virtuoso',
            'items':[{'uri':'content://provider/document/2','file_name':'2.mp3','title':'MP3'}]})
        with self.assertRaisesRegex(RuntimeError,'FLAC locaux'):
            app._start_usb_library(0)
    def test_native_volume_stays_fixed(self):
        app.STATE.update({'audio_output':'android','audio_engine':'virtuoso'})
        self.assertFalse(app.get_audio_volume()['available'])
        with self.assertRaisesRegex(RuntimeError,'0 dB'):
            app.set_audio_volume(80)

if __name__=='__main__': unittest.main()
