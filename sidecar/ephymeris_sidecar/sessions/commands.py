"""Prefixes, sessions and running boxes: the commands."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..cohorts import folders, relocate
from ..sketches.library import refuse_decode_only
from ..wire.commands import BadArgument, Handler, box_arg, boxes_arg, str_arg
from ..wire.protocol import Cmd, Evt
from ..wire.server import Args
from .lifecycle import MappingEntry, SessionNotReady, SessionRefused
from .paths import resolve_session_folder

if TYPE_CHECKING:
    from ..app import Application


async def prefixes_list(app: Application, _args: Args) -> dict[str, Any]:
    return await app.prefixes_payload()


async def prefixes_create(app: Application, args: Args) -> dict[str, Any]:
    prefix = await asyncio.to_thread(app.sessions.create_prefix, args["name"].strip())
    await app.server.publish(Evt.PREFIXES_UPDATED)
    return {"prefix": prefix.to_json()}


async def prefixes_delete(app: Application, args: Args) -> dict[str, Any]:
    prefix_id = str_arg(args, "id")
    await asyncio.to_thread(app.sessions.delete_prefix, prefix_id)
    await app.server.publish(Evt.PREFIXES_UPDATED)
    return {"deleted": True}


async def sessions_suggest_number(app: Application, args: Args) -> dict[str, Any]:
    prefix_id = str_arg(args, "prefixId")
    suggestion = await asyncio.to_thread(
        app.sessions.suggest_session_number, prefix_id
    )
    same_day = await asyncio.to_thread(
        app.sessions.session_numbers_on, prefix_id, datetime.now().date().isoformat()
    )
    return {"suggestion": suggestion, "sameDayNumbers": same_day}


async def sessions_create(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "cohortId")
    prefix_id = str_arg(args, "prefixId")
    session_number = args["sessionNumber"].strip()
    if not session_number:
        raise SessionRefused("A session number is required.")
    duration = args.get("durationMinutes")
    if duration is not None and duration <= 0:
        raise SessionRefused(
            "durationMinutes must be a positive whole number of minutes.",
        )

    cohort = await asyncio.to_thread(app.cohorts.get, cohort_id)

    # Readiness (`ARCHITECTURE.md#configuration`): an animal to run.
    if not cohort.animals:
        raise SessionNotReady(
            "This cohort has no animals yet.",
        )

    prefix = await asyncio.to_thread(app.sessions.get_prefix, prefix_id)
    if prefix is None:
        raise SessionRefused("Unknown session prefix.")

    # The folder would be made at the old place while the records move to
    # the new one (`DATA.md#data-folder`).
    if await asyncio.to_thread(relocate.moving, app.db, cohort_id):
        raise SessionRefused(
            "This cohort's data folder is being moved. Set up the session once it finishes.",
        )

    when = datetime.now()
    folder = resolve_session_folder(
        cohort.data_folder, prefix.name, session_number, when
    )
    try:
        await asyncio.to_thread(folders.ensure_folder, folder)
    except Exception as exc:  # noqa: BLE001
        raise SessionRefused(
            f"Couldn't create the session folder: {exc}"
        ) from exc

    session = await asyncio.to_thread(
        app.sessions.create_session,
        cohort_id,
        prefix,
        session_number,
        when.date().isoformat(),
        str(folder),
        duration,
        args.get("recording") is True,
    )
    await app.require_lifecycle().announce()
    return {"session": session.to_json()}


async def sessions_abandon(app: Application, args: Args) -> dict[str, Any]:
    session_id = str_arg(args, "sessionId")
    session = await app.require_lifecycle().abandon(session_id)
    return {"session": session.to_json()}


async def sessions_confirm_mapping(app: Application, args: Args) -> dict[str, Any]:
    session_id = str_arg(args, "sessionId")
    entries = [
        MappingEntry(
            box=entry["box"],
            animal_id=entry["animalId"],
            sketch_path=entry["sketchPath"],
            config=entry["config"],
        )
        for entry in args["boxes"]
    ]
    for entry in entries:
        refuse_decode_only(app.sketches, entry.sketch_path, entry.box)
    await app.require_lifecycle().confirm_mapping(session_id, entries)
    return {"ok": True}


async def sessions_status(app: Application, args: Args) -> dict[str, Any]:
    session_id = str_arg(args, "sessionId")
    return await app.require_lifecycle().status(session_id)


async def sessions_active(app: Application, _args: Args) -> dict[str, Any]:
    return await app.require_lifecycle().active()


async def sessions_flash(app: Application, args: Args) -> dict[str, Any]:
    session_id = str_arg(args, "sessionId")
    boxes = boxes_arg(args)
    if not boxes:
        raise BadArgument("`boxes` must name at least one box")
    await app.require_lifecycle().flash(session_id, boxes)
    flashes = app.require_flashes()
    await flashes.publish()
    return flashes.status()


async def sessions_start_all(app: Application, args: Args) -> dict[str, Any]:
    session_id = str_arg(args, "sessionId")
    session = await app.require_lifecycle().start_all(session_id)
    return {"session": session.to_json()}


async def sessions_end_round(app: Application, args: Args) -> dict[str, Any]:
    """End the round and wait between rounds (`ARCHITECTURE.md#between-rounds`)."""
    session_id = str_arg(args, "sessionId")
    session = await app.require_lifecycle().end_round(session_id)
    return {"session": session.to_json()}


async def sessions_resume(app: Application, args: Args) -> dict[str, Any]:
    """Continue one of today's sessions with another round
    (`DATA.md#continuing-between-rounds`)."""
    session_id = str_arg(args, "sessionId")
    session = await app.require_lifecycle().resume(session_id)
    return {"session": session.to_json()}


async def sessions_end(app: Application, args: Args) -> dict[str, Any]:
    session_id = str_arg(args, "sessionId")
    session = await app.require_lifecycle().end(session_id)
    return {"session": session.to_json()}


async def port_start_session(app: Application, args: Args) -> dict[str, Any]:
    box = box_arg(args)
    await app.require_lifecycle().start_box(box)
    return {"state": app.require_ports().handler(box).state.value}


async def port_stop_session(app: Application, args: Args) -> dict[str, Any]:
    box = box_arg(args)
    app.require_lifecycle().stop_box(box)
    return {"state": app.require_ports().handler(box).state.value}


HANDLERS: dict[str, Handler] = {
    Cmd.PREFIXES_LIST: prefixes_list,
    Cmd.PREFIXES_CREATE: prefixes_create,
    Cmd.PREFIXES_DELETE: prefixes_delete,
    Cmd.SESSIONS_SUGGEST_NUMBER: sessions_suggest_number,
    Cmd.SESSIONS_CREATE: sessions_create,
    Cmd.SESSIONS_ABANDON: sessions_abandon,
    Cmd.SESSIONS_CONFIRM_MAPPING: sessions_confirm_mapping,
    Cmd.SESSIONS_STATUS: sessions_status,
    Cmd.SESSIONS_ACTIVE: sessions_active,
    Cmd.SESSIONS_FLASH: sessions_flash,
    Cmd.SESSIONS_START_ALL: sessions_start_all,
    Cmd.SESSIONS_END_ROUND: sessions_end_round,
    Cmd.SESSIONS_RESUME: sessions_resume,
    Cmd.SESSIONS_END: sessions_end,
    Cmd.PORT_START_SESSION: port_start_session,
    Cmd.PORT_STOP_SESSION: port_stop_session,
}
