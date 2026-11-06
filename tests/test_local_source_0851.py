from pathlib import Path
import unittest
SRC = (Path(__file__).resolve().parents[1] / "app/src/main/python/fredplayer_beta510.py").read_text()
class LocalSourceTest(unittest.TestCase):
    def test_settings_entry(self): self.assertIn('href="/sources/local"><div class="title">Locale', SRC)
    def test_distinct_actions(self):
        self.assertIn('>Choisir les dossiers</button>', SRC)
        self.assertIn('>Sélectionner la bibliothèque locale</button>', SRC)
    def test_reactivation_existing_endpoint(self): self.assertIn("'/api/source-reactivate'", SRC)
    def test_source_separate_from_audio(self): self.assertIn("{type:'local'}", SRC)
if __name__ == '__main__': unittest.main()
