"""Reads `protocol/schema/*.py` into a `Protocol`. The files are parsed, never run, so a payload may name
one declared later or in another file.

A type becomes the spec the sidecar's `validate()` walks: a primitive is its name, and anything else is
("lit", values), ("list", item), ("map", value), ("union", options), ("ref", shape) or
("obj", ((field, spec, optional), ...)).
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

PRIMITIVES = {"str": "str", "int": "int", "float": "float", "bool": "bool", "Any": "any"}


@dataclass(frozen=True)
class Shape:
    name: str
    spec: Any
    doc: Optional[str]
    field_docs: dict[str, Optional[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Command:
    name: str
    args: Any
    result: Any
    doc: Optional[str]
    feature: str


@dataclass(frozen=True)
class Event:
    name: str
    data: Any
    doc: Optional[str]


@dataclass(frozen=True)
class ErrorCode:
    name: str
    doc: Optional[str]


@dataclass
class Protocol:
    version: int
    shapes: list[Shape] = field(default_factory=list)
    commands: list[Command] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    errors: list[ErrorCode] = field(default_factory=list)


def const_name(wire_name: str) -> str:
    """`cohorts.setDataFolder` becomes `COHORTS_SET_DATA_FOLDER`."""
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", wire_name.replace(".", "_")).upper()


def _spec(node: ast.expr) -> Any:
    if isinstance(node, ast.Constant) and node.value is None:
        return "null"
    if isinstance(node, ast.Name):
        return PRIMITIVES.get(node.id) or ("ref", node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return ("union", tuple(_union_options(node)))
    if isinstance(node, ast.Dict):
        return _object((key.value, value) for key, value in zip(node.keys, node.values))
    if isinstance(node, ast.Subscript):
        generic = node.value.id
        if generic == "Literal":
            literal = ast.literal_eval(node.slice)
            return ("lit", literal if isinstance(literal, tuple) else (literal,))
        if generic == "list":
            return ("list", _spec(node.slice))
        if generic == "dict" and node.slice.elts[0].id == "str":
            return ("map", _spec(node.slice.elts[1]))
    raise SyntaxError(f"the wire has no type `{ast.unparse(node)}`")


def _union_options(node: ast.expr) -> Iterator[Any]:
    if isinstance(node, ast.BinOp):
        yield from _union_options(node.left)
        yield from _union_options(node.right)
    else:
        yield _spec(node)


def _object(fields: Iterator[tuple[str, ast.expr]]) -> Any:
    return ("obj", tuple(_field(name, node) for name, node in fields))


def _field(name: str, node: ast.expr) -> tuple[str, Any, bool]:
    """A trailing underscore is dropped, for a wire name that is a Python keyword (`from_`)."""
    optional = isinstance(node, ast.Subscript) and node.value.id == "NotRequired"
    return (name.rstrip("_"), _spec(node.slice if optional else node), optional)


def _with_docs(body: list[ast.stmt]) -> Iterator[tuple[ast.stmt, Optional[str]]]:
    """Each statement with the string written under it."""
    for statement, below in zip(body, [*body[1:], None]):
        if _text(statement) is None:
            yield statement, _text(below)


def _text(statement: Optional[ast.stmt]) -> Optional[str]:
    if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant):
        return " ".join(statement.value.value.split())
    return None


def _class_shape(node: ast.ClassDef) -> Shape:
    fields = [(s.target.id, s.annotation, doc) for s, doc in _with_docs(node.body) if isinstance(s, ast.AnnAssign)]
    return Shape(
        node.name,
        _object((name, annotation) for name, annotation, _ in fields),
        _text(node.body[0]),
        {name.rstrip("_"): doc for name, _, doc in fields},
    )


def _command(node: ast.FunctionDef, feature: str) -> Command:
    return Command(
        name=node.decorator_list[0].args[0].value,
        args=_object((arg.arg, arg.annotation) for arg in node.args.args),
        result=_spec(node.returns),
        doc=_text(node.body[0]),
        feature=feature,
    )


def _refs(spec: Any) -> Iterator[str]:
    if isinstance(spec, tuple):
        if spec[:1] == ("ref",):
            yield spec[1]
        elif spec[:1] != ("lit",):
            for part in spec:
                yield from _refs(part)


def _check_names(protocol: Protocol) -> None:
    for kind in ("shapes", "commands", "events", "errors"):
        names = [entry.name for entry in getattr(protocol, kind)]
        if twice := {name for name in names if names.count(name) > 1}:
            raise NameError(f"{kind} declared twice: {sorted(twice)}")
    used = [s.spec for s in protocol.shapes] + [e.data for e in protocol.events]
    used += [spec for c in protocol.commands for spec in (c.args, c.result)]
    if unknown := {name for spec in used for name in _refs(spec)} - {s.name for s in protocol.shapes}:
        raise NameError(f"undeclared shapes: {sorted(unknown)}")


def _add(protocol: Protocol, node: ast.stmt, doc: Optional[str], feature: str) -> None:
    if isinstance(node, ast.ClassDef):
        protocol.shapes.append(_class_shape(node))
    elif isinstance(node, ast.FunctionDef):
        protocol.commands.append(_command(node, feature))
    elif isinstance(node, ast.Assign):
        protocol.shapes.append(Shape(node.targets[0].id, _spec(node.value), doc))
    elif isinstance(node, ast.Expr) and node.value.func.id == "event":
        name, data = node.value.args
        protocol.events.append(Event(name.value, _spec(data), doc))
    elif isinstance(node, ast.Expr) and node.value.func.id == "error":
        protocol.errors.append(ErrorCode(node.value.args[0].value, doc))
    else:
        raise SyntaxError("not a payload, command, event or error")


def read(folder: Path, features: tuple[str, ...], version: int) -> Protocol:
    protocol = Protocol(version)
    for feature in features:
        path = folder / f"{feature}.py"
        for node, doc in _with_docs(ast.parse(path.read_text(encoding="utf-8"), str(path)).body):
            try:
                _add(protocol, node, doc, feature)
            except (SyntaxError, AttributeError) as error:
                raise SyntaxError(f"{path}:{node.lineno}: {error}") from error
    _check_names(protocol)
    return protocol
