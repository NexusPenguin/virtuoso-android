from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = (ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio/UsbExclusiveSession.java').read_text()
MAIN = (ROOT/'app/src/main/java/fr/fredbottaro/ultimateaudio/MainActivity.java').read_text()
UI = (ROOT/'app/src/main/python/fredplayer_beta510.py').read_text()

class UsbReleaseSafety(unittest.TestCase):
    def test_release_explains_audio_not_restored(self):
        self.assertIn('android_audio_restored_verified", false', JAVA)
        self.assertIn('débranche puis rebranche le DAC', JAVA)
        self.assertIn('android_audio_reconnection_may_be_required', JAVA)
    def test_close_releases_then_closes(self):
        self.assertLess(JAVA.index('connection.releaseInterface(claimedInterface)'), JAVA.index('connection.close()'))
        self.assertIn('UsbExclusiveSession.release();', MAIN)
    def test_ui_does_not_claim_bitperfect(self):
        self.assertIn('Restituer le DAC à Android', UI)
        self.assertIn('ne peut pas garantir le rétablissement',UI)
        self.assertIn('bit-perfect n\\\'est pas validé',UI)

if __name__=='__main__':unittest.main()
