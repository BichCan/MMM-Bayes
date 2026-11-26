from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from src.pipeline.modeling import design as dz
from src.pipeline.modeling.engine import FitData, FitError
from src.services import features_frame as ff
from src.services import priors

INDUSTRIES = ("Apparel", "Beauty & Fitness", "Home & Garden", "(khác)")
CHANNELS = ("google_display", "google_pmax", "google_search", "google_shopping", "google_video",
            "meta_facebook", "meta_instagram", "meta_other", "tiktok")
CONFIG = priors.settings()
HEADER = "industry,channel,median,hdi_low,hdi_high,mu_log,sd_log,n_companies,n_companies_channel\n"


@pytest.fixture(scope="module")
def table() -> priors.LearnedPriors:
    loaded = priors.load_learned()
    assert loaded is not None, "configs/priors/learned_priors_export.csv phải có và hợp lệ"
    return loaded


def _channel(column: str, name: str | None = None, group: bool = False) -> dict:
    return {"id": "ch1", "name": name or column, "column": column, "columns": [column], "group": group}


def test_learned_file_has_all_36_cells(table):
    assert len(table.rows) == 36
    assert set(table.rows) == {(i, c) for i in INDUSTRIES for c in CHANNELS}
    assert len(table.sha256) == 64
    for row in table.rows.values():
        assert math.isfinite(row["mu_log"]) and row["sd_log"] > 0


def test_learned_prior_reproduces_the_file_median_and_hdi(table):
    for (industry, channel), row in table.rows.items():
        if industry == "(khác)":
            continue
        resolved = priors.resolve_roi_prior(_channel(f"{channel}_spend"), industry, {"source": "learned"}, 0.2, table, CONFIG)
        assert resolved["source"] == "learned" and resolved["learned_channel"] == channel and resolved["learned_industry"] == industry
        assert (resolved["mu"], resolved["sigma"]) == (row["mu_log"], row["sd_log"])
        assert math.exp(resolved["mu"]) == pytest.approx(row["median"], rel=0.01)
        z_low, z_high = ((math.log(row[k]) - resolved["mu"]) / resolved["sigma"] for k in ("hdi_low", "hdi_high"))
        mass = 0.5 * (math.erf(z_high / math.sqrt(2)) - math.erf(z_low / math.sqrt(2)))
        assert mass == pytest.approx(0.94, abs=0.05)


@pytest.mark.parametrize("name,expected", [
    ("google_search_spend", "google_search"), ("Google Shopping", "google_shopping"), ("spend_pmax", "google_pmax"),
    ("google_performance_max", "google_pmax"), ("google_display_cost", "google_display"), ("youtube_spend", "google_video"),
    ("facebook_ads", "meta_facebook"), ("fb_spend", "meta_facebook"), ("meta_instagram_spend", "meta_instagram"),
    ("ig_spend", "meta_instagram"), ("meta_other_spend", "meta_other"), ("TikTok Ads", "tiktok"),
    ("meta_spend", None), ("Meta", None), ("google_spend", None), ("tv_spend", None), ("big_spend", None),
    ("facebook_instagram_spend", None),
])
def test_channel_names_match_only_when_unambiguous(name, expected):
    assert priors.match_channel(name, CONFIG["channel_keywords"]) == expected


def test_industry_outside_the_table_uses_the_default_with_a_reason(table):
    for industry in ("Electronics", "(khác)", None, ""):
        resolved = priors.resolve_roi_prior(_channel("tiktok_spend"), industry, {"source": "learned"}, 0.3, table, CONFIG)
        assert resolved["source"] == "default" and resolved["mu"] == pytest.approx(math.log(2))
        assert resolved["fallback_reason"]
    resolved = priors.resolve_roi_prior(_channel("tiktok_spend"), "Electronics", {"source": "learned"}, 0.3, table, CONFIG)
    assert "Electronics" in resolved["fallback_reason"]
    label = priors.describe(resolved)
    assert label.startswith("Mặc định") and "Electronics" in label
    options = priors.prior_options(_channel("tiktok_spend"), "Electronics", 0.3, table, CONFIG)
    assert options["learned"] is None and "Electronics" in options["learned_unavailable_reason"]


