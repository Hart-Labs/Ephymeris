"""Intan recording: the commands."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from ..analytics import reader as analytics_reader
from ..sessions import run_document
from ..sessions.lifecycle import SessionRefused
from ..wire.commands import BadArgument, Handler, box_arg, str_arg
from ..wire.protocol import Cmd
from ..wire.server import Args
from . import probemap as intan_probemap
from .impedance_store import Measurement
from .offline import NotRecorded, psth_view
from .service import channel_name

if TYPE_CHECKING:
    from ..app import Application


async def intan_status(app: Application, _args: Args) -> dict[str, Any]:
    return app.require_intan().status_json()


async def intan_connect(app: Application, _args: Args) -> dict[str, Any]:
    intan = app.require_intan()
    await intan.connect()
    return intan.status_json()


async def intan_disconnect(app: Application, _args: Args) -> dict[str, Any]:
    intan = app.require_intan()
    await intan.disconnect()
    return intan.status_json()


async def intan_configure(app: Application, args: Args) -> dict[str, Any]:
    intan = app.require_intan()
    session_id = str_arg(args, "sessionId")
    config = args["config"]
    session = await asyncio.to_thread(app.sessions.get_session, session_id)
    cohort = await asyncio.to_thread(app.cohorts.get, session.cohort_id)
    if session.recording is None:
        raise SessionRefused("That session is not a recording.")

    rows = config.get("boxes") or []
    # A box the held mapping lacks would reach RHX with no animal.
    lifecycle = app.require_lifecycle()
    mapped = lifecycle.mapped_boxes(session_id, (b["box"] for b in rows))
    # `<prefix>_<number>_<date>_<animal>-<animal>…`, the recorded animals
    # in box order; RHX appends its own timestamp. No spaces: the name is
    # one token of a `set` command.
    animals = "-".join(filename_token(mapped[box].animal_name) for box in sorted(mapped))
    base = "_".join(
        [
            *(
                filename_token(part)
                for part in (session.prefix_name, session.session_number, session.date)
            ),
            animals,
        ]
    )
    # Read with the mapping, before RHX is awaited: a confirmation landing
    # during the setup leaves it for the earlier one, which Start refuses.
    confirmation = lifecycle.confirmations
    mapping = ", ".join(
        f"box {b['box']}={mapped[b['box']].animal_name} port {b.get('port')}" for b in rows
    )
    notes = (
        f"Ephymeris {session.prefix_name} {session.session_number} {session.date}",
        f"cohort {cohort.name}",
        mapping,
    )
    await intan.configure(session_id, config, base, notes, confirmation=confirmation)
    return intan.status_json()


async def intan_parse_probe_map(app: Application, args: Args) -> dict[str, Any]:
    path = str_arg(args, "path")
    return {"probeMap": await asyncio.to_thread(intan_probemap.parse_file, path)}


async def intan_probe_map(app: Application, args: Args) -> dict[str, Any]:
    return {"probeMap": app.require_intan().probe_map_for(box_arg(args))}


async def intan_force_stop(app: Application, _args: Args) -> dict[str, Any]:
    app.require_intan().force_stop.set()
    return {"ok": True}


async def intan_measure_impedance(app: Application, args: Args) -> dict[str, Any]:
    """Measure, keep each box's sites
    under the animal the confirmed mapping puts there, compare with its last."""
    intan = app.require_intan()
    session_id = str_arg(args, "sessionId")
    directory = str_arg(args, "saveDirectory")
    rows = args.get("boxes") or []
    if not rows:
        raise BadArgument("Choose at least one box to measure.")
    mapped = app.require_lifecycle().mapped_boxes(session_id, (r["box"] for r in rows))
    now = datetime.now(UTC)
    measured_at = now.isoformat(timespec="milliseconds")
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    reading, csv_path = await intan.measure_impedance(directory, f"impedance_{stamp}")
    by_channel = {site.channel: site for site in reading.sites}

    measurements = []
    for row in rows:
        channels = [
            channel_name(str(row["port"]), n)
            for n in range(int(row["firstChannel"]), int(row["lastChannel"]) + 1)
        ]
        measurements.append(
            Measurement(
                animal_id=mapped[row["box"]].animal_id,
                measured_at=measured_at,
                box=int(row["box"]),
                session_id=session_id,
                frequency_hz=reading.frequency_hz,
                csv_file=str(csv_path),
                sites=tuple(by_channel[c] for c in channels if c in by_channel),
            )
        )
    await asyncio.to_thread(app.impedances.add, measurements)
    out = {}
    for m in measurements:
        out[m.animal_id] = await asyncio.to_thread(impedance_comparison, app, m)
    return {"measurements": out}


async def intan_check_thresholds(app: Application, _args: Args) -> dict[str, Any]:
    return {"channels": await app.require_intan().check_thresholds()}


async def intan_set_thresholds(app: Application, args: Args) -> dict[str, Any]:
    await app.require_intan().set_thresholds(args["thresholds"])
    return {"ok": True}


async def intan_impedance_history(app: Application, args: Args) -> dict[str, Any]:
    ids = [a for a in args.get("animalIds") or [] if isinstance(a, str)]
    latest = {}
    for animal_id in dict.fromkeys(ids):
        found = await asyncio.to_thread(app.impedances.latest, animal_id)
        if found is not None:
            latest[animal_id] = await asyncio.to_thread(impedance_comparison, app, found)
    return {"latest": latest}


async def intan_recorded_runs(app: Application, args: Args) -> dict[str, Any]:
    """Which runs name a recording, from their headers alone."""
    session_id = str_arg(args, "sessionId")

    def find() -> list[str]:
        out = []
        for run in app.sessions.runs_for(session_id):
            if not run.file_path:
                continue
            result = analytics_reader.read_run(run.file_path)
            if result.ok and result.document and run_document.recording_name_of(result.document):
                out.append(run.id)
        return out

    return {"runIds": await asyncio.to_thread(find)}


async def intan_event_psth(app: Application, args: Args) -> dict[str, Any]:
    run_id = str_arg(args, "runId")
    split = args["split"]
    pre, post, bin_ = args["preMs"], args["postMs"], args["binMs"]
    if not (0 <= pre <= 10_000 and 1 <= post <= 20_000 and 1 <= bin_ <= 1_000):
        raise BadArgument("Window: before 0–10 s, after up to 20 s, bins 1–1000 ms.")
    archive = app.archive
    run = archive.run(run_id) if archive is not None else app.sessions.run(run_id)
    if run is None or not run.file_path:
        raise NotRecorded("That run has no file.")

    def build() -> dict[str, Any]:
        loaded = app.offline_runs.get(run.file_path)
        return psth_view(
            loaded, args.get("code"), pre_ms=pre, post_ms=post, bin_ms=bin_,
            split=split, raster_channel=args.get("rasterChannel"),
        )

    view = await asyncio.to_thread(build)
    if archive is not None and not app.offline_runs.get_cached_filled(run.file_path):
        # The pass at the recording's end did not reach this run (RHX was
        # away, or a box was running): its first view fills its files too.
        app.align_later(archive, run.file_path)
    return view


async def intan_acknowledge_tether(app: Application, args: Args) -> dict[str, Any]:
    intan = app.require_intan()
    await intan.acknowledge_tether(box_arg(args))
    return intan.status_json()


async def intan_yield_history(app: Application, args: Args) -> dict[str, Any]:
    limit = args.get("limit", 10)
    if not 1 <= limit <= 200:
        raise BadArgument("`limit` must be from 1 to 200")
    ids = [a for a in args.get("animalIds") or [] if isinstance(a, str)]
    history = {}
    for animal_id in dict.fromkeys(ids):
        runs = await asyncio.to_thread(app.spike_yields.history, animal_id, limit=limit)
        if runs:
            history[animal_id] = runs
    return {"history": history}


def impedance_comparison(app: Application, current: Measurement) -> dict[str, Any]:
    previous = app.impedances.latest(current.animal_id, before=current.measured_at)
    return {
        "current": current.to_json(),
        "previous": previous.to_json() if previous is not None else None,
    }


def filename_token(text: str) -> str:
    """One piece of an RHX base filename: no spaces (the name is a single
    token of a `set` command) and nothing a filesystem objects to."""
    cleaned = "".join(c if c.isalnum() or c in "-." else "-" for c in str(text).strip())
    return cleaned.strip("-") or "x"


HANDLERS: dict[str, Handler] = {
    Cmd.INTAN_STATUS: intan_status,
    Cmd.INTAN_CONNECT: intan_connect,
    Cmd.INTAN_DISCONNECT: intan_disconnect,
    Cmd.INTAN_CONFIGURE: intan_configure,
    Cmd.INTAN_PARSE_PROBE_MAP: intan_parse_probe_map,
    Cmd.INTAN_PROBE_MAP: intan_probe_map,
    Cmd.INTAN_FORCE_STOP: intan_force_stop,
    Cmd.INTAN_MEASURE_IMPEDANCE: intan_measure_impedance,
    Cmd.INTAN_CHECK_THRESHOLDS: intan_check_thresholds,
    Cmd.INTAN_SET_THRESHOLDS: intan_set_thresholds,
    Cmd.INTAN_IMPEDANCE_HISTORY: intan_impedance_history,
    Cmd.INTAN_RECORDED_RUNS: intan_recorded_runs,
    Cmd.INTAN_EVENT_PSTH: intan_event_psth,
    Cmd.INTAN_ACKNOWLEDGE_TETHER: intan_acknowledge_tether,
    Cmd.INTAN_YIELD_HISTORY: intan_yield_history,
}
