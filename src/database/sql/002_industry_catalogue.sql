CREATE TABLE public.verticals (
    vertical_id serial PRIMARY KEY,
    name character varying(100) NOT NULL CHECK (btrim(name) <> ''),
    created_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX uq_verticals_name ON public.verticals (lower(btrim(name)));

CREATE TABLE public.subverticals (
    subvertical_id serial PRIMARY KEY,
    vertical_id integer NOT NULL REFERENCES public.verticals(vertical_id) ON DELETE RESTRICT,
    name character varying(100) NOT NULL CHECK (btrim(name) <> ''),
    created_by integer REFERENCES public.users(user_id) ON DELETE SET NULL,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_subverticals_vertical_pair UNIQUE (vertical_id, subvertical_id)
);

CREATE UNIQUE INDEX uq_subverticals_name ON public.subverticals (vertical_id, lower(btrim(name)));

ALTER TABLE public.organisations
    ADD COLUMN vertical_id integer REFERENCES public.verticals(vertical_id) ON DELETE RESTRICT,
    ADD COLUMN subvertical_id integer;

ALTER TABLE public.organisations
    ADD CONSTRAINT organisations_subvertical_pair_fkey
        FOREIGN KEY (vertical_id, subvertical_id)
        REFERENCES public.subverticals(vertical_id, subvertical_id) ON DELETE RESTRICT;

CREATE INDEX idx_orgs_vertical ON public.organisations (vertical_id);
CREATE INDEX idx_orgs_subvertical ON public.organisations (subvertical_id);

INSERT INTO public.verticals (name)
SELECT DISTINCT ON (lower(btrim(vertical))) btrim(vertical)
FROM public.organisations
WHERE btrim(coalesce(vertical, '')) <> ''
ORDER BY lower(btrim(vertical)), btrim(vertical);

UPDATE public.organisations o
SET vertical_id = v.vertical_id
FROM public.verticals v
WHERE lower(btrim(o.vertical)) = lower(btrim(v.name));

INSERT INTO public.subverticals (vertical_id, name)
SELECT DISTINCT ON (o.vertical_id, lower(btrim(o.subvertical))) o.vertical_id, btrim(o.subvertical)
FROM public.organisations o
WHERE o.vertical_id IS NOT NULL AND btrim(coalesce(o.subvertical, '')) <> ''
ORDER BY o.vertical_id, lower(btrim(o.subvertical)), btrim(o.subvertical);

UPDATE public.organisations o
SET subvertical_id = s.subvertical_id
FROM public.subverticals s
WHERE s.vertical_id = o.vertical_id
  AND lower(btrim(o.subvertical)) = lower(btrim(s.name));
