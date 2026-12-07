import os
import sys
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from logic import check_admin_credentials, evaluate_local_contract, normalize_code


class Campus404LogicTests(unittest.TestCase):
    def test_normalize_code_handles_whitespace_and_crlf(self):
        self.assertEqual(
            normalize_code("  print('hi')   \r\n  x = 1  \n"),
            "print('hi')\n  x = 1",
        )

    def test_evaluate_local_contract_accepts_matching_solution(self):
        ok, status, out = evaluate_local_contract(
            'print("Hello World")  \r\n',
            'print("Hello World")',
            "Hello World",
        )
        self.assertTrue(ok)
        self.assertEqual(status, "Accepted")
        self.assertEqual(out, "Hello World")

        fail_ok, fail_status, _ = evaluate_local_contract(
            "print Hello",
            'print("Hello World")',
            "Hello World",
        )
        self.assertFalse(fail_ok)
        self.assertEqual(fail_status, "Wrong Answer")

    def test_check_admin_credentials_fails_closed(self):
        prev_user = os.environ.get("ADMIN_USERNAME")
        prev_pass = os.environ.get("ADMIN_PASSWORD")
        try:
            os.environ.pop("ADMIN_PASSWORD", None)
            ok, reason = check_admin_credentials("admin", "anything")
            self.assertFalse(ok)
            self.assertEqual(reason, "unconfigured")

            os.environ["ADMIN_USERNAME"] = "admin"
            os.environ["ADMIN_PASSWORD"] = "s3cr3t-pass"
            self.assertEqual(check_admin_credentials("admin", "wrong"), (False, "unauthorized"))
            self.assertEqual(check_admin_credentials(None, None), (False, "unauthorized"))
            self.assertEqual(check_admin_credentials("admin", "s3cr3t-pass"), (True, "ok"))
        finally:
            if prev_user is not None:
                os.environ["ADMIN_USERNAME"] = prev_user
            else:
                os.environ.pop("ADMIN_USERNAME", None)
            if prev_pass is not None:
                os.environ["ADMIN_PASSWORD"] = prev_pass
            else:
                os.environ.pop("ADMIN_PASSWORD", None)


if __name__ == "__main__":
    unittest.main()
