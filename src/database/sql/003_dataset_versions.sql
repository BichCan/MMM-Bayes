ALTER TABLE public.datasets
    ADD COLUMN parent_dataset_id integer
        REFERENCES public.datasets(dataset_id) ON DELETE CASCADE,
    ADD COLUMN version smallint NOT NULL DEFAULT 1;

ALTER TABLE public.datasets
    ADD CONSTRAINT datasets_version_check CHECK (version >= 1),
    ADD CONSTRAINT datasets_lineage_check CHECK ((parent_dataset_id IS NULL) = (version = 1)),
    ADD CONSTRAINT datasets_not_own_parent CHECK (parent_dataset_id IS DISTINCT FROM dataset_id);

ALTER TABLE public.datasets DROP CONSTRAINT datasets_file_hash_key;

CREATE UNIQUE INDEX uq_datasets_original_hash
    ON public.datasets (file_hash)
    WHERE parent_dataset_id IS NULL;

CREATE INDEX idx_datasets_file_hash ON public.datasets (file_hash);
CREATE INDEX idx_datasets_parent ON public.datasets (parent_dataset_id);

CREATE TABLE public.data_fixes (
    fix_id serial PRIMARY KEY,
    project_id integer NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    from_dataset_id integer NOT NULL REFERENCES public.datasets(dataset_id) ON DELETE CASCADE,
    to_dataset_id integer NOT NULL REFERENCES public.datasets(dataset_id) ON DELETE CASCADE,
    action character varying(30) NOT NULL
        CHECK (action IN ('fill_zero', 'fill_mean', 'delete_rows', 'map_column')),
    column_name character varying(255),
    row_selector jsonb,
    n_rows integer CHECK (n_rows IS NULL OR n_rows >= 0),
    user_id integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT data_fixes_distinct_versions CHECK (from_dataset_id <> to_dataset_id)
);

CREATE INDEX idx_data_fixes_project ON public.data_fixes (project_id, created_at);
CREATE INDEX idx_data_fixes_to_dataset ON public.data_fixes (to_dataset_id);
CREATE INDEX idx_data_fixes_from_dataset ON public.data_fixes (from_dataset_id);
