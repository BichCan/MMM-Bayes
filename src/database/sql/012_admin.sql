ALTER TABLE public.users
    ADD COLUMN role character varying(20) NOT NULL DEFAULT 'user'
        CONSTRAINT users_role_check CHECK (role IN ('user', 'admin'));

ALTER TABLE public.channel_transforms DROP CONSTRAINT IF EXISTS channel_transforms_adstock_check;
ALTER TABLE public.channel_transforms DROP CONSTRAINT IF EXISTS channel_transforms_saturation_check;
ALTER TABLE public.channel_transforms DROP CONSTRAINT IF EXISTS channel_transforms_roi_prior_check;
ALTER TABLE public.channel_transforms ADD CONSTRAINT channel_transforms_roi_prior_check
    CHECK ((roi_prior ->> 'source') IN ('hierarchical', 'learned', 'default', 'manual'));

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
