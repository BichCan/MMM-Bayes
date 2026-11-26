from __future__ import annotations

import math

import pytest

from src.api.admin.uploads import file_field
from src.api.errors import ApiError
from src.services import catalogue, priors
from src.services import features_frame as ff
from src.services.admin import common, prior_import, samplers, transforms, users
from src.services.admin import priors as admin_priors


def _user(**kw) -> dict:
    return {"id": 2, "role": "admin", "is_active": True, **kw}


@pytest.mark.parametrize(
    "actor, target, role, active, admins",
    [
        (2, _user(), "user", True, 3),
        (2, _user(), "admin", False, 3),
        (1, _user(), "user", True, 1),
        (1, _user(), "admin", False, 1),
    ],
)
def test_change_that_would_lock_out_the_admin_area_is_409(actor, target, role, active, admins):
    with pytest.raises(ApiError) as e:
        users.check_change(actor, target, role, active, admins)
    assert e.value.status_code == 409


@pytest.mark.parametrize(
    "target, role, active, admins",
    [
        (_user(), "user", True, 2),
        (_user(role="user"), "admin", True, 1),
        (_user(role="user"), "user", False, 1),
        (_user(is_active=False), "user", False, 1),
    ],
)
def test_allowed_changes_pass(target, role, active, admins):
    users.check_change(1, target, role, active, admins)


def test_check_admin_reads_role_and_lock_state(monkeypatch):
    rows = {1: {"role": "admin", "is_active": True}, 2: {"role": "user", "is_active": True}, 3: {"role": "admin", "is_active": False}}

    class Repo:
        def access(self, user_id):
            return rows.get(user_id)

    monkeypatch.setattr(users, "_repo", lambda: Repo())
    users.check_admin(1)
    for user_id, status in ((2, 403), (3, 401), (9, 401)):
        with pytest.raises(ApiError) as e:
            users.check_admin(user_id)
        assert e.value.status_code == status


@pytest.mark.parametrize("query", [{"role": "boss"}, {"status": "gone"}, {"page": "0"}, {"page_size": "201"}, {"page": "x"}])
def test_user_list_rejects_bad_filters(query):
    args = {"q": None, "role": None, "status": None, "page": None, "page_size": None, **query}
    with pytest.raises(ApiError) as e:
        users.list_users(**args)
    assert e.value.status_code == 422


def test_paging_defaults_and_limit():
    assert common.paging(None, None, 20) == (1, 20)
    assert common.paging("3", "200", 20) == (3, 200)


@pytest.mark.parametrize(
    "body",
    [
        {"distribution": "Gamma", "params": {"alpha": -1, "beta": 1}},
        {"distribution": "Cauchy", "params": {}},
        {"distribution": "Beta", "params": {"alpha": 2}},
    ],
)
def test_prior_with_invalid_parameters_is_422_before_touching_the_database(body):
    with pytest.raises(ApiError) as e:
        admin_priors.validate_fields(body)
    assert e.value.status_code == 422


def test_preview_maps_registry_errors_to_422():
    assert set(admin_priors.preview({"distribution": "Beta", "params": {"alpha": 2, "beta": 2}})) == {"x", "density", "summary"}
    with pytest.raises(ApiError) as e:
        admin_priors.preview({"distribution": "Beta", "params": {"alpha": 2, "beta": 0}})
    assert e.value.status_code == 422


def test_prior_summary_is_none_for_a_stored_prior_that_no_longer_validates():
    assert admin_priors.prior_summary("Beta", {"alpha": 2, "beta": 2})["median"] == pytest.approx(0.5)
    assert admin_priors.prior_summary("Beta", {"alpha": -2, "beta": 2}) is None


def test_learned_prior_codes_are_stable_slugs():
    assert prior_import.learned_code("Beauty & Fitness", "google_search") == "learned.roi.beauty_fitness.google_search"
    assert prior_import.learned_code("(khác)", "tiktok") == "learned.roi.khac.tiktok"


