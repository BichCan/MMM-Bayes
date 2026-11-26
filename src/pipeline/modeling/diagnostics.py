"""Convergence checks of a fit against the thresholds in Settings (R-hat, ESS, divergences)."""
from __future__ import annotations

from typing import Any


def evaluate(parameters: list[dict[str, Any]], divergences: int, thresholds: dict[str, Any]) -> dict[str, Any]:
    """Judge a fit.

    Args:
        parameters: one dict per parameter with ``name``, ``rhat``, ``ess_bulk``, ``ess_tail``.
        divergences: number of divergent transitions over all chains.
        thresholds: ``rhat_max``, ``ess_min`` and ``divergences_max`` (Settings → model defaults).

    Returns:
        ``{"summary": {...}, "parameters": [...]}`` with parameters sorted worst-first.
    """
    rows = [
        {
            "name": p["name"],
            "rhat": round(float(p["rhat"]), 3),
            "ess_bulk": int(p["ess_bulk"]),
            "ess_tail": int(p["ess_tail"]),
            "passed": bool(p["rhat"] < thresholds["rhat_max"] and p["ess_bulk"] >= thresholds["ess_min"] and p["ess_tail"] >= thresholds["ess_min"]),
        }
        for p in parameters
    ]
    rows.sort(key=lambda r: min(r["ess_bulk"], r["ess_tail"]))
    max_rhat = max((r["rhat"] for r in rows), default=None)
    min_ess = min((min(r["ess_bulk"], r["ess_tail"]) for r in rows), default=None)
    divergences = int(divergences)
    checks = {
        "rhat": {"value": max_rhat, "threshold": thresholds["rhat_max"], "passed": bool(max_rhat is not None and max_rhat < thresholds["rhat_max"])},
        "ess": {"value": min_ess, "threshold": thresholds["ess_min"], "passed": bool(min_ess is not None and min_ess >= thresholds["ess_min"])},
        "divergences": {"value": divergences, "threshold": thresholds["divergences_max"], "passed": bool(divergences <= thresholds["divergences_max"])},
    }
    return {"summary": {"passed": all(c["passed"] for c in checks.values()), **checks}, "parameters": rows}
