\restrict LjAdy7BkbbRtT7STZSwZMBcdOjfwDM93SwzbPerwVUH2YwBvtLHWXe8GLlCKyBC


SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;


CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA public;


COMMENT ON EXTENSION "uuid-ossp" IS 'generate universally unique identifiers (UUIDs)';


CREATE FUNCTION public.create_project_steps() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    INSERT INTO public.project_steps (project_id, step)
    SELECT NEW.project_id, s.step
    FROM unnest(ARRAY['upload_mapping', 'data_quality', 'feature_engineering',
                      'modeling', 'reporting', 'optimization']) AS s(step)
    ON CONFLICT DO NOTHING;
    RETURN NEW;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;


CREATE TABLE public._meta (
    key character varying(50) NOT NULL,
    value text NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE public.activity_log (
    activity_id bigint NOT NULL,
    user_id integer,
    project_id integer,
    category character varying(20) NOT NULL,
    action character varying(50) NOT NULL,
    entity_type character varying(50),
    entity_id integer,
    detail jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT activity_log_category_check CHECK (((category)::text = ANY ((ARRAY['data'::character varying, 'decision'::character varying, 'fit'::character varying, 'export'::character varying])::text[])))
);


CREATE SEQUENCE public.activity_log_activity_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.activity_log_activity_id_seq OWNED BY public.activity_log.activity_id;


CREATE TABLE public.app_settings (
    key character varying(50) NOT NULL,
    value jsonb NOT NULL,
    updated_by integer,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


CREATE TABLE public.auth_tokens (
    token_id integer NOT NULL,
    user_id integer NOT NULL,
    purpose character varying(20) NOT NULL,
    token_hash character varying(64) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    used_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT auth_tokens_purpose_check CHECK (((purpose)::text = ANY ((ARRAY['verify_email'::character varying, 'password_reset'::character varying])::text[])))
);


CREATE SEQUENCE public.auth_tokens_token_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.auth_tokens_token_id_seq OWNED BY public.auth_tokens.token_id;


CREATE TABLE public.calendar_events (
    calendar_event_id integer NOT NULL,
    project_id integer NOT NULL,
    name character varying(255) NOT NULL,
    rule jsonb NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    is_default boolean DEFAULT false NOT NULL,
    default_rule jsonb,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT calendar_events_default_rule CHECK ((is_default = (default_rule IS NOT NULL))),
    CONSTRAINT calendar_events_name_check CHECK ((btrim((name)::text) <> ''::text)),
    CONSTRAINT calendar_events_rule_check CHECK (((rule ->> 'type'::text) = ANY (ARRAY['fixed'::text, 'nth_weekday'::text, 'lunar'::text])))
);


CREATE SEQUENCE public.calendar_events_calendar_event_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.calendar_events_calendar_event_id_seq OWNED BY public.calendar_events.calendar_event_id;


CREATE TABLE public.channel_group_members (
    group_id integer NOT NULL,
    project_id integer NOT NULL,
    mapping_id integer NOT NULL
);


CREATE TABLE public.channel_groups (
    group_id integer NOT NULL,
    project_id integer NOT NULL,
    name character varying(100) NOT NULL,
    column_name character varying(100) NOT NULL,
    status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT channel_groups_column_name_check CHECK ((btrim((column_name)::text) <> ''::text)),
    CONSTRAINT channel_groups_name_check CHECK ((btrim((name)::text) <> ''::text)),
    CONSTRAINT channel_groups_status_check CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'applied'::character varying])::text[])))
);


CREATE SEQUENCE public.channel_groups_group_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.channel_groups_group_id_seq OWNED BY public.channel_groups.group_id;


CREATE TABLE public.channel_transforms (
    project_id integer NOT NULL,
    channel_name character varying(100) NOT NULL,
    adstock character varying(20) DEFAULT 'geometric'::character varying NOT NULL,
    max_lag smallint NOT NULL,
    saturation character varying(20) DEFAULT 'hill'::character varying NOT NULL,
    roi_prior jsonb DEFAULT '{"source": "hierarchical"}'::jsonb NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT channel_transforms_max_lag_check CHECK ((max_lag > 0)),
    CONSTRAINT channel_transforms_roi_prior_check CHECK (((roi_prior ->> 'source'::text) = ANY (ARRAY['hierarchical'::text, 'learned'::text, 'default'::text, 'manual'::text])))
);


CREATE TABLE public.column_mappings (
    mapping_id integer NOT NULL,
    project_id integer NOT NULL,
    column_id integer NOT NULL,
    role character varying(20) NOT NULL,
    channel_name character varying(100),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT column_mappings_channel_name CHECK ((((role)::text = 'channel'::text) = ((channel_name IS NOT NULL) AND (btrim((channel_name)::text) <> ''::text)))),
    CONSTRAINT column_mappings_role_check CHECK (((role)::text = ANY ((ARRAY['date'::character varying, 'gross_price'::character varying, 'discount'::character varying, 'channel'::character varying, 'currency'::character varying])::text[])))
);


CREATE SEQUENCE public.column_mappings_mapping_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.column_mappings_mapping_id_seq OWNED BY public.column_mappings.mapping_id;


CREATE TABLE public.data_fixes (
    fix_id integer NOT NULL,
    project_id integer NOT NULL,
    from_dataset_id integer NOT NULL,
    to_dataset_id integer NOT NULL,
    action character varying(30) NOT NULL,
    row_selector jsonb,
    n_rows integer,
    user_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    columns text[],
    value jsonb,
    undone_at timestamp with time zone,
    undone_by integer,
    CONSTRAINT data_fixes_action_check CHECK (((action)::text = ANY ((ARRAY['fill_zero'::character varying, 'fill_mean'::character varying, 'fill_median'::character varying, 'interpolate'::character varying, 'keep'::character varying, 'delete_rows'::character varying, 'merge_duplicates'::character varying, 'keep_first'::character varying, 'set_value'::character varying, 'clip'::character varying, 'edit_cells'::character varying])::text[]))),
    CONSTRAINT data_fixes_distinct_versions CHECK ((from_dataset_id <> to_dataset_id)),
    CONSTRAINT data_fixes_n_rows_check CHECK (((n_rows IS NULL) OR (n_rows >= 0)))
);


CREATE SEQUENCE public.data_fixes_fix_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.data_fixes_fix_id_seq OWNED BY public.data_fixes.fix_id;


