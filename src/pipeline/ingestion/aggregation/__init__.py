"""Aggregation module for MMM ingestion pipeline.

Detects and resolves double-counting risks when both aggregate spend columns
(e.g. ``meta_spend``) and their component columns (e.g. ``meta_facebook_spend``,
``meta_instagram_spend``) are present in the same DataFrame.

Public API
----------
- :class:`AggregationDetector`  — detect candidates (4 rules)
- :class:`DecisionEngine`       — produce decisions (drop / review / error)
- :class:`AggregationExecutor`  — apply decisions to a DataFrame
- :class:`AggregationReport`    — render a human-readable report
- :class:`VIFAnalyzer`          — validate data quality via VIF + correlation
- :exc:`AggregationError`       — raised in strict mode on Rule-1 violations
"""

from .aggregation_detector import AggregationCandidate, AggregationDetector
from .aggregation_executor import AggregationExecutor, ExecutionResult
from .aggregation_report import AggregationReport
from .decision_engine import AggregationDecision, DecisionEngine
from .vif_analyzer import VIFAnalyzer
from .exceptions import AggregationError

__all__ = [
    "AggregationCandidate",
    "AggregationDetector",
    "AggregationDecision",
    "AggregationExecutor",
    "AggregationReport",
    "DecisionEngine",
    "ExecutionResult",
    "VIFAnalyzer",
    "AggregationError",
]
