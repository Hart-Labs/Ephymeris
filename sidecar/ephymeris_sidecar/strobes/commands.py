"""The strobe vocabulary: the commands."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..wire.commands import Handler
from ..wire.protocol import Cmd
from ..wire.server import Args

if TYPE_CHECKING:
    from ..app import Application


async def strobes_get(app: Application, _args: Args) -> dict[str, Any]:
    return await app.vocabulary.vocabulary()


async def strobes_usage(app: Application, args: Args) -> dict[str, Any]:
    return await app.vocabulary.usage(args["name"], scan=args.get("scan") is True)


async def strobes_add(app: Application, args: Args) -> dict[str, Any]:
    return await app.vocabulary.add(
        args["name"], args["code"],
        rationale=args["rationale"], emitted_on=args.get("emittedOn", ""),
    )


async def strobes_edit(app: Application, args: Args) -> dict[str, Any]:
    return await app.vocabulary.edit(
        args["name"], rationale=args["rationale"], emitted_on=args.get("emittedOn", "")
    )


async def strobes_retire(app: Application, args: Args) -> dict[str, Any]:
    return await app.vocabulary.retire(args["name"], confirm=args["confirm"])


async def strobes_reinstate(app: Application, args: Args) -> dict[str, Any]:
    return await app.vocabulary.reinstate(args["name"])


async def strobes_remove(app: Application, args: Args) -> dict[str, Any]:
    return await app.vocabulary.remove(args["name"], confirm=args["confirm"])


async def strobes_export(app: Application, _args: Args) -> dict[str, Any]:
    return await app.vocabulary.export()


async def strobes_import(app: Application, args: Args) -> dict[str, Any]:
    return await app.vocabulary.import_(args["document"], apply=args["apply"])


HANDLERS: dict[str, Handler] = {
    Cmd.STROBES_GET: strobes_get,
    Cmd.STROBES_USAGE: strobes_usage,
    Cmd.STROBES_ADD: strobes_add,
    Cmd.STROBES_EDIT: strobes_edit,
    Cmd.STROBES_RETIRE: strobes_retire,
    Cmd.STROBES_REINSTATE: strobes_reinstate,
    Cmd.STROBES_REMOVE: strobes_remove,
    Cmd.STROBES_EXPORT: strobes_export,
    Cmd.STROBES_IMPORT: strobes_import,
}
