"""Registry of the adstock and saturation functions the engine has code for.

This is the one place that lists, for each kind, the implemented codes, their parameters and the prior each
parameter falls back to when the configuration does not carry one. The formulas live in ``transforms`` (numpy)
and ``model`` (PyMC); adding a function means coding it there and adding an entry here. The admin catalogue
(``transform_functions``) can only list codes that are in this registry.

Parameter names become model variable names (``<name>_<channel id>``), so they must be unique across kinds.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

KINDS = ("adstock", "saturation")


@dataclass(frozen=True)
class EngineParam:
    name: str
    label: str
    domain: str  # values the parameter may take: "positive" or "unit" (see ``distributions.DOMAINS``)
    distribution: str
    params: tuple[tuple[str, float], ...]  # default prior parameters

    def default_prior(self) -> dict[str, Any]:
        return {"distribution": self.distribution, "params": dict(self.params)}


@dataclass(frozen=True)
class EngineFunction:
    kind: str
    code: str
    label: str
    formula: str
    params: tuple[EngineParam, ...]

    @property
    def param_names(self) -> tuple[str, ...]:
        return tuple(p.name for p in self.params)


def _p(name: str, label: str, domain: str, distribution: str, **params: float) -> EngineParam:
    return EngineParam(name, label, domain, distribution, tuple(params.items()))


ENGINE_FUNCTIONS: dict[str, dict[str, EngineFunction]] = {
    "adstock": {
        "geometric": EngineFunction("adstock", "geometric", "Geometric", "w(l) = alpha^l / Σ alpha^l",
                                    (_p("alpha", "Adstock (tốc độ giảm)", "unit", "Beta", alpha=2.0, beta=2.0),)),
        "weibull": EngineFunction("adstock", "weibull", "Weibull", "w(l) = exp(-(l / scale)^shape) / Σ",
                                  (_p("shape", "Adstock (hình dạng)", "positive", "Gamma", alpha=2.0, beta=1.0),
                                   _p("scale", "Adstock (thang thời gian)", "positive", "Gamma", alpha=2.0, beta=0.5))),
    },
    "saturation": {
        "hill": EngineFunction("saturation", "hill", "Hill", "f(x) = x^slope / (x^slope + ec^slope)",
                               (_p("ec", "Bão hòa (EC50)", "unit", "Beta", alpha=2.0, beta=2.0),
                                _p("slope", "Bão hòa (độ dốc)", "positive", "Gamma", alpha=3.0, beta=2.0))),
        "logistic": EngineFunction("saturation", "logistic", "Logistic", "f(x) = (1 - e^(-lam·x)) / (1 + e^(-lam·x))",
                                   (_p("lam", "Bão hòa (λ)", "positive", "Gamma", alpha=3.0, beta=1.0),)),
    },
}
DEFAULT_CODES = {"adstock": "geometric", "saturation": "hill"}  # used when the catalogue is empty


def codes(kind: str) -> tuple[str, ...]:
    return tuple(ENGINE_FUNCTIONS.get(kind, {}))


def has(kind: str, code: str) -> bool:
    return code in ENGINE_FUNCTIONS.get(kind, {})


def get(kind: str, code: str) -> EngineFunction:
    """The registered function.

    Raises:
        KeyError: the engine has no such function.
    """
    try:
        return ENGINE_FUNCTIONS[kind][code]
    except KeyError:
        raise KeyError(f"engine has no {kind} function {code!r}") from None


def param_names(kind: str, code: str) -> tuple[str, ...]:
    return get(kind, code).param_names


def default_priors(kind: str, code: str) -> dict[str, dict[str, Any]]:
    """Parameter name -> ``{distribution, params}`` used when the configuration carries no prior."""
    return {p.name: p.default_prior() for p in get(kind, code).params}


def param_labels() -> dict[str, str]:
    return {p.name: p.label for fns in ENGINE_FUNCTIONS.values() for f in fns.values() for p in f.params}


def listing() -> list[dict[str, Any]]:
    """Every registered function as ``{kind, code, params: [name]}``."""
    return [{"kind": f.kind, "code": f.code, "params": list(f.param_names)} for fns in ENGINE_FUNCTIONS.values() for f in fns.values()]