CREATE TABLE public.dataset_columns (
    column_id integer NOT NULL,
    dataset_id integer NOT NULL,
    original_name character varying(255),
    mapped_field character varying(100),
    data_type character varying(50),
    schema_type character varying(50),
    n_missing integer DEFAULT 0,
    pct_missing numeric(5,2) DEFAULT 0,
    n_unique integer,
    min_value text,
    max_value text,
    mean_value numeric(15,4),
    std_value numeric(15,4),
    mapping_score numeric(5,4),
    mapping_algorithm character varying(50),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


CREATE SEQUENCE public.dataset_columns_column_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.dataset_columns_column_id_seq OWNED BY public.dataset_columns.column_id;


CREATE TABLE public.datasets (
    dataset_id integer NOT NULL,
    user_id integer NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    file_name character varying(255) NOT NULL,
    file_path text NOT NULL,
    file_size_bytes bigint,
    file_hash character varying(64),
    file_format character varying(20),
    storage_backend character varying(20) DEFAULT 'local'::character varying,
    storage_key text,
    n_rows integer,
    n_columns integer,
    date_range_start date,
    date_range_end date,
    time_granularity character varying(20),
    status character varying(20) DEFAULT 'pending'::character varying,
    error_message text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    parent_dataset_id integer,
    version smallint DEFAULT 1 NOT NULL,
    CONSTRAINT datasets_lineage_check CHECK (((parent_dataset_id IS NULL) = (version = 1))),
    CONSTRAINT datasets_not_own_parent CHECK ((parent_dataset_id IS DISTINCT FROM dataset_id)),
    CONSTRAINT datasets_version_check CHECK ((version >= 1))
);


CREATE SEQUENCE public.datasets_dataset_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.datasets_dataset_id_seq OWNED BY public.datasets.dataset_id;


CREATE TABLE public.model_artifacts (
    artifact_id integer NOT NULL,
    model_id integer NOT NULL,
    kind character varying(30) NOT NULL,
    path text NOT NULL,
    sha256 character varying(64),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT model_artifacts_kind_check CHECK (((kind)::text = ANY ((ARRAY['trace'::character varying, 'decomposition'::character varying, 'response_curve'::character varying, 'diagnostics'::character varying, 'report'::character varying])::text[]))),
    CONSTRAINT model_artifacts_path_check CHECK ((btrim(path) <> ''::text))
);


CREATE SEQUENCE public.model_artifacts_artifact_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.model_artifacts_artifact_id_seq OWNED BY public.model_artifacts.artifact_id;


CREATE TABLE public.model_coefficients (
    id integer NOT NULL,
    model_id integer NOT NULL,
    channel_name character varying(100),
    parameter_name character varying(100),
    level character varying(50),
    level_value character varying(255),
    mean numeric(15,6),
    std numeric(15,6),
    median numeric(15,6),
    ci_lower numeric(15,6),
    ci_upper numeric(15,6),
    computed_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


CREATE SEQUENCE public.model_coefficients_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.model_coefficients_id_seq OWNED BY public.model_coefficients.id;


CREATE TABLE public.model_config_confirmations (
    project_id integer NOT NULL,
    config_hash character varying(64) NOT NULL,
    confirmed_by integer,
    confirmed_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


CREATE TABLE public.future_events (
    event_id integer GENERATED ALWAYS AS IDENTITY NOT NULL,
    project_id integer NOT NULL,
    name character varying(255) NOT NULL,
    event_type character varying(50),
    date_from date NOT NULL,
    date_to date NOT NULL,
    created_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT future_events_name_check CHECK ((btrim((name)::text) <> ''::text)),
    CONSTRAINT future_events_range_check CHECK ((date_to >= date_from))
);


CREATE TABLE public.budget_scenarios (
    scenario_id integer GENERATED ALWAYS AS IDENTITY NOT NULL,
    project_id integer NOT NULL,
    name character varying(255) NOT NULL,
    payload jsonb NOT NULL,
    created_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT budget_scenarios_name_check CHECK ((btrim((name)::text) <> ''::text))
);


CREATE TABLE public.model_metrics (
    id integer NOT NULL,
    model_id integer NOT NULL,
    metric_name character varying(50) NOT NULL,
    metric_value numeric(15,6),
    metric_std numeric(15,6),
    ci_lower numeric(15,6),
    ci_upper numeric(15,6),
    computed_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    fold smallint DEFAULT 0 NOT NULL,
    CONSTRAINT model_metrics_fold_check CHECK ((fold >= 0))
);


CREATE SEQUENCE public.model_metrics_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.model_metrics_id_seq OWNED BY public.model_metrics.id;


CREATE TABLE public.model_roi (
    id integer NOT NULL,
    model_id integer NOT NULL,
    channel_name character varying(100),
    level character varying(50),
    level_value character varying(255),
    roi_mean numeric(15,6),
    roi_std numeric(15,6),
    roi_ci_lower numeric(15,6),
    roi_ci_upper numeric(15,6),
    incremental_revenue numeric(15,2),
    spend numeric(15,2),
    period_start date,
    period_end date,
    computed_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    hdi_prob numeric(4,3),
    mroi_mean numeric(15,6),
    mroi_ci_lower numeric(15,6),
    mroi_ci_upper numeric(15,6),
    prob_roi_gt_1 numeric(5,4),
    evidence_status character varying(20),
    contribution_pct_mean numeric(9,4),
    contribution_pct_ci_lower numeric(9,4),
    contribution_pct_ci_upper numeric(9,4),
    CONSTRAINT model_roi_evidence_check CHECK (((evidence_status IS NULL) OR ((evidence_status)::text = ANY ((ARRAY['supported'::character varying, 'weak'::character varying, 'placebo_fail'::character varying])::text[])))),
    CONSTRAINT model_roi_hdi_prob_check CHECK (((hdi_prob IS NULL) OR ((hdi_prob > (0)::numeric) AND (hdi_prob < (1)::numeric)))),
    CONSTRAINT model_roi_prob_gt_1_check CHECK (((prob_roi_gt_1 IS NULL) OR ((prob_roi_gt_1 >= (0)::numeric) AND (prob_roi_gt_1 <= (1)::numeric))))
);


CREATE SEQUENCE public.model_roi_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.model_roi_id_seq OWNED BY public.model_roi.id;


CREATE TABLE public.models (
    model_id integer NOT NULL,
    user_id integer NOT NULL,
    organisation_id integer NOT NULL,
    project_id integer,
    dataset_id integer NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    model_type character varying(50) DEFAULT 'hierarchical_bayesian'::character varying,
    framework character varying(50),
    config_json jsonb NOT NULL,
    hierarchy_structure text,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    progress_pct numeric(5,2) DEFAULT 0,
    error_message text,
    n_observations integer,
    n_parameters integer,
    training_duration_seconds numeric(10,2),
    artifact_path text,
    trace_path text,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    run_id integer,
    convergence_ok boolean,
    unreliable_acknowledged_at timestamp with time zone,
    unreliable_acknowledged_by integer,
    CONSTRAINT models_status_check CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'training'::character varying, 'ready'::character varying, 'not_converged'::character varying, 'cancelled'::character varying, 'failed'::character varying])::text[])))
);


