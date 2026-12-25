"""Generate both wire-protocol mirrors from `schema/`, by filling in `templates/`.

    python protocol/generate.py            # (re)write both mirrors
    python protocol/generate.py --check    # exit 1 if either committed mirror is stale

Stdlib-only on purpose: this must run from a bare interpreter (≥ 3.9) so the
frontend build can invoke it without the sidecar venv existing yet.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable, Iterable
from itertools import groupby
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from parse import Command, Protocol, Shape, const_name  # noqa: E402
from schema import PROTOCOL  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = REPO_ROOT / "protocol" / "templates"
PY_OUT = REPO_ROOT / "sidecar" / "ephymeris_sidecar" / "wire" / "protocol.py"
TS_OUT = REPO_ROOT / "src" / "lib" / "ws" / "protocol.ts"

TS_PRIMITIVES = {
    "str": "string", "int": "number", "float": "number", "bool": "boolean", "any": "unknown", "null": "null",
}
TS_WIDTH = 98


def fill(template: str, **blocks: Any) -> str:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda match: str(blocks[match[1]]), text)


def table(entries: Iterable[Any], row: Callable[[Any], str]) -> str:
    return "\n".join(row(entry) for entry in entries)


def by_feature(commands: list[Command], comment: str, row: Callable[[Command], str]) -> str:
    groups = groupby(commands, key=lambda command: command.feature)
    return "\n\n".join(f"  {comment} {feature}\n{table(group, row)}" for feature, group in groups)


def emit_py(protocol: Protocol) -> str:
    def constant(entry: Any) -> str:
        return f'    {const_name(entry.name)}: Final = "{entry.name}"'

    return fill(
        "protocol.py.tmpl",
        version=protocol.version,
        commands=by_feature(protocol.commands, "  #", constant),
        events=table(protocol.events, constant),
        errors=table(protocol.errors, lambda e: f'    {e.name}: Final = "{e.name}"'),
        shapes=table(protocol.shapes, lambda s: f'    "{s.name}": {s.spec!r},'),
        command_args=table(protocol.commands, lambda c: f'    "{c.name}": {c.args!r},'),
        command_results=table(protocol.commands, lambda c: f'    "{c.name}": {c.result!r},'),
        event_data=table(protocol.events, lambda e: f'    "{e.name}": {e.data!r},'),
    )


def ts_type(spec: Any) -> str:
    if isinstance(spec, str):
        return TS_PRIMITIVES[spec]
    tag, inner = spec
    if tag == "lit":
        return " | ".join(f'"{value}"' for value in inner)
    if tag == "list":
        item = ts_type(inner)
        return f"Array<{item}>" if " " in item else f"{item}[]"
    if tag == "map":
        return f"Record<string, {ts_type(inner)}>"
    if tag == "union":
        # `int | float` is one `number`.
        return " | ".join(dict.fromkeys(ts_type(option) for option in inner))
    if tag == "ref":
        return inner
    return "{ " + "; ".join(ts_field(*field) for field in inner) + " }" if inner else "Record<string, never>"


def ts_field(name: str, spec: Any, optional: bool) -> str:
    return f"{name}{'?' if optional else ''}: {ts_type(spec)}"


def ts_doc(doc: Optional[str], indent: str = "") -> list[str]:
    if not doc:
        return []
    if len(doc) <= TS_WIDTH - 2 - len(indent):
        return [f"{indent}/** {doc} */"]
    lines = [f"{indent} *"]
    for word in doc.split():
        if len(lines[-1]) + len(word) + 1 > TS_WIDTH:
            lines.append(f"{indent} *")
        lines[-1] += f" {word}"
    return [f"{indent}/**", *lines, f"{indent} */"]


def ts_shape(shape: Shape) -> str:
    if shape.spec[0] != "obj":
        return "\n".join([*ts_doc(shape.doc), f"export type {shape.name} = {ts_type(shape.spec)};", ""])
    lines = [*ts_doc(shape.doc), f"export interface {shape.name} {{"]
    for field in shape.spec[1]:
        lines += [*ts_doc(shape.field_docs.get(field[0]), "  "), f"  {ts_field(*field)};"]
    return "\n".join([*lines, "}", ""])


def emit_ts(protocol: Protocol) -> str:
    def constant(entry: Any) -> str:
        return f'  {const_name(entry.name)}: "{entry.name}",'

    return fill(
        "protocol.ts.tmpl",
        version=protocol.version,
        commands=by_feature(protocol.commands, "//", constant),
        events=table(protocol.events, constant),
        errors=table(protocol.errors, lambda e: f'  {e.name}: "{e.name}",'),
        shapes=table(protocol.shapes, ts_shape).rstrip("\n"),
        command_args=table(protocol.commands, lambda c: f'  "{c.name}": {ts_type(c.args)};'),
        command_results=table(protocol.commands, lambda c: f'  "{c.name}": {ts_type(c.result)};'),
        event_data=table(protocol.events, lambda e: f'  "{e.name}": {ts_type(e.data)};'),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="verify the committed mirrors match the schema instead of writing"
    )
    check = parser.parse_args().check

    outputs = {PY_OUT: emit_py(PROTOCOL), TS_OUT: emit_ts(PROTOCOL)}
    if not check:
        for path, content in outputs.items():
            path.write_bytes(content.encode("utf-8"))
            print(f"wrote {path.relative_to(REPO_ROOT)}")
        return 0

    stale = [
        str(path.relative_to(REPO_ROOT)) for path, content in outputs.items()
        if not path.exists() or path.read_text(encoding="utf-8") != content
    ]
    if stale:
        print(
            f"stale generated mirror(s): {', '.join(stale)}\n"
            "run `npm run gen:protocol` (or `python protocol/generate.py`) and commit the result",
            file=sys.stderr,
        )
        return 1
    print("protocol mirrors are current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
