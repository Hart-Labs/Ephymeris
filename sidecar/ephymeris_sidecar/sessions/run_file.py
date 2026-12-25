"""The version-3 run file: how a run's document is laid out on disk, for the lab's analysis to depend on.

In memory every run is the nested document `run_document` describes. This turns one into the file and
back, and `loads` reads a file of any version. A table is `{"columns": [...], "data": [[...], ...]}`,
one row per line:

- `trials`: what happened on each trial, counted from 0.
- `board_ms`: when, on the Arduino's clock, for every run.
- `recording_s`: when, on the RHX recording's clock. Absent until the run is aligned.
- `strobes`: every strobe as it came, with its RHX sample once aligned.
- `odors`, and a recorded run's `channels`.

A missing value is null. `reader/ephymeris_data.py` is the other half: change them together.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

from ..analytics.stream import grammar2
from ..rig import registry
from ..tasks.profile import embedded_profile
from . import run_document as rd

Table = dict[str, Any]

STROBES = ("name", "code", "board_ms", "sample", "trial")
ODORS = ("line", "name", "onset_code", "side", "reward_ms", "pool_weight")
CHANNELS = ("native", "device_channel", "target", "x_um", "y_um")
TABLES = ("odors", "channels", "trials", "board_ms", "recording_s", "strobes")

_WHOLE_SESSION = ("START_SESSION", "END_SESSION")
TABLE_VERSION, _GRAMMAR = "trial_table_version", "trial_table_grammar"


def table(columns: tuple[str, ...], rows: Any) -> Table:
    return {"columns": list(columns), "data": [list(row) for row in rows]}


def is_table(value: Any) -> bool:
    return isinstance(value, dict) and value.keys() == {"columns", "data"}


def records(value: Table) -> list[dict[str, Any]]:
    return [dict(zip(value["columns"], row, strict=True)) for row in value["data"]]


def _columns(value: Table) -> dict[str, list[Any]]:
    data = value["data"]
    by_column = zip(*data, strict=True) if data else ([] for _ in value["columns"])
    return {name: list(cells) for name, cells in zip(value["columns"], by_column, strict=True)}


def _trial_columns(rows: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """The columns of `trials`, and those of the two clock tables, from the fields of a trial's row."""
    fields = list(rows[0]) if rows else [field.name for field in dataclasses.fields(grammar2.TrialRow)]
    times = [name.removesuffix("_s") for name in fields if name.endswith("_s")]
    clocks = {f"{time}_{unit}" for time in times for unit in ("ms", "s")}
    return [name for name in fields if name != "index" and name not in clocks], times


def _origin(strobes: list[Any]) -> int:
    """The board time a trial's row counts from (`grammar2.TrialRow`): the file has both on one clock."""
    return min((ms for _, ms in strobes), default=0)


def _table_of(columns: tuple[str, ...], rows: list[dict[str, Any]]) -> Table:
    return table(columns, ([row.get(c) for c in columns] for row in rows))


def _strobe_names(document: rd.Document) -> dict[int, str]:
    """Each code's name: the run's own snapshot, then this machine's vocabulary."""
    profile = embedded_profile(document)
    return {**registry.vocabulary().code_map(), **(profile.strobes if profile is not None else {})}


def encode(document: rd.Document) -> dict[str, Any]:
    """The version-3 file of a nested `document` that has a run id."""
    task = dict(document.get("task") or {})
    block = rd.trial_table_of(document)
    rows = block["trials"] if block else []
    if block:
        task |= {TABLE_VERSION: block["replay_version"], _GRAMMAR: block["grammar"]}
    out: dict[str, Any] = {"format": rd.FILE_FORMAT, rd.VERSION_KEY: rd.FILE_VERSION,
                           "run": document["run"], "task": task, "params": rd.params_of(document)}
    if (odors := rd.odors_of(document)) is not None:
        out["odors"] = _table_of(ODORS, odors)
    for name in ("recording", rd.IMPLANT_KEY):
        if name in document:
            out[name] = document[name]
    if (channels := rd.channels_of(document)) is not None:
        out["channels"] = _table_of(CHANNELS, channels)
    samples = rd.samples_of(document)
    if block:
        what, times = _trial_columns(rows)
        origin = _origin(rd.strobes_of(document) or [])
        out["trials"] = table(("trial", *what), ([r["index"], *(r[c] for c in what)] for r in rows))
        out["board_ms"] = table(("trial", *times), (
            [r["index"], *(None if (ms := r[f"{c}_ms"]) is None else origin + ms for c in times)] for r in rows))
        if samples is not None:
            out["recording_s"] = table(("trial", *times), ([r["index"], *(r[f"{c}_s"] for c in times)] for r in rows))
    out["strobes"] = table(STROBES, _strobe_rows(document, samples, rows))
    if (snapshot := rd.snapshot_of(document)) is not None:
        out |= {rd.SNAPSHOT_KEY: snapshot}
    return out


