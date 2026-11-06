"""Regression: inline main-page JavaScript must parse, or the startup spinner never closes."""
import pathlib
import re
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

class MainPageJavaScriptTests(unittest.TestCase):
    def test_embedded_main_script_parses(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node.js unavailable; run node --check on the main script manually')
        source = (ROOT/'app/src/main/python/fredplayer_beta510.py').read_text(encoding='utf8')
        markup = re.search(r"HTML_NAV\s*=\s*r'''(.*?)'''", source, re.S)
        self.assertIsNotNone(markup)
        script = re.search(r'<script>(.*?)</script>', markup.group(1), re.S)
        self.assertIsNotNone(script)
        proc = subprocess.run([node,'--check','-'],input=script.group(1),text=True,capture_output=True)
        self.assertEqual(proc.returncode,0,proc.stderr)

if __name__=='__main__': unittest.main()
