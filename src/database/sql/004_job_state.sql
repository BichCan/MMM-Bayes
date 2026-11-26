UPDATE public.pipeline_runs
SET status = CASE
        WHEN lower(status) IN ('completed', 'complete', 'success', 'succeeded', 'done', 'ready') THEN 'succeeded'
        WHEN lower(status) IN ('error', 'failed', 'failure') THEN 'failed'
        WHEN lower(status) IN ('canceled', 'cancelled') THEN 'cancelled'
        WHEN lower(status) IN ('pending', 'queued') THEN 'queued'
        WHEN lower(status) IN ('running', 'training') THEN 'running'
        ELSE 'failed'
    END,
    error_message = CASE
        WHEN status IS NULL OR lower(status) NOT IN (
            'completed', 'complete', 'success', 'succeeded', 'done', 'ready',
            'error', 'failed', 'failure', 'canceled', 'cancelled',
            'pending', 'queued', 'running', 'training')
        THEN concat_ws(' | ', error_message, 'legacy status: ' || coalesce(status, 'NULL'))
        ELSE error_message
    END;

ALTER TABLE public.pipeline_runs
    ADD COLUMN project_id integer REFERENCES public.projects(project_id) ON DELETE CASCADE,
    ADD COLUMN queued_at timestamp with time zone,
    ADD COLUMN worker_id character varying(100),
    ADD COLUMN heartbeat_at timestamp with time zone,
    ADD COLUMN cancel_requested boolean NOT NULL DEFAULT false,
    ADD COLUMN stage character varying(50),
    ADD COLUMN progress jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN attempt smallint NOT NULL DEFAULT 1,
    ADD COLUMN random_seed integer,
    ADD COLUMN library_versions jsonb;

UPDATE public.pipeline_runs SET queued_at = coalesce(started_at, CURRENT_TIMESTAMP);

ALTER TABLE public.pipeline_runs
    ALTER COLUMN queued_at SET NOT NULL,
    ALTER COLUMN queued_at SET DEFAULT CURRENT_TIMESTAMP,
    ALTER COLUMN status SET NOT NULL,
    ALTER COLUMN status SET DEFAULT 'queued',
    ALTER COLUMN started_at DROP DEFAULT;

ALTER TABLE public.pipeline_runs
    ADD CONSTRAINT pipeline_runs_status_check CHECK (status IN (
        'queued', 'running', 'cancelling', 'cancelled', 'failed', 'succeeded')),
    ADD CONSTRAINT pipeline_runs_attempt_check CHECK (attempt >= 1),
    ADD CONSTRAINT pipeline_runs_progress_object CHECK (jsonb_typeof(progress) = 'object');

CREATE INDEX idx_pipeline_runs_status_queued ON public.pipeline_runs (status, queued_at);
CREATE INDEX idx_pipeline_runs_project ON public.pipeline_runs (project_id, started_at DESC);


CREATE TABLE public.project_steps (
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    step character varying(30) NOT NULL CHECK (step IN (
        'upload_mapping', 'data_quality', 'feature_engineering',
        'modeling', 'reporting', 'optimization')),
    status character varying(20) NOT NULL DEFAULT 'not_started' CHECK (status IN (
        'not_started', 'in_progress', 'done', 'stale', 'error')),
    dataset_id integer REFERENCES public.datasets(dataset_id) ON DELETE SET NULL,
    run_id integer REFERENCES public.pipeline_runs(run_id) ON DELETE SET NULL,
    message text,
    updated_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (project_id, step)
);

CREATE FUNCTION public.create_project_steps() RETURNS trigger
    LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO public.project_steps (project_id, step)
    SELECT NEW.project_id, s.step
    FROM unnest(ARRAY['upload_mapping', 'data_quality', 'feature_engineering',
                      'modeling', 'reporting', 'optimization']) AS s(step)
    ON CONFLICT DO NOTHING;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_projects_create_steps
    AFTER INSERT ON public.projects
    FOR EACH ROW EXECUTE FUNCTION public.create_project_steps();

INSERT INTO public.project_steps (project_id, step)
SELECT p.project_id, s.step
FROM public.projects p
CROSS JOIN unnest(ARRAY['upload_mapping', 'data_quality', 'feature_engineering',
                        'modeling', 'reporting', 'optimization']) AS s(step)
ON CONFLICT DO NOTHING;


UPDATE public.models
SET status = CASE
        WHEN lower(status) IN ('pending', 'queued') THEN 'pending'
        WHEN lower(status) IN ('training', 'running') THEN 'training'
        WHEN lower(status) IN ('ready', 'completed', 'succeeded', 'success') THEN 'ready'
        WHEN lower(status) IN ('canceled', 'cancelled') THEN 'cancelled'
        WHEN lower(status) = 'not_converged' THEN 'not_converged'
        ELSE 'failed'
    END,
    error_message = CASE
        WHEN status IS NULL OR lower(status) NOT IN (
            'pending', 'queued', 'training', 'running', 'ready', 'completed',
            'succeeded', 'success', 'canceled', 'cancelled', 'not_converged', 'failed')
        THEN concat_ws(' | ', error_message, 'legacy status: ' || coalesce(status, 'NULL'))
        ELSE error_message
    END;

ALTER TABLE public.models
    ALTER COLUMN status SET NOT NULL,
    ADD CONSTRAINT models_status_check CHECK (status IN (
        'pending', 'training', 'ready', 'not_converged', 'cancelled', 'failed')),
    ADD COLUMN run_id integer REFERENCES public.pipeline_runs(run_id) ON DELETE SET NULL,
    ADD COLUMN convergence_ok boolean;

CREATE INDEX idx_models_run ON public.models (run_id);