def test_labels_name_the_source(table):
    learned = priors.resolve_roi_prior(_channel("tiktok_spend"), "Apparel", {"source": "learned"}, 0.3, table, CONFIG)
    assert priors.describe(learned).startswith("Học được từ ngành Apparel")
    assert priors.describe(priors.default_prior()).startswith("Mặc định")
    manual = priors.resolve_roi_prior(_channel("tiktok_spend"), "Apparel", {"source": "manual", "median": 3, "hdi_low": 1, "hdi_high": 6})
    assert priors.describe(manual).startswith("Tự nhập")
    same = priors.resolve_roi_prior(_channel("tiktok_spend"), "apparel", {"source": "hierarchical"}, 0.3, table, CONFIG)
    assert same["learned_industry"] == "Apparel"


def test_default_prior_is_used_when_no_learned_prior_applies(table):
    default = priors.default_prior()
    assert default["mu"] == pytest.approx(math.log(2)) and default["sigma"] == pytest.approx(0.252, abs=1e-3)
    cases = [
        (_channel("meta_spend"), 0.3, table),
        (_channel("google_search_spend"), 0.005, table),
        (_channel("google_search_spend", group=True), 0.3, table),
        (_channel("google_search_spend"), 0.3, None),
    ]
    for channel, share, tbl in cases:
        resolved = priors.resolve_roi_prior(channel, "Apparel", {"source": "learned"}, share, tbl, CONFIG)
        assert resolved["source"] == "default" and resolved["fallback_reason"]
        assert (resolved["mu"], resolved["sigma"]) == (default["mu"], default["sigma"])
    forced = priors.resolve_roi_prior(_channel("google_search_spend"), "Apparel", {"source": "default"}, 0.3, table, CONFIG)
    assert forced["source"] == "default" and "fallback_reason" not in forced


def test_manual_prior_always_wins(table):
    manual = {"source": "manual", "median": 1.5, "hdi_low": 0.8, "hdi_high": 2.6}
    resolved = priors.resolve_roi_prior(_channel("google_search_spend"), "Apparel", manual, 0.3, table, CONFIG)
    assert resolved["source"] == "manual" and resolved["mu"] == pytest.approx(math.log(1.5))


def test_labels_name_the_source_and_the_matched_channel(table):
    learned = priors.resolve_roi_prior(_channel("google_search_spend"), "Apparel", {"source": "learned"}, 0.3, table, CONFIG)
    assert priors.describe(learned).startswith("Học được từ ngành Apparel (google_search): 2,44 (")
    fallback = priors.resolve_roi_prior(_channel("meta_spend"), "Apparel", {"source": "learned"}, 0.3, table, CONFIG)
    assert priors.describe(fallback).startswith("Mặc định: 2 (1,2 – 3,1). ")
    manual = priors.resolve_roi_prior(_channel("x"), None, {"source": "manual", "median": 1.5, "hdi_low": 0.8, "hdi_high": 2.6})
    assert priors.describe(manual) == "Tự nhập: 1,5 (0,8 – 2,6)"
    options = priors.prior_options(_channel("meta_spend"), "Apparel", 0.3, table, CONFIG)
    assert options["learned"] is None and options["learned_unavailable_reason"] and options["default"]["source"] == "default"


