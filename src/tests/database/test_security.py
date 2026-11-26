import unittest
from src.database.security import hash_password, verify_password


class TestSecurity(unittest.TestCase):

    def test_hash_password_format(self):
        hashed = hash_password("secret_pass")
        self.assertTrue(hashed.startswith("pbkdf2_sha256$600000$"))
        parts = hashed.split("$")
        self.assertEqual(len(parts), 4)
        self.assertEqual(parts[0], "pbkdf2_sha256")
        self.assertEqual(parts[1], "600000")
        self.assertGreater(len(parts[2]), 0)
        self.assertGreater(len(parts[3]), 0)

    def test_verify_password_success(self):
        hashed = hash_password("mypassword123", iterations=10_000)
        self.assertTrue(verify_password("mypassword123", hashed))

    def test_verify_password_failure(self):
        hashed = hash_password("mypassword123", iterations=10_000)
        self.assertFalse(verify_password("wrongpassword", hashed))

    def test_verify_password_invalid_hash_format(self):
        self.assertFalse(verify_password("mypassword123", "invalid_format"))
        self.assertFalse(verify_password("mypassword123", "md5$123$abc$def"))

    def test_hash_password_uniqueness(self):
        h1 = hash_password("same_password", iterations=10_000)
        h2 = hash_password("same_password", iterations=10_000)
        self.assertNotEqual(h1, h2)
        self.assertTrue(verify_password("same_password", h1))
        self.assertTrue(verify_password("same_password", h2))


if __name__ == "__main__":
    unittest.main()
