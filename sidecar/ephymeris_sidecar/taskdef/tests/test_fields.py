"""The parameter catalogue against the firmware that parses it."""

from __future__ import annotations

import re
from pathlib import Path

from ephymeris_sidecar.taskdef.fields import RAMPED_FIELDS, RESERVED_WIRE_KEYS, SCALAR_FIELDS

HEADER = Path(__file__).parents[4] / "firmware/libraries/BehaviorBox/BehaviorBox.h"
#: Durations are `P_ULONG` in the firmware and `int` in a profile.
PROFILE_TYPE = {"P_INT": "int", "P_ULONG": "int", "P_FLOAT": "float", "P_BOOL": "bool"}


def macro_body(name: str) -> str:
    """A `#define`, with its continuation lines."""
    match = re.search(rf"#define {re.escape(name)}[^\n]*\\\n(?:[^\n]*\\\n)*[^\n]*", HEADER.read_text(encoding="utf-8"))
    assert match, f"{name} is not in {HEADER.name}"
    return match[0]


def test_the_catalogue_is_exactly_what_the_firmware_parses() -> None:
    parsed = {
        key: PROFILE_TYPE[macro]
        for macro, key in re.findall(r'(P_\w+)\("(\w+)"', macro_body("TASK_PARAM_LIST"))
        if key not in RESERVED_WIRE_KEYS
    }
    assert {field["wireKey"]: field["type"] for field in SCALAR_FIELDS} == parsed


def test_each_ramp_key_sets_the_firmware_field_it_is_named_for() -> None:
    parsed = dict(re.findall(r'"S" #n "(\w)", stage\[n\]\.(\w+)', macro_body("TASK_STAGE_KEYS(n)")))
    for field in RAMPED_FIELDS:
        head, *rest = field["metadataKey"].split("_")
        assert parsed[field["wireKey"]] == head + "".join(word.title() for word in rest)
