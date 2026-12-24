"""The session log: the commands."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..wire.commands import Handler, str_arg
from ..wire.protocol import Cmd
from ..wire.server import Args

if TYPE_CHECKING:
    from ..app import Application


async def logbook_cohort(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "cohortId")
    return await app.require_logbook().cohort(cohort_id)


async def logbook_open_flags(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "cohortId")
    return await app.require_logbook().open_flags(cohort_id)


async def logbook_add_note(app: Application, args: Args) -> dict[str, Any]:
    session_id = str_arg(args, "sessionId")
    return await app.require_logbook().add_note(session_id, args)


async def logbook_edit_note(app: Application, args: Args) -> dict[str, Any]:
    note_id = str_arg(args, "noteId")
    fields = {k: v for k, v in args.items() if k != "noteId"}
    return await app.require_logbook().edit_note(note_id, fields)


async def logbook_delete_note(app: Application, args: Args) -> dict[str, Any]:
    note_id = str_arg(args, "noteId")
    return await app.require_logbook().delete_note(note_id)


async def logbook_resolve_flag(app: Application, args: Args) -> dict[str, Any]:
    note_id = str_arg(args, "noteId")
    return await app.require_logbook().resolve_flag(
        note_id, args["resolved"], args.get("sessionId") or None
    )


async def logbook_set_session_log(app: Application, args: Args) -> dict[str, Any]:
    session_id = str_arg(args, "sessionId")
    fields = {k: args[k] for k in ("operator", "summary") if k in args}
    return await app.require_logbook().set_session_log(session_id, fields)


async def logbook_set_health(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "cohortId")
    animal_id = str_arg(args, "animalId")
    return await app.require_logbook().set_health(
        cohort_id, animal_id, args.get("date"), args.get("weightG"), args.get("baseline")
    )


HANDLERS: dict[str, Handler] = {
    Cmd.LOGBOOK_COHORT: logbook_cohort,
    Cmd.LOGBOOK_OPEN_FLAGS: logbook_open_flags,
    Cmd.LOGBOOK_ADD_NOTE: logbook_add_note,
    Cmd.LOGBOOK_EDIT_NOTE: logbook_edit_note,
    Cmd.LOGBOOK_DELETE_NOTE: logbook_delete_note,
    Cmd.LOGBOOK_RESOLVE_FLAG: logbook_resolve_flag,
    Cmd.LOGBOOK_SET_SESSION_LOG: logbook_set_session_log,
    Cmd.LOGBOOK_SET_HEALTH: logbook_set_health,
}
