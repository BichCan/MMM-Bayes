from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from src.services import features_frame as ff

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "model_config.yaml"
SOURCES = ("learned", "default", "manual")
REQUIRED_COLUMNS = ("industry", "channel", "median", "hdi_low", "hdi_high", "mu_log", "sd_log", "n_companies", "n_companies_channel")
SUBSTRING_MIN_LENGTH = 4


class PriorFileError(ValueError):
    pass


@dataclass(frozen=True)
class LearnedPriors:
    rows: dict[tuple[str, str], dict[str, Any]]
    sha256: str
    industries: tuple[str, ...]
    channels: tuple[str, ...]


def settings() -> dict[str, Any]:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return (yaml.safe_load(fh) or {}).get("priors") or {}


def parse_learned(content: bytes) -> LearnedPriors:
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise PriorFileError(f"Tệp prior học được thiếu cột: {', '.join(missing)}.")
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for line, raw in enumerate(reader, start=2):
        key = (raw["industry"].strip(), raw["channel"].strip())
        try:
            row = {
                "industry": key[0], "channel": key[1],
                **{k: float(raw[k]) for k in ("median", "hdi_low", "hdi_high", "mu_log", "sd_log")},
                "n_companies": int(float(raw["n_companies"])), "n_companies_channel": int(float(raw["n_companies_channel"])),
            }
        except (TypeError, ValueError):
            raise PriorFileError(f"Tệp prior học được có giá trị không phải số ở dòng {line}.") from None
        if not math.isfinite(row["mu_log"]) or not math.isfinite(row["sd_log"]) or row["sd_log"] <= 0:
            raise PriorFileError(f"Tệp prior học được có mu_log không hữu hạn hoặc sd_log ≤ 0 ở dòng {line}.")
        if key in rows:
            raise PriorFileError(f"Tệp prior học được lặp ô {key[0]} × {key[1]} ở dòng {line}.")
        rows[key] = row
    if not rows:
        raise PriorFileError("Tệp prior học được không có dòng nào.")
    return LearnedPriors(
        rows=rows, sha256=hashlib.sha256(content).hexdigest(),
        industries=tuple(dict.fromkeys(k[0] for k in rows)), channels=tuple(dict.fromkeys(k[1] for k in rows)),
    )


@lru_cache(maxsize=4)
def _parsed(sha256: str, content: bytes) -> LearnedPriors:
    return parse_learned(content)


def load_learned(path: Path | None = None) -> LearnedPriors | None:
    if path is None:
        configured = settings().get("learned_file")
        if not configured:
            return None
        path = ROOT / configured
    try:
        content = path.read_bytes()
        return _parsed(hashlib.sha256(content).hexdigest(), content)
    except (OSError, PriorFileError, UnicodeDecodeError):
        return None


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", text.lower()) if t]


def _has(keyword: str, text: str, tokens: list[str]) -> bool:
    keyword = keyword.lower()
    return keyword in text if len(keyword) >= SUBSTRING_MIN_LENGTH else keyword in tokens


def match_channel(name: str, keywords: dict[str, list[list[str]]]) -> str | None:
    text, tokens = name.lower(), _tokens(name)
    found = [ch for ch, alternatives in keywords.items() if any(all(_has(w, text, tokens) for w in alt) for alt in alternatives)]
    return found[0] if len(found) == 1 else None


