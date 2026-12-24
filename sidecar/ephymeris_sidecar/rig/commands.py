"""Rig wiring: the commands. Validation and file writes run off the event loop, which owns the serial ports."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Any

from ..wire.commands import Handler
from ..wire.protocol import Cmd
from ..wire.server import Args
from . import definition as rig_definition
from . import wiring_service
from . import wiring_store
from .wiring_store import NotAWiringDocument

if TYPE_CHECKING:
    from ..app import Application


async def hardware_get(app: Application, _args: Args) -> dict[str, Any]:
    return await asyncio.to_thread(
        wiring_service.document_payload,
        app.hardware_store,
        in_force=app.rig_definition.in_force(),
    )


async def hardware_preview(app: Application, args: Args) -> dict[str, Any]:
    document = rig_document_arg(args)

    def preview() -> dict[str, Any]:
        breaks = rig_definition.impact_of(app.task_store, wiring=document)
        return wiring_service.preview_payload(
            app.hardware_store,
            document,
            breaks,
            in_force=app.rig_definition.in_force(),
            confirmed_pins=bool(args.get("confirmedPins")),
        )

    async with app.preview_gate:
        return await asyncio.to_thread(preview)


async def hardware_save(app: Application, args: Args) -> dict[str, Any]:
    document = rig_document_arg(args)
    # EVERY GENERATED SKETCH IS STALE once this lands -- the rebuild inside
    # the write is what makes "a pin change applies to everything" true
    # rather than a claim.
    return await app.rig_definition.save_wiring(
        document, confirm=args["confirm"], confirmed_pins=bool(args.get("confirmedPins"))
    )


async def hardware_reset(app: Application, _args: Args) -> dict[str, Any]:
    # A wiring change like any other -- see `_hardware_save`.
    return await app.rig_definition.reset_wiring()


async def hardware_export_channel_set(app: Application, _args: Args) -> dict[str, Any]:
    return await asyncio.to_thread(app.rig_definition.export_channel_set)


async def hardware_import_channel_set(app: Application, args: Args) -> dict[str, Any]:
    # A rig definition write when applied (`TASKS.md#moving-the-channel-set-between-machines`).
    return await app.rig_definition.import_channel_set(
        args["document"],
        apply=args["apply"],
        confirm=bool(args.get("confirm")),
        pins=args.get("pins"),
    )


def rig_document_arg(args: Args) -> dict[str, Any]:
    """`RIG_INVALID` is for a document that is not a document.

    A well-formed document describing an impossible box is NOT this -- it
    is a successful reply carrying located problems.
    """
    document = args["document"]
    if not isinstance(document, dict):
        raise NotAWiringDocument("`document` must be an object.")
    if len(json.dumps(document).encode()) > wiring_store.MAX_RIG_BYTES:
        raise NotAWiringDocument(
            f"The document is over {wiring_store.MAX_RIG_BYTES // 1024} KB — "
            "that is not a pin map.",
        )
    return document


HANDLERS: dict[str, Handler] = {
    Cmd.HARDWARE_GET: hardware_get,
    Cmd.HARDWARE_PREVIEW: hardware_preview,
    Cmd.HARDWARE_SAVE: hardware_save,
    Cmd.HARDWARE_RESET: hardware_reset,
    Cmd.HARDWARE_EXPORT_CHANNEL_SET: hardware_export_channel_set,
    Cmd.HARDWARE_IMPORT_CHANNEL_SET: hardware_import_channel_set,
}
