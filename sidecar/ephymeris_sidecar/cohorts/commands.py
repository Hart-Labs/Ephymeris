"""Cohorts: the commands."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..wire.commands import BadArgument, Handler, str_arg
from ..wire.protocol import Cmd
from ..wire.server import Args
from . import folders
from .move import MoveRequest

if TYPE_CHECKING:
    from ..app import Application

log = logging.getLogger(__name__)


async def cohorts_list(app: Application, _args: Args) -> dict[str, Any]:
    return await app.cohorts_payload()


async def cohorts_get(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "id")
    cohort = await asyncio.to_thread(app.cohorts.get, cohort_id)
    return {"cohort": cohort.to_json()}


async def cohorts_create(app: Application, args: Args) -> dict[str, Any]:
    name = str(args.get("name") or "").strip()
    override = args.get("dataFolder")

    # `DATA.md#data-folder`: an explicit folder wins; otherwise derive
    # one from the
    # configured data directory, suffixing until the path is unused.
    # Resolving is side-effect free — nothing is created yet.
    if isinstance(override, str) and override.strip():
        target = Path(override.strip()).expanduser()
    else:
        target = await asyncio.to_thread(
            folders.resolve_default_folder, app.settings.data_directory, name
        )

    # The record goes in first so a duplicate name fails *before* any
    # directory is made — otherwise a rejected create would litter the
    # user's data directory with orphaned folders. The roster rides
    # along when the editor has one, making creation a single call
    # rather than a create plus a patch that could fail on its own.
    cohort = await asyncio.to_thread(
        app.cohorts.create,
        name,
        str(target),
        args.get("animals"),
    )
    try:
        await asyncio.to_thread(folders.ensure_folder, target)
    except Exception:
        # Roll back rather than leave a cohort pointing at a folder
        # that couldn't be created.
        await asyncio.to_thread(app.cohorts.purge, cohort.id)
        raise

    log.info("cohort created: %s at %s", cohort.name, cohort.data_folder)
    await app.broadcast_cohorts()
    return {"cohort": cohort.to_json()}


async def cohorts_update(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "id")
    cohort = await asyncio.to_thread(app.cohorts.update, cohort_id, args["patch"])
    await app.broadcast_cohorts()
    return {"cohort": cohort.to_json()}


async def cohorts_archive(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "id")
    cohort = await asyncio.to_thread(app.cohorts.archive, cohort_id)
    await app.broadcast_cohorts()
    return {"cohort": cohort.to_json()}


async def cohorts_restore(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "id")
    cohort = await asyncio.to_thread(app.cohorts.restore, cohort_id)
    await app.broadcast_cohorts()
    return {"cohort": cohort.to_json()}


async def cohorts_delete(app: Application, args: Args) -> dict[str, Any]:
    """Permanent delete (`DATA.md#archive-and-delete`). Removes bookkeeping
    only, never data files."""
    cohort_id = str_arg(args, "id")
    if args.get("confirm") is not True:
        raise BadArgument(
            "Permanent delete requires `confirm: true`."
        )
    await asyncio.to_thread(app.cohorts.delete, cohort_id)
    log.info("cohort deleted: %s (data folder left on disk)", cohort_id)
    await app.broadcast_cohorts()
    return {"deleted": True}


async def cohorts_set_data_folder(app: Application, args: Args) -> dict[str, Any]:
    """The explicit relocate (`DATA.md#data-folder`). Moving the contents
    moves the records' paths with them, so it waits for an idle rig: a
    session writing into the folder would be writing into one that moves."""
    cohort_id = str_arg(args, "id")
    path = str_arg(args, "path")
    move_existing = args.get("moveExisting") is True
    await app.require_archive().relocate(cohort_id, path, move_existing)
    cohort = await asyncio.to_thread(app.cohorts.get, cohort_id)
    return {"cohort": cohort.to_json()}


async def cohorts_move_animals(app: Application, args: Args) -> dict[str, Any]:
    """Move animals, their files and their history to another cohort
    (`DATA.md#moving-animals-between-cohorts`). `apply` false is a preview.

    Refused while the rig is in use anywhere, not just in these cohorts:
    copying an archive competes with the write-ahead log's per-strobe
    fsync, and one session runs at a time app-wide.
    """
    request = MoveRequest(
        source_id=str_arg(args, "cohortId"),
        animal_ids=args["animalIds"],
        dest_id=str_arg(args, "destinationCohortId"),
    )
    return await app.require_archive().move_animals(
        request, apply=args.get("apply") is True
    )


HANDLERS: dict[str, Handler] = {
    Cmd.COHORTS_LIST: cohorts_list,
    Cmd.COHORTS_GET: cohorts_get,
    Cmd.COHORTS_CREATE: cohorts_create,
    Cmd.COHORTS_UPDATE: cohorts_update,
    Cmd.COHORTS_ARCHIVE: cohorts_archive,
    Cmd.COHORTS_RESTORE: cohorts_restore,
    Cmd.COHORTS_DELETE: cohorts_delete,
    Cmd.COHORTS_SET_DATA_FOLDER: cohorts_set_data_folder,
    Cmd.COHORTS_MOVE_ANIMALS: cohorts_move_animals,
}