@pytest.mark.parametrize("bad", [
    "Apparel,tiktok,2,1,3,0.7,0,1,1\n",
    "Apparel,tiktok,2,1,3,0.7,-0.1,1,1\n",
    "Apparel,tiktok,2,1,3,nan,0.5,1,1\n",
    "Apparel,tiktok,2,1,3,inf,0.5,1,1\n",
    "Apparel,tiktok,2,1,3,x,0.5,1,1\n",
    "Apparel,tiktok,2,1,3,0.7,0.5,1,1\nApparel,tiktok,2,1,3,0.7,0.5,1,1\n",
    "",
])
def test_invalid_learned_files_are_rejected(bad, tmp_path: Path):
    with pytest.raises(priors.PriorFileError):
        priors.parse_learned((HEADER + bad).encode("utf-8"))
    path = tmp_path / "bad.csv"
    path.write_bytes((HEADER + bad).encode("utf-8"))
    assert priors.load_learned(path) is None
    assert priors.load_learned(tmp_path / "missing.csv") is None
    with pytest.raises(priors.PriorFileError):
        priors.parse_learned(b"industry,channel\nApparel,tiktok\n")


def test_file_is_reparsed_only_when_its_content_changes(tmp_path: Path):
    path = tmp_path / "p.csv"
    path.write_bytes((HEADER + "Apparel,tiktok,2,1,3,0.7,0.5,1,1\n").encode("utf-8"))
    first = priors.load_learned(path)
    assert priors.load_learned(path) is first
    path.write_bytes((HEADER + "Apparel,tiktok,2,1,3,0.9,0.5,1,1\n").encode("utf-8"))
    second = priors.load_learned(path)
    assert second is not first and second.sha256 != first.sha256 and second.rows[("Apparel", "tiktok")]["mu_log"] == 0.9


def test_validate_prior_accepts_the_three_sources_and_only_stored_rows_keep_the_old_name():
    assert ff.stored_prior({"source": "hierarchical"}) == {"source": "learned"}
    assert ff.stored_prior({"source": "default"}) == {"source": "default"}
    with pytest.raises(ff.TransformError):
        ff.validate_prior({"source": "hierarchical"})
    assert ff.validate_prior({"source": "learned"}) == {"source": "learned"}
    assert ff.validate_prior({"source": "default"}) == {"source": "default"}
    assert ff.validate_prior({"source": "manual", "median": 2, "hdi_low": 1, "hdi_high": 3})["source"] == "manual"
    with pytest.raises(ff.TransformError):
        ff.validate_prior({"source": "other"})


def _data(n: int = 60) -> FitData:
    rng = np.random.default_rng(0)
    dates = [str(np.datetime64("2025-01-06") + np.timedelta64(7 * i, "D")) for i in range(n)]
    return FitData(dates=dates, revenue=1000 + 100 * rng.random(n), spend={"ch1": 10 + 5 * rng.random(n)}, step_days=7)


def test_design_uses_the_resolved_prior_of_the_snapshot(table):
    channel = {"id": "ch1", "name": "Google Search", "max_lag": 4, "adstock": "geometric", "saturation": "hill", "roi_prior": {"source": "learned"}}
    resolved = priors.resolve_roi_prior(_channel("google_search_spend"), "Apparel", {"source": "learned"}, 1.0, table, CONFIG)
    d = dz.build_design({"channels": [{**channel, "roi_prior_resolved": resolved}]}, _data())
    assert (d.channels[0].prior_mu, d.channels[0].prior_sigma) == (resolved["mu"], resolved["sigma"])
    old = dz.build_design({"channels": [{**channel, "roi_prior": {"source": "hierarchical"}}]}, _data())
    assert old.channels[0].prior_mu == pytest.approx(math.log(2))
    with pytest.raises(FitError):
        dz.build_design({"channels": [{**channel, "roi_prior_resolved": {**resolved, "sigma": 0.0}}]}, _data())


def test_spend_shares():
    assert priors.spend_shares({"a": 99.0, "b": 1.0}) == {"a": 0.99, "b": 0.01}
    assert priors.spend_shares({"a": 0.0}) == {}


def test_stage1_industry_catalogue_matches_the_learned_prior_file(table):
    import re

    sql = (Path(priors.ROOT) / "src" / "database" / "sql" / "010_stage1_industries.sql").read_text(encoding="utf-8")
    first_insert = sql.split("INSERT INTO public.subverticals")[0]
    names = set(re.findall(r"\('([^']+)'\)", first_insert))
    assert names == {i for i in table.industries if i != "(khác)"}
