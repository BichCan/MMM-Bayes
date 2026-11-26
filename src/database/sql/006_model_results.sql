ALTER TABLE public.model_metrics
    ADD COLUMN fold smallint NOT NULL DEFAULT 0;

ALTER TABLE public.model_metrics
    ADD CONSTRAINT model_metrics_fold_check CHECK (fold >= 0),
    DROP CONSTRAINT model_metrics_model_id_metric_name_key,
    ADD CONSTRAINT model_metrics_model_metric_fold_key UNIQUE (model_id, metric_name, fold);

ALTER TABLE public.model_roi
    ADD COLUMN hdi_prob numeric(4,3),
    ADD COLUMN mroi_mean numeric(15,6),
    ADD COLUMN mroi_ci_lower numeric(15,6),
    ADD COLUMN mroi_ci_upper numeric(15,6),
    ADD COLUMN prob_roi_gt_1 numeric(5,4),
    ADD COLUMN evidence_status character varying(20);

ALTER TABLE public.model_roi
    ADD CONSTRAINT model_roi_hdi_prob_check CHECK (hdi_prob IS NULL OR (hdi_prob > 0 AND hdi_prob < 1)),
    ADD CONSTRAINT model_roi_prob_gt_1_check CHECK (prob_roi_gt_1 IS NULL OR prob_roi_gt_1 BETWEEN 0 AND 1),
    ADD CONSTRAINT model_roi_evidence_check CHECK (
        evidence_status IS NULL OR evidence_status IN ('supported', 'weak', 'placebo_fail'));

CREATE TABLE public.model_artifacts (
    artifact_id serial PRIMARY KEY,
    model_id integer NOT NULL REFERENCES public.models(model_id) ON DELETE CASCADE,
    kind character varying(30) NOT NULL CHECK (kind IN (
        'trace', 'decomposition', 'response_curve', 'diagnostics', 'report')),
    path text NOT NULL CHECK (btrim(path) <> ''),
    sha256 character varying(64),
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_model_artifacts_kind UNIQUE (model_id, kind)
);
