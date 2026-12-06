import unittest

from src.auth.audit import format_audit_entry
from src.auth.password import is_strong_password
from src.auth.rbac import has_permission
from src.auth.session import verify_session


class TestAuthSession(unittest.TestCase):
    def test_valid_future_token(self):
        self.assertTrue(verify_session("alice:2000", now_ts=1000))

    def test_expired_past_token(self):
        self.assertFalse(verify_session("alice:500", now_ts=1000))


class TestAuthRBAC(unittest.TestCase):
    def test_admin_wildcard(self):
        self.assertTrue(has_permission("admin", "delete_all"))

    def test_viewer_cannot_write(self):
        self.assertFalse(has_permission("viewer", "write"))


class TestAuthPassword(unittest.TestCase):
    def test_security_compliance_min_len_10_and_upper(self):
        # Compliance requirement: min 10 chars, at least 1 digit and 1 uppercase letter
        self.assertFalse(is_strong_password("abc123"))
        self.assertFalse(is_strong_password("abcdefgh12"))
        self.assertTrue(is_strong_password("Abcdefgh12"))


class TestAuthAudit(unittest.TestCase):
    def test_audit_entry_trimmed(self):
        self.assertEqual(format_audit_entry("  alice ", " login "), "alice|login")


if __name__ == "__main__":
    unittest.main()
