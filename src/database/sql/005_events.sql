CREATE TABLE public.events (
    event_id serial PRIMARY KEY,
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    day date NOT NULL,
    event_type character varying(30) NOT NULL DEFAULT 'other'
        CHECK (event_type IN ('promotion', 'holiday', 'other')),
    name character varying(255) NOT NULL CHECK (btrim(name) <> ''),
    source character varying(20) NOT NULL
        CHECK (source IN ('system_calendar', 'user_label')),
    is_future boolean NOT NULL DEFAULT false,
    created_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_events_project_day_name UNIQUE (project_id, day, name)
);

CREATE INDEX idx_events_project_day ON public.events (project_id, day);

CREATE TABLE public.spike_days (
    spike_id serial PRIMARY KEY,
    dataset_id integer NOT NULL REFERENCES public.datasets(dataset_id) ON DELETE CASCADE,
    day date NOT NULL,
    ratio numeric(12,4),
    robust_z numeric(12,4),
    decision character varying(20) NOT NULL DEFAULT 'pending'
        CHECK (decision IN ('pending', 'labeled', 'ignored')),
    event_id integer REFERENCES public.events(event_id) ON DELETE RESTRICT,
    decided_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    decided_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_spike_days_dataset_day UNIQUE (dataset_id, day),
    CONSTRAINT spike_days_label_needs_event CHECK (decision <> 'labeled' OR event_id IS NOT NULL),
    CONSTRAINT spike_days_decided_fields CHECK ((decision = 'pending') = (decided_at IS NULL))
);

CREATE INDEX idx_spike_days_event ON public.spike_days (event_id);
