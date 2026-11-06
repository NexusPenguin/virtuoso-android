import unittest
from unittest.mock import patch
import fredplayer_beta510 as app

class ControllerSync0812(unittest.TestCase):
    def test_snapshot_uses_renderer_index_and_metadata(self):
        queue={'index':1,'count':2,'transport':'PAUSED_PLAYBACK','position_ms':2000,
               'duration_ms':10000,'tracks':[{'title':'Une','uri':'http://host/1'},
               {'title':'Deux','artist':'Artiste','album':'Album','art':'http://host/art.jpg','uri':'http://host/2'}]}
        with patch.object(app,'_vq_remote_state',return_value=queue):
            snap=app._vq_controller_snapshot()
        self.assertEqual(snap['title'],'Deux')
        self.assertEqual(snap['index'],1)
        self.assertEqual(snap['art'],'http://host/art.jpg')
        self.assertEqual(snap['transport'],'PAUSED_PLAYBACK')
    def test_remote_pause_does_not_restart_first_track(self):
        with patch.dict(app.STATE,{'vq_active_host':'192.0.2.55','audio_output':'renderer','stopped':True}):
            with patch.object(app,'_vq_remote_state',return_value={'transport':'PLAYING'}), patch.object(app,'_vq_remote_command',return_value=True) as command, patch.object(app,'start_normal') as start:
                app.playpause_ca()
                command.assert_called_once_with('transport.pause')
                start.assert_not_called()
    def test_unreachable_does_not_restart(self):
        with patch.dict(app.STATE,{'vq_active_host':'192.0.2.55','audio_output':'renderer','stopped':True}):
            with patch.object(app,'_vq_remote_state',return_value=None),patch.object(app,'start_normal') as start:
                with self.assertRaises(RuntimeError):app.playpause_ca()
                start.assert_not_called()
if __name__=='__main__':unittest.main()
