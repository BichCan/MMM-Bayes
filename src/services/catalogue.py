from __future__ import annotations

import os
from typing import Any

from src.database import PriorRepository, SamplerProfileRepository, TransformFunctionRepository, get_db
from src.pipeline.modeling import registry

FAST_PROFILE = "fast"


def transform_rows() -> list[dict[str, Any]]:
    rows = TransformFunctionRepository(get_db()).list_all()
    if not rows:
        return [
            {"kind": f["kind"], "code": f["code"], "name": registry.get(f["kind"], f["code"]).label, "params": [],
             "is_enabled": True, "is_default": registry.DEFAULT_CODES[f["kind"]] == f["code"], "sort_order": i}
            for i, f in enumerate(registry.listing())
        ]
    return [r for r in rows if registry.has(r["kind"], r["code"])]


def transform_options(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, str]]]:
    out: dict[str, list[dict[str, str]]] = {kind: [] for kind in registry.KINDS}
    for r in sorted(rows, key=lambda r: (r["sort_order"], r["code"])):
        if r["is_enabled"]:
            out[r["kind"]].append({"code": r["code"], "name": r["name"]})
    return out


def enabled_codes(rows: list[dict[str, Any]]) -> dict[str, set[str]]:
    return {kind: {o["code"] for o in opts} for kind, opts in transform_options(rows).items()}


def default_codes(rows: list[dict[str, Any]]) -> dict[str, str]:
    out = dict(registry.DEFAULT_CODES)
    options = transform_options(rows)
    for kind in registry.KINDS:
        flagged = next((r["code"] for r in rows if r["kind"] == kind and r["is_default"] and r["is_enabled"]), None)
        out[kind] = flagged or (options[kind][0]["code"] if options[kind] else out[kind])
    return out


def param_priors(rows: list[dict[str, Any]], adstock: str, saturation: str, priors: dict[int, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for kind, code in (("adstock", adstock), ("saturation", saturation)):
        row = next((r for r in rows if r["kind"] == kind and r["code"] == code), None)
        assigned = {p["name"]: priors.get(p.get("prior_id")) for p in (row or {}).get("params", [])}
        for name, default in registry.default_priors(kind, code).items():
            prior = assigned.get(name)
            out[name] = ({"distribution": prior["distribution"], "params": prior["params"], "prior_code": prior["code"]}
                         if prior else {**default, "prior_code": None})
    return out


def assigned_priors(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    ids = sorted({p["prior_id"] for r in rows for p in r.get("params", []) if p.get("prior_id") is not None})
    return PriorRepository(get_db()).find_many(ids)


def _profile(row: dict[str, Any]) -> dict[str, Any]:
    cores = row["cores"]
    return {
        "code": row["code"], "name": row["name"], "chains": int(row["chains"]), "warmup": int(row["warmup"]),
        "draws": int(row["draws"]), "target_accept": float(row["target_accept"]),
        "cores": cores if cores == "auto" else int(cores), "compile_mode": row.get("compile_mode"),
    }


def sampler_profile() -> dict[str, Any] | None:
    repo = SamplerProfileRepository(get_db())
    row = repo.find_by_code(FAST_PROFILE) if os.getenv("MMM_SAMPLER", "").lower() == FAST_PROFILE else None
    row = row or repo.find_default()
    return _profile(row) if row else None