@pytest.mark.parametrize("content", [b"", b"industry,channel\nA,b\n", b"\xff\xfe\x00bad"])
def test_import_rejects_unusable_files_with_422(content):
    with pytest.raises(ApiError) as e:
        prior_import.import_csv(1, content)
    assert e.value.status_code == 422


def test_multipart_file_field_is_read_without_python_multipart():
    body = (b"--XyZ\r\nContent-Disposition: form-data; name=\"note\"\r\n\r\nhi\r\n"
            b"--XyZ\r\nContent-Disposition: form-data; name=\"file\"; filename=\"p.csv\"\r\nContent-Type: text/csv\r\n\r\n"
            b"industry,channel\r\nA,b\r\n--XyZ--\r\n")
    assert file_field(body, "multipart/form-data; boundary=XyZ") == b"industry,channel\r\nA,b"
    assert file_field(b"raw,csv\n", "text/csv") == b"raw,csv\n"
    with pytest.raises(ApiError):
        file_field(body, "multipart/form-data; boundary=XyZ", field="other")


def _fn(**kw) -> dict:
    return {"kind": "adstock", "code": "geometric", "is_enabled": True, "is_default": False, **kw}


@pytest.mark.parametrize(
    "current, enabled, default, others",
    [
        (_fn(is_default=True), False, True, 1),
        (_fn(is_default=True), True, False, 1),
        (_fn(), False, False, 0),
        (_fn(is_enabled=False), False, True, 1),
        (_fn(code="delayed", is_enabled=False), True, False, 1),
    ],
)
def test_transform_switch_rules_are_409(current, enabled, default, others):
    with pytest.raises(ApiError) as e:
        transforms.check_switches(current, enabled, default, others)
    assert e.value.status_code == 409


def test_transform_switches_that_keep_a_default_pass():
    transforms.check_switches(_fn(), False, False, 1)
    transforms.check_switches(_fn(), True, True, 0)


def test_available_in_engine_lists_registered_functions_missing_from_the_catalogue():
    rows = [{"kind": "adstock", "code": "geometric"}, {"kind": "saturation", "code": "hill"}]
    assert transforms.available_in_engine(rows) == [
        {"kind": "adstock", "code": "weibull", "params": ["shape", "scale"]},
        {"kind": "saturation", "code": "logistic", "params": ["lam"]},
    ]


@pytest.mark.parametrize("items", ["x", [], [{"name": "alpha"}, {"name": "beta"}], [{"name": "theta", "prior_id": None}]])
def test_transform_parameters_must_be_exactly_the_engine_ones(items):
    with pytest.raises(ApiError) as e:
        transforms.validate_params("adstock", "geometric", items)
    assert e.value.status_code == 422


def test_create_transform_with_a_code_the_engine_lacks_is_400():
    with pytest.raises(ApiError) as e:
        transforms.create_transform(1, {"kind": "adstock", "code": "delayed", "name": "D", "params": []})
    assert e.value.status_code == 400


def _profile(**kw) -> dict:
    return {"name": "S", "chains": 4, "warmup": 1000, "draws": 1000, "target_accept": 0.99, "cores": "auto", "compile_mode": "NUMBA", **kw}


@pytest.mark.parametrize(
    "kw",
    [{"chains": 0}, {"chains": 9}, {"warmup": 49}, {"draws": 10001}, {"target_accept": 0.49}, {"target_accept": 1.0},
     {"cores": 0}, {"cores": 65}, {"cores": "4"}, {"compile_mode": "C"}, {"name": " "}, {"chains": 2.5}, {"is_default": "yes"}],
)
def test_sampler_limits(kw):
    with pytest.raises(ApiError) as e:
        samplers.validate_profile(_profile(**kw))
    assert e.value.status_code == 422


def test_valid_sampler_profile_is_normalised():
    out = samplers.validate_profile(_profile(cores=8, compile_mode=None, target_accept=0.5))
    assert out == {"name": "S", "chains": 4, "warmup": 1000, "draws": 1000, "target_accept": 0.5, "cores": "8",
                   "compile_mode": None, "is_default": False}
    assert samplers.profile_view({"id": 1, "code": "x", **out, "cores": "8"})["cores"] == 8


