import base64
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test-admin-secret"

import main  # noqa: E402


class Campus404ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_ctx = TestClient(main.app)
        cls.client = cls.client_ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_ctx.__exit__(None, None, None)
        main.engine.dispose()
        try:
            os.unlink(TEST_DB_FILE.name)
        except OSError:
            pass

    def test_health_and_seeded_labs(self):
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok"})

        labs = self.client.get("/labs")
        self.assertEqual(labs.status_code, 200)
        data = labs.json()
        self.assertGreaterEqual(len(data), 1)

        lab_id = data[0]["id"]
        levels = self.client.get(f"/labs/{lab_id}/levels")
        self.assertEqual(levels.status_code, 200)
        self.assertGreaterEqual(len(levels.json()), 1)
        self.assertNotIn("official_solution", levels.json()[0])

    def test_submission_hint_after_three_failures_and_xp_award(self):
        labs = self.client.get("/labs").json()
        levels = self.client.get(f"/labs/{labs[0]['id']}/levels").json()
        level_id = levels[0]["id"]

        for attempt in range(1, 4):
            res = self.client.post(
                "/submissions",
                json={
                    "username": "student1",
                    "level_id": level_id,
                    "source_code": "print Hello",
                },
            )
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertFalse(body["accepted"])
            self.assertEqual(body["failed_attempts"], attempt)
            if attempt < 3:
                self.assertIsNone(body["hint"])
            else:
                self.assertIsNotNone(body["hint"])

        ok_res = self.client.post(
            "/submissions",
            json={
                "username": "student1",
                "level_id": level_id,
                "source_code": 'print("Hello World")',
            },
        )
        self.assertEqual(ok_res.status_code, 200)
        ok_body = ok_res.json()
        self.assertTrue(ok_body["accepted"])
        self.assertEqual(ok_body["xp_awarded"], 20)
        self.assertEqual(ok_body["total_xp"], 20)

    def test_admin_requires_basic_auth(self):
        unauth = self.client.get("/admin")
        self.assertEqual(unauth.status_code, 401)

        token = base64.b64encode(b"admin:test-admin-secret").decode("ascii")
        auth = self.client.get(
            "/admin", headers={"Authorization": f"Basic {token}"}
        )
        self.assertEqual(auth.status_code, 200)
        self.assertIn("Campus404", auth.text)


if __name__ == "__main__":
    unittest.main()
