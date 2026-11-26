"""Pytest fixtures for metadata injector test suite."""

import os
from pathlib import Path
import pytest
import pandas as pd
from dotenv import load_dotenv

from src.database.connection import DatabaseConnection
from src.database.repositories.user_repository import UserRepository
from src.database.repositories.organisation_repository import OrganisationRepository
from src.pipeline.ingestion.metadata import MetadataInjector

load_dotenv()

TEST_DB_NAME = os.getenv("TEST_DB_NAME", "MMM_test")
TABLES_TO_TRUNCATE = [
    "users",
    "organisations",
]


def _truncate_tables(conn: DatabaseConnection) -> None:
    """Clean tables between tests."""
    with conn.cursor() as cur:
        tbl_names = ", ".join(TABLES_TO_TRUNCATE)
        cur.execute(f"TRUNCATE TABLE {tbl_names} RESTART IDENTITY CASCADE;")


@pytest.fixture
def sample_df():
    """Sample DataFrame without metadata."""
    return pd.DataFrame({
        "date": ["2024-01-01", "2024-01-08"],
        "holiday": [0, 0],
        "all_purchases": [1000.0, 1200.0],
    })


@pytest.fixture
def in_memory_db_empty():
    """Test DB with tables truncated (0 organisations)."""
    conn = DatabaseConnection(dbname=TEST_DB_NAME)
    _truncate_tables(conn)
    yield conn
    _truncate_tables(conn)
    conn.close()


@pytest.fixture
def in_memory_db_with_org(in_memory_db_empty):
    """Test DB populated with 1 user and 1 organisation."""
    db = in_memory_db_empty
    user_repo = UserRepository(db)
    org_repo = OrganisationRepository(db)

    user_id = user_repo.create(
        email="test_owner@example.com",
        password="password123",
        full_name="Owner User"
    )

    org_id = org_repo.create(
        owner_user_id=user_id,
        name="Acme Fashion",
        vertical="Retail",
        subvertical="E-commerce",
        currency="USD",
        country="VN"
    )

    yield db


@pytest.fixture
def injector(in_memory_db_with_org):
    """MetadataInjector instance wired to in_memory_db_with_org."""
    return MetadataInjector(db=in_memory_db_with_org)
