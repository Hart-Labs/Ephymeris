"""The bundled library must resolve every sketch name the lab's archives record, by folder name or
`legacyNames`. For an adopted archive the name is the only key, so dropping a sketch would stop a
year of history decoding **with a warning, not an error**.

ARCHIVE_RECORDED_NAMES is a transcript of the archives (2026-08-03), which this test cannot read.
When a new archive brings a new name, add it.

`Shape - L` / `Shape - R` resolve ONLY through `legacyNames`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
FIRMWARE = REPO / "firmware"

#: Every value of `sketch` observed across the lab's session archives.
ARCHIVE_RECORDED_NAMES = frozenset(
    {
        "GRGL_2-Odor",
        "GRGL_Sim",
        "Shape - L",
        "Shape - R",
    }
)

pytestmark = pytest.mark.skipif(
    not FIRMWARE.is_dir(),
    reason="no firmware/ beside the sidecar (a packaged build)",
)


def _resolvable_names() -> set[str]:
    """Folder names plus every legacyNames entry, mirroring the app's rule."""
    names: set[str] = set()
    for ino in FIRMWARE.rglob("*.ino"):
        folder = ino.parent
        if ino.stem != folder.name:
            continue  # not a valid sketch; discovery would skip it too
        names.add(folder.name)
        profile = folder / "task.json"
        if profile.is_file():
            try:
                legacy = json.loads(profile.read_text(encoding="utf-8")).get("legacyNames", [])
            except (OSError, json.JSONDecodeError):
                continue  # a broken profile is its own problem, reported elsewhere
            names.update(n for n in legacy if isinstance(n, str))
    return names


def test_every_archived_sketch_name_resolves_against_the_bundle():
    unresolvable = sorted(ARCHIVE_RECORDED_NAMES - _resolvable_names())
    assert not unresolvable, (
        "these sketch names appear in the lab's session archives but resolve "
        "against nothing in the bundled library:\n  "
        + "\n  ".join(unresolvable)
        + "\n\nShipping this build would make those runs stop decoding in "
        "Analytics — silently, because a missing profile is treated as data. "
        "Restore the sketch folder, or add the name to an existing sketch's "
        "legacyNames."
    )


def test_the_label_valued_names_still_ride_on_legacy_names():
    """The two names that would not survive a folder rename.

    Separate from the superset check so that a failure names the actual hazard:
    these resolve through shaping_GL/shaping_GR's `legacyNames` arrays alone,
    and editing those profiles is where the history quietly breaks.
    """
    names = _resolvable_names()
    assert "Shape - L" in names
    assert "Shape - R" in names


def test_the_transcript_itself_is_not_empty():
    """Guards the guard: an emptied list would pass everything forever."""
    assert len(ARCHIVE_RECORDED_NAMES) >= 4
