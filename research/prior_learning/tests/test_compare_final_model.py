import numpy as np
import pandas as pd

from compare_final_model import build, nopool_metrics
from data_io import load_config
from stage2_lik import pair_params

O = load_config()["stage2"]
RNG = np.random.default_rng(0)


def _P(post, prior):
    return pair_params(post, prior, O["gmm_kmax"], O["clamp_prior_quantiles"])


def test_nopool_lpd_is_about_zero_by_construction():
    prior = RNG.normal(0.5, 1.2, 10000)
    post = RNG.normal(0.2, 0.3, 4000)
    m = nopool_metrics(prior, _P(post, prior))
    assert abs(m["lpd_nopool"]) < 0.1
    assert m["covered_nopool"] is True
    assert m["width_nopool"] > 2 * 1.881 * 1.1   # ít nhất độ rộng của prior


def test_build_table_without_structure_runs(tmp_path, monkeypatch):
    import compare_final_model as cfm
    monkeypatch.setattr(cfm, "STRUCT", tmp_path)          # chưa có kết quả cấu trúc
    m = pd.DataFrame(dict(cid=["a", "a", "b"], channel=["x", "y", "x"], d17_pass=[True, True, False],
                          lpd_learned=[0.3, -0.1, 0.5], lpd_default=[0.1, 0.0, 0.2], lpd_nopool=[0.0, 0.01, 0.0],
                          covered_learned=[True, True, False], covered_default=[False, True, False],
                          covered_nopool=[True, True, True], width_learned=[4.0, 4.2, 4.1],
                          width_default=[1.5, 1.5, 1.5], width_nopool=[6.0, 6.5, 6.1]))
    table, by, summ = build(m)
    r = table.set_index("doi_chung")
    assert r.loc["Không gộp (tiên nghiệm ngầm giai đoạn 1)", "n_cap"] == 2       # bỏ cặp D17 trượt
    assert r.loc["Không gộp (tiên nghiệm ngầm giai đoạn 1)", "ty_le_cap_day_du_tot_hon"] == 0.5
    assert "chưa chạy" in r.loc["Gộp hết (một ROI chung)", "ghi_chu"]
    assert list(by.index) == ["x", "y"]
