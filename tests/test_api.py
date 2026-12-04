import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from service.api import app

class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{"CLOUDRESCUE_VIEWER_TOKEN":"test-viewer","CLOUDRESCUE_AWS":"disabled"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client=TestClient(app)
    def test_no_token(self):
        self.assertEqual(self.client.get("/incidents").status_code,401)
    def test_viewer_cannot_run_drills(self):
        r=self.client.post("/drills",headers={"Authorization":"Bearer test-viewer"},
                           json={"kind":"restore","request_id":"unit-test-1","dry_run":True})
        self.assertEqual(r.status_code,403)
    def test_disconnected_aws(self):
        r=self.client.get("/aws/inventory",headers={"Authorization":"Bearer test-viewer"})
        self.assertEqual(r.status_code,503)
    def test_health(self):
        self.assertEqual(self.client.get("/health").json()["status"],"ok")
