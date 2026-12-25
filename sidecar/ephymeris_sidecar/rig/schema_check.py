"""The part of JSON Schema that `schema/rig_hardware.v1.json` uses, and no more: a keyword this
module does not know is an error, never a rule skipped."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

Problem = tuple[tuple[str, ...], str]

_ANNOTATIONS = {"$schema", "$id", "$defs", "title", "description", "_readme"}


def _is(value: Any, kind: str) -> bool:
    if kind == "object":
        return isinstance(value, dict)
    if kind == "string":
        return isinstance(value, str)
    if kind == "integer":
        return _is(value, "number") and (isinstance(value, int) or value.is_integer())
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    raise ValueError(f"the schema uses a type this check does not know: {kind!r}")


def problems(value: Any, schema: dict[str, Any], root: dict[str, Any] | None = None) -> Iterator[Problem]:
    """(path, message) for every way `value` breaks `schema`."""
    root = schema if root is None else root
    is_object, is_text, is_number = (_is(value, kind) for kind in ("object", "string", "number"))
    known = schema.get("properties", {})
    for keyword, rule in schema.items():
        if keyword in _ANNOTATIONS:
            continue
        elif keyword == "$ref":
            yield from problems(value, root["$defs"][rule.removeprefix("#/$defs/")], root)
        elif keyword == "type":
            if not _is(value, rule):
                yield (), f"{value!r} is not of type {rule!r}"
        elif keyword == "const":
            if isinstance(value, bool) or value != rule:
                yield (), f"{rule!r} was expected"
        elif keyword == "enum":
            if value not in rule:
                yield (), f"{value!r} is not one of {rule!r}"
        elif keyword == "pattern":
            if is_text and not re.search(rule, value):
                yield (), f"{value!r} does not match {rule!r}"
        elif keyword == "minimum":
            if is_number and value < rule:
                yield (), f"{value!r} is less than the minimum of {rule!r}"
        elif keyword == "maximum":
            if is_number and value > rule:
                yield (), f"{value!r} is greater than the maximum of {rule!r}"
        elif keyword == "minProperties":
            if is_object and len(value) < rule:
                yield (), f"{value!r} should be non-empty"
        elif keyword == "required":
            if is_object:
                yield from (((), f"{name!r} is a required property") for name in rule if name not in value)
        elif keyword == "propertyNames":
            if is_object:
                for name in value:
                    yield from problems(name, rule, root)
        elif keyword == "properties":
            if is_object:
                for name in rule:
                    if name in value:
                        yield from _under(name, problems(value[name], rule[name], root))
        elif keyword == "additionalProperties":
            extra = [name for name in value if name not in known] if is_object else []
            if rule is False and extra:
                verb = "was" if len(extra) == 1 else "were"
                named = ", ".join(repr(name) for name in sorted(extra))
                yield (), f"Additional properties are not allowed ({named} {verb} unexpected)"
            elif rule:
                for name in extra:
                    yield from _under(name, problems(value[name], rule, root))
        else:
            raise ValueError(f"the schema uses a keyword this check does not know: {keyword!r}")


def _under(name: str, found: Iterator[Problem]) -> Iterator[Problem]:
    return (((name, *path), message) for path, message in found)
