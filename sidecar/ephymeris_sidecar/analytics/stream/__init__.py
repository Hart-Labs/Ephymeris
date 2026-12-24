"""Evaluating a strobe stream.

**Pure.** No I/O, no database, no clock: `(document, profile)` in, numbers out
(`tests/test_analytics_stream_is_pure.py`).

Every run is read into its trial table (`trial_table`): a stream-grammar-2 run by `grammar2`, a
grammar-1 run by `legacy/`. Every number is read off that table.
"""

from __future__ import annotations

from . import false_starts, legacy
from .curves import (
    MetricSeries,
    StrategyAxes,
    StrategyPoint,
    series,
    strategy_axes,
    strategy_trail,
)
from .document import codes_of
from .engagement import TrialEngagement, engagement_of
from .outcomes import (
    ConditionOutcomes,
    TrialOutcomes,
    TrialRecord,
    conditions_of,
    outcomes_of,
    trials_of,
)
from .stats import Z_95, wilson_interval
from .summary import (
    CLEAN_STOP_REASON,
    DEFAULT_MIN_COUNTED,
    OVERALL_ID,
    MetricSummary,
    RunSummary,
    summarize,
    trial_table_of,
    with_threshold,
)

__all__ = [
    "CLEAN_STOP_REASON",
    "DEFAULT_MIN_COUNTED",
    "OVERALL_ID",
    "Z_95",
    "ConditionOutcomes",
    "MetricSeries",
    "MetricSummary",
    "RunSummary",
    "StrategyAxes",
    "StrategyPoint",
    "TrialEngagement",
    "TrialOutcomes",
    "TrialRecord",
    "codes_of",
    "conditions_of",
    "engagement_of",
    "false_starts",
    "legacy",
    "outcomes_of",
    "series",
    "strategy_axes",
    "strategy_trail",
    "summarize",
    "trial_table_of",
    "trials_of",
    "wilson_interval",
    "with_threshold",
]