def default_prior(stored: dict[str, Any] | None = None, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    if stored is not None:
        mu, sigma = float(stored["mu"]), float(stored["sigma"])
        median, low, high = _band(mu, sigma, meta)
        return {"source": "default", "median": median, "hdi_low": low, "hdi_high": high, "mu": mu, "sigma": sigma}
    d = ff.DEFAULT_ROI_PRIOR
    mu, sigma = ff.lognormal_from(d["median"], d["hdi_low"], d["hdi_high"])
    return {"source": "default", "median": d["median"], "hdi_low": d["hdi_low"], "hdi_high": d["hdi_high"], "mu": mu, "sigma": sigma}


BAND_TOLERANCE = 1e-6


def _band(mu: float, sigma: float, meta: dict[str, Any] | None = None) -> tuple[float, float, float]:
    m = meta or {}
    if all(isinstance(m.get(k), (int, float)) and m[k] > 0 for k in ("median", "hdi_low", "hdi_high")) and m["hdi_low"] < m["hdi_high"]:
        mu_m = math.log(m["median"])
        sigma_m = (math.log(m["hdi_high"]) - math.log(m["hdi_low"])) / (2 * ff.HDI_Z)
        if abs(mu_m - mu) <= BAND_TOLERANCE and abs(sigma_m - sigma) <= BAND_TOLERANCE:
            return float(m["median"]), float(m["hdi_low"]), float(m["hdi_high"])
    return math.exp(mu), math.exp(mu - ff.HDI_Z * sigma), math.exp(mu + ff.HDI_Z * sigma)


def learned_from_rows(rows: list[dict[str, Any]]) -> LearnedPriors | None:
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        key = (str(r["industry"]).strip(), str(r["channel"]).strip())
        if key in out:
            continue
        mu, sigma = float(r["params"]["mu"]), float(r["params"]["sigma"])
        meta = r.get("meta") or {}
        median, low, high = _learned_band(mu, sigma, meta)
        out[key] = {
            "industry": key[0], "channel": key[1], "mu_log": mu, "sd_log": sigma,
            "median": median, "hdi_low": low, "hdi_high": high,
            "n_companies": int(meta.get("n_companies") or 0), "n_companies_channel": int(meta.get("n_companies_channel") or 0),
        }
    if not out:
        return None
    digest = hashlib.sha256(json.dumps(sorted((k, v["mu_log"], v["sd_log"]) for k, v in out.items())).encode("utf-8")).hexdigest()
    return LearnedPriors(rows=out, sha256=digest, industries=tuple(dict.fromkeys(k[0] for k in out)), channels=tuple(dict.fromkeys(k[1] for k in out)))


def _learned_band(mu: float, sigma: float, meta: dict[str, Any]) -> tuple[float, float, float]:
    if meta.get("mu_log") == mu and meta.get("sd_log") == sigma and all(k in meta for k in ("median", "hdi_low", "hdi_high")):
        return float(meta["median"]), float(meta["hdi_low"]), float(meta["hdi_high"])
    return _band(mu, sigma)


def current_default() -> dict[str, Any]:
    from src.database import PriorRepository, get_db

    row = PriorRepository(get_db()).active_default_roi()
    return default_prior(row["params"], row.get("meta")) if row else default_prior()


def current_learned() -> LearnedPriors | None:
    from src.database import PriorRepository, get_db

    return learned_from_rows(PriorRepository(get_db()).active_learned_roi()) or load_learned()


def learned_candidate(
    channel: dict[str, Any], industry: str | None, spend_share: float | None,
    table: LearnedPriors | None, config: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    if table is None:
        return None, "Chưa có tệp prior học được."
    if channel.get("group"):
        return None, "Kênh nhóm gộp nhiều kênh nên không có prior học được."
    keywords = config.get("channel_keywords") or {}
    matched = match_channel(str(channel.get("column") or ""), keywords) or match_channel(str(channel.get("name") or ""), keywords)
    if matched is None or matched not in table.channels:
        return None, "Tên kênh không khớp rõ với kênh nào trong dữ liệu học được."
    min_share = float(config.get("learned_prior_min_share", 0.01))
    if spend_share is not None and spend_share < min_share:
        return None, f"Kênh chiếm dưới {min_share * 100:g}% tổng chi."
    other = str(config.get("other_industry", "(khác)")).lower()
    by_name = {i.lower(): i for i in table.industries if i.lower() != other}
    row_industry = by_name.get((industry or "").strip().lower())
    if row_industry is None:
        name = (industry or "").strip()
        return None, f"Ngành {name} chưa có trong dữ liệu học được." if name else "Dự án chưa chọn ngành."
    row = table.rows.get((row_industry, matched))
    if row is None:
        return None, "Không có dòng prior học được cho ngành và kênh này."
    return {
        "source": "learned", "median": row["median"], "hdi_low": row["hdi_low"], "hdi_high": row["hdi_high"],
        "mu": row["mu_log"], "sigma": row["sd_log"], "learned_channel": matched, "learned_industry": row_industry,
        "n_companies": row["n_companies"], "n_companies_channel": row["n_companies_channel"],
    }, None


def prior_options(
    channel: dict[str, Any], industry: str | None, spend_share: float | None = None,
    table: LearnedPriors | None = None, config: dict[str, Any] | None = None, default: dict[str, Any] | None = None,
) -> dict[str, Any]:
    learned, reason = learned_candidate(channel, industry, spend_share, table, settings() if config is None else config)
    return {"learned": learned, "learned_unavailable_reason": reason, "default": default or default_prior()}


def resolve_roi_prior(
    channel: dict[str, Any], industry: str | None, roi_prior: dict[str, Any] | None, spend_share: float | None = None,
    table: LearnedPriors | None = None, config: dict[str, Any] | None = None, default: dict[str, Any] | None = None,
) -> dict[str, Any]:
    source = (roi_prior or {}).get("source", "learned")
    if source == "manual":
        mu, sigma = ff.lognormal_from(roi_prior["median"], roi_prior["hdi_low"], roi_prior["hdi_high"])
        return {"source": "manual", "median": float(roi_prior["median"]), "hdi_low": float(roi_prior["hdi_low"]),
                "hdi_high": float(roi_prior["hdi_high"]), "mu": mu, "sigma": sigma}
    fallback = default or default_prior()
    if source == "default":
        return fallback
    learned, reason = learned_candidate(channel, industry, spend_share, table, settings() if config is None else config)
    return learned if learned is not None else {**fallback, "fallback_reason": reason}


def _num(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") if x < 10 else f"{x:.1f}".replace(".", ",")


def describe(resolved: dict[str, Any]) -> str:
    band = f"{_num(resolved['median'])} ({_num(resolved['hdi_low'])} – {_num(resolved['hdi_high'])})"
    if resolved["source"] == "manual":
        return f"Tự nhập: {band}"
    if resolved["source"] == "learned":
        return f"Học được từ ngành {resolved['learned_industry']} ({resolved['learned_channel']}): {band}"
    reason = resolved.get("fallback_reason")
    return f"Mặc định: {band}" + (f". {reason}" if reason else "")


def spend_shares(totals: dict[str, float]) -> dict[str, float]:
    grand = sum(v for v in totals.values() if v > 0)
    return {k: max(v, 0.0) / grand for k, v in totals.items()} if grand > 0 else {}