CREATE SEQUENCE public.models_model_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.models_model_id_seq OWNED BY public.models.model_id;


CREATE TABLE public.organisations (
    organisation_id integer NOT NULL,
    owner_user_id integer NOT NULL,
    name character varying(255) NOT NULL,
    slug character varying(100),
    description text,
    logo_url text,
    vertical character varying(100) NOT NULL,
    subvertical character varying(100) NOT NULL,
    country character varying(2) DEFAULT 'VN'::character varying,
    currency character varying(3) DEFAULT 'VND'::character varying,
    size_category character varying(20),
    allow_benchmarking boolean DEFAULT true,
    is_benchmark_ready boolean DEFAULT false,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    vertical_id integer,
    subvertical_id integer
);


CREATE SEQUENCE public.organisations_organisation_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.organisations_organisation_id_seq OWNED BY public.organisations.organisation_id;


CREATE TABLE public.pipeline_runs (
    run_id integer NOT NULL,
    user_id integer NOT NULL,
    run_type character varying(50),
    entity_type character varying(50),
    entity_id integer,
    status character varying(20) DEFAULT 'queued'::character varying NOT NULL,
    error_message text,
    config_json jsonb,
    code_version character varying(50),
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    duration_seconds numeric(10,2),
    project_id integer,
    queued_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    worker_id character varying(100),
    heartbeat_at timestamp with time zone,
    cancel_requested boolean DEFAULT false NOT NULL,
    stage character varying(50),
    progress jsonb DEFAULT '{}'::jsonb NOT NULL,
    attempt smallint DEFAULT 1 NOT NULL,
    random_seed integer,
    library_versions jsonb,
    error_detail jsonb,
    config_hash character varying(64),
    CONSTRAINT pipeline_runs_attempt_check CHECK ((attempt >= 1)),
    CONSTRAINT pipeline_runs_error_detail_check CHECK (((error_detail IS NULL) OR (jsonb_typeof(error_detail) = 'object'::text))),
    CONSTRAINT pipeline_runs_progress_object CHECK ((jsonb_typeof(progress) = 'object'::text)),
    CONSTRAINT pipeline_runs_status_check CHECK (((status)::text = ANY ((ARRAY['queued'::character varying, 'running'::character varying, 'cancelling'::character varying, 'cancelled'::character varying, 'failed'::character varying, 'succeeded'::character varying])::text[])))
);


CREATE SEQUENCE public.pipeline_runs_run_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pipeline_runs_run_id_seq OWNED BY public.pipeline_runs.run_id;


CREATE TABLE public.project_steps (
    project_id integer NOT NULL,
    step character varying(30) NOT NULL,
    status character varying(20) DEFAULT 'not_started'::character varying NOT NULL,
    dataset_id integer,
    run_id integer,
    message text,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT project_steps_status_check CHECK (((status)::text = ANY ((ARRAY['not_started'::character varying, 'in_progress'::character varying, 'done'::character varying, 'stale'::character varying, 'error'::character varying])::text[]))),
    CONSTRAINT project_steps_step_check CHECK (((step)::text = ANY ((ARRAY['upload_mapping'::character varying, 'data_quality'::character varying, 'feature_engineering'::character varying, 'modeling'::character varying, 'reporting'::character varying, 'optimization'::character varying])::text[])))
);


CREATE TABLE public.projects (
    project_id integer NOT NULL,
    user_id integer NOT NULL,
    organisation_id integer,
    name character varying(255) NOT NULL,
    description text,
    tags text,
    color character varying(7),
    status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    is_quick_analysis boolean DEFAULT false,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    archived_at timestamp with time zone,
    dataset_id integer,
    CONSTRAINT projects_status_check CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'processing'::character varying, 'error'::character varying, 'completed'::character varying])::text[])))
);


CREATE SEQUENCE public.projects_project_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.projects_project_id_seq OWNED BY public.projects.project_id;


CREATE TABLE public.revenue_anomalies (
    anomaly_id integer NOT NULL,
    project_id integer NOT NULL,
    dataset_id integer NOT NULL,
    kind character varying(20) NOT NULL,
    day date NOT NULL,
    ratio numeric(12,4),
    robust_z numeric(12,4),
    spend_ratio numeric(12,4),
    yoy_pct numeric(12,4),
    decision character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    event_type character varying(100),
    event_name character varying(255),
    start_date date,
    reason text,
    note text,
    decided_by integer,
    decided_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT revenue_anomalies_decided_fields CHECK ((((decision)::text = 'pending'::text) = (decided_at IS NULL))),
    CONSTRAINT revenue_anomalies_decision_check CHECK (((((kind)::text = 'spike'::text) AND ((decision)::text = ANY ((ARRAY['pending'::character varying, 'event'::character varying, 'ignore'::character varying])::text[]))) OR (((kind)::text = 'regime'::text) AND ((decision)::text = ANY ((ARRAY['pending'::character varying, 'keep'::character varying, 'regime_shift'::character varying])::text[]))))),
    CONSTRAINT revenue_anomalies_event_fields CHECK ((((decision)::text <> 'event'::text) OR ((btrim((COALESCE(event_type, ''::character varying))::text) <> ''::text) AND (btrim((COALESCE(event_name, ''::character varying))::text) <> ''::text)))),
    CONSTRAINT revenue_anomalies_kind_check CHECK (((kind)::text = ANY ((ARRAY['spike'::character varying, 'regime'::character varying])::text[]))),
    CONSTRAINT revenue_anomalies_regime_start CHECK ((((decision)::text <> 'regime_shift'::text) OR (start_date IS NOT NULL)))
);


CREATE SEQUENCE public.revenue_anomalies_anomaly_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.revenue_anomalies_anomaly_id_seq OWNED BY public.revenue_anomalies.anomaly_id;


