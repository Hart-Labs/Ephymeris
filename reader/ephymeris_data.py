"""Read Ephymeris run files (format version 3).

    pip install "ephymeris-data @ git+https://github.com/Hart-Labs/Ephymeris@<commit>#subdirectory=reader"

    run  = load("behavior.json/<run>.json")
    hits = run["trials"].query("correct == True and side == 'left'").trial
    odor = run["recording_s"].set_index("trial").odor_on[hits]
    rel, which = around(spike_s, odor, before=0.5, after=1.0)

`recording_s` is on the clock spikes are on, and a run that was never aligned has none. `board_ms` is
the Arduino's clock, about 0.5% off it.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

FORMAT, VERSION = "ephymeris.run", 3


def load(path: str | Path, tables: Collection[str] | None = None) -> dict[str, Any]:
    """One run: its blocks as dicts and its tables as DataFrames, only `tables` when they are named."""
    file = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(file, dict) or (file.get("format"), file.get("schema_version")) != (FORMAT, VERSION):
        raise ValueError(f"{path} is not a version {VERSION} run file: convert it first")
    return {name: _frame(value) if _is_table(value) else value for name, value in file.items()
            if tables is None or not _is_table(value) or name in tables}


def load_trials(folder: str | Path) -> pd.DataFrame:
    """Every run under `folder` as one table. A row is one trial, and (`run`, `trial`) is its key."""
    frames = []
    for path in sorted(Path(folder).rglob("behavior.json/[!.]*.json")):
        run = load(path, tables=("trials",))
        if "trials" in run:
            facts = {"run": run["run"]["id"], **{key: run["run"].get(key) for key in ("animal", "session_id", "date")}}
            frames.append(run["trials"].assign(**facts))
    if not frames:
        raise FileNotFoundError(f"no version {VERSION} run with trials under {folder}")
    table = pd.concat(frames, ignore_index=True)
    if table.duplicated(["run", "trial"]).any():
        raise ValueError(f"{folder} holds the same run twice")
    return table


def around(spike_s: np.ndarray, event_s: np.ndarray, before: float, after: float) -> tuple[np.ndarray, np.ndarray]:
    """Each spike within `before` and `after` seconds of an event: its time from that event, and the
    event's position in `event_s`. `spike_s` is sorted; an event with no time has no spikes."""
    spike_s, event_s = np.asarray(spike_s, float), np.asarray(event_s, float)
    first, last = np.searchsorted(spike_s, [event_s - before, event_s + after])
    counts = np.where(np.isnan(event_s), 0, last - first)
    which = np.repeat(np.arange(len(event_s)), counts)
    at = np.arange(counts.sum()) - np.repeat(np.cumsum(counts) - counts, counts) + np.repeat(first, counts)
    return spike_s[at] - event_s[which], which


def _is_table(value: Any) -> bool:
    return isinstance(value, dict) and value.keys() == {"columns", "data"}


def _frame(table: dict[str, Any]) -> pd.DataFrame:
    """A column with no value at all is NaN, so its type is not a matter of which run it came from."""
    frame = pd.DataFrame(table["data"], columns=table["columns"])
    empty = [name for name in frame if frame[name].isna().all()]
    return frame.astype(dict.fromkeys(empty, float))
