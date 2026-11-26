CREATE TABLE public.model_config_confirmations (
    project_id integer PRIMARY KEY REFERENCES public.projects(project_id) ON DELETE CASCADE,
    config_hash character varying(64) NOT NULL,
    confirmed_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    confirmed_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);
