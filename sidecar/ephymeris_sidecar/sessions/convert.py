"""Copy an archive's run files to version 3, for analysis:

    python -m ephymeris_sidecar.sessions.convert <data folder> <new folder>

The data folder is only read. Each run lands in the same session folder under the new one, and a run
already there is left alone, so a second pass adds only what is new.

An older task's trials (stream grammar 1) fill fewer columns: what its strobes never said stays null.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

from ..analytics import reader
from ..analytics.stream import codes_of, grammar2, trial_table
from ..analytics.stream.document import ran_by_the_trial_runner
from ..analytics.stream.legacy import decode, infer
from ..intan import alignment, offline
from ..intan.events import AlignedEvent, Alignment
from ..rig import registry
from ..tasks.profile import embedded_profile
from . import derived, matwriter, recovery, run_file
from . import run_document as rd
from .paths import parse_name_date
from .writer import write_atomic


class Empty(Exception):
    """Nothing was recorded, so there is nothing to convert."""


def convert(source: Path, target: Path) -> Iterator[tuple[Path, str, str]]:
    """Convert every run under `source`: each one's path, status and note. A run that fails stops no
    other."""
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("the new folder must be outside the data folder, and must not hold it")
    crashed = reader.walk_orphaned_tsvs(source, parse_json=True)
    torn = {reader.sibling_json(tsv) for tsv in crashed}
    for path in sorted([*(p for p in reader.walk_session_files(source) if p not in torn), *crashed]):
        try:
            yield path, *_convert(path, target / reader.session_folder_of(path).relative_to(source))
        except Empty as exc:
            yield path, "skipped", str(exc)
        except Exception as exc:  # noqa: BLE001 - one run's failure is that run's line
            yield path, "failed", str(exc) or repr(exc)


def _convert(path: Path, folder: Path) -> tuple[str, str]:
    json_path = folder / reader.JSON_DIR / f"{path.stem}.json"
    if json_path.exists():
        return "already there", ""
    document, note = version_3(path)
    mat_path = folder / reader.MAT_DIR / f"{path.stem}.mat"
    refused = matwriter.refusal(document)
    if refused is None:
        mat_path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(mat_path, lambda part: matwriter.savemat(str(part), document))
    json_path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(json_path, run_file.text_of(document))
    return "converted", "; ".join(filter(None, (note, refused)))


def version_3(path: Path) -> tuple[rd.Document, str]:
    """One run, from its `.json` or a crashed run's `.tsv`, as the document this build would write."""
    document = _read(path)
    folder = reader.session_folder_of(path)
    day = parse_name_date(folder.name)
    known = {"rat": rd.animal_of(document) or reader.animal_token(path),
             "date": (document.get("run") or {}).get("date") or (day.isoformat() if day else None)}
    facts = {name: None for name in rd.RUN_FACTS} | (document.get("run") or {})
    document = rd.replaced({**document, "run": facts}, run_id=rd.run_id_of(document) or path.stem, **known)
    document, note = _aligned(document, path)
    document = derived.with_derived(document)
    if rd.trial_table_of(document) is None:
        block = legacy_block(document)
        if block is None:
            return document, "; ".join(filter(None, (note, "no trial table: strobes only")))
        document = rd.with_trial_table(document, block)
    return document, note


def _read(path: Path) -> rd.Document:
    if path.suffix == ".tsv":
        parsed = recovery.parse_tsv(path)
        if not parsed.events:
            raise Empty("the log holds no strobe")
        return rd.without_trial_table(recovery.recovered_document(parsed))
    result = reader.read_run(path)
    if result.document is None:
        raise ValueError(result.detail or result.status)
    return result.document


def _aligned(document: rd.Document, path: Path) -> tuple[rd.Document, str]:
    """`document` with its strobes' samples: its own, else from the events file an older build wrote
    beside it, else matched again from RHX's files."""
    if not rd.recording_name_of(document) or rd.samples_of(document) is not None:
        return document, ""
    folder = Path(str(rd.recording_path_of(document))) / str(rd.recording_name_of(document))
    first = offline.time_span(folder)[0] if (folder / "time.dat").is_file() else None
    events = reader.session_folder_of(path) / "events" / f"{path.stem}.events.json"
    try:
        if events.is_file():
            held = json.loads(events.read_text(encoding="utf-8"))
            placed = tuple(AlignedEvent(e["code"], e["ms"], e["sample"]) for e in held["events"])
            return alignment.with_alignment(document, Alignment(placed, **held["sync"]), held["sampleRate"], first), ""
        run = offline.align_run(path)
        return alignment.with_alignment(document, run.alignment, run.rate, first), ""
    except offline.NotRecorded as exc:
        return rd.with_recording_sync(document, None), f"not aligned: {exc}"


def legacy_block(document: rd.Document) -> dict[str, Any] | None:
    """A grammar-1 run's trial table, by the verdicts Analytics scores it with; None when its strobes
    show no trial."""
    if not ran_by_the_trial_runner(document):
        return None
    codes, vocabulary = codes_of(document), registry.vocabulary()
    profile = embedded_profile(document)
    if profile is None or not profile.live_metrics:
        profile = infer.infer_profile(codes, vocabulary=vocabulary)
    if profile is None:
        return None
    profile = infer.widen_no_go(grammar2.for_grammar_1(profile, codes, vocabulary), vocabulary)
    table = decode.table_of(document, profile)
    if not table.trials:
        return None
    conditions = {condition.id: condition for condition in table.conditions}
    names = {row["line"]: row["name"] for row in rd.odors_of(document) or []}
    return {"status": "ok", "interp": rd.interp_of(document), "replay_version": trial_table.REPLAY_VERSION,
            "grammar": 1, "trials": [_legacy_row(t, conditions.get(t.row), names) for t in table.trials]}


def _legacy_row(trial: trial_table.ReplayTrial, condition: decode.Condition | None,
                names: dict[int, str]) -> dict[str, Any]:
    row = dict.fromkeys(field.name for field in dataclasses.fields(grammar2.TrialRow))
    row |= {"index": trial.index, "sampled": condition is not None, "outcome_class": trial.outcome,
            "correct": trial.correct, "response_ms": trial.response_ms, "outcome_ms": trial.outcome_ms}
    if condition is None:
        return row | {"odor_name": "", "light_on_ms": trial.at_ms}
    onset = registry.vocabulary().code_map().get(condition.trigger, "")
    line = int(onset.split("_")[1]) if onset.startswith("ODOR_") else None
    side = "no_go" if condition.answer_side == "withhold" else condition.answer_side
    response = trial.response or ""
    return row | {"odor_line": line, "odor_name": names.get(line), "side": side, "odor_on_ms": trial.at_ms,
                  "response": "left" if response.endswith("_L") else "right" if response.endswith("_R") else None}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Copy an archive's run files to version 3, for analysis.")
    parser.add_argument("source", type=Path, help="the data folder; only read")
    parser.add_argument("target", type=Path, help="the new folder, outside the data folder")
    args = parser.parse_args(argv)
    if not args.source.is_dir():
        parser.error(f"{args.source} is not a folder")
    counts: Counter[str] = Counter()
    for path, status, note in convert(args.source, args.target):
        counts[status] += 1
        if note:
            print(f"{status}: {path.name}: {note}")
    print(", ".join(f"{n} {status}" for status, n in counts.items()) or "no runs found")
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
