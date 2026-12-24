"""What every feature's `commands.py` shares: reading a checked argument, and the refusals no one feature owns."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from ..settings import BOX_COUNT
from .server import Args

if TYPE_CHECKING:
    from ..app import Application

Handler = Callable[["Application", Args], Awaitable[dict[str, Any]]]


class BadArgument(Exception):
    """An argument of the right shape and an impossible value."""


class NotRunning(Exception):
    """A command reached a subsystem before `Application.start` built it."""


def str_arg(args: Args, key: str) -> str:
    """A string the schema has checked, which must not also be blank."""
    value = args[key]
    if not value.strip():
        raise BadArgument(f"`{key}` must be a non-empty string")
    return value


def box_arg(args: Args) -> int:
    """`box`, which the schema has made an int, as a box number."""
    box = args["box"]
    if not 1 <= box <= BOX_COUNT:
        raise BadArgument(f"`box` must be a box number 1–{BOX_COUNT}")
    return box


def boxes_arg(args: Args) -> list[int] | None:
    """An optional `boxes` list, in the order sent, without repeats."""
    boxes = args.get("boxes")
    if boxes is None:
        return None
    if any(not 1 <= b <= BOX_COUNT for b in boxes):
        raise BadArgument(f"`boxes` must be a list of box numbers 1–{BOX_COUNT}")
    return list(dict.fromkeys(boxes))
