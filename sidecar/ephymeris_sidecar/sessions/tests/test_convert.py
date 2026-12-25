"""An archive's copies in version 3: every run's strobes and trials arrive, and the archive is only read."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import ephymeris_data
import numpy as np
import pytest

from ephymeris_sidecar.analytics import reader
from ephymeris_sidecar.analytics.tests import test_grammar2 as g2
from ephymeris_sidecar.intan import alignment
from ephymeris_sidecar.intan.tests import test_alignment_pass as recorded
from ephymeris_sidecar.sessions import convert, recovery, run_file
from ephymeris_sidecar.sessions import run_document as rd

GOLDEN = Path(__file__).resolve().parents[3] / "tests" / "golden" / "runs"


def archive(root: Path) -> Path:
    """The golden runs as a lab archive lays them out."""
    for path in GOLDEN.iterdir():
        named = re.fullmatch(r"remy\d_(.+)_\d{6}", path.stem)
        if named:
            folder = root / named[1] / (reader.JSON_DIR if path.suffix == ".json" else reader.TSV_DIR)
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, folder)
    return root


def contents(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def version_2(json_path: Path) -> rd.Document:
    """A run rewritten as the version-2 file an older build left."""
    document = rd.without_field(run_file.loads(json_path.read_text(encoding="utf-8")), "run_id")
    json_path.write_text(json.dumps(document), encoding="utf-8")
    return document


def test_every_old_run_arrives_whole_and_the_archive_is_untouched(tmp_path: Path) -> None:
    source, target = archive(tmp_path / "data"), tmp_path / "v3"
    before = contents(source)
    results = {path: status for path, status, _ in convert.convert(source, target)}
    assert contents(source) == before
    assert set(results.values()) == {"converted", "skipped"}

    for path, status in results.items():
        folder = target / path.parent.parent.name
        converted = folder / reader.JSON_DIR / f"{path.stem}.json"
        assert converted.is_file() is (status == "converted")
        if status == "skipped":
            continue
        assert (folder / reader.MAT_DIR / f"{path.stem}.mat").is_file()
        old = (rd.lifted(json.loads(path.read_text(encoding="utf-8"))) if path.suffix == ".json"
               else recovery.recovered_document(recovery.parse_tsv(path)))
        run = ephymeris_data.load(converted)
        assert run["strobes"][["code", "board_ms"]].to_numpy().tolist() == [list(p) for p in rd.strobes_of(old)]
        assert run["strobes"].name.notna().all()
        assert run["params"] == rd.params_of(old)
        assert run["run"]["animal"] == path.stem.split("_")[0] and run["run"]["date"]


def test_an_older_tasks_trials_sit_on_their_strobes(tmp_path: Path) -> None:
    list(convert.convert(archive(tmp_path / "data"), tmp_path / "v3"))
    checked = 0
    for path in sorted((tmp_path / "v3").rglob("*.json/*.json")):
        run = ephymeris_data.load(path)
        if "trials" not in run or run["task"]["trial_table_grammar"] != 1:
            continue
        at = {(name, ms) for name, ms in zip(run["strobes"].name, run["strobes"].board_ms)}
        assert run["strobes"].trial.isna().all(), "no header says which trial a strobe is in"
        for (_, trial), (_, ms) in zip(run["trials"].iterrows(), run["board_ms"].iterrows(), strict=True):
            if trial.sampled:
                assert (f"ODOR_{int(trial.odor_line)}_ON", ms.odor_on) in at
                checked += 1
            if trial.outcome_class == "correct":
                assert trial.correct is True and trial.response == trial.side
            if trial.outcome_class == "wrong_response":
                assert trial.correct is False and trial.response != trial.side
    assert checked > 1000


def test_a_second_pass_leaves_what_is_there(tmp_path: Path) -> None:
    source, target = archive(tmp_path / "data"), tmp_path / "v3"
    list(convert.convert(source, target))
    before = contents(target)
    assert "converted" not in {status for _, status, _ in convert.convert(source, target)}
    assert contents(target) == before


@pytest.mark.parametrize("target", ["data", "data/v3", "."])
def test_the_copies_never_land_in_the_archive(tmp_path: Path, target: str) -> None:
    source = archive(tmp_path / "data")
    with pytest.raises(ValueError, match="outside the data folder"):
        list(convert.convert(source, tmp_path / target))


def test_a_run_that_cannot_be_read_stops_no_other(tmp_path: Path) -> None:
    source = archive(tmp_path / "data")
    path = next(source.rglob("*.json/*.json"))
    path.write_text(json.dumps({"schema_version": 9}), encoding="utf-8")
    results = {p: (status, note) for p, status, note in convert.convert(source, tmp_path / "v3")}
    assert results[path][0] == "failed" and "newer" in results[path][1]
    assert sum(status == "converted" for status, _ in results.values()) > 10


def recorded_run(tmp_path: Path, how: str) -> np.ndarray:
    """A version-2 recorded run converted, its samples found `how`: each strobe's sample."""
    recorded.record(tmp_path)
    json_path = recorded.finalized(tmp_path)
    if how == "events file":
        alignment.align_file(json_path)
        run = ephymeris_data.load(json_path)
        events = [{"code": int(s.code), "ms": int(s.board_ms), "sample": int(s["sample"])}
                  for _, s in run["strobes"].iterrows()]
        beside = json_path.parent.parent / "events" / f"{json_path.stem}.events.json"
        beside.parent.mkdir()
        beside.write_text(json.dumps({"sampleRate": recorded.FS, "sync": run["recording"]["sync"], "events": events}))
    if how != "RHX's files":
        shutil.rmtree(tmp_path / "ephys")
    version_2(json_path)
    [(_, status, note)] = convert.convert(tmp_path / "data", tmp_path / "v3")
    assert status == "converted" and ("not aligned" in note) is (how == "nothing")
    run = ephymeris_data.load(next((tmp_path / "v3").rglob("*.json/*.json")))
    assert ("recording_s" in run) is (how != "nothing")
    return run["strobes"]["sample"].to_numpy()


