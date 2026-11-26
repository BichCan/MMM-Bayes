import json
from pathlib import Path

import numpy as np
import pandas as pd

from data_io import load_config
from stage1_info_check import KL_REF_HALF_VAR, channel_corr, pair_metrics, run

O = load_config()["stage2"]
RNG = np.random.default_rng(0)


def _write_company(root: Path, cid: str, post: dict, prior: dict, shares: dict) -> None:
    d = root / cid
    d.mkdir(parents=True)
    roi = {f"{ch}_spend": dict(spend_share=shares[ch], spend_train=1000.0 * shares[ch]) for ch in post}
    (d / "summary.json").write_text(json.dumps(dict(company_id=cid, group="Apparel", roi=roi)), encoding="utf-8")
    rows = [dict(channel=f"{ch}_spend", kind="posterior", draw=i, roi=v) for ch, x in post.items() for i, v in enumerate(x)]
    pd.DataFrame(rows).to_csv(d / "roi_draws.csv", index=False)
    rows = [dict(channel=f"{ch}_spend", draw=i, roi=v) for ch, x in prior.items() for i, v in enumerate(x)]
    pd.DataFrame(rows).to_csv(d / "roi_prior_draws.csv", index=False)


def test_kl_near_zero_when_posterior_equals_prior():
    x = RNG.normal(0.5, 1.0, 4000)
    m = pair_metrics(x, RNG.normal(0.5, 1.0, 10000), O["gmm_kmax"], O["clamp_prior_quantiles"])
    assert abs(m["info_kl"]) < 0.03
    assert abs(m["c_var_log"]) < 0.1


def test_kl_matches_closed_form_for_half_variance():
    post = RNG.normal(0.0, np.sqrt(0.5), 4000)
    m = pair_metrics(post, RNG.normal(0.0, 1.0, 10000), O["gmm_kmax"], O["clamp_prior_quantiles"])
    assert abs(m["info_kl"] - KL_REF_HALF_VAR) < 0.03
    assert abs(m["c_var_log"] - 0.5) < 0.06


def test_shift_without_shrink_is_detected_by_kl_not_contraction():
    post = RNG.normal(2.0, 1.0, 4000)   # dịch 2 SD, không hẹp đi
    m = pair_metrics(post, RNG.normal(0.0, 1.0, 10000), O["gmm_kmax"], O["clamp_prior_quantiles"])
    assert abs(m["c_var_log"]) < 0.1
    assert m["shift_z"] > 1.8
    assert m["info_kl"] > 1.0          # KL chuẩn đóng = 2² / 2 = 2


def test_channel_corr_recovers_negative_correlation():
    z = RNG.multivariate_normal([0, 0], [[1, -0.8], [-0.8, 1]], 4000)
    post = pd.DataFrame([dict(channel=ch, draw=i, roi=np.exp(z[i, k])) for k, ch in enumerate(["a", "b"]) for i in range(4000)])
    c = channel_corr(post, O["roi_floor"])
    assert len(c) == 1
    assert abs(c["corr"].iloc[0] + 0.8) < 0.05


def test_run_summary_excludes_low_share_pairs(tmp_path):
    n = 2000
    post = dict(google=np.exp(RNG.normal(0.5, 0.3, n)), meta=np.exp(RNG.normal(0.0, 0.5, n)), tiny=np.exp(RNG.normal(0, 1, n)))
    prior = {ch: np.exp(RNG.normal(0.7, 1.0, 5000)) for ch in post}
    _write_company(tmp_path, "c1", post, prior, dict(google=0.6, meta=0.395, tiny=0.005))
    _write_company(tmp_path, "c2", post, prior, dict(google=0.5, meta=0.49, tiny=0.01))
    pairs, corr, summ = run(tmp_path, O, tmp_path / "cache.npz")
    assert summ["n_pairs_all"] == 6
    assert summ["n_pairs_stage2"] == 5          # c1 tiny < 1% bị loại theo D48
    assert summ["n_channel_pairs"] == 4         # c1: google-meta; c2: 3 cặp
    assert set(corr["ch1"]) | set(corr["ch2"]) == {"google", "meta", "tiny"}
