import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from service.lab import checksum,restore,run
from service.store import execute,history

class RecoveryTests(unittest.TestCase):
    def test_dry_run(self):
        self.assertEqual(run("restore",True)["status"],"planned")
    def test_input(self):
        with self.assertRaises(ValueError):
            run("unknown")
    def test_real_drills(self):
        for kind,loss in [("process",0),("http",1),("restore",1)]:
            with self.subTest(kind=kind):
                r=run(kind)
                self.assertEqual(r["lost_revisions"],loss)
                self.assertGreater(r["downtime_ms"],0)
                self.assertEqual(len(r["baseline_ms"]),5)
    def test_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            src,dest=Path(tmp)/"snapshot",Path(tmp)/"dest"
            src.write_bytes(b"damaged")
            dest.write_bytes(b"untouched")
            with self.assertRaises(ValueError):
                restore(src,checksum(b"valid"),dest)
            self.assertEqual(dest.read_bytes(),b"untouched")
    def test_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"db"
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(lambda _:execute(db,"req","process"),range(2)))
            self.assertIn("recovered",[r["status"] for r in results])
            self.assertEqual(len(history(db)),1)
            with self.assertRaises(RuntimeError):
                execute(db,"second","process")
            with self.assertRaises(ValueError):
                execute(db,"req","restore")
