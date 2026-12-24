"""The box utility: the commands."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..wire.commands import Handler, box_arg
from ..wire.protocol import Cmd
from ..wire.server import Args

if TYPE_CHECKING:
    from ..app import Application


async def utility_ensure(app: Application, args: Args) -> dict[str, Any]:
    """Schedule a baseline restore and return the picture as it stands.

    Deliberately doesn't await the flashing: six boxes take minutes, and
    the client watches `utility.updated` instead of holding a reply open.
    """
    utility = app.require_utility()
    targets = args.get("boxes")
    # Arriving over the wire means a person asked: that is what releases a
    # Debug Mode pin. The automatic triggers call `ensure` directly.
    utility.unpin(targets)
    utility.ensure(targets, force=args.get("force") is True)
    return utility.status()


async def utility_identify(app: Application, args: Args) -> dict[str, Any]:
    delivered, state = await app.require_utility().identify(box_arg(args), args["on"])
    return {"delivered": delivered, "state": state}


HANDLERS: dict[str, Handler] = {
    Cmd.UTILITY_ENSURE: utility_ensure,
    Cmd.UTILITY_IDENTIFY: utility_identify,
}
