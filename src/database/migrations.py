from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .connection import DatabaseConnection

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "sql"
BASELINE_VERSION = 1
_FILE_PATTERN = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")


@dataclass(frozen=True)
class Migration:
    version: int
    path: Path


def discover_migrations(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    migrations = []
    for path in directory.glob("*.sql"):
        match = _FILE_PATTERN.match(path.name)
        if match is None:
            raise ValueError(f"Migration file name not recognised: {path.name}")
        migrations.append(Migration(int(match.group(1)), path))
    migrations.sort(key=lambda m: m.version)

    expected = list(range(BASELINE_VERSION + 1, BASELINE_VERSION + 1 + len(migrations)))
    actual = [m.version for m in migrations]
    if actual != expected:
        raise ValueError(f"Migration versions must be consecutive from {BASELINE_VERSION + 1}: {actual}")
    return migrations


SCHEMA_VERSION = BASELINE_VERSION + len(discover_migrations())


def get_current_version(db: DatabaseConnection) -> int:
    tables = db.execute_one(
        "SELECT to_regclass('public._meta') IS NOT NULL AS has_meta,"
        " to_regclass('public.users') IS NOT NULL AS has_users"
    )
    if not tables or not tables["has_users"]:
        return 0
    if tables["has_meta"]:
        row = db.execute_one("SELECT value FROM _meta WHERE key = %s", ("schema_version",))
        if row and row.get("value"):
            return int(row["value"])
    return BASELINE_VERSION


_SET_VERSION_SQL = """
    INSERT INTO _meta (key, value, updated_at)
    VALUES ('schema_version', %s, CURRENT_TIMESTAMP)
    ON CONFLICT(key) DO UPDATE SET
        value = EXCLUDED.value,
        updated_at = EXCLUDED.updated_at
"""


def set_version(db: DatabaseConnection, version: int) -> None:
    db.execute_write(_SET_VERSION_SQL, (str(version),))
    logger.info("Database schema version set to %d", version)


def apply_migrations(db: DatabaseConnection) -> int:
    current = get_current_version(db)
    logger.info("Current DB schema version: %d. Target version: %d", current, SCHEMA_VERSION)
    if current == 0:
        raise RuntimeError("Database has no schema; load src/database/schema_postgres.sql first.")
    if current > SCHEMA_VERSION:
        raise RuntimeError(f"Database schema version {current} is newer than code ({SCHEMA_VERSION}).")

    for migration in discover_migrations():
        if migration.version <= current:
            continue
        sql = migration.path.read_text(encoding="utf-8")
        with db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                cur.execute(_SET_VERSION_SQL, (str(migration.version),))
        logger.info("Applied migration %s", migration.path.name)
        current = migration.version

    return current
