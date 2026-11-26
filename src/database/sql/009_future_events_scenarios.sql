CREATE TABLE public.future_events (
    event_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    name character varying(255) NOT NULL CHECK (btrim(name) <> ''),
    event_type character varying(50),
    date_from date NOT NULL,
    date_to date NOT NULL,
    created_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT future_events_range_check CHECK (date_to >= date_from)
);
CREATE INDEX future_events_project_idx ON public.future_events (project_id, date_from);

CREATE TABLE public.budget_scenarios (
    scenario_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    name character varying(255) NOT NULL CHECK (btrim(name) <> ''),
    payload jsonb NOT NULL,
    created_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX budget_scenarios_project_idx ON public.budget_scenarios (project_id, scenario_id DESC);
