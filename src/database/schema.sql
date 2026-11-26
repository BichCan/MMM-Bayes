PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    email             TEXT UNIQUE NOT NULL,
    password_hash     TEXT NOT NULL,
    full_name         TEXT,
    avatar_url        TEXT,
    
    is_active         INTEGER DEFAULT 1,
    is_verified       INTEGER DEFAULT 0,
    
    preferred_language TEXT DEFAULT 'vi',
    timezone          TEXT DEFAULT 'Asia/Ho_Chi_Minh',
    
    last_login_at     TEXT,
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active);


CREATE TABLE IF NOT EXISTS organisations (
    organisation_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_user_id     INTEGER NOT NULL,
    
    name              TEXT NOT NULL,
    slug              TEXT UNIQUE,
    description       TEXT,
    logo_url          TEXT,
    
    vertical          TEXT NOT NULL,
    subvertical       TEXT NOT NULL,
    country           TEXT DEFAULT 'VN',
    currency          TEXT DEFAULT 'VND',
    size_category     TEXT,
    
    is_active         INTEGER DEFAULT 1,
    
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now')),
    
    FOREIGN KEY (owner_user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_orgs_owner ON organisations(owner_user_id);
CREATE INDEX IF NOT EXISTS idx_orgs_vertical ON organisations(vertical, subvertical);


CREATE TABLE IF NOT EXISTS datasets (
    dataset_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL,
    organisation_id   INTEGER NOT NULL,
    
    name              TEXT NOT NULL,
    description       TEXT,
    
    file_name         TEXT NOT NULL,
    file_path         TEXT NOT NULL,
    file_size_bytes   INTEGER,
    file_hash         TEXT UNIQUE,
    file_format       TEXT,
    
    storage_backend   TEXT DEFAULT 'local',
    storage_key       TEXT,
    
    n_rows            INTEGER,
    n_columns         INTEGER,
    date_range_start  TEXT,
    date_range_end    TEXT,
    time_granularity  TEXT,
    
    status            TEXT DEFAULT 'pending',
    error_message     TEXT,
    
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now')),
    
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (organisation_id) REFERENCES organisations(organisation_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_datasets_user ON datasets(user_id);
CREATE INDEX IF NOT EXISTS idx_datasets_org ON datasets(organisation_id);
CREATE INDEX IF NOT EXISTS idx_datasets_status ON datasets(status);


CREATE TABLE IF NOT EXISTS dataset_columns (
    column_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id        INTEGER NOT NULL,
    
    original_name     TEXT,
    mapped_field      TEXT,
    data_type         TEXT,
    schema_type       TEXT,
    
    n_missing         INTEGER DEFAULT 0,
    pct_missing       REAL DEFAULT 0,
    n_unique          INTEGER,
    min_value         TEXT,
    max_value         TEXT,
    mean_value        REAL,
    std_value         REAL,
    
    mapping_score     REAL,
    mapping_algorithm TEXT,
    
    created_at        TEXT DEFAULT (datetime('now')),
    
    FOREIGN KEY (dataset_id) REFERENCES datasets(dataset_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_dataset_cols_dataset ON dataset_columns(dataset_id);


CREATE TABLE IF NOT EXISTS projects (
    project_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL,
    organisation_id   INTEGER NOT NULL,
    
    name              TEXT NOT NULL,
    description       TEXT,
    tags              TEXT,
    color             TEXT,
    
    status            TEXT DEFAULT 'active',
    is_quick_analysis INTEGER DEFAULT 0,
    
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now')),
    archived_at       TEXT,
    
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (organisation_id) REFERENCES organisations(organisation_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id);
CREATE INDEX IF NOT EXISTS idx_projects_org ON projects(organisation_id);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);


CREATE TABLE IF NOT EXISTS project_datasets (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id        INTEGER NOT NULL,
    dataset_id        INTEGER NOT NULL,
    is_primary        INTEGER DEFAULT 0,
    added_at          TEXT DEFAULT (datetime('now')),
    
    UNIQUE(project_id, dataset_id),
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
    FOREIGN KEY (dataset_id) REFERENCES datasets(dataset_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_proj_ds_project ON project_datasets(project_id);
CREATE INDEX IF NOT EXISTS idx_proj_ds_dataset ON project_datasets(dataset_id);


CREATE TABLE IF NOT EXISTS models (
    model_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL,
    organisation_id   INTEGER NOT NULL,
    project_id        INTEGER,
    dataset_id        INTEGER NOT NULL,
    
    name              TEXT NOT NULL,
    description       TEXT,
    model_type        TEXT DEFAULT 'hierarchical_bayesian',
    framework         TEXT,
    
    config_json       TEXT NOT NULL,
    hierarchy_structure TEXT,
    
    status            TEXT DEFAULT 'pending',
    progress_pct      REAL DEFAULT 0,
    error_message     TEXT,
    
    n_observations    INTEGER,
    n_parameters      INTEGER,
    training_duration_seconds REAL,
    
    artifact_path     TEXT,
    trace_path        TEXT,
    
    started_at        TEXT,
    completed_at      TEXT,
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now')),
    
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (organisation_id) REFERENCES organisations(organisation_id) ON DELETE CASCADE,
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE SET NULL,
    FOREIGN KEY (dataset_id) REFERENCES datasets(dataset_id)
);

CREATE INDEX IF NOT EXISTS idx_models_user ON models(user_id);
CREATE INDEX IF NOT EXISTS idx_models_org ON models(organisation_id);
CREATE INDEX IF NOT EXISTS idx_models_project ON models(project_id);
CREATE INDEX IF NOT EXISTS idx_models_dataset ON models(dataset_id);
CREATE INDEX IF NOT EXISTS idx_models_status ON models(status);


CREATE TABLE IF NOT EXISTS model_metrics (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id          INTEGER NOT NULL,
    metric_name       TEXT NOT NULL,
    metric_value      REAL,
    metric_std        REAL,
    ci_lower          REAL,
    ci_upper          REAL,
    computed_at       TEXT DEFAULT (datetime('now')),
    
    UNIQUE(model_id, metric_name),
    FOREIGN KEY (model_id) REFERENCES models(model_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_model_metrics_model ON model_metrics(model_id);


CREATE TABLE IF NOT EXISTS model_coefficients (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id          INTEGER NOT NULL,
    
    channel_name      TEXT,
    parameter_name    TEXT,
    
    level             TEXT,
    level_value       TEXT,
    
    mean              REAL,
    std               REAL,
    median            REAL,
    ci_lower          REAL,
    ci_upper          REAL,
    
    computed_at       TEXT DEFAULT (datetime('now')),
    
    FOREIGN KEY (model_id) REFERENCES models(model_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_model_coef_model ON model_coefficients(model_id);
CREATE INDEX IF NOT EXISTS idx_model_coef_channel ON model_coefficients(channel_name);
CREATE INDEX IF NOT EXISTS idx_model_coef_level ON model_coefficients(level, level_value);


CREATE TABLE IF NOT EXISTS model_roi (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id          INTEGER NOT NULL,
    
    channel_name      TEXT,
    level             TEXT,
    level_value       TEXT,
    
    roi_mean          REAL,
    roi_std           REAL,
    roi_ci_lower      REAL,
    roi_ci_upper      REAL,
    incremental_revenue REAL,
    spend             REAL,
    
    period_start      TEXT,
    period_end        TEXT,
    
    computed_at       TEXT DEFAULT (datetime('now')),
    
    FOREIGN KEY (model_id) REFERENCES models(model_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_model_roi_model ON model_roi(model_id);
CREATE INDEX IF NOT EXISTS idx_model_roi_channel ON model_roi(channel_name);


CREATE TABLE IF NOT EXISTS scenarios (
    scenario_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id          INTEGER NOT NULL,
    user_id           INTEGER NOT NULL,
    
    name              TEXT NOT NULL,
    description       TEXT,
    scenario_type     TEXT,
    
    budget_config_json TEXT,
    constraints_json  TEXT,
    results_json      TEXT,
    
    total_budget      REAL,
    expected_revenue  REAL,
    expected_roi      REAL,
    
    status            TEXT DEFAULT 'pending',
    
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now')),
    
    FOREIGN KEY (model_id) REFERENCES models(model_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_scenarios_model ON scenarios(model_id);
CREATE INDEX IF NOT EXISTS idx_scenarios_user ON scenarios(user_id);


CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL,
    
    run_type          TEXT,
    entity_type       TEXT,
    entity_id         INTEGER,
    
    status            TEXT DEFAULT 'running',
    error_message     TEXT,
    
    config_json       TEXT,
    code_version      TEXT,
    
    started_at        TEXT DEFAULT (datetime('now')),
    completed_at      TEXT,
    duration_seconds  REAL,
    
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_user ON pipeline_runs(user_id);
CREATE INDEX IF NOT EXISTS idx_pipeline_runs_entity ON pipeline_runs(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_pipeline_runs_status ON pipeline_runs(status);


CREATE TABLE IF NOT EXISTS _meta (
    key               TEXT PRIMARY KEY,
    value             TEXT NOT NULL,
    updated_at        TEXT DEFAULT (datetime('now'))
);