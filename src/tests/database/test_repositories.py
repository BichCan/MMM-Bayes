import json
import os
import unittest
from dotenv import load_dotenv

from src.database.connection import DatabaseConnection
from src.database.exceptions import DuplicateError, NotFoundError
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
]


class TestRepositories(unittest.TestCase):

    def setUp(self):
        self.db = DatabaseConnection(dbname=TEST_DB_NAME)
        self._truncate()

        self.user_repo = UserRepository(self.db)
        self.org_repo = OrganisationRepository(self.db)
        self.dataset_repo = DatasetRepository(self.db)
        self.project_repo = ProjectRepository(self.db)
        self.model_repo = ModelRepository(self.db)
        self.scenario_repo = ScenarioRepository(self.db)

    def tearDown(self):
        self._truncate()
        self.db.close()

    def _truncate(self):
        with self.db.cursor() as cur:
            tbl_names = ", ".join(TABLES_TO_TRUNCATE)
            cur.execute(f"TRUNCATE TABLE {tbl_names} RESTART IDENTITY CASCADE;")


    def test_user_create_and_get(self):
        user_id = self.user_repo.create(
            email="test@user.com",
            password="password123",
            full_name="Test User"
        )
        self.assertGreater(user_id, 0)

        user = self.user_repo.get_by_id(user_id)
        self.assertIsNotNone(user)
        self.assertEqual(user["email"], "test@user.com")
        self.assertEqual(user["full_name"], "Test User")
        self.assertTrue(user["is_active"])
        self.assertNotIn("password_hash", user)

    def test_user_duplicate_email(self):
        self.user_repo.create(email="dup@user.com", password="pw1")
        with self.assertRaises(DuplicateError):
            self.user_repo.create(email="dup@user.com", password="pw2")

    def test_user_verify_password(self):
        user_id = self.user_repo.create(email="auth@user.com", password="mypassword")
        is_valid = self.user_repo.verify_password("auth@user.com", "mypassword")
        self.assertTrue(is_valid)

        self.assertFalse(self.user_repo.verify_password("auth@user.com", "wrongpass"))
        self.assertFalse(self.user_repo.verify_password("nonexistent@user.com", "pass"))

    def test_user_deactivate(self):
        user_id = self.user_repo.create(email="deact@user.com", password="pw")
        self.assertTrue(self.user_repo.deactivate(user_id))
        user = self.user_repo.get_by_id(user_id)
        self.assertFalse(user["is_active"])
        self.assertFalse(self.user_repo.verify_password("deact@user.com", "pw"))


    def test_organisation_create_and_slug(self):
        user_id = self.user_repo.create(email="org_owner@test.com", password="pw")
        org_id = self.org_repo.create(
            owner_user_id=user_id,
            name="Nike Global Direct",
            vertical="ecommerce",
            subvertical="fashion",
            currency="USD"
        )
        self.assertGreater(org_id, 0)

        org = self.org_repo.get_by_id(org_id)
        self.assertEqual(org["name"], "Nike Global Direct")
        self.assertEqual(org["slug"], "nike-global-direct")
        self.assertEqual(org["currency"], "USD")

    def test_organisation_duplicate_slug_increments(self):
        user_id = self.user_repo.create(email="org_owner2@test.com", password="pw")
        org1_id = self.org_repo.create(
            owner_user_id=user_id,
            name="AdTech Inc",
            vertical="saas",
            subvertical="b2b",
            currency="EUR"
        )
        org2_id = self.org_repo.create(
            owner_user_id=user_id,
            name="AdTech Inc",
            vertical="saas",
            subvertical="b2b",
            currency="EUR"
        )

        org1 = self.org_repo.get_by_id(org1_id)
        org2 = self.org_repo.get_by_id(org2_id)
        self.assertEqual(org1["slug"], "adtech-inc")
        self.assertEqual(org2["slug"], "adtech-inc-1")

    def test_organisation_get_by_user_and_vertical(self):
        user_id = self.user_repo.create(email="user_multi@test.com", password="pw")
        self.org_repo.create(owner_user_id=user_id, name="Org Retail", vertical="retail", subvertical="groceries", currency="USD")
        self.org_repo.create(owner_user_id=user_id, name="Org FMCG", vertical="fmcg", subvertical="food", currency="USD")

        user_orgs = self.org_repo.get_by_user(user_id)
        self.assertEqual(len(user_orgs), 2)

        retail_orgs = self.org_repo.list_by_vertical("retail")
        self.assertTrue(any(o["name"] == "Org Retail" for o in retail_orgs))


    def test_dataset_lifecycle(self):
        user_id = self.user_repo.create(email="ds_user@test.com", password="pw")
        org_id = self.org_repo.create(owner_user_id=user_id, name="DS Org", vertical="ecommerce", subvertical="fashion", currency="USD")

        ds_id = self.dataset_repo.create(
            user_id=user_id,
            name="Spend Data",
            file_name="spend_data.csv",
            file_path="data/raw/spend_data.csv",
            file_size_bytes=1024,
            file_format="csv"
        )
        self.assertGreater(ds_id, 0)

        ds = self.dataset_repo.get_by_id(ds_id)
        self.assertEqual(ds["status"], "pending")

        self.dataset_repo.update_status(ds_id, "ready")
        ds = self.dataset_repo.get_by_id(ds_id)
        self.assertEqual(ds["status"], "ready")

        ready_datasets = self.dataset_repo.get_ready_datasets(user_id)
        self.assertEqual(len(ready_datasets), 1)
        self.assertEqual(ready_datasets[0]["dataset_id"], ds_id)

        self.dataset_repo.update_profile(
            ds_id,
            n_rows=52,
            n_columns=8,
            date_range_start="2023-01-01",
            date_range_end="2023-12-31"
        )
        ds = self.dataset_repo.get_by_id(ds_id)
        self.assertEqual(str(ds["date_range_start"]), "2023-01-01")
        self.assertEqual(ds["n_rows"], 52)


    def test_project_linking_and_archival(self):
        user_id = self.user_repo.create(email="proj_user@test.com", password="pw")
        org_id = self.org_repo.create(owner_user_id=user_id, name="Proj Org", vertical="ecommerce", subvertical="fashion", currency="USD")
        ds_id = self.dataset_repo.create(
            user_id=user_id,
            name="Data",
            file_name="data.csv",
            file_path="data/raw/data.csv"
        )

        proj_id = self.project_repo.create(
            user_id=user_id,
            organisation_id=org_id,
            name="Meridian Model 2024",
            description="Testing project linking"
        )
        self.assertGreater(proj_id, 0)

        self.assertEqual(self.project_repo.get_by_id(proj_id)["status"], "draft")

        self.project_repo.set_dataset(proj_id, ds_id)
        self.assertEqual(self.project_repo.get_dataset(proj_id)["dataset_id"], ds_id)
        self.assertEqual(self.dataset_repo.get_by_organisation(org_id)[0]["dataset_id"], ds_id)

        self.project_repo.set_dataset(proj_id, None)
        self.assertIsNone(self.project_repo.get_dataset(proj_id))

        self.project_repo.archive(proj_id)
        p = self.project_repo.get_by_id(proj_id)
        self.assertIsNotNone(p["archived_at"])


    def test_model_metrics_coefficients_roi(self):
        user_id = self.user_repo.create(email="model_user@test.com", password="pw")
        org_id = self.org_repo.create(owner_user_id=user_id, name="Model Org", vertical="ecommerce", subvertical="fashion", currency="USD")
        proj_id = self.project_repo.create(
            user_id=user_id,
            organisation_id=org_id,
            name="MMM Project"
        )
        ds_id = self.dataset_repo.create(
            user_id=user_id,
            name="Data",
            file_name="data.csv",
            file_path="data/raw/data.csv"
        )

        model_id = self.model_repo.create(
            user_id=user_id,
            organisation_id=org_id,
            project_id=proj_id,
            dataset_id=ds_id,
            name="Meridian Bayesian v1",
            framework="meridian",
            model_type="hierarchical_bayesian",
            config_json={"draws": 1000, "chains": 4}
        )
        self.assertGreater(model_id, 0)

        model = self.model_repo.get_by_id(model_id)
        self.assertEqual(model["status"], "pending")

        self.model_repo.update_progress(model_id, 45.5)
        model = self.model_repo.get_by_id(model_id)
        self.assertEqual(model["progress_pct"], 45.5)

        self.model_repo.mark_completed(model_id, duration_seconds=12.5)
        model = self.model_repo.get_by_id(model_id)
        self.assertEqual(model["status"], "ready")
        self.assertIsNotNone(model["completed_at"])

        self.model_repo.save_metrics(
            model_id,
            {"train_r2": 0.88, "train_mape": 0.09, "holdout_r2": 0.85, "holdout_mape": 0.11}
        )
        metrics = self.model_repo.get_metrics(model_id)
        self.assertEqual(metrics["train_r2"], 0.88)
        self.assertEqual(metrics["train_mape"], 0.09)

        self.model_repo.save_coefficients(model_id, [
            {
                "channel": "google_search",
                "channel_type": "paid_search",
                "roi_mean": 3.5,
                "contribution_pct": 32.0,
                "adstock_decay": 0.45,
                "hill_half_saturation": 12000.0,
                "hill_slope": 1.2
            },
            {
                "channel": "meta_ads",
                "channel_type": "paid_social",
                "roi_mean": 2.2,
                "contribution_pct": 25.0,
                "adstock_decay": 0.25,
                "hill_half_saturation": 8500.0,
                "hill_slope": 0.9
            }
        ])
        coeffs = self.model_repo.get_coefficients(model_id)
        self.assertEqual(len(coeffs), 2)
        self.assertEqual(coeffs[0]["channel_name"], "google_search")

        self.model_repo.save_roi(model_id, [
            {
                "channel": "google_search",
                "total_spend": 100000.0,
                "incremental_outcome": 350000.0,
                "roi_mean": 3.5,
                "mroi_mean": 2.1
            },
            {
                "channel": "meta_ads",
                "total_spend": 80000.0,
                "incremental_outcome": 176000.0,
                "roi_mean": 2.2,
                "mroi_mean": 1.5
            }
        ])
        rois = self.model_repo.get_roi(model_id)
        self.assertEqual(len(rois), 2)
        self.assertEqual(rois[0]["channel_name"], "google_search")


    def test_scenario_creation_and_results(self):
        user_id = self.user_repo.create(email="scen_user@test.com", password="pw")
        org_id = self.org_repo.create(owner_user_id=user_id, name="Scen Org", vertical="ecommerce", subvertical="fashion", currency="USD")
        proj_id = self.project_repo.create(user_id=user_id, organisation_id=org_id, name="Scen Project")
        ds_id = self.dataset_repo.create(user_id=user_id, name="Data", file_name="data.csv", file_path="data/raw/data.csv")

        model_id = self.model_repo.create(
            user_id=user_id,
            organisation_id=org_id,
            project_id=proj_id,
            dataset_id=ds_id,
            name="Base Model",
            config_json={}
        )

        scenario_id = self.scenario_repo.create(
            model_id=model_id,
            user_id=user_id,
            name="Budget Reallocation +20% Search",
            budget_config={"google_search": 120000.0, "meta_ads": 60000.0}
        )
        self.assertGreater(scenario_id, 0)

        scen = self.scenario_repo.get_by_id(scenario_id)
        self.assertEqual(scen["name"], "Budget Reallocation +20% Search")
        budget_cfg = scen["budget_config_json"]
        if isinstance(budget_cfg, str):
            budget_cfg = json.loads(budget_cfg)
        self.assertEqual(budget_cfg["google_search"], 120000.0)

        self.scenario_repo.update_results(
            scenario_id,
            results={"predicted_outcome": 1250000.0},
            total_budget=180000.0,
            expected_revenue=1250000.0,
            expected_roi=6.94
        )
        scen = self.scenario_repo.get_by_id(scenario_id)
        self.assertEqual(scen["status"], "ready")
        self.assertEqual(scen["expected_revenue"], 1250000.0)
        self.assertEqual(scen["expected_roi"], 6.94)

        scenarios = self.scenario_repo.get_by_model(model_id)
        self.assertEqual(len(scenarios), 1)
        self.assertEqual(scenarios[0]["scenario_id"], scenario_id)


if __name__ == "__main__":
    unittest.main()