ROWS = [
    {"kind": "adstock", "code": "weibull", "name": "Weibull", "is_enabled": True, "is_default": True, "sort_order": 2,
     "params": [{"name": "shape", "prior_id": 11}, {"name": "scale", "prior_id": None}]},
    {"kind": "adstock", "code": "geometric", "name": "Geometric", "is_enabled": False, "is_default": False, "sort_order": 1, "params": []},
    {"kind": "saturation", "code": "logistic", "name": "Logistic", "is_enabled": True, "is_default": False, "sort_order": 1, "params": []},
    {"kind": "saturation", "code": "hill", "name": "Hill", "is_enabled": True, "is_default": False, "sort_order": 2, "params": []},
]


def test_transform_options_list_enabled_functions_in_order():
    assert catalogue.transform_options(ROWS) == {
        "adstock": [{"code": "weibull", "name": "Weibull"}],
        "saturation": [{"code": "logistic", "name": "Logistic"}, {"code": "hill", "name": "Hill"}],
    }
    assert catalogue.enabled_codes(ROWS) == {"adstock": {"weibull"}, "saturation": {"logistic", "hill"}}


def test_default_codes_fall_back_to_the_first_enabled_function():
    assert catalogue.default_codes(ROWS) == {"adstock": "weibull", "saturation": "logistic"}
    assert catalogue.default_codes([]) == {"adstock": "geometric", "saturation": "hill"}


def test_param_priors_use_the_assigned_prior_else_the_registry_default():
    assigned = {11: {"code": "adstock.weibull.shape", "distribution": "Gamma", "params": {"alpha": 4.0, "beta": 2.0}}}
    out = catalogue.param_priors(ROWS, "weibull", "hill", assigned)
    assert out["shape"] == {"distribution": "Gamma", "params": {"alpha": 4.0, "beta": 2.0}, "prior_code": "adstock.weibull.shape"}
    assert out["scale"] == {"distribution": "Gamma", "params": {"alpha": 2.0, "beta": 0.5}, "prior_code": None}
    assert set(out) == {"shape", "scale", "ec", "slope"}


def test_step3_choices_are_checked_against_the_enabled_functions():
    allowed = catalogue.enabled_codes(ROWS)
    with pytest.raises(ff.TransformError):
        ff.validate_transform({"adstock": "geometric", "max_lag": 5, "saturation": "hill"}, allowed)
    assert ff.validate_transform({"adstock": "weibull", "max_lag": 5, "saturation": "logistic"}, allowed)["adstock"] == "weibull"
    assert ff.default_transform("x", False, {"adstock": "weibull", "saturation": "logistic"})["adstock"] == "weibull"


def test_default_prior_from_the_catalogue_matches_the_constant():
    constant = priors.default_prior()
    params = {"mu": constant["mu"], "sigma": constant["sigma"]}
    stored = priors.default_prior(params, {"median": 2.0, "hdi_low": 1.2, "hdi_high": 3.1})
    for key in ("median", "hdi_low", "hdi_high", "mu", "sigma"):
        assert stored[key] == pytest.approx(constant[key])
    assert stored["source"] == "default"
    edited = priors.default_prior({"mu": math.log(2.0), "sigma": 0.3}, {"median": 2.0, "hdi_low": 1.2, "hdi_high": 3.1})
    assert edited["median"] == pytest.approx(2.0) and edited["hdi_high"] == pytest.approx(2.0 * math.exp(ff.HDI_Z * 0.3))


def test_resolve_uses_the_given_default():
    custom = priors.default_prior({"mu": math.log(3.0), "sigma": 0.3})
    channel = {"id": "ch1", "name": "Radio", "column": "radio", "group": False}
    out = priors.resolve_roi_prior(channel, None, {"source": "default"}, None, None, {}, default=custom)
    assert out["median"] == pytest.approx(3.0)
    fallback = priors.resolve_roi_prior(channel, None, {"source": "learned"}, None, None, {}, default=custom)
    assert fallback["median"] == pytest.approx(3.0) and fallback["fallback_reason"]


