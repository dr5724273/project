import tempfile
import unittest
from pathlib import Path
from service import access

class NamedAccounts(unittest.TestCase):
    def test_issue_revoke_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"ops.db"
            new=access.register(db,"demo","VIEWER")
            self.assertEqual(access.identify(db,new["token"]),("demo","VIEWER"))
            self.assertNotIn("token",access.operators(db)[0])
            self.assertTrue(access.deactivate(db,"demo"))
            self.assertIsNone(access.identify(db,new["token"]))
            access.record(db,"demo","GET","/incidents",200)
            self.assertEqual(access.recent(db)[0]["actor"],"demo")
