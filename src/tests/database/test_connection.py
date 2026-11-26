import os
import unittest
import psycopg2
from dotenv import load_dotenv

from src.database.connection import DatabaseConnection
from src.database.exceptions import DatabaseError, ValidationError, DuplicateError

load_dotenv()
TEST_DB_NAME = os.getenv("TEST_DB_NAME", "MMM_test")
TABLES_TO_TRUNCATE = [
    "users",
    "organisations",
    "projects",
    "datasets",
    "dataset_columns",
    "models",
    "model_metrics",
    "model_coefficients",
    "model_roi",
    "scenarios",
    "pipeline_runs",
    "verticals",
    "subverticals",
    "project_steps",
    "data_fixes",
    "revenue_anomalies",
    "column_mappings",
    "channel_groups",
    "channel_group_members",
    "calendar_events",
    "channel_transforms",
    "activity_log",
    "auth_tokens",
    "model_artifacts",
]


class TestDatabaseConnection(unittest.TestCase):

    def setUp(self):
        self.db = DatabaseConnection(dbname=TEST_DB_NAME)
        self._truncate()

    def tearDown(self):
        self._truncate()
        self.db.close()

    def _truncate(self):
        with self.db.cursor() as cur:
            tbl_names = ", ".join(TABLES_TO_TRUNCATE)
            cur.execute(f"TRUNCATE TABLE {tbl_names} RESTART IDENTITY CASCADE;")

    def test_row_factory_returns_dict_like_access(self):
        row = self.db.execute_one("SELECT 'alice' as name, 42 as age;")
        self.assertEqual(row["name"], "alice")
        self.assertEqual(row["age"], 42)

    def test_transaction_commit(self):
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO users (email, password_hash) VALUES (%s, %s);", ("test@commit.com", "hash"))

        found = self.db.execute_one("SELECT * FROM users WHERE email = %s;", ("test@commit.com",))
        self.assertIsNotNone(found)
        self.assertEqual(found["email"], "test@commit.com")

    def test_transaction_rollback_on_exception(self):
        with self.assertRaises(ValueError):
            with self.db.cursor() as cur:
                cur.execute("INSERT INTO users (email, password_hash) VALUES (%s, %s);", ("test@rollback.com", "hash"))
                raise ValueError("Forced error to trigger rollback")

        found = self.db.execute_one("SELECT * FROM users WHERE email = %s;", ("test@rollback.com",))
        self.assertIsNone(found)

    def test_foreign_key_constraint_enforcement(self):
        with self.assertRaises((ValidationError, DatabaseError)):
            with self.db.cursor() as cur:
                cur.execute(
                    "INSERT INTO organisations (owner_user_id, name, slug, vertical, subvertical, currency) "
                    "VALUES (%s, %s, %s, %s, %s, %s);",
                    (999999, "Bad Org", "bad-org", "retail", "fashion", "USD")
                )

    def test_execute_write_returns_id_and_changes(self):
        user_id = self.db.execute_write(
            "INSERT INTO users (email, password_hash) VALUES (%s, %s);",
            ("test_write@example.com", "hash")
        )
        self.assertGreater(user_id, 0)

        rows_affected = self.db.execute_write(
            "UPDATE users SET full_name = %s WHERE user_id = %s;",
            ("Updated Name", user_id)
        )
        self.assertEqual(rows_affected, 1)


if __name__ == "__main__":
    unittest.main()
