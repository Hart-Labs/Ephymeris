"""The legacy decoder: the only code that reads meaning out of a grammar-1 run's strobe names, into
the trial table every run is scored from (`decode.table_of`). `trials.MetricSet` is also the live
runner's scorer.

**Frozen**: a change here moves a number already reported, so `tests/test_legacy_pin.py` must pass
unchanged. **Pure**.
"""

from __future__ import annotations

from . import decode, infer, strobes
from .decode import Condition, LegacyTable, table_of
from .strobes import answer_side_of
from .trials import (
    MetricAccumulator,
    MetricSet,
    MetricValue,
    boundaries_for,
    compute_series,
    live_equivalent,
)

__all__ = [
    "Condition",
    "LegacyTable",
    "MetricAccumulator",
    "MetricSet",
    "MetricValue",
    "answer_side_of",
    "boundaries_for",
    "compute_series",
    "decode",
    "infer",
    "live_equivalent",
    "strobes",
    "table_of",
]