def test_a_recorded_run_keeps_its_place_on_the_recording(tmp_path: Path) -> None:
    expected = [recorded.sample_of(ms) for _, ms in recorded.strobes()]
    assert recorded_run(tmp_path / "a", "events file").tolist() == expected
    assert recorded_run(tmp_path / "b", "RHX's files").tolist() == expected
    assert np.isnan(recorded_run(tmp_path / "c", "nothing")).all()


def test_an_older_table_is_derived_again(tmp_path: Path) -> None:
    json_path = recorded.finalized(tmp_path, recorded=False)
    document = version_2(json_path)
    old = [{**row, "phases": []} for row in rd.trial_table_of(document)["trials"][:2]]
    json_path.write_text(json.dumps(rd.with_trial_table(
        document, {**rd.trial_table_of(document), "replay_version": 5, "trials": old})), encoding="utf-8")
    list(convert.convert(tmp_path / "data", tmp_path / "v3"))
    trials = ephymeris_data.load_trials(tmp_path / "v3")
    assert len(trials) == len(g2.EVERY) and "phases" not in trials


def test_the_command_reports_and_fails_only_when_a_run_did(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = archive(tmp_path / "data")
    assert convert.main([str(source), str(tmp_path / "v3")]) == 0
    assert "converted" in capsys.readouterr().out
    next(source.rglob("*.json/*.json")).write_text('{"schema_version": 9}', encoding="utf-8")
    assert convert.main([str(source), str(tmp_path / "again")]) == 1


def test_a_run_whose_json_was_cut_short_is_converted_from_its_log(tmp_path: Path) -> None:
    source = archive(tmp_path / "data")
    path = next(p for p in sorted(source.rglob("*.json/*.json")) if reader.sibling_tsv(p).is_file())
    path.write_text('{"rat": "re', encoding="utf-8")
    results = {p.name: status for p, status, _ in convert.convert(source, tmp_path / "v3")}
    assert results[f"{path.stem}.tsv"] == "converted" and path.name not in results
