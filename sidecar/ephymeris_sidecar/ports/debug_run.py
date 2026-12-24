"""Live metrics for a task started by hand from Debug Mode.

- **It scores with `MetricSet` and nothing else**, the class real sessions use.
- **It records nothing**: a Debug run is not data.
- **It is armed only by `port.sendStart`**, the one moment the sidecar knows which sketch is on the
  board.

It ends on the profile's `END_SESSION` strobe, which only the firmware emits, or when the port
leaves `PASSTHROUGH`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .handler import STROBE_RE, OutputLine
from ..analytics.stream.legacy import MetricSet
from ..tasks.profile import TaskProfile


@dataclass
class _DebugRun:
    metrics: MetricSet
    end_code: int | None


class DebugRuns:
    """At most one hand-started run per box, scored as its strobes arrive."""

    def __init__(self) -> None:
        self._runs: dict[int, _DebugRun] = {}

    def running(self, box: int) -> bool:
        return box in self._runs

    def arm(self, box: int, profile: TaskProfile | None) -> dict[str, Any]:
        """A `START` just went out for `profile`'s sketch. Returns the opening payload.

        Re-arming replaces the run rather than continuing it: a second `START`
        is a fresh count, the same rule a restarted box follows in a session.
        A profile-less sketch is armed too — it has no metrics, but the client
        still needs `running` to offer **End**.
        """
        run = _DebugRun(
            metrics=MetricSet(profile),
            end_code=profile.end_code if profile is not None else None,
        )
        self._runs[box] = run
        return _payload(box, True, run)

    def offer(self, box: int, lines: Iterable[OutputLine]) -> dict[str, Any] | None:
        """Feed one `port.output` batch. Returns a payload if anything changed.

        One payload per batch, not per strobe: the batch is already the ~20 Hz
        unit the console is delivered in, every payload carries the whole
        metric set, and a client can only draw the latest one anyway.
        """
        run = self._runs.get(box)
        if run is None:
            return None
        changed = False
        for line in lines:
            if line.dir != "rx":
                continue
            match = STROBE_RE.match(line.text.strip())
            if match is None:
                continue
            code = int(match.group(1))
            run.metrics.offer(code)
            changed = True
            if run.end_code is not None and code == run.end_code:
                del self._runs[box]
                return _payload(box, False, run)
        return _payload(box, True, run) if changed and not run.metrics.empty else None

    def snapshot(self) -> list[dict[str, Any]]:
        """One `running` payload per armed run, with its metrics so far: what a
        client that connects now is owed. `offer` sends nothing for a batch
        that changed no metric -- every batch, for a profile-less sketch -- so
        a client that missed `arm` hears of the run only from here."""
        return [_payload(box, True, run) for box, run in sorted(self._runs.items())]

    def drop(self, box: int) -> dict[str, Any] | None:
        """The port stopped being a console. Returns the closing payload, if any."""
        run = self._runs.pop(box, None)
        return _payload(box, False, run) if run is not None else None


def _payload(box: int, running: bool, run: _DebugRun) -> dict[str, Any]:
    return {
        "box": box,
        "running": running,
        "metrics": [value.to_json() for value in run.metrics.values()],
    }