def test_learned_table_from_catalogue_rows():
    rows = [
        {"industry": "Apparel", "channel": "tiktok", "params": {"mu": 0.5, "sigma": 0.4},
         "meta": {"median": 1.65, "hdi_low": 0.8, "hdi_high": 3.4, "mu_log": 0.5, "sd_log": 0.4, "n_companies": 7}},
        {"industry": "Apparel", "channel": "tiktok", "params": {"mu": 9.0, "sigma": 0.4}, "meta": {}},
        {"industry": "Apparel", "channel": "google_search", "params": {"mu": 0.1, "sigma": 0.2}, "meta": {}},
    ]
    table = priors.learned_from_rows(rows)
    assert set(table.rows) == {("Apparel", "tiktok"), ("Apparel", "google_search")}
    assert table.rows[("Apparel", "tiktok")]["mu_log"] == 0.5 and table.rows[("Apparel", "tiktok")]["median"] == 1.65
    assert table.rows[("Apparel", "google_search")]["median"] == pytest.approx(math.exp(0.1))
    assert len(table.sha256) == 64 and table.sha256 != priors.learned_from_rows(rows[2:]).sha256
    assert priors.learned_from_rows([]) is None


def test_imported_learned_priors_give_the_same_table_as_the_csv_file():
    from src.pipeline.modeling import distributions

    csv_table = priors.load_learned()
    assert csv_table is not None
    rows = []
    for row in csv_table.rows.values():
        params = distributions.validate("LogNormal", {"mu": row["mu_log"], "sigma": row["sd_log"]})
        rows.append({"industry": row["industry"], "channel": row["channel"], "params": params, "meta": prior_import._meta(row, csv_table.sha256)})
    assert priors.learned_from_rows(rows).rows == csv_table.rows


def _stub_channel_specs(monkeypatch, saved: list[dict]) -> None:
    from src.services import features_service as fs
    from src.services import model_config

    class Db:
        def execute(self, sql, params=()):
            return saved

    channel = {"id": "ch1", "name": "TikTok", "column": "tiktok_spend", "columns": ["tiktok_spend"], "group": False}
    monkeypatch.setattr(model_config, "get_db", lambda: Db())
    monkeypatch.setattr(fs, "effective_channels", lambda project_id: [channel])
    monkeypatch.setattr(fs, "spend_shares", lambda df, channels: {"ch1": 1.0})
    monkeypatch.setattr(priors, "current_default", lambda: priors.default_prior())
    monkeypatch.setattr(catalogue, "transform_rows", lambda: ROWS)
    monkeypatch.setattr(catalogue, "assigned_priors", lambda rows: {
        11: {"code": "adstock.weibull.shape", "distribution": "Gamma", "params": {"alpha": 4.0, "beta": 2.0}}})


def test_configuration_captures_parameter_priors_of_the_catalogue_defaults(monkeypatch):
    from src.services import model_config

    _stub_channel_specs(monkeypatch, [])
    [spec] = model_config._channel_specs(1, None, None, None)
    assert (spec["adstock"], spec["saturation"]) == ("weibull", "logistic")
    assert spec["param_priors"]["shape"]["prior_code"] == "adstock.weibull.shape"
    assert set(spec["param_priors"]) == {"shape", "scale", "lam"}


def test_configuration_with_a_disabled_function_is_409(monkeypatch):
    from src.services import model_config

    saved = [{"channel_name": "TikTok", "adstock": "geometric", "max_lag": 7, "saturation": "hill", "roi_prior": {"source": "default"}}]
    _stub_channel_specs(monkeypatch, saved)
    with pytest.raises(ApiError) as e:
        model_config._channel_specs(1, None, None, None)
    assert e.value.status_code == 409
