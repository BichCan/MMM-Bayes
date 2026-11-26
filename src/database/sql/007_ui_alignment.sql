ALTER TABLE public.projects
    ADD COLUMN dataset_id integer REFERENCES public.datasets(dataset_id) ON DELETE RESTRICT,
    ALTER COLUMN organisation_id DROP NOT NULL;

UPDATE public.projects p
SET dataset_id = pick.dataset_id
FROM (
    SELECT DISTINCT ON (project_id) project_id, dataset_id
    FROM public.project_datasets
    ORDER BY project_id, is_primary DESC, added_at, id
) pick
WHERE pick.project_id = p.project_id;

ALTER TABLE public.projects
    ADD CONSTRAINT uq_projects_organisation_dataset UNIQUE (organisation_id, dataset_id);

CREATE INDEX idx_projects_dataset ON public.projects (dataset_id);

DROP TABLE public.project_datasets;

ALTER TABLE public.datasets DROP COLUMN organisation_id;

UPDATE public.projects
SET archived_at = coalesce(archived_at, updated_at, CURRENT_TIMESTAMP)
WHERE status = 'archived';

UPDATE public.projects
SET status = CASE WHEN status IN ('draft', 'processing', 'error', 'completed') THEN status ELSE 'draft' END;

ALTER TABLE public.projects
    ALTER COLUMN status SET NOT NULL,
    ALTER COLUMN status SET DEFAULT 'draft',
    ADD CONSTRAINT projects_status_check CHECK (status IN ('draft', 'processing', 'error', 'completed'));


CREATE TABLE public.column_mappings (
    mapping_id serial PRIMARY KEY,
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    column_id integer NOT NULL REFERENCES public.dataset_columns(column_id) ON DELETE CASCADE,
    role character varying(20) NOT NULL
        CHECK (role IN ('date', 'gross_price', 'discount', 'channel', 'currency')),
    channel_name character varying(100),
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT column_mappings_channel_name CHECK (
        (role = 'channel') = (channel_name IS NOT NULL AND btrim(channel_name) <> '')),
    CONSTRAINT uq_column_mappings_column UNIQUE (project_id, column_id),
    CONSTRAINT uq_column_mappings_project_pair UNIQUE (project_id, mapping_id)
);

CREATE UNIQUE INDEX uq_column_mappings_role ON public.column_mappings (project_id, role)
    WHERE role <> 'channel';
CREATE UNIQUE INDEX uq_column_mappings_channel_name ON public.column_mappings (project_id, lower(btrim(channel_name)))
    WHERE role = 'channel';


CREATE TABLE public.channel_groups (
    group_id serial PRIMARY KEY,
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    name character varying(100) NOT NULL CHECK (btrim(name) <> ''),
    column_name character varying(100) NOT NULL CHECK (btrim(column_name) <> ''),
    status character varying(20) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'applied')),
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_channel_groups_column UNIQUE (project_id, column_name),
    CONSTRAINT uq_channel_groups_project_pair UNIQUE (project_id, group_id)
);

CREATE TABLE public.channel_group_members (
    group_id integer NOT NULL,
    project_id integer NOT NULL,
    mapping_id integer NOT NULL,
    PRIMARY KEY (group_id, mapping_id),
    CONSTRAINT uq_channel_group_members_mapping UNIQUE (mapping_id),
    FOREIGN KEY (project_id, group_id)
        REFERENCES public.channel_groups(project_id, group_id) ON DELETE CASCADE,
    FOREIGN KEY (project_id, mapping_id)
        REFERENCES public.column_mappings(project_id, mapping_id) ON DELETE CASCADE
);


ALTER TABLE public.data_fixes
    DROP CONSTRAINT data_fixes_action_check,
    DROP COLUMN column_name,
    ADD COLUMN columns text[],
    ADD COLUMN value jsonb,
    ADD COLUMN undone_at timestamp with time zone,
    ADD COLUMN undone_by integer REFERENCES public.users(user_id) ON DELETE SET NULL;

ALTER TABLE public.data_fixes
    ADD CONSTRAINT data_fixes_action_check CHECK (action IN (
        'fill_zero', 'fill_mean', 'fill_median', 'interpolate', 'keep', 'delete_rows',
        'merge_duplicates', 'keep_first', 'set_value', 'clip', 'edit_cells'));


DROP TABLE public.spike_days;
DROP TABLE public.events;

