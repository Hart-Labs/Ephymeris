"""Analytics and archive upkeep: the commands."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..wire.commands import BadArgument, Handler, str_arg
from ..wire.protocol import Cmd
from ..wire.server import Args

if TYPE_CHECKING:
    from ..app import Application


async def sessions_list(app: Application, args: Args) -> dict[str, Any]:
    """A cohort's sessions, chronologically. **Never touches the filesystem.**

    Deliberately cheap so the dashboard's selectors populate instantly
    while `analytics.summary` is still reading files.
    """
    cohort_id = str_arg(args, "cohortId")
    include_aborted = args.get("includeAborted") is True
    # Recovered sessions (DATA.md#orphan-adoption) are listed beside the
    # recorded ones so the Analytics selectors cover the whole archive; the
    # archive reads the database only, so the no-filesystem rule holds.
    view = await asyncio.to_thread(
        app.require_archive().view, cohort_id, include_aborted=include_aborted
    )
    counts = view.run_counts()
    return {
        "sessions": [
            session.to_list_item(index + 1, run_count=counts.get(session.id, 0))
            for index, session in enumerate(view.sessions)
        ]
    }


async def analytics_summary(app: Application, args: Args) -> dict[str, Any]:
    cohort_id = str_arg(args, "cohortId")
    return await app.require_analytics().summary(
        cohort_id,
        session_ids=args.get("sessionIds"),
        animal_ids=args.get("animalIds"),
        min_counted=args.get("minCountedTrials"),
    )


async def analytics_set_false_start(app: Application, args: Args) -> dict[str, Any]:
    """A person's ruling on one run (`ANALYTICS.md#false-starts`)."""
    cohort_id = str_arg(args, "cohortId")
    run_id = str_arg(args, "runId")
    value = args["falseStart"]
    analytics = app.require_analytics()
    try:
        await asyncio.to_thread(analytics.set_false_start, cohort_id, run_id, value)
    except KeyError as exc:
        raise BadArgument(
            f"run {run_id} is not in this cohort"
        ) from exc
    # The log's what-changed is recomputed around the run — the run after
    # it now compares with a different predecessor — so every session of
    # the cohort's log is re-announced, not only this one.
    if app.logbook is not None:
        await app.logbook.refresh(cohort_id)
    return {"runId": run_id}


async def analytics_series(app: Application, args: Args) -> dict[str, Any]:
    run_ids = args["runIds"]
    if not run_ids:
        raise BadArgument("`runIds` must be a non-empty list")
    try:
        return await app.require_analytics().series(
            run_ids, mode=args.get("mode", "rolling"), metric_ids=args.get("metricIds")
        )
    except ValueError as exc:
        raise BadArgument(str(exc)) from exc


async def analytics_rescan(app: Application, args: Args) -> dict[str, Any]:
    """The explicit archive walk (`DATA.md#database-first`) — never a side
    effect of opening a view."""
    cohort_id = str_arg(args, "cohortId")
    adopting = args.get("adoptOrphans") is not False
    result = await app.require_archive().rescan(cohort_id, adopt_orphans=adopting)
    # What was just read in is written back out, and every session folder
    # that had no log file gets one (`DATA.md#the-log-file`): after the
    # reply, off its path, like every other mirror write. A scan that only
    # looks writes nothing.
    if app.logbook is not None and adopting and not result["folderMissing"]:
        await app.logbook.mirror_cohort(cohort_id)
    return result


async def sessions_tidy(app: Application, args: Args) -> dict[str, Any]:
    """Merge a day's split session records and drop empty ones
    (`DATA.md#tidy-records`).

    `apply` false (the default) is a preview. The held session is never
    touched, whatever the plan says; everything else the planner decides.
    """
    cohort_id = str_arg(args, "cohortId")
    return await app.require_archive().tidy(
        cohort_id,
        apply=args.get("apply") is True,
        today=datetime.now().date().isoformat(),
    )


async def analytics_recent_sessions(app: Application, args: Args) -> dict[str, Any]:
    """Folder-name recency across every active cohort — cheap on purpose,
    so the Dashboard can ask without the rescan's cost or its ceremony."""
    return await app.require_analytics().recent_sessions(args.get("limit"))


async def sessions_recover(app: Application, args: Args) -> dict[str, Any]:
    """The crash-recovery backfill (`DATA.md#crash-recovery`), through the
    archive (`CohortArchive.recover`)."""
    return await app.require_archive().recover(str_arg(args, "cohortId"))


async def sessions_rederive(app: Application, args: Args) -> dict[str, Any]:
    """Re-derive a cohort's runs' trial tables (`DATA.md#re-derive`), through the
    archive (`CohortArchive.rederive`)."""
    return await app.require_archive().rederive(str_arg(args, "cohortId"))


HANDLERS: dict[str, Handler] = {
    Cmd.SESSIONS_LIST: sessions_list,
    Cmd.ANALYTICS_SUMMARY: analytics_summary,
    Cmd.ANALYTICS_SET_FALSE_START: analytics_set_false_start,
    Cmd.ANALYTICS_SERIES: analytics_series,
    Cmd.ANALYTICS_RESCAN: analytics_rescan,
    Cmd.SESSIONS_TIDY: sessions_tidy,
    Cmd.ANALYTICS_RECENT_SESSIONS: analytics_recent_sessions,
    Cmd.SESSIONS_RECOVER: sessions_recover,
    Cmd.SESSIONS_REDERIVE: sessions_rederive,
}
