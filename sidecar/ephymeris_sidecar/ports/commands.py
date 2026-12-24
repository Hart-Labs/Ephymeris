"""Ports and flashing: the commands."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from ..rig.definition import WiringNotLoaded
from ..sketches.library import SketchUnknown, refuse_decode_only
from ..tasks import profile as task_profile
from ..tasks.start_command import build_start_command
from ..wire.commands import BadArgument, Handler, box_arg, boxes_arg
from ..wire.protocol import Cmd, Evt, event
from ..wire.server import Args
from .flashing import FlashJob
from .handler import DEFAULT_LINE_ENDING

if TYPE_CHECKING:
    from ..app import Application


async def passthrough_open(app: Application, args: Args) -> dict[str, Any]:
    state = app.require_ports().open_passthrough(box_arg(args), args.get("baud"))
    return {"state": state.value}


async def passthrough_close(app: Application, args: Args) -> dict[str, Any]:
    box = box_arg(args)
    state = app.require_ports().close_passthrough(box)
    return {"state": state.value}


async def port_send(app: Application, args: Args) -> dict[str, Any]:
    written = app.require_ports().send(
        box_arg(args), args["text"], args.get("lineEnding", DEFAULT_LINE_ENDING)
    )
    return {"bytesWritten": written}


async def port_send_start(app: Application, args: Args) -> dict[str, Any]:
    """Start a behaviour sketch by hand from the Debug console.

    The block is built here rather than in the client for the reason a
    session's is: `build_start_command` is the one place that knows the
    profile's wire keys and the firmware's line cap, and a `SET` line the
    board silently truncates is the failure this whole path exists to avoid.
    The board's `PARAMS` reply is held against what was sent, as a session's
    is, before the bare `START` goes out.
    """
    box = box_arg(args)
    path = args["sketchPath"]
    # The profile is read from a generated folder a rig definition write
    # would rebuild (`TASKS.md#the-rig-definition`).
    async with app.rig_definition.reading():
        sketch = app.sketches.find(path)
        if sketch is None:
            raise SketchUnknown(
                "That sketch isn't in the sketch library — refresh the list and "
                "flash it again.",
                {"sketchPath": path},
            )
        refuse_decode_only(app.sketches, path)
        try:
            profile = await asyncio.to_thread(task_profile.load_profile, sketch.path)
        except task_profile.TaskProfileError:
            profile = None  # profile-less: bare START, as in a session
        # A `TaskProfileError` here is a parameter that cannot be sent as
        # written: a wrong-type value, or one over the firmware's cap.
        command = build_start_command(profile, args.get("config", {}))
        # Off the loop: each `SET` line waits for the board's `PARAMS`.
        written = await asyncio.to_thread(app.require_ports().send_start, box, command)
    # Armed only once the line is really on the wire, and only here: this is
    # the one moment the sidecar knows which profile the strobes that follow
    # should be scored against (`ports/debug_run.py`).
    await app.server.broadcast(
        event(Evt.PORT_TELEMETRY, app.debug_runs.arm(box, profile))
    )
    return {"command": "START", "bytesWritten": written}


async def flash_enqueue(app: Application, args: Args) -> dict[str, Any]:
    """Queue a Debug Mode flash of one sketch onto these boxes."""
    flashes = app.require_flashes()
    boxes = boxes_arg(args)
    if not boxes:
        raise BadArgument("`boxes` must name at least one box")
    path = args["sketchPath"]
    baud = args.get("baud")
    if (problem := app.rig_definition.wiring_problem()) is not None:
        # Every sketch here is built on the pins in force, the shipped ones
        # meanwhile (`ARCHITECTURE.md#unloaded-wiring-holds-it`).
        raise WiringNotLoaded(problem)
    # Only a discovered sketch is flashable (`TASKS.md#sketch-library`) —
    # enforced here, not just by the picker only listing discovered
    # sketches, and again when the job runs.
    if app.sketches.find(path) is None:
        raise SketchUnknown(
            "That sketch isn't in the sketch library — "
            "refresh the list and pick again.",
            {"sketchPath": path},
        )
    refuse_decode_only(app.sketches, path)
    # With a baud the box ends in a console, whichever state it started
    # in: someone who has just put a sketch on a board wants to talk to it,
    # and a flash from IDLE would otherwise land with nothing on screen.
    flashes.submit(
        FlashJob(box=box, origin="debug", prepare=lambda path=path: path, sketch_path=path, baud=baud)
        for box in boxes
    )
    # Before the reply: a client reading its store on the reply finds its
    # own jobs there, not the last flash's outcome.
    await flashes.publish()
    return flashes.status()


async def flash_cancel(app: Application, args: Args) -> dict[str, Any]:
    flashes = app.require_flashes()
    flashes.cancel(origins=("session", "debug"), boxes=boxes_arg(args))
    await flashes.publish()
    return flashes.status()


async def flash_status(app: Application, _args: Args) -> dict[str, Any]:
    return app.require_flashes().status()


async def port_reset(app: Application, args: Args) -> dict[str, Any]:
    box = box_arg(args)
    state, resumed = await app.require_ports().reset(box)
    return {"state": state.value, "resumedPassthrough": resumed}


async def port_error_ack(app: Application, args: Args) -> dict[str, Any]:
    box = box_arg(args)
    state = app.require_ports().acknowledge_error(box)
    return {"state": state.value}


HANDLERS: dict[str, Handler] = {
    Cmd.PORT_PASSTHROUGH_OPEN: passthrough_open,
    Cmd.PORT_PASSTHROUGH_CLOSE: passthrough_close,
    Cmd.PORT_SEND: port_send,
    Cmd.PORT_SEND_START: port_send_start,
    Cmd.FLASH_ENQUEUE: flash_enqueue,
    Cmd.FLASH_CANCEL: flash_cancel,
    Cmd.FLASH_STATUS: flash_status,
    Cmd.PORT_RESET: port_reset,
    Cmd.PORT_ERROR_ACK: port_error_ack,
}