CREATE TABLE public.scenarios (
    scenario_id integer NOT NULL,
    model_id integer NOT NULL,
    user_id integer NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    scenario_type character varying(50),
    budget_config_json jsonb,
    constraints_json jsonb,
    results_json jsonb,
    total_budget numeric(15,2),
    expected_revenue numeric(15,2),
    expected_roi numeric(10,4),
    status character varying(20) DEFAULT 'pending'::character varying,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


CREATE SEQUENCE public.scenarios_scenario_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.scenarios_scenario_id_seq OWNED BY public.scenarios.scenario_id;


CREATE TABLE public.subverticals (
    subvertical_id integer NOT NULL,
    vertical_id integer NOT NULL,
    name character varying(100) NOT NULL,
    created_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT subverticals_name_check CHECK ((btrim((name)::text) <> ''::text))
);


CREATE SEQUENCE public.subverticals_subvertical_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.subverticals_subvertical_id_seq OWNED BY public.subverticals.subvertical_id;


CREATE TABLE public.users (
    user_id integer NOT NULL,
    email character varying(255) NOT NULL,
    password_hash character varying(255) NOT NULL,
    full_name character varying(255),
    avatar_url text,
    is_active boolean DEFAULT true,
    is_verified boolean DEFAULT false,
    preferred_language character varying(10) DEFAULT 'vi'::character varying,
    timezone character varying(50) DEFAULT 'Asia/Ho_Chi_Minh'::character varying,
    last_login_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    failed_login_count smallint DEFAULT 0 NOT NULL,
    locked_until timestamp with time zone,
    role character varying(20) DEFAULT 'user'::character varying NOT NULL,
    CONSTRAINT users_failed_login_count_check CHECK ((failed_login_count >= 0)),
    CONSTRAINT users_role_check CHECK (((role)::text = ANY ((ARRAY['user'::character varying, 'admin'::character varying])::text[])))
);


CREATE SEQUENCE public.users_user_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.users_user_id_seq OWNED BY public.users.user_id;


CREATE TABLE public.verticals (
    vertical_id integer NOT NULL,
    name character varying(100) NOT NULL,
    created_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT verticals_name_check CHECK ((btrim((name)::text) <> ''::text))
);


CREATE SEQUENCE public.verticals_vertical_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.verticals_vertical_id_seq OWNED BY public.verticals.vertical_id;


ALTER TABLE ONLY public.activity_log ALTER COLUMN activity_id SET DEFAULT nextval('public.activity_log_activity_id_seq'::regclass);


ALTER TABLE ONLY public.auth_tokens ALTER COLUMN token_id SET DEFAULT nextval('public.auth_tokens_token_id_seq'::regclass);


ALTER TABLE ONLY public.calendar_events ALTER COLUMN calendar_event_id SET DEFAULT nextval('public.calendar_events_calendar_event_id_seq'::regclass);


ALTER TABLE ONLY public.channel_groups ALTER COLUMN group_id SET DEFAULT nextval('public.channel_groups_group_id_seq'::regclass);


ALTER TABLE ONLY public.column_mappings ALTER COLUMN mapping_id SET DEFAULT nextval('public.column_mappings_mapping_id_seq'::regclass);


ALTER TABLE ONLY public.data_fixes ALTER COLUMN fix_id SET DEFAULT nextval('public.data_fixes_fix_id_seq'::regclass);


ALTER TABLE ONLY public.dataset_columns ALTER COLUMN column_id SET DEFAULT nextval('public.dataset_columns_column_id_seq'::regclass);


ALTER TABLE ONLY public.datasets ALTER COLUMN dataset_id SET DEFAULT nextval('public.datasets_dataset_id_seq'::regclass);


ALTER TABLE ONLY public.model_artifacts ALTER COLUMN artifact_id SET DEFAULT nextval('public.model_artifacts_artifact_id_seq'::regclass);


ALTER TABLE ONLY public.model_coefficients ALTER COLUMN id SET DEFAULT nextval('public.model_coefficients_id_seq'::regclass);


ALTER TABLE ONLY public.model_metrics ALTER COLUMN id SET DEFAULT nextval('public.model_metrics_id_seq'::regclass);


ALTER TABLE ONLY public.model_roi ALTER COLUMN id SET DEFAULT nextval('public.model_roi_id_seq'::regclass);


ALTER TABLE ONLY public.models ALTER COLUMN model_id SET DEFAULT nextval('public.models_model_id_seq'::regclass);


ALTER TABLE ONLY public.organisations ALTER COLUMN organisation_id SET DEFAULT nextval('public.organisations_organisation_id_seq'::regclass);


ALTER TABLE ONLY public.pipeline_runs ALTER COLUMN run_id SET DEFAULT nextval('public.pipeline_runs_run_id_seq'::regclass);


ALTER TABLE ONLY public.projects ALTER COLUMN project_id SET DEFAULT nextval('public.projects_project_id_seq'::regclass);


ALTER TABLE ONLY public.revenue_anomalies ALTER COLUMN anomaly_id SET DEFAULT nextval('public.revenue_anomalies_anomaly_id_seq'::regclass);


ALTER TABLE ONLY public.scenarios ALTER COLUMN scenario_id SET DEFAULT nextval('public.scenarios_scenario_id_seq'::regclass);


ALTER TABLE ONLY public.subverticals ALTER COLUMN subvertical_id SET DEFAULT nextval('public.subverticals_subvertical_id_seq'::regclass);


ALTER TABLE ONLY public.users ALTER COLUMN user_id SET DEFAULT nextval('public.users_user_id_seq'::regclass);


ALTER TABLE ONLY public.verticals ALTER COLUMN vertical_id SET DEFAULT nextval('public.verticals_vertical_id_seq'::regclass);


ALTER TABLE ONLY public._meta
    ADD CONSTRAINT _meta_pkey PRIMARY KEY (key);


ALTER TABLE ONLY public.activity_log
    ADD CONSTRAINT activity_log_pkey PRIMARY KEY (activity_id);


ALTER TABLE ONLY public.app_settings
    ADD CONSTRAINT app_settings_pkey PRIMARY KEY (key);


ALTER TABLE ONLY public.auth_tokens
    ADD CONSTRAINT auth_tokens_pkey PRIMARY KEY (token_id);


ALTER TABLE ONLY public.auth_tokens
    ADD CONSTRAINT auth_tokens_token_hash_key UNIQUE (token_hash);


ALTER TABLE ONLY public.calendar_events
    ADD CONSTRAINT calendar_events_pkey PRIMARY KEY (calendar_event_id);


ALTER TABLE ONLY public.channel_group_members
    ADD CONSTRAINT channel_group_members_pkey PRIMARY KEY (group_id, mapping_id);


ALTER TABLE ONLY public.channel_groups
    ADD CONSTRAINT channel_groups_pkey PRIMARY KEY (group_id);


ALTER TABLE ONLY public.channel_transforms
    ADD CONSTRAINT channel_transforms_pkey PRIMARY KEY (project_id, channel_name);


ALTER TABLE ONLY public.column_mappings
    ADD CONSTRAINT column_mappings_pkey PRIMARY KEY (mapping_id);


ALTER TABLE ONLY public.data_fixes
    ADD CONSTRAINT data_fixes_pkey PRIMARY KEY (fix_id);


ALTER TABLE ONLY public.dataset_columns
    ADD CONSTRAINT dataset_columns_pkey PRIMARY KEY (column_id);


ALTER TABLE ONLY public.datasets
    ADD CONSTRAINT datasets_pkey PRIMARY KEY (dataset_id);


ALTER TABLE ONLY public.model_artifacts
    ADD CONSTRAINT model_artifacts_pkey PRIMARY KEY (artifact_id);


ALTER TABLE ONLY public.model_coefficients
    ADD CONSTRAINT model_coefficients_pkey PRIMARY KEY (id);


ALTER TABLE ONLY public.model_metrics
    ADD CONSTRAINT model_metrics_model_metric_fold_key UNIQUE (model_id, metric_name, fold);


ALTER TABLE ONLY public.model_metrics
    ADD CONSTRAINT model_metrics_pkey PRIMARY KEY (id);


ALTER TABLE ONLY public.model_roi
    ADD CONSTRAINT model_roi_pkey PRIMARY KEY (id);


ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_pkey PRIMARY KEY (model_id);


ALTER TABLE ONLY public.organisations
    ADD CONSTRAINT organisations_pkey PRIMARY KEY (organisation_id);


ALTER TABLE ONLY public.organisations
    ADD CONSTRAINT organisations_slug_key UNIQUE (slug);


ALTER TABLE ONLY public.pipeline_runs
    ADD CONSTRAINT pipeline_runs_pkey PRIMARY KEY (run_id);


ALTER TABLE ONLY public.model_config_confirmations
    ADD CONSTRAINT model_config_confirmations_pkey PRIMARY KEY (project_id);


ALTER TABLE ONLY public.project_steps
    ADD CONSTRAINT project_steps_pkey PRIMARY KEY (project_id, step);


ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_pkey PRIMARY KEY (project_id);


ALTER TABLE ONLY public.revenue_anomalies
    ADD CONSTRAINT revenue_anomalies_pkey PRIMARY KEY (anomaly_id);


ALTER TABLE ONLY public.scenarios
    ADD CONSTRAINT scenarios_pkey PRIMARY KEY (scenario_id);


ALTER TABLE ONLY public.subverticals
    ADD CONSTRAINT subverticals_pkey PRIMARY KEY (subvertical_id);


ALTER TABLE ONLY public.calendar_events
    ADD CONSTRAINT uq_calendar_events_name UNIQUE (project_id, name);


ALTER TABLE ONLY public.channel_group_members
    ADD CONSTRAINT uq_channel_group_members_mapping UNIQUE (mapping_id);


ALTER TABLE ONLY public.channel_groups
    ADD CONSTRAINT uq_channel_groups_column UNIQUE (project_id, column_name);


ALTER TABLE ONLY public.channel_groups
    ADD CONSTRAINT uq_channel_groups_project_pair UNIQUE (project_id, group_id);


ALTER TABLE ONLY public.column_mappings
    ADD CONSTRAINT uq_column_mappings_column UNIQUE (project_id, column_id);


ALTER TABLE ONLY public.column_mappings
    ADD CONSTRAINT uq_column_mappings_project_pair UNIQUE (project_id, mapping_id);


ALTER TABLE ONLY public.model_artifacts
    ADD CONSTRAINT uq_model_artifacts_kind UNIQUE (model_id, kind);


ALTER TABLE ONLY public.projects
    ADD CONSTRAINT uq_projects_organisation_dataset UNIQUE (organisation_id, dataset_id);


ALTER TABLE ONLY public.revenue_anomalies
    ADD CONSTRAINT uq_revenue_anomalies_day UNIQUE (project_id, kind, day);


ALTER TABLE ONLY public.subverticals
    ADD CONSTRAINT uq_subverticals_vertical_pair UNIQUE (vertical_id, subvertical_id);


ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (user_id);


ALTER TABLE ONLY public.verticals
    ADD CONSTRAINT verticals_pkey PRIMARY KEY (vertical_id);


CREATE INDEX idx_activity_log_category ON public.activity_log USING btree (category, created_at DESC);


CREATE INDEX idx_activity_log_project ON public.activity_log USING btree (project_id, created_at DESC);


CREATE INDEX idx_activity_log_user ON public.activity_log USING btree (user_id, created_at DESC);


CREATE INDEX idx_auth_tokens_user ON public.auth_tokens USING btree (user_id, purpose, created_at DESC);


CREATE INDEX idx_data_fixes_from_dataset ON public.data_fixes USING btree (from_dataset_id);


CREATE INDEX idx_data_fixes_project ON public.data_fixes USING btree (project_id, created_at);


CREATE INDEX idx_data_fixes_to_dataset ON public.data_fixes USING btree (to_dataset_id);


CREATE INDEX idx_datasets_file_hash ON public.datasets USING btree (file_hash);


CREATE INDEX idx_datasets_parent ON public.datasets USING btree (parent_dataset_id);


CREATE INDEX idx_datasets_user ON public.datasets USING btree (user_id);


CREATE INDEX idx_model_roi_model ON public.model_roi USING btree (model_id);


CREATE INDEX idx_models_project ON public.models USING btree (project_id);


CREATE INDEX idx_models_run ON public.models USING btree (run_id);


CREATE INDEX idx_models_status ON public.models USING btree (status);


CREATE INDEX idx_orgs_owner ON public.organisations USING btree (owner_user_id);


CREATE INDEX idx_orgs_subvertical ON public.organisations USING btree (subvertical_id);


CREATE INDEX idx_orgs_vertical ON public.organisations USING btree (vertical_id);


CREATE INDEX idx_pipeline_runs_project ON public.pipeline_runs USING btree (project_id, started_at DESC);


CREATE INDEX idx_pipeline_runs_status_queued ON public.pipeline_runs USING btree (status, queued_at);


CREATE INDEX idx_projects_dataset ON public.projects USING btree (dataset_id);


CREATE INDEX idx_projects_user ON public.projects USING btree (user_id);


CREATE INDEX idx_scenarios_model ON public.scenarios USING btree (model_id);


CREATE INDEX idx_users_email ON public.users USING btree (email);


CREATE UNIQUE INDEX uq_column_mappings_channel_name ON public.column_mappings USING btree (project_id, lower(btrim((channel_name)::text))) WHERE ((role)::text = 'channel'::text);


CREATE UNIQUE INDEX uq_column_mappings_role ON public.column_mappings USING btree (project_id, role) WHERE ((role)::text <> 'channel'::text);


CREATE UNIQUE INDEX uq_datasets_original_hash ON public.datasets USING btree (file_hash) WHERE (parent_dataset_id IS NULL);


CREATE UNIQUE INDEX uq_pipeline_runs_active_fit ON public.pipeline_runs USING btree (project_id) WHERE (((run_type)::text = 'fit'::text) AND ((status)::text = ANY ((ARRAY['queued'::character varying, 'running'::character varying, 'cancelling'::character varying])::text[])));


CREATE UNIQUE INDEX uq_subverticals_name ON public.subverticals USING btree (vertical_id, lower(btrim((name)::text)));


CREATE UNIQUE INDEX uq_verticals_name ON public.verticals USING btree (lower(btrim((name)::text)));


CREATE TRIGGER trg_projects_create_steps AFTER INSERT ON public.projects FOR EACH ROW EXECUTE FUNCTION public.create_project_steps();


ALTER TABLE ONLY public.activity_log
    ADD CONSTRAINT activity_log_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.activity_log
    ADD CONSTRAINT activity_log_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.app_settings
    ADD CONSTRAINT app_settings_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(user_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.auth_tokens
    ADD CONSTRAINT auth_tokens_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.calendar_events
    ADD CONSTRAINT calendar_events_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.channel_group_members
    ADD CONSTRAINT channel_group_members_project_id_group_id_fkey FOREIGN KEY (project_id, group_id) REFERENCES public.channel_groups(project_id, group_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.channel_group_members
    ADD CONSTRAINT channel_group_members_project_id_mapping_id_fkey FOREIGN KEY (project_id, mapping_id) REFERENCES public.column_mappings(project_id, mapping_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.channel_groups
    ADD CONSTRAINT channel_groups_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.channel_transforms
    ADD CONSTRAINT channel_transforms_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.column_mappings
    ADD CONSTRAINT column_mappings_column_id_fkey FOREIGN KEY (column_id) REFERENCES public.dataset_columns(column_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.column_mappings
    ADD CONSTRAINT column_mappings_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.data_fixes
    ADD CONSTRAINT data_fixes_from_dataset_id_fkey FOREIGN KEY (from_dataset_id) REFERENCES public.datasets(dataset_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.data_fixes
    ADD CONSTRAINT data_fixes_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.data_fixes
    ADD CONSTRAINT data_fixes_to_dataset_id_fkey FOREIGN KEY (to_dataset_id) REFERENCES public.datasets(dataset_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.data_fixes
    ADD CONSTRAINT data_fixes_undone_by_fkey FOREIGN KEY (undone_by) REFERENCES public.users(user_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.data_fixes
    ADD CONSTRAINT data_fixes_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.dataset_columns
    ADD CONSTRAINT dataset_columns_dataset_id_fkey FOREIGN KEY (dataset_id) REFERENCES public.datasets(dataset_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.datasets
    ADD CONSTRAINT datasets_parent_dataset_id_fkey FOREIGN KEY (parent_dataset_id) REFERENCES public.datasets(dataset_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.datasets
    ADD CONSTRAINT datasets_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.model_artifacts
    ADD CONSTRAINT model_artifacts_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.models(model_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.model_coefficients
    ADD CONSTRAINT model_coefficients_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.models(model_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.model_metrics
    ADD CONSTRAINT model_metrics_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.models(model_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.model_roi
    ADD CONSTRAINT model_roi_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.models(model_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_dataset_id_fkey FOREIGN KEY (dataset_id) REFERENCES public.datasets(dataset_id);


ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(organisation_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.pipeline_runs(run_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_unreliable_acknowledged_by_fkey FOREIGN KEY (unreliable_acknowledged_by) REFERENCES public.users(user_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.organisations
    ADD CONSTRAINT organisations_owner_user_id_fkey FOREIGN KEY (owner_user_id) REFERENCES public.users(user_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.organisations
    ADD CONSTRAINT organisations_subvertical_pair_fkey FOREIGN KEY (vertical_id, subvertical_id) REFERENCES public.subverticals(vertical_id, subvertical_id) ON DELETE RESTRICT;


ALTER TABLE ONLY public.organisations
    ADD CONSTRAINT organisations_vertical_id_fkey FOREIGN KEY (vertical_id) REFERENCES public.verticals(vertical_id) ON DELETE RESTRICT;


ALTER TABLE ONLY public.pipeline_runs
    ADD CONSTRAINT pipeline_runs_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.pipeline_runs
    ADD CONSTRAINT pipeline_runs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.project_steps
    ADD CONSTRAINT project_steps_dataset_id_fkey FOREIGN KEY (dataset_id) REFERENCES public.datasets(dataset_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.model_config_confirmations
    ADD CONSTRAINT model_config_confirmations_confirmed_by_fkey FOREIGN KEY (confirmed_by) REFERENCES public.users(user_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.model_config_confirmations
    ADD CONSTRAINT model_config_confirmations_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.project_steps
    ADD CONSTRAINT project_steps_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.project_steps
    ADD CONSTRAINT project_steps_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.pipeline_runs(run_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_dataset_id_fkey FOREIGN KEY (dataset_id) REFERENCES public.datasets(dataset_id) ON DELETE RESTRICT;


ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(organisation_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.revenue_anomalies
    ADD CONSTRAINT revenue_anomalies_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;

ALTER TABLE ONLY public.revenue_anomalies
    ADD CONSTRAINT revenue_anomalies_dataset_id_fkey FOREIGN KEY (dataset_id) REFERENCES public.datasets(dataset_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.revenue_anomalies
    ADD CONSTRAINT revenue_anomalies_decided_by_fkey FOREIGN KEY (decided_by) REFERENCES public.users(user_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.scenarios
    ADD CONSTRAINT scenarios_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.models(model_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.scenarios
    ADD CONSTRAINT scenarios_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id) ON DELETE CASCADE;


ALTER TABLE ONLY public.subverticals
    ADD CONSTRAINT subverticals_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(user_id) ON DELETE SET NULL;


ALTER TABLE ONLY public.subverticals
    ADD CONSTRAINT subverticals_vertical_id_fkey FOREIGN KEY (vertical_id) REFERENCES public.verticals(vertical_id) ON DELETE RESTRICT;


ALTER TABLE ONLY public.verticals
    ADD CONSTRAINT verticals_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(user_id) ON DELETE SET NULL;


INSERT INTO public.app_settings (key, value) VALUES
    ('max_parallel_fits', '1'),
    ('browser_notifications', 'false'),
    ('number_format', '"vi-VN"')
    ON CONFLICT (key) DO NOTHING;


ALTER TABLE ONLY public.future_events ADD CONSTRAINT future_events_pkey PRIMARY KEY (event_id);
ALTER TABLE ONLY public.budget_scenarios ADD CONSTRAINT budget_scenarios_pkey PRIMARY KEY (scenario_id);
CREATE INDEX future_events_project_idx ON public.future_events USING btree (project_id, date_from);
CREATE INDEX budget_scenarios_project_idx ON public.budget_scenarios USING btree (project_id, scenario_id DESC);
ALTER TABLE ONLY public.future_events ADD CONSTRAINT future_events_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;
ALTER TABLE ONLY public.future_events ADD CONSTRAINT future_events_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(user_id) ON DELETE SET NULL;
ALTER TABLE ONLY public.budget_scenarios ADD CONSTRAINT budget_scenarios_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(project_id) ON DELETE CASCADE;
ALTER TABLE ONLY public.budget_scenarios ADD CONSTRAINT budget_scenarios_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(user_id) ON DELETE SET NULL;

INSERT INTO public.verticals (name)
SELECT v.name FROM (VALUES ('Apparel'), ('Beauty & Fitness'), ('Home & Garden')) AS v(name)
WHERE NOT EXISTS (SELECT 1 FROM public.verticals x WHERE lower(btrim(x.name)) = lower(v.name));

INSERT INTO public.subverticals (vertical_id, name)
SELECT x.vertical_id, s.sub
FROM (VALUES
    ('Apparel', 'Athletic Apparel'), ('Apparel', 'Children''s Clothing'), ('Apparel', 'Clothing Accessories'),
    ('Apparel', 'Footwear'), ('Apparel', 'Undergarments'), ('Apparel', 'Women''s Clothing'), ('Apparel', 'Other'),
    ('Beauty & Fitness', 'Face & Body Care'), ('Beauty & Fitness', 'Spas & Beauty Services'),
    ('Home & Garden', 'Bed & Bath'), ('Home & Garden', 'Home & Interior Decor'), ('Home & Garden', 'Home Appliances'),
    ('Home & Garden', 'Home Furnishings'), ('Home & Garden', 'Home Improvement'), ('Home & Garden', 'Kitchen & Dining')
) AS s(vertical, sub)
JOIN public.verticals x ON lower(btrim(x.name)) = lower(s.vertical)
WHERE NOT EXISTS (
    SELECT 1 FROM public.subverticals y WHERE y.vertical_id = x.vertical_id AND lower(btrim(y.name)) = lower(s.sub)
);


CREATE TABLE public.prior_categories (
    category_id serial PRIMARY KEY,
    code character varying(50) NOT NULL UNIQUE CHECK (btrim(code) <> ''),
    name character varying(120) NOT NULL CHECK (btrim(name) <> ''),
    description text,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE public.priors (
    prior_id serial PRIMARY KEY,
    code character varying(150) NOT NULL UNIQUE CHECK (btrim(code) <> ''),
    name character varying(200) NOT NULL CHECK (btrim(name) <> ''),
    category_id integer NOT NULL REFERENCES public.prior_categories(category_id) ON DELETE RESTRICT,
    target character varying(100) NOT NULL CHECK (btrim(target) <> ''),
    distribution character varying(30) NOT NULL,
    params jsonb NOT NULL CHECK (jsonb_typeof(params) = 'object'),
    scope character varying(20) NOT NULL DEFAULT 'global'
        CHECK (scope IN ('global', 'industry', 'channel', 'industry_channel')),
    industry character varying(120),
    channel character varying(120),
    source character varying(20) NOT NULL DEFAULT 'manual' CHECK (source IN ('default', 'learned', 'manual')),
    status character varying(20) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'archived')),
    description text,
    meta jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(meta) = 'object'),
    created_by integer,
    updated_by integer,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT priors_scope_fields CHECK (
        (scope IN ('industry', 'industry_channel')) = (industry IS NOT NULL)
        AND (scope IN ('channel', 'industry_channel')) = (channel IS NOT NULL)
    )
);
CREATE INDEX idx_priors_target_status ON public.priors (target, status);
CREATE INDEX idx_priors_category ON public.priors (category_id);

CREATE TABLE public.transform_functions (
    transform_id serial PRIMARY KEY,
    kind character varying(20) NOT NULL CHECK (kind IN ('adstock', 'saturation')),
    code character varying(50) NOT NULL CHECK (btrim(code) <> ''),
    name character varying(120) NOT NULL CHECK (btrim(name) <> ''),
    formula text,
    description text,
    params jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(params) = 'array'),
    is_enabled boolean NOT NULL DEFAULT false,
    is_default boolean NOT NULL DEFAULT false,
    sort_order integer NOT NULL DEFAULT 0,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT transform_functions_kind_code UNIQUE (kind, code),
    CONSTRAINT transform_functions_default_enabled CHECK (NOT is_default OR is_enabled)
);
CREATE UNIQUE INDEX uq_transform_functions_default ON public.transform_functions (kind) WHERE is_default;

CREATE TABLE public.sampler_profiles (
    sampler_profile_id serial PRIMARY KEY,
    code character varying(50) NOT NULL UNIQUE CHECK (btrim(code) <> ''),
    name character varying(120) NOT NULL CHECK (btrim(name) <> ''),
    chains smallint NOT NULL CHECK (chains BETWEEN 1 AND 8),
    warmup integer NOT NULL CHECK (warmup BETWEEN 50 AND 10000),
    draws integer NOT NULL CHECK (draws BETWEEN 50 AND 10000),
    target_accept numeric(4,3) NOT NULL CHECK (target_accept BETWEEN 0.5 AND 0.999),
    cores character varying(10) NOT NULL DEFAULT 'auto' CHECK (cores = 'auto' OR cores ~ '^[0-9]{1,2}$'),
    compile_mode character varying(20) CHECK (compile_mode IS NULL OR compile_mode = 'NUMBA'),
    is_default boolean NOT NULL DEFAULT false,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX uq_sampler_profiles_default ON public.sampler_profiles ((true)) WHERE is_default;

CREATE TABLE public.admin_audit_log (
    audit_id bigserial PRIMARY KEY,
    user_id integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    action character varying(30) NOT NULL
        CHECK (action IN ('create', 'update', 'delete', 'import', 'grant_admin', 'revoke_admin', 'lock', 'unlock')),
    entity character varying(50) NOT NULL,
    entity_id integer,
    before jsonb,
    after jsonb,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_admin_audit_log_created ON public.admin_audit_log (created_at DESC);
CREATE INDEX idx_admin_audit_log_entity ON public.admin_audit_log (entity, created_at DESC);


INSERT INTO public.prior_categories (code, name, description) VALUES
    ('roi', 'ROI', 'Prior của ROI từng kênh.'),
    ('adstock', 'Adstock', 'Tham số tác động trễ.'),
    ('saturation', 'Bão hòa', 'Tham số đường cong bão hòa.'),
    ('baseline', 'Nền', 'Hệ số chặn và xu hướng.'),
    ('noise', 'Nhiễu', 'Độ lệch chuẩn của sai số quan sát.');

INSERT INTO public.priors (code, name, category_id, target, distribution, params, scope, source, status, description)
SELECT s.code, s.name, c.category_id, s.target, s.distribution, s.params, 'global', 'default', 'active', s.description
FROM (VALUES
    ('roi.default', 'ROI mặc định', 'roi', 'roi', 'LogNormal',
     jsonb_build_object('mu', ln(2.0::double precision), 'sigma', (ln(3.1::double precision) - ln(1.2::double precision)) / (2 * 1.881)),
     'Dùng khi không có prior học được cho kênh (trung vị 2,0; HDI 94% 1,2 – 3,1).'),
    ('adstock.geometric.alpha', 'Tốc độ giữ tác động (geometric)', 'adstock', 'adstock.geometric.alpha', 'Beta', '{"alpha": 2.0, "beta": 2.0}'::jsonb, NULL),
    ('adstock.weibull.shape', 'Hình dạng Weibull', 'adstock', 'adstock.weibull.shape', 'Gamma', '{"alpha": 2.0, "beta": 1.0}'::jsonb, NULL),
    ('adstock.weibull.scale', 'Thang Weibull', 'adstock', 'adstock.weibull.scale', 'Gamma', '{"alpha": 2.0, "beta": 0.5}'::jsonb, NULL),
    ('saturation.hill.ec', 'Điểm nửa bão hòa (Hill)', 'saturation', 'saturation.hill.ec', 'Beta', '{"alpha": 2.0, "beta": 2.0}'::jsonb, NULL),
    ('saturation.hill.slope', 'Độ dốc (Hill)', 'saturation', 'saturation.hill.slope', 'Gamma', '{"alpha": 3.0, "beta": 2.0}'::jsonb, NULL),
    ('saturation.logistic.lam', 'Tham số lambda (Logistic)', 'saturation', 'saturation.logistic.lam', 'Gamma', '{"alpha": 3.0, "beta": 1.0}'::jsonb, NULL)
) AS s(code, name, category, target, distribution, params, description)
JOIN public.prior_categories c ON c.code = s.category;

UPDATE public.priors SET meta = '{"median": 2.0, "hdi_low": 1.2, "hdi_high": 3.1}'::jsonb WHERE code = 'roi.default';

INSERT INTO public.transform_functions (kind, code, name, formula, description, params, is_enabled, is_default, sort_order)
SELECT s.kind, s.code, s.name, s.formula, s.description,
       (SELECT jsonb_agg(jsonb_build_object('name', p.name, 'label', p.label, 'prior_id', pr.prior_id) ORDER BY p.ord)
        FROM jsonb_to_recordset(s.params) AS p(ord int, name text, label text, prior text)
        JOIN public.priors pr ON pr.code = p.prior),
       true, s.is_default, s.sort_order
FROM (VALUES
    ('adstock', 'geometric', 'Geometric', 'w(l) = alpha^l / Σ alpha^l', 'Tác động giảm dần ngay từ kỳ chi.',
     '[{"ord": 1, "name": "alpha", "label": "Tốc độ giữ", "prior": "adstock.geometric.alpha"}]'::jsonb, true, 1),
    ('adstock', 'weibull', 'Weibull', 'w(l) = exp(-(l / scale)^shape) / Σ', 'Có thể giữ tác động lâu hơn rồi giảm nhanh.',
     '[{"ord": 1, "name": "shape", "label": "Hình dạng", "prior": "adstock.weibull.shape"},
       {"ord": 2, "name": "scale", "label": "Thang", "prior": "adstock.weibull.scale"}]'::jsonb, false, 2),
    ('saturation', 'hill', 'Hill', 'f(x) = x^slope / (x^slope + ec^slope)', 'Đường cong chữ S.',
     '[{"ord": 1, "name": "ec", "label": "Điểm nửa bão hòa", "prior": "saturation.hill.ec"},
       {"ord": 2, "name": "slope", "label": "Độ dốc", "prior": "saturation.hill.slope"}]'::jsonb, true, 1),
    ('saturation', 'logistic', 'Logistic', 'f(x) = (1 - e^(-lam·x)) / (1 + e^(-lam·x))', 'Tăng nhanh rồi phẳng dần.',
     '[{"ord": 1, "name": "lam", "label": "Lambda", "prior": "saturation.logistic.lam"}]'::jsonb, false, 2)
) AS s(kind, code, name, formula, description, params, is_default, sort_order);

INSERT INTO public.sampler_profiles (code, name, chains, warmup, draws, target_accept, cores, compile_mode, is_default) VALUES
    ('standard', 'Chuẩn', 4, 1000, 1000, 0.99, 'auto', 'NUMBA', true),
    ('fast', 'Nhanh (chạy thử)', 2, 200, 200, 0.9, 'auto', 'NUMBA', false);

INSERT INTO public._meta (key, value) VALUES ('schema_version', '12')
    ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = CURRENT_TIMESTAMP;


\unrestrict LjAdy7BkbbRtT7STZSwZMBcdOjfwDM93SwzbPerwVUH2YwBvtLHWXe8GLlCKyBC

