"""The version-3 run file against the reader the lab's analysis installs (`reader/ephymeris_data.py`):
what the app writes is what the reader, and the app itself, reads back."""

from __future__ import annotations

import json
from pathlib import Path

import ephymeris_data
import numpy as np
import pytest

from ephymeris_sidecar.analytics import reader
from ephymeris_sidecar.analytics.stream import grammar2
from ephymeris_sidecar.analytics.tests import test_grammar2 as g2
from ephymeris_sidecar.intan import alignment
from ephymeris_sidecar.intan.tests import test_alignment_pass as recorded
from ephymeris_sidecar.sessions import derived, run_file
from ephymeris_sidecar.sessions import run_document as rd

TIMES = ["trial", "start", "light_on", "odor_poke", "odor_on", "odor_off", "odor_unpoke", "response", "outcome",
         "reward_on", "end"]


def aligned(tmp_path: Path, **more) -> Path:  # noqa: ANN003
    recorded.record(tmp_path, **more)
    json_path = recorded.finalized(tmp_path)
    assert alignment.align_file(json_path)["status"] == "aligned"
    return json_path


def test_the_layout_the_lab_depends_on(tmp_path: Path) -> None:
    """Analysis code names these. A change here is a new version of the file."""
    file = json.loads(aligned(tmp_path).read_text(encoding="utf-8"))
    assert list(file) == ["format", "schema_version", "run", "task", "params", "odors", "recording", "implant",
                          "channels", "trials", "board_ms", "recording_s", "strobes", "task_profile"]
    assert (file["format"], file["schema_version"], list(file["run"])[0]) == ("ephymeris.run", 3, "id")
    assert file["trials"]["columns"] == [
        "trial", "type_slot", "odor_line", "odor_name", "side", "sampled", "outcome", "outcome_class", "correct",
        "response", "reaction_ms", "reward_ms", "repeat", "correction"]
    assert file["board_ms"]["columns"] == file["recording_s"]["columns"] == TIMES
    assert file["strobes"]["columns"] == ["name", "code", "board_ms", "sample", "trial"]


def test_a_table_is_one_row_to_a_line_with_its_columns_lined_up(tmp_path: Path) -> None:
    text = aligned(tmp_path).read_text(encoding="utf-8")
    lines = text.split('"strobes": {\n')[1].split("\n    ]")[0].splitlines()
    rows = lines[2:]
    assert len(rows) == len(recorded.strobes())
    assert len({len(line.rstrip(",")) for line in rows}) == 1
    assert len(lines[0].split("[")[1]) == len(rows[0].split("[")[1]), "the names sit above their columns"


def test_the_file_reads_back_as_the_document_it_was_written_from(tmp_path: Path) -> None:
    json_path = aligned(tmp_path)
    text = json_path.read_text(encoding="utf-8")
    document = run_file.loads(text)
    assert rd.strobes_of(document) == [list(pair) for pair in recorded.strobes()]
    assert run_file.text_of(document) == text


def test_every_table_is_on_the_clock_it_is_named_for(tmp_path: Path) -> None:
    """This run's first strobe came at 1000 ms: a trial's times and its strobes' still agree."""
    run = ephymeris_data.load(aligned(tmp_path))
    strobes, rate = run["strobes"], run["recording"]["sample_rate"]
    headers = strobes[strobes.name == "TRIAL_START"]
    assert headers.trial.tolist() == run["trials"].trial.tolist() == list(range(len(g2.EVERY)))
    assert headers.board_ms.tolist() == run["board_ms"].start.tolist()
    np.testing.assert_allclose(headers["sample"] / rate, run["recording_s"].start, atol=1e-6)
    onsets = strobes[strobes.name.str.fullmatch(r"ODOR_\d+_ON")].set_index("trial")
    odor_on = run["recording_s"].set_index("trial").odor_on.dropna()
    np.testing.assert_allclose(onsets["sample"].loc[odor_on.index] / rate, odor_on, atol=1e-6)


