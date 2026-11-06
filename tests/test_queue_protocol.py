import importlib.util
from pathlib import Path
import unittest
path=Path(__file__).resolve().parents[1]/'app/src/main/python/virtuoso_queue_protocol.py'
spec=importlib.util.spec_from_file_location('queue',path)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.q=m.QueueState()
        self.songs=[{'uri':'http://server/a.flac','title':'A'}, {'uri':'http://server/b.flac','title':'B'}]
    def test_replace_navigate_and_revision(self):
        s=self.q.replace(self.songs,0);self.assertEqual(s['revision'],1)
        song,s=self.q.navigate(1,1);self.assertEqual(song['title'],'B')
        self.assertEqual(s['index'],1)
        with self.assertRaises(m.QueueError):self.q.navigate(1)
        with self.assertRaises(m.QueueError):self.q.replace(self.songs,0,1)
    def test_no_external_mutation(self):
        self.q.replace(self.songs,0)
        self.songs[0]['title']='Modified'
        self.assertEqual(self.q.snapshot()['tracks'][0]['title'],'A')
    def test_reject_invalid_uri(self):
        with self.assertRaises(m.QueueError):self.q.replace([{'uri':'file:///secret'}],0)
    def test_pairing_approval_and_revocation(self):
        p=m.PairingRegistry();rid=p.request('phone','Mon téléphone')
        self.assertFalse(p.authenticate('phone','anything'))
        tok=p.approve(rid);self.assertTrue(p.authenticate('phone',tok))
        self.assertFalse(p.authenticate('other',tok))
        p.revoke('phone');self.assertFalse(p.authenticate('phone',tok))

if __name__=='__main__':unittest.main()