def _strobe_rows(document: rd.Document, samples: list[int | None] | None,
                 rows: list[dict[str, Any]]) -> list[list[Any]]:
    """Each strobe, in the trial whose header it follows. An older stream grammar sends no header, so its
    strobes name no trial."""
    strobes, names = rd.strobes_of(document) or [], _strobe_names(document)
    out, trial = [], -1
    for (code, ms), sample in zip(strobes, samples or [None] * len(strobes), strict=True):
        name = names.get(code)
        trial += name == "TRIAL_START"
        inside = bool(rows) and trial >= 0 and name not in _WHOLE_SESSION
        out.append([name, code, ms, sample, trial if inside else None])
    return out


def decode(file: dict[str, Any]) -> rd.Document:
    """The nested document a version-3 `file` was written from."""
    task = dict(file["task"])
    version, grammar = task.pop(TABLE_VERSION, None), task.pop(_GRAMMAR, None)
    strobes = _columns(file["strobes"])
    pairs = [list(pair) for pair in zip(strobes["code"], strobes["board_ms"])]
    out: rd.Document = {rd.VERSION_KEY: rd.SCHEMA_VERSION, "run": file["run"], "task": task,
                        rd.PARAMS_KEY: file["params"]}
    for name in ("odors", "recording", rd.IMPLANT_KEY, "channels"):
        if name in file:
            out[name] = records(file[name]) if is_table(file[name]) else file[name]
    if "trials" in file:
        out = rd.with_trial_table(out, {
            "status": "ok", "interp": rd.interp_of(out), "replay_version": version, "grammar": grammar,
            "trials": _trial_rows(file, _origin(pairs))})
    out = rd.with_strobes(out, pairs)
    if rd.recording_sync_of(out) is not None:
        out = rd.with_samples(out, strobes["sample"])
    if (snapshot := rd.snapshot_of(file)) is not None:
        out |= {rd.SNAPSHOT_KEY: snapshot}
    return out


def _trial_rows(file: dict[str, Any], origin: int) -> list[dict[str, Any]]:
    board = records(file["board_ms"])
    seconds = records(file["recording_s"]) if "recording_s" in file else [{}] * len(board)
    times = file["board_ms"]["columns"][1:]
    return [
        {"index": what.pop("trial"), **what,
         **{f"{c}_ms": None if ms[c] is None else ms[c] - origin for c in times}, **{f"{c}_s": s.get(c) for c in times}}
        for what, ms, s in zip(records(file["trials"]), board, seconds, strict=True)
    ]


def loads(text: str | bytes) -> Any:
    """A run file of any version: a version-3 one as its nested document, anything else as it is stored.
    Raises `ValueError` for text that is not JSON, or a version-3 file whose tables do not hold together."""
    raw = json.loads(text)
    if not (isinstance(raw, dict) and rd.is_version_3(raw)):
        return raw
    try:
        return decode(raw)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"its version 3 tables do not hold together ({exc!r})") from exc


def text_of(document: rd.Document) -> str:
    """The `.json` of a run: version 3, or for a run without an id the shape its file already has."""
    return json.dumps(document, indent=2) if rd.run_id_of(document) is None else dumps(encode(document))


def dumps(file: dict[str, Any]) -> str:
    """The file as text a person can read: a table's columns line up, one row to a line."""
    blocks = (f"  {json.dumps(key)}: {_block(key, value)}" for key, value in file.items())
    return "{\n" + ",\n\n".join(blocks) + "\n}\n"


def _block(key: str, value: Any) -> str:
    if is_table(value):
        return _grid(value)
    if key == rd.SNAPSHOT_KEY:
        return json.dumps(value)
    return json.dumps(value, indent=2).replace("\n", "\n  ")


def _grid(value: Table) -> str:
    head, *body = [[json.dumps(cell) for cell in row] for row in (value["columns"], *value["data"])]
    widths = [max(map(len, column)) for column in zip(head, *body)]

    def line(cells: list[str]) -> str:
        return "[" + ", ".join(cell.rjust(width) for cell, width in zip(cells, widths)) + "]"

    indent = "\n" + " " * 15
    data = "[" + indent + ("," + indent).join(map(line, body)) + "\n    ]" if body else "[]"
    return '{\n    "columns": ' + line(head) + ',\n    "data": ' + data + "\n  }"
