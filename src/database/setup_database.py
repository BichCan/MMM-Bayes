import argparse
import sys
from typing import Sequence

from .connection import DatabaseConnection, get_db
from .migrations import SCHEMA_VERSION, apply_migrations
from .repositories.user_repository import UserRepository
from .repositories.organisation_repository import OrganisationRepository
from .repositories.project_repository import ProjectRepository
from .repositories.dataset_repository import DatasetRepository

EXPECTED_TABLES = [
    "_meta",
    "users",
    "organisations",
    "datasets",
    "dataset_columns",
    "projects",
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
    "app_settings",
    "auth_tokens",
    "model_artifacts",
    "prior_categories",
    "priors",
    "transform_functions",
    "sampler_profiles",
    "admin_audit_log",
]


def verify_database(dbname: str | None = None) -> bool:
    db = get_db(dbname)

    rows = db.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = %s AND table_type = 'BASE TABLE' ORDER BY table_name;",
        ("public",),
    )
    existing_tables = {row["table_name"] for row in rows}

    missing_tables = [tbl for tbl in EXPECTED_TABLES if tbl not in existing_tables]
    if missing_tables:
        print(f"[-] Verification failed: Missing tables: {', '.join(missing_tables)}")
        return False

    print(f"[+] Database verified successfully! All {len(EXPECTED_TABLES)} tables present.")
    return True


def migrate_database(dbname: str | None = None) -> None:
    version = apply_migrations(get_db(dbname))
    print(f"[+] Database schema at version {version} (code expects {SCHEMA_VERSION}).")


def seed_database(dbname: str | None = None) -> None:
    db = get_db(dbname)
    user_repo = UserRepository(db)
    org_repo = OrganisationRepository(db)
    proj_repo = ProjectRepository(db)
    ds_repo = DatasetRepository(db)

    print("Seeding database with demo data...")

    demo_email = "demo@example.com"
    existing_user = user_repo.get_by_email(demo_email)
    if existing_user:
        user_id = existing_user["user_id"]
        print(f"Demo user already exists: {demo_email} (ID: {user_id})")
    else:
        user_id = user_repo.create(
            email=demo_email,
            password="demo123",
            full_name="Demo User"
        )
        print(f"Created demo user: {demo_email} (ID: {user_id}, password: 'demo123')")

    demo_org_slug = "acme-ecommerce"
    existing_org = org_repo.get_by_slug(demo_org_slug)
    if existing_org:
        org_id = existing_org["organisation_id"]
        print(f"Demo organisation already exists: {demo_org_slug} (ID: {org_id})")
    else:
        org_id = org_repo.create(
            owner_user_id=user_id,
            name="Acme E-commerce",
            vertical="ecommerce",
            subvertical="fashion",
            slug=demo_org_slug,
            currency="USD",
            description="Demo E-commerce business for MMM"
        )
        print(f"Created demo organisation: Acme E-commerce (ID: {org_id})")

    existing_projects = proj_repo.get_by_user(user_id)
    if existing_projects:
        proj_id = existing_projects[0]["project_id"]
        print(f"Demo project already exists: {existing_projects[0]['name']} (ID: {proj_id})")
    else:
        proj_id = proj_repo.create(
            user_id=user_id,
            organisation_id=org_id,
            name="Q4 Marketing Mix Model",
            description="Acme Q4 MMM project with Google Meridian",
            tags=["demo", "q4", "meridian"]
        )
        print(f"Created demo project: Q4 Marketing Mix Model (ID: {proj_id})")

    existing_datasets = ds_repo.get_by_organisation(org_id)
    if existing_datasets:
        ds_id = existing_datasets[0]["dataset_id"]
        print(f"Demo dataset already exists: {existing_datasets[0]['name']} (ID: {ds_id})")
    else:
        ds_id = ds_repo.create(
            user_id=user_id,
            name="Acme Weekly Spend 2023",
            file_name="acme_weekly_spend_2023.csv",
            file_path="data/raw/acme_weekly_spend_2023.csv",
            file_format="csv"
        )
        ds_repo.update_status(ds_id, "ready")
        ds_repo.update_profile(
            ds_id,
            n_rows=104,
            n_columns=12,
            date_range_start="2023-01-01",
            date_range_end="2024-12-31",
            time_granularity="weekly"
        )
        proj_repo.set_dataset(proj_id, ds_id)
        print(f"Created demo dataset: acme_weekly_spend_2023.csv (ID: {ds_id}) and linked to project.")

    print("[+] Seeding completed successfully!")


def main():
    parser = argparse.ArgumentParser(description="MMM PostgreSQL Database Management Tool")
    parser.add_argument("--db", type=str, default=None, help="Database name (defaults to DB_NAME from .env)")
    parser.add_argument("--verify", action="store_true", help="Verify tables exist in PostgreSQL")
    parser.add_argument("--seed", action="store_true", help="Seed database with demo data")
    parser.add_argument("--migrate", action="store_true", help="Apply pending schema migrations")

    args = parser.parse_args()

    if not (args.verify or args.seed or args.migrate):
        verify_database(args.db)
        return

    if args.migrate:
        migrate_database(args.db)

    if args.seed:
        seed_database(args.db)

    if args.verify:
        verify_database(args.db)


if __name__ == "__main__":
    main()
