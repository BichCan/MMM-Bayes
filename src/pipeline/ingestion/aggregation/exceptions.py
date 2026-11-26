"""Custom exceptions for the aggregation module."""


class AggregationError(Exception):
    """Raised when a Rule-1 (aggregate vs component) violation is detected
    in strict mode and ``dry_run=False``.

    Attributes:
        aggregate_col: The aggregate column name involved.
        component_cols: The component column names that caused the conflict.
        message: Human-readable description of the error.
    """

    def __init__(
        self,
        aggregate_col: str,
        component_cols: list[str],
        message: str = "",
    ) -> None:
        self.aggregate_col = aggregate_col
        self.component_cols = component_cols
        self.message = message or (
            f"Double-counting risk: aggregate '{aggregate_col}' coexists with "
            f"components {component_cols}. "
            "Remove components or the aggregate before proceeding."
        )
        super().__init__(self.message)
