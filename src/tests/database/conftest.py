import os
import psycopg2
import pytest
from dotenv import load_dotenv

from src.database.connection import DatabaseConnection
from src.database.repositories.user_repository import UserRepository
from src.database.repositories.organisation_repository import OrganisationRepository
from src.database.repositories.dataset_repository import DatasetRepository
from src.database.repositories.project_repository import ProjectRepository
from src.database.repositories.model_repository import ModelRepository
from src.database.repositories.scenario_repository import ScenarioRepository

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
    "admin_audit_log",
]


def _truncate_tables(conn: DatabaseConnection) -> None:
    with conn.cursor() as cur:
        tbl_names = ", ".join(TABLES_TO_TRUNCATE)
        cur.execute(f"TRUNCATE TABLE {tbl_names} RESTART IDENTITY CASCADE;")


@pytest.fixture
def db():
    conn = DatabaseConnection(dbname=TEST_DB_NAME)
    _truncate_tables(conn)
    yield conn
    _truncate_tables(conn)
    conn.close()


@pytest.fixture
def user_repo(db):
    return UserRepository(db)


@pytest.fixture
def org_repo(db):
    return OrganisationRepository(db)


@pytest.fixture
def dataset_repo(db):
    return DatasetRepository(db)


@pytest.fixture
def project_repo(db):
    return ProjectRepository(db)


@pytest.fixture
def model_repo(db):
    return ModelRepository(db)


@pytest.fixture
def scenario_repo(db):
    return ScenarioRepository(db)
