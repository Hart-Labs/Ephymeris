"""The sketch library: the commands."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..wire.commands import Handler
from ..wire.protocol import Cmd
from ..wire.server import Args

if TYPE_CHECKING:
    from ..app import Application


async def sketches_refresh(app: Application, _args: Args) -> dict[str, Any]:
    async with app.rig_definition.reading():
        await app.sketches.rescan()
        return app.sketches.current.to_json()


HANDLERS: dict[str, Handler] = {
    Cmd.SKETCHES_REFRESH: sketches_refresh,
}
