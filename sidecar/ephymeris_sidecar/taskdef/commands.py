"""Tasks: the commands. Validation and file writes run off the event loop, which owns the serial ports."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from ..rig import definition as rig_definition
from ..rig import registry as rig_registry
from ..tasks import profile as task_profile
from ..wire.commands import Handler, str_arg
from ..wire.protocol import Cmd
from ..wire.server import Args
from . import store as taskdef_store
from . import generate
from . import transfer as task_transfer
from .model import TaskDefinition, TaskDefinitionError, TaskNameTaken, TaskNotFound, folder_key
from .validate import validate as validate_task

if TYPE_CHECKING:
    from ..app import Application


async def tasks_get_profile(app: Application, args: Args) -> dict[str, Any]:
    sketch_path = str_arg(args, "sketchPath")
    async with app.rig_definition.reading():
        # A malformed task.json is surfaced (`TaskProfileError`) so it can
        # be fixed; the sketch is otherwise treated as profile-less (bare
        # START, raw strobe log).
        profile = await asyncio.to_thread(task_profile.load_profile, sketch_path)
        return profile.to_json() if profile is not None else {"profile": None}


async def tasks_list(app: Application, _args: Args) -> dict[str, Any]:
    return {"tasks": await asyncio.to_thread(app.task_store.list_entries)}


async def tasks_get(app: Application, args: Args) -> dict[str, Any]:
    task_id = str_arg(args, "taskId")
    definition = await asyncio.to_thread(app.task_store.get, task_id)
    if definition is None:
        raise TaskNotFound(
            f"No task profile called {task_id!r} on this rig.",
            {"taskId": task_id},
        )
    diagnostics = await asyncio.to_thread(validate_task, definition)
    return {
        "definition": definition.to_json(),
        "diagnostics": [d.to_json() for d in diagnostics],
    }


async def tasks_preview(app: Application, args: Args) -> dict[str, Any]:
    definition = definition_arg(args)
    async with app.preview_gate:
        return await asyncio.to_thread(preview_payload, definition)


def preview_payload(definition: TaskDefinition) -> dict[str, Any]:
    """Compile without writing."""
    diagnostics = validate_task(definition)
    profile = generate.build_profile(definition)
    # The same profile compiled with the overrides stripped. Two compiles
    # rather than one because "what does this profile PIN" is not derivable
    # from the merged result: a value equal to the catalogue's is
    # indistinguishable from one that was never set, and storing it would
    # freeze the field against a later correction.
    bare = generate.build_profile(replace(definition, params={}))
    return {
        "diagnostics": [d.to_json() for d in diagnostics],
        "profile": profile.to_json(),
        "catalogueDefaults": {f.metadata_key: f.default for f in bare.config},
    }


async def tasks_save(app: Application, args: Args) -> dict[str, Any]:
    definition = definition_arg(args)
    async with app.rig_definition.writing(rig_definition.TASKS_IN_USE):
        # Checked inside the write, so two saves racing on one name cannot
        # both pass.
        #
        # A generated sketch and a bundled one sharing a name makes the
        # picker ambiguous and the flash a coin flip, so this is refused
        # rather than reported: it is the one problem saving cannot leave
        # for later.
        collision = app.sketches.bundled_named(definition.name)
        if collision is not None:
            raise TaskNameTaken(
                f"A sketch that ships with Ephymeris is already called "
                f"{definition.name!r}. Give this task another name.",
                {"sketchPath": collision.path},
            )
        # Two saved tasks sharing a name share a sketch folder: saving one
        # overwrites the other's firmware and deleting either removes both.
        # Duplicating a task makes this the easy mistake, so it is refused
        # too. Compared as Windows compares folder names (`folder_key`),
        # since the lab machines' filesystem is case-insensitive and drops
        # a trailing dot or space. A stored task that no longer reads still
        # holds its folder, so it is counted too.
        twin = next(
            (e for e in await asyncio.to_thread(app.task_store.list_entries)
             if e["id"] != definition.id
             and folder_key(str(e["name"])) == folder_key(definition.name)),
            None,
        )
        if twin is not None:
            raise TaskNameTaken(
                f"Another task is already called {twin['name']!r}. "
                "Give this task another name.",
                {"taskId": twin["id"]},
            )

        diagnostics = await asyncio.to_thread(app.task_store.save, definition)
        # The folder is a sketch from this moment, so the library must be
        # rescanned before anyone can flash it. The rescan publishes
        # `sketches.updated`; the task list rides alongside it.
        await app.sketches.rescan()
        await app.broadcast_tasks()

        entry = next(
            (e for e in app.task_store.list_entries() if e["id"] == definition.id), None
        )
        sketch_dir = app.task_store.sketch_dir(definition)
    return {
        "entry": entry,
        "diagnostics": diagnostics,
        "sketchPath": str(sketch_dir) if sketch_dir.is_dir() else None,
    }


async def tasks_delete(app: Application, args: Args) -> dict[str, Any]:
    task_id = str_arg(args, "taskId")
    async with app.rig_definition.writing(rig_definition.TASKS_IN_USE):
        deleted = await asyncio.to_thread(app.task_store.delete, task_id)
        if deleted:
            await app.sketches.rescan()
            await app.broadcast_tasks()
    return {"deleted": deleted}


async def tasks_export(app: Application, args: Args) -> dict[str, Any]:
    task_id = str_arg(args, "taskId")

    def export() -> dict[str, Any]:
        problem = app.rig_definition.wiring_problem()
        if problem:
            raise rig_definition.WiringNotLoaded(problem)
        document = app.task_store.document(task_id)
        # Unreadable as a definition is unreadable: a stored file this
        # build cannot parse is not a task it can describe.
        if not isinstance(document, dict) or app.task_store.get(task_id) is None:
            raise TaskNotFound(
                f"No readable task profile called {task_id!r} on this rig.",
                {"taskId": task_id},
            )
        return task_transfer.export_document(
            document, rig_registry.channels(), rig_registry.vocabulary()
        )

    exported = await asyncio.to_thread(export)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    return {"document": exported, "filename": f"task-{task_id}-{stamp}.json"}


async def tasks_import(app: Application, args: Args) -> dict[str, Any]:
    document = args["document"]
    if not args["apply"]:
        plan = await asyncio.to_thread(plan_task_import, app, document)
        return {"plan": plan.to_json(), "applied": False}
    async with app.rig_definition.writing(rig_definition.TASKS_IN_USE):
        # Planned again inside the write: a task saved, or a wiring
        # changed, since the dialog's plan is judged here.
        plan = await asyncio.to_thread(plan_task_import, app, document)
        if plan.conflicts:
            raise task_transfer.TaskImportConflict(plan.conflicts)
        if plan.identical:
            return {"plan": plan.to_json(), "applied": False}
        if plan.replaces and not args.get("confirm"):
            raise task_transfer.TaskImportReplaces(
                f"{plan.replaces_name or plan.task_id!r} is saved here under this task's "
                f"id, {plan.task_id!r}"
                + (", and its file will not read" if plan.replaces_unreadable else "")
                + ". Importing replaces it; confirm to go ahead."
            )
        # Verbatim: fields this build does not know are kept.
        await asyncio.to_thread(app.task_store.save_document, plan.definition)
        await app.sketches.rescan()
        await app.broadcast_tasks()
    return {"plan": plan.to_json(), "applied": True}


def plan_task_import(app: Application, document: Any) -> task_transfer.ImportPlan:
    problem = app.rig_definition.wiring_problem()
    if problem:
        raise rig_definition.WiringNotLoaded(problem)
    return task_transfer.plan_import(
        document,
        channels=rig_registry.channels(),
        vocabulary=rig_registry.vocabulary(),
        tasks=app.task_store,
        bundled_named=app.sketches.bundled_named,
    )


def definition_arg(args: Args) -> TaskDefinition:
    """`TASK_INVALID` is for a document that is not a definition.

    A well-formed definition describing an impossible task — a channel this
    rig lacks, a reward line serving the wrong well — is NOT this. It is a
    successful reply carrying located diagnostics, exactly as a wiring
    document is.
    """
    raw = args["definition"]
    if not isinstance(raw, dict):
        raise TaskDefinitionError("`definition` must be an object.")
    if len(json.dumps(raw).encode()) > taskdef_store.MAX_DEFINITION_BYTES:
        raise TaskDefinitionError(
            f"The definition is over "
            f"{taskdef_store.MAX_DEFINITION_BYTES // 1024} KB — that is not a task.",
        )
    # A `TaskDefinitionError` for anything else that makes it not one.
    return TaskDefinition.from_json(raw)


HANDLERS: dict[str, Handler] = {
    Cmd.TASKS_GET_PROFILE: tasks_get_profile,
    Cmd.TASKS_LIST: tasks_list,
    Cmd.TASKS_GET: tasks_get,
    Cmd.TASKS_PREVIEW: tasks_preview,
    Cmd.TASKS_SAVE: tasks_save,
    Cmd.TASKS_DELETE: tasks_delete,
    Cmd.TASKS_EXPORT: tasks_export,
    Cmd.TASKS_IMPORT: tasks_import,
}
