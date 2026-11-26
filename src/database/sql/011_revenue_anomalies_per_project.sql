ALTER TABLE public.revenue_anomalies
    ADD COLUMN project_id integer REFERENCES public.projects(project_id) ON DELETE CASCADE;

UPDATE public.revenue_anomalies ra
SET project_id = (SELECT min(p.project_id) FROM public.projects p WHERE p.dataset_id = ra.dataset_id);

INSERT INTO public.revenue_anomalies (project_id, dataset_id, kind, day, ratio, robust_z, spend_ratio, yoy_pct, decision,
                                      event_type, event_name, start_date, reason, note, decided_by, decided_at)
SELECT p.project_id, ra.dataset_id, ra.kind, ra.day, ra.ratio, ra.robust_z, ra.spend_ratio, ra.yoy_pct, ra.decision,
       ra.event_type, ra.event_name, ra.start_date, ra.reason, ra.note, ra.decided_by, ra.decided_at
FROM public.revenue_anomalies ra
JOIN public.projects p ON p.dataset_id = ra.dataset_id AND p.project_id <> ra.project_id;

DELETE FROM public.revenue_anomalies WHERE project_id IS NULL;

ALTER TABLE public.revenue_anomalies ALTER COLUMN project_id SET NOT NULL;
ALTER TABLE public.revenue_anomalies DROP CONSTRAINT uq_revenue_anomalies_day;
ALTER TABLE public.revenue_anomalies ADD CONSTRAINT uq_revenue_anomalies_day UNIQUE (project_id, kind, day);