CREATE TABLE public.revenue_anomalies (
    anomaly_id serial PRIMARY KEY,
    dataset_id integer NOT NULL REFERENCES public.datasets(dataset_id) ON DELETE CASCADE,
    kind character varying(20) NOT NULL CHECK (kind IN ('spike', 'regime')),
    day date NOT NULL,
    ratio numeric(12,4),
    robust_z numeric(12,4),
    spend_ratio numeric(12,4),
    yoy_pct numeric(12,4),
    decision character varying(20) NOT NULL DEFAULT 'pending',
    event_type character varying(100),
    event_name character varying(255),
    start_date date,
    reason text,
    note text,
    decided_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    decided_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_revenue_anomalies_day UNIQUE (dataset_id, kind, day),
    CONSTRAINT revenue_anomalies_decision_check CHECK (
        (kind = 'spike' AND decision IN ('pending', 'event', 'ignore'))
        OR (kind = 'regime' AND decision IN ('pending', 'keep', 'regime_shift'))),
    CONSTRAINT revenue_anomalies_event_fields CHECK (
        decision <> 'event'
        OR (btrim(coalesce(event_type, '')) <> '' AND btrim(coalesce(event_name, '')) <> '')),
    CONSTRAINT revenue_anomalies_regime_start CHECK (decision <> 'regime_shift' OR start_date IS NOT NULL),
    CONSTRAINT revenue_anomalies_decided_fields CHECK ((decision = 'pending') = (decided_at IS NULL))
);


CREATE TABLE public.calendar_events (
    calendar_event_id serial PRIMARY KEY,
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    name character varying(255) NOT NULL CHECK (btrim(name) <> ''),
    rule jsonb NOT NULL CHECK (rule->>'type' IN ('fixed', 'nth_weekday', 'lunar')),
    enabled boolean NOT NULL DEFAULT true,
    is_default boolean NOT NULL DEFAULT false,
    default_rule jsonb,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_calendar_events_name UNIQUE (project_id, name),
    CONSTRAINT calendar_events_default_rule CHECK (is_default = (default_rule IS NOT NULL))
);


CREATE TABLE public.channel_transforms (
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    channel_name character varying(100) NOT NULL,
    adstock character varying(20) NOT NULL DEFAULT 'geometric' CHECK (adstock IN ('geometric', 'weibull')),
    max_lag smallint NOT NULL CHECK (max_lag > 0),
    saturation character varying(20) NOT NULL DEFAULT 'hill' CHECK (saturation IN ('hill', 'logistic')),
    roi_prior jsonb NOT NULL DEFAULT '{"source": "hierarchical"}'::jsonb
        CHECK (roi_prior->>'source' IN ('hierarchical', 'manual')),
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (project_id, channel_name)
);


CREATE TABLE public.activity_log (
    activity_id bigserial PRIMARY KEY,
    user_id integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    project_id integer REFERENCES public.projects(project_id) ON DELETE SET NULL,
    category character varying(20) NOT NULL CHECK (category IN ('data', 'decision', 'fit', 'export')),
    action character varying(50) NOT NULL,
    entity_type character varying(50),
    entity_id integer,
    detail jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_activity_log_project ON public.activity_log (project_id, created_at DESC);
CREATE INDEX idx_activity_log_user ON public.activity_log (user_id, created_at DESC);
CREATE INDEX idx_activity_log_category ON public.activity_log (category, created_at DESC);


CREATE TABLE public.app_settings (
    key character varying(50) PRIMARY KEY,
    value jsonb NOT NULL,
    updated_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO public.app_settings (key, value) VALUES
    ('max_parallel_fits', '1'),
    ('browser_notifications', 'false'),
    ('number_format', '"vi-VN"');


CREATE TABLE public.auth_tokens (
    token_id serial PRIMARY KEY,
    user_id integer NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    purpose character varying(20) NOT NULL CHECK (purpose IN ('verify_email', 'password_reset')),
    token_hash character varying(64) NOT NULL UNIQUE,
    expires_at timestamp with time zone NOT NULL,
    used_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_auth_tokens_user ON public.auth_tokens (user_id, purpose, created_at DESC);

ALTER TABLE public.users
    ADD COLUMN failed_login_count smallint NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    ADD COLUMN locked_until timestamp with time zone;


ALTER TABLE public.pipeline_runs
    ADD COLUMN error_detail jsonb CHECK (error_detail IS NULL OR jsonb_typeof(error_detail) = 'object'),
    ADD COLUMN config_hash character varying(64);

CREATE UNIQUE INDEX uq_pipeline_runs_active_fit ON public.pipeline_runs (project_id)
    WHERE run_type = 'fit' AND status IN ('queued', 'running', 'cancelling');

ALTER TABLE public.models
    ADD COLUMN unreliable_acknowledged_at timestamp with time zone,
    ADD COLUMN unreliable_acknowledged_by integer REFERENCES public.users(user_id) ON DELETE SET NULL;

ALTER TABLE public.model_roi
    ADD COLUMN contribution_pct_mean numeric(9,4),
    ADD COLUMN contribution_pct_ci_lower numeric(9,4),
    ADD COLUMN contribution_pct_ci_upper numeric(9,4);
