"""The rig document's shape check: one broken document for every rule the schema makes."""

from __future__ import annotations

import copy
import json

import pytest

from ephymeris_sidecar.rig import schema_check, wiring_store
from ephymeris_sidecar.rig.paths import RIG_SCHEMA

DOCUMENT = {
    "rig_version": 1,
    "pin_range": {"min": 0, "max": 53},
    "channels": {"left": {"kind": "response", "port_slot": 1, "onset_strobe": "ODOR_1_ON"}},
    "pins": {"left": {"index": 3, "watch_bit": 1}},
}

BROKEN = [
    ("rig_version", 2, ("rig_version", "1 was expected")),
    ("rig_version", True, ("rig_version", "1 was expected")),
    ("extra", 1, ("wiring.json", "Additional properties are not allowed ('extra' was unexpected)")),
    ("pins", {}, ("pins", "{} should be non-empty")),
    ("pins.left", {}, ("pins.left", "'index' is a required property")),
    ("pins.left.index", "3", ("pins.left.index", "'3' is not of type 'integer'")),
    ("pins.left.index", True, ("pins.left.index", "True is not of type 'integer'")),
    ("pins.left.index", 3.5, ("pins.left.index", "3.5 is not of type 'integer'")),
    ("pins.left.index", -1, ("pins.left.index", "-1 is less than the minimum of 0")),
    ("pins.left.index", 240, ("pins.left.index", "240 is greater than the maximum of 239")),
    ("pins.Bad Name", {"index": 1}, ("pins", "'Bad Name' does not match '^[a-z][a-z0-9_]{0,31}$'")),
    ("channels.left.well", "Bad", ("channels.left.well", "'Bad' does not match '^[a-z][a-z0-9_]{0,31}$'")),
    ("channels.left.onset_strobe", "odor", ("channels.left.onset_strobe", "'odor' does not match '^[A-Z][A-Z0-9_]*$'")),
    ("channels.left.mode", "pulse", ("channels.left.mode", "'pulse' is not one of ['level', 'train']")),
]


@pytest.mark.parametrize(("where", "value", "problem"), BROKEN)
def test_each_rule_names_the_field_and_what_is_wrong(where: str, value: object, problem: tuple[str, str]) -> None:
    document = copy.deepcopy(DOCUMENT)
    assert wiring_store.validate(document) == []
    *parents, name = where.split(".")
    target = document
    for parent in parents:
        target = target[parent]
    target[name] = value
    assert wiring_store.validate(document) == [problem]


def test_a_rule_the_check_does_not_know_is_an_error_not_a_pass() -> None:
    with pytest.raises(ValueError, match="maxLength"):
        list(schema_check.problems("x", {"maxLength": 1}))
    with pytest.raises(ValueError, match="array"):
        list(schema_check.problems([], {"type": "array"}))


def test_the_check_knows_every_rule_in_the_schema() -> None:
    def rules(schema: dict) -> list[dict]:
        nested = [*schema.get("properties", {}).values(), *schema.get("$defs", {}).values()]
        nested += [schema[k] for k in ("additionalProperties", "propertyNames") if isinstance(schema.get(k), dict)]
        return [schema, *(rule for inner in nested for rule in rules(inner))]

    schema = json.loads(RIG_SCHEMA.read_text(encoding="utf-8"))
    for rule in rules(schema):
        for value in ({}, "x", 1):
            list(schema_check.problems(value, rule, schema))
