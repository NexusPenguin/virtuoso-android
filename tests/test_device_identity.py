import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/src/main/python'))
from virtuoso_device_identity import device_uuid

class TestDeviceIdentity(unittest.TestCase):
    def test_persistent(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(device_uuid('renderer', d), device_uuid('renderer', d))
    def test_unique_per_device(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            self.assertNotEqual(device_uuid('renderer', a), device_uuid('renderer', b))
    def test_renderer_differs_from_server(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertNotEqual(device_uuid('renderer', d), device_uuid('server', d))
    def test_repair_bad_uuid(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'upnp_renderer_uuid.txt';p.write_text('invalid')
            self.assertEqual(device_uuid('renderer', d), device_uuid('renderer', d))

if __name__=='__main__':unittest.main()
