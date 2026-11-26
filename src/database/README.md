# MMM Platform — Database Access Layer

A modular database abstraction and repository layer built on SQLite 3 with foreign key enforcement, connection pooling, migrations, PBKDF2 password hashing, and clean domain repositories.

---

## 1. Architecture Overview

```
src/database/
├── __init__.py                # Public API exports
├── schema.sql                 # Canonical SQLite schema (12 domain tables + _meta)
├── connection.py              # DatabaseConnection context manager & connection pool
├── security.py                # PBKDF2-HMAC-SHA256 password hashing (OWASP standard)
├── exceptions.py              # Domain database exceptions hierarchy
├── migrations.py              # Schema versioning and migration runner
├── base_repository.py         # Abstract CRUD BaseRepository
├── setup_database.py          # Database management CLI tool
└── repositories/
    ├── __init__.py
    ├── user_repository.py         # Users & authentication
    ├── organisation_repository.py # Organisations & slug generation
    ├── dataset_repository.py      # Datasets & data profiling
    ├── project_repository.py      # Projects & dataset linking
    ├── model_repository.py        # Meridian MMM runs, metrics, coefficients & ROI
    └── scenario_repository.py     # Budget scenarios & simulation results
```

---

## 2. Security & Standards

- **Password Hashing**: Implements `PBKDF2-HMAC-SHA256` with `600,000` iterations (OWASP 2023 guideline) and 16-byte random salt. Format: `pbkdf2_sha256$600000$<salt_b64>$<hash_b64>`. Verification utilizes `secrets.compare_digest` for timing attack immunity.
- **Foreign Key Constraints**: Automatically enabled on all SQLite connections via `PRAGMA foreign_keys = ON;`.
- **WAL Journaling**: Uses `PRAGMA journal_mode = WAL;` and `PRAGMA busy_timeout = 5000;` for concurrent read/write support.
- **SQL Injection Prevention**: All queries use parameterized SQL execution (`?` placeholders).

---

## 3. CLI Management (`setup_database.py`)

Run schema setup, verification, or demo seeding from the terminal:

```bash
# Initialize schema and verify database integrity
python -m src.database.setup_database --init --verify

# Seed demo user ('demo@example.com' / 'demo123'), organisation, project, and dataset
python -m src.database.setup_database --seed

# Recreate all tables from scratch (use with caution!)
python -m src.database.setup_database --reset --yes --seed --verify

# Target a custom database path
python -m src.database.setup_database --db "data/custom.db" --verify
```

---

## 4. Python API Usage Examples

### Connection & Transactions

```python
from src.database import get_db

db = get_db()

# Auto-commit transaction context
with db.cursor() as cur:
    cur.execute("UPDATE users SET full_name = ? WHERE user_id = ?", ("New Name", 1))

# Helper write query
user_id = db.execute_write(
    "INSERT INTO users (email, password_hash) VALUES (?, ?)",
    ("user@example.com", "hash")
)
```

### Repositories

```python
from src.database import get_db
from src.database.repositories import (
    UserRepository,
    OrganisationRepository,
    ProjectRepository,
    DatasetRepository,
    ModelRepository,
    ScenarioRepository,
)

db = get_db()
user_repo = UserRepository(db)
org_repo = OrganisationRepository(db)
model_repo = ModelRepository(db)

# 1. Create User
user_id = user_repo.create(
    email="analyst@company.com",
    password="supersecretpassword",
    full_name="Lead Analyst",
    role="analyst"
)

# 2. Verify Credentials
is_valid = user_repo.verify_password("analyst@company.com", "supersecretpassword")

# 3. Create Organisation
org_id = org_repo.create(
    owner_user_id=user_id,
    name="Acme Fashion",
    vertical="ecommerce",
    subvertical="fashion",
    currency="USD"
)

# 4. Save MMM Model Outputs
model_repo.save_metrics(model_id=1, metrics={"r_squared": 0.89, "mape": 0.08})
model_repo.save_roi(model_id=1, roi_data=[
    {"channel_name": "google_search", "total_spend": 50000.0, "roi_mean": 3.4},
    {"channel_name": "meta_ads", "total_spend": 30000.0, "roi_mean": 2.1}
])
```

---

## 5. Running Tests

Run the complete test suite:

```bash
python -m unittest discover -s src/tests/database -p "test_*.py" -v
```
