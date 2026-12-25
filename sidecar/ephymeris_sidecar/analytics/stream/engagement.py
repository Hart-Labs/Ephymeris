"""How far each offered trial got before the animal dropped out.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...tasks.profile import TaskProfile
from .stats import _round, wilson_interval
from .legacy import decode


@dataclass(frozen=True)
class TrialEngagement:
    """How far each *offered* trial got before the animal dropped out.

    `TrialOutcomes` is delimited on **odor onset**, so a trial the animal ignored is invisible to
    it. This is delimited on the **trial light**, which every attempt starts with.

    A **ladder**, not a partition: `presented >= poked >= odor_delivered`.

    - `presented - poked`: never engaged the odor port (or, once per run, a session that ended
      mid-window).
    - `poked - odor_delivered`: let go before the pre-odor hold cleared. `TrialOutcomes.aborted` is
      the animal that did receive odor and left.
    """

    #: Every trial the box offered — one per `LIGHTS_ON`.
    presented: int = 0
    #: Of those, the ones the animal poked the odor port on.
    poked: int = 0
    #: Of those, the ones that reached odor delivery. Equals
    #: `TrialOutcomes.trials` on any well-formed stream — the same trials
    #: counted from the other end — and `test_analytics_derive` pins that
    #: agreement rather than either side assuming it.
    odor_delivered: int = 0

    @property
    def p_engaged(self) -> float | None:
        """Share of offered trials the animal poked at all — the participation
        rate the accuracy figures are silently conditioned on."""
        return self.poked / self.presented if self.presented else None

    @property
    def p_delivered(self) -> float | None:
        """Share of offered trials that got as far as odor delivery."""
        return self.odor_delivered / self.presented if self.presented else None

    def to_json(self) -> dict[str, Any]:
        engaged_interval = wilson_interval(self.poked, self.presented)
        return {
            "presented": self.presented,
            "poked": self.poked,
            "odorDelivered": self.odor_delivered,
            "noPoke": self.presented - self.poked,
            "pokeAborted": self.poked - self.odor_delivered,
            "pEngaged": _round(self.p_engaged),
            "pDelivered": _round(self.p_delivered),
            "engagedLow": _round(engaged_interval[0] if engaged_interval else None),
            "engagedHigh": _round(engaged_interval[1] if engaged_interval else None),
        }


def tally_engagement(table: decode.LegacyTable) -> TrialEngagement | None:
    """The ladder, read off a legacy table's presentations: every row that opens one, poked when an
    onset opened it or the animal let go before odor, delivered when an onset did.

    `None` when the profile declares neither the light nor the poke: "the box
    offered 300 trials and we can't say whether any were engaged" is worse
    than saying nothing, because it reads as zero engagement.
    """
    if not table.engagement:
        return None
    shown = [t for t in table.trials if t.presented]
    return TrialEngagement(
        presented=len(shown),
        poked=sum(1 for t in shown if t.row is not None or t.outcome == decode.POKED_NO_ODOR),
        odor_delivered=sum(1 for t in shown if t.row is not None),
    )


def engagement_of(codes: list[int], profile: TaskProfile | None) -> TrialEngagement | None:
    """The engagement ladder of bare codes."""
    return tally_engagement(decode.table_of_codes(codes, profile))