def test_a_pulse_that_never_came_is_a_gap_never_a_guess(tmp_path: Path) -> None:
    lost = next(ms for code, ms in recorded.strobes() if code == g2.code("ODOR_1_ON"))
    run = ephymeris_data.load(aligned(tmp_path, drop={lost}))
    strobes = run["strobes"].set_index("board_ms")
    assert np.isnan(strobes["sample"][lost]) and strobes["sample"].notna().sum() == len(strobes) - 1
    assert np.isnan(run["recording_s"].odor_on[0]) and run["board_ms"].odor_on[0] == lost


def test_a_run_that_was_never_aligned_has_no_recording_clock(tmp_path: Path) -> None:
    run = ephymeris_data.load(recorded.finalized(tmp_path))
    assert "recording_s" not in run and run["strobes"]["sample"].isna().all()


def test_rederive_places_the_trials_again_from_the_strobes(tmp_path: Path) -> None:
    json_path = aligned(tmp_path)
    before = json_path.read_text(encoding="utf-8")
    document = run_file.loads(before)
    stale = {**rd.trial_table_of(document), "replay_version": 0, "trials": []}
    json_path.write_text(run_file.text_of(rd.with_trial_table(document, stale)), encoding="utf-8")
    assert derived.rederive_file(json_path)["status"] == "rewritten"
    assert json_path.read_text(encoding="utf-8") == before


def test_a_file_whose_tables_do_not_hold_together_is_unreadable_and_says_so(tmp_path: Path) -> None:
    json_path = aligned(tmp_path)
    file = json.loads(json_path.read_text(encoding="utf-8"))
    file["strobes"]["data"][3].pop()
    json_path.write_text(json.dumps(file), encoding="utf-8")
    result = reader.read_run(json_path)
    assert result.status == "unreadable" and json_path.name in result.detail


def test_an_older_file_reads_as_it_is_stored() -> None:
    for stored in ({"rat": "a1", "ts_data": []}, {"schema_version": 2, "run": {"animal": "a1"}}, [1]):
        assert run_file.loads(json.dumps(stored)) == stored
        if isinstance(stored, dict):
            assert json.loads(run_file.text_of(stored)) == stored, "and is written back as the version it was"


def test_a_trial_s_columns_are_flat() -> None:
    kinds = {kind.name for _, kind in derived.fields_of(grammar2.TrialRow)}
    assert kinds <= {"number", "bool", "text"}, "a table's cell is one value"


def test_the_reader_refuses_an_older_file(tmp_path: Path) -> None:
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"schema_version": 2}), encoding="utf-8")
    with pytest.raises(ValueError, match="convert it first"):
        ephymeris_data.load(path)


def test_a_folder_of_runs_is_one_trial_table_and_never_counts_a_run_twice(tmp_path: Path) -> None:
    for stem in ("remy1_P_1_2026-09-01_090001", "remy2_P_1_2026-09-01_090002"):
        first = recorded.finalized(tmp_path, recorded=False, stem=stem)
    (first.parent / f"._{first.name}").write_bytes(b"\x00\x05\x16\x07")
    trials = ephymeris_data.load_trials(tmp_path)
    assert trials.groupby("run").size().tolist() == [len(g2.EVERY)] * 2
    copy = tmp_path / "copy" / "behavior.json" / first.name
    copy.parent.mkdir(parents=True)
    copy.write_bytes(first.read_bytes())
    with pytest.raises(ValueError, match="twice"):
        ephymeris_data.load_trials(tmp_path)


def test_spikes_around_an_event_match_a_plain_loop() -> None:
    random = np.random.default_rng(0)
    spikes, events = np.sort(random.uniform(0, 100, 500)), random.uniform(0, 100, 30)
    events[4] = np.nan
    relative, which = ephymeris_data.around(spikes, events, before=0.5, after=1.0)
    expected = [(k, s - e) for k, e in enumerate(events) for s in spikes if e - 0.5 <= s < e + 1.0]
    assert which.tolist() == [k for k, _ in expected] and 4 not in which
    np.testing.assert_allclose(relative, [at for _, at in expected])
