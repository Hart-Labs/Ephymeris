"""Application state: what is built, in what order, and what tells what.

Keeps `__main__` thin and owns the hardware layer. Each feature's handlers are in
its own `commands.py`, take a command's schema-checked arguments and return its
result; the exceptions they let through are answered by `wire/wire_errors.py`
(`ARCHITECTURE.md#dispatch`), so every other domain module stays protocol-free.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from functools import partial
from pathlib import Path
from typing import Any

from .analytics import commands as analytics_commands
from .analytics import AnalyticsService, CohortArchive
from .analytics.archive import ArchiveChange
from .analytics.repository import AnalyticsRepository
from .backup import commands as backup_commands
from .backup import BackupManager
from .boards import create_board_tool
from .boards.tool import BoardTool
from .cohorts import commands as cohort_commands
from .cohorts import move_apply, relocate
from .cohorts.repository import CohortRepository
from .database.db import DB_FILENAME, Database, has_mark
from .intan import commands as intan_commands
from .intan.impedance_store import ImpedanceStore
from .intan.offline import OfflineRuns
from .intan.service import IntanService
from .intan.yield_store import SpikeYieldStore
from .logbook import commands as logbook_commands
from .logbook.service import LogbookService
from .ports import commands as port_commands
from .ports.debug_run import DebugRuns
from .ports.flashing import FlashQueue, Origin
from .ports.handler import OpenSerial, OutputLine
from .ports.manager import PortManager
from .ports.states import PortState
from .rig import commands as rig_commands
from .rig import registry as rig_registry
from .rig import wiring_store
from .rig import definition as rig_definition
from .sessions import commands as session_commands
from .sessions.lifecycle import SessionLifecycle
from .sessions.repository import SessionRepository
from .sessions.runner import SessionRunner
from .sessions.writer import sweep_parts
from .settings import SidecarSettings
from .simulation import commands as simulation_commands
from .sketches import commands as sketch_commands
from .sketches.library import SketchLibrary
from .strobes import commands as strobe_commands
from .strobes import store as strobe_store
from .strobes.editor import VocabularyEditor
from .strobes.usage import ArchiveScanner
from .taskdef import commands as task_commands
from .taskdef import store as taskdef_store
from .taskdef import bundled as bundled_sketches
from .utility import commands as utility_commands
from .utility.baseline import UtilityBaseline
from .wire.commands import NotRunning
from .wire.protocol import Cmd, Evt, event
from .wire.server import Args, SidecarServer
from .wire.wire_errors import ERRORS

log = logging.getLogger(__name__)

FEATURES = (
    analytics_commands, backup_commands, cohort_commands, intan_commands, logbook_commands, port_commands,
    rig_commands, session_commands, simulation_commands, sketch_commands, strobe_commands, task_commands,
    utility_commands,
)

class _LifecycleRig:
    """The session lifecycle's answers for the archive, which is built before
    the lifecycle is: no lifecycle yet means nothing holds the rig."""

    def __init__(self, app: Application) -> None:
        self._app = app

    @property
    def held(self) -> str | None:
        lifecycle = self._app.lifecycle
        return lifecycle.held if lifecycle is not None else None

    @property
    def in_use(self) -> bool:
        lifecycle = self._app.lifecycle
        return lifecycle is not None and lifecycle.in_use

    @property
    def writing(self) -> bool:
        lifecycle = self._app.lifecycle
        return lifecycle is not None and lifecycle.writing


class Application:
    def __init__(
        self, server: SidecarServer, data_dir: Path, *, tool: BoardTool | None = None,
        open_serial: OpenSerial | None = None,
    ) -> None:
        self.server = server
        self._open_serial = open_serial
        self.settings = SidecarSettings()
        #: When this process started, as far as `sweep_parts` is concerned: no
        #: part written since then can be an earlier run's.
        self._started = time.time()
        self._parts_swept = False
        #: This rig's task profiles, and the sketches generated from them.
        #: Built before the first scan, because `discover()` reads its root.
        self.task_store = taskdef_store.TaskStore(data_dir)
        #: Where the bundled sketches are rebuilt against this rig's wiring
        #: (`taskdef/bundled.py`). A separate root from the profiles: one holds
        #: what the operator authored, the other a build output the app can
        #: throw away and remake.
        self.pinned_root = data_dir / "rig" / "sketches"
        #: Every flashable sketch, as of the last scan (`sketches/library.py`).
        self.sketches = SketchLibrary(
            self.task_store.root,
            self.pinned_root,
            on_rescan=lambda: self.server.publish(Evt.SKETCHES_UPDATED),
        )
        # data_dir is where the bundled arduino data seed gets its writable
        # copy in a packaged install (`boards/cli_tool.py`). The factory picks
        # the gRPC daemon backend when grpcio is importable, the subprocess
        # backend otherwise (`boards/__init__.py`). Tests pass their own.
        self.tool = tool if tool is not None else create_board_tool(app_data_dir=data_dir)
        self.ports: PortManager | None = None
        #: Every flash: one compile at a time, restores side by side (`ports/flashing.py`).
        self.flashes: FlashQueue | None = None
        self.utility: UtilityBaseline | None = None
        #: Tasks started by hand from Debug Mode, scored live (`ports/debug_run.py`).
        self.debug_runs = DebugRuns()

        self.db = Database(data_dir / DB_FILENAME)
        self.cohorts = CohortRepository(self.db)
        self.sessions = SessionRepository(self.db)
        self.impedances = ImpedanceStore(self.db)
        self.spike_yields = SpikeYieldStore(self.db)
        # Recorded runs read back for the named-event PSTH (`RECORDING.md#event-psth`).
        self.offline_runs = OfflineRuns(lambda code: rig_registry.vocabulary().name_of(code))
        self.runner: SessionRunner | None = None
        self.backup: BackupManager | None = None
        self.archive: CohortArchive | None = None
        self.analytics: AnalyticsService | None = None
        #: The session log (`DATA.md#the-session-log`). Off the session path:
        #: the runner never calls it, and its `notes.md` writes never block a reply.
        self.logbook: LogbookService | None = None
        #: The Intan RHX recording subsystem (`RECORDING.md`). Never on the
        #: session path except at `start_recording`.
        self.intan: IntanService | None = None
        self.profiles = AnalyticsRepository(self.db)
        #: The held session and its whole lifecycle (`sessions/lifecycle.py`).
        #: Built with the runner it sequences, in `start`.
        self.lifecycle: SessionLifecycle | None = None
        # Runs being aligned after a first view (`_align_later`): held so the
        # tasks are not collected mid-flight.
        self._aligning: set[asyncio.Task[None]] = set()
        #: One preview at a time, for load alone: `hardware.preview` and
        #: `tasks.preview` fire on every keystroke and re-validate every stored
        #: task profile. Correctness needs no lock -- a hypothetical is
        #: context-local (`TASKS.md#the-rig-definition`).
        self.preview_gate = asyncio.Semaphore(1)
        self.simulation_gate = asyncio.Lock()
        #: The rig's own wiring, if it has one. Pointed at the registries by
        #: the rig definition rather than read by them, so `rig` never learns
        #: about data_dir.
        self.hardware_store = wiring_store.HardwareStore(data_dir)
        #: The machine's first start, as the database records it -- never the
        #: wiring record's own absence, which a lost record would fake
        #: (`HardwareStore.settle_record`). Marked once `start` connects.
        self._first_start = not has_mark(data_dir / DB_FILENAME, wiring_store.FIRST_START_MARK)
        #: This machine's strobe vocabulary — the one source of every code
        #: (`TASKS.md#strobe-vocabulary`). Seeded from the shipped default on
        #: first start, caught up with the codes a newer build ships on every
        #: later one, then pointed at the registry exactly as the wiring is.
        self.vocab_store = strobe_store.VocabularyStore(data_dir)
        try:
            if not self.vocab_store.ensure_seeded():
                self.vocab_store.catch_up()
        except (OSError, strobe_store.StrobeRefused) as exc:
            log.error("could not seed or catch up the strobe vocabulary (%s); decoding with what is there", exc)
        #: The rig wiring plus the vocabulary: installs both, and owns every
        #: write to either and the lock generated-folder readers take
        #: (`TASKS.md#the-rig-definition`).
        self.rig_definition = rig_definition.RigDefinition(
            hardware=self.hardware_store,
            vocabulary=self.vocab_store,
            tasks=self.task_store,
            repin=lambda: bundled_sketches.repin_all(self.pinned_root),
            in_use=lambda: self.lifecycle is not None and self.lifecycle.in_use,
            rescan=self.sketches.rescan,
            after_rebuild=self._after_rebuild,
            broadcast=lambda message: self.server.broadcast(message),
            first_start=self._first_start,
        )
        #: The Strobes page's edits and the evidence they're judged on.
        self.vocabulary = VocabularyEditor(
            rig=self.rig_definition,
            tasks=self.task_store,
            # Which recorded files contain which codes, for `strobes.remove`.
            scanner=ArchiveScanner(self.db),
            archive_roots=self._cohort_roots,
            broadcast=lambda message: self.server.broadcast(message),
        )
        #: hardware_id → detected interpreter baud. Detection costs a boot
        #: cycle per candidate rate, so the answer is kept for the app's
        #: lifetime — and invalidated on any flash to that box, since flashing
        #: is precisely what changes it.
        self._board_bauds: dict[str, int] = {}

    # --- lifecycle --------------------------------------------------------

    def register(self) -> None:
        """Every command's handler, the error table and the snapshots a
        client is sent on connect (`ARCHITECTURE.md#dispatch`)."""
        self.server.map_errors(ERRORS)
        self.server.register(Cmd.SETTINGS_PUSH, self._settings_push)
        for feature in FEATURES:
            for command, handler in feature.HANDLERS.items():
                self.server.register(command, partial(handler, self))

        missing = self.server.unhandled()
        if missing:
            raise RuntimeError(f"protocol/schema/ declares commands with no handler: {sorted(missing)}")

        # Replayed to a client on connect in this order, and broadcast by
        # `publish`. Port states first: everything after reads against them.
        self.server.register_snapshot(Evt.PORT_STATE, self._port_states)
        self.server.register_snapshot(Evt.PORT_TELEMETRY, self.debug_runs.snapshot)
        self.server.register_snapshot(Evt.BOARDS_PRESENCE, self._presence)
        self.server.register_snapshot(Evt.SKETCHES_UPDATED, lambda: self.sketches.current.to_json())
        self.server.register_snapshot(Evt.TASKS_UPDATED, self.tasks_payload)
        self.server.register_snapshot(Evt.COHORTS_UPDATED, self.cohorts_payload)
        self.server.register_snapshot(Evt.PREFIXES_UPDATED, self.prefixes_payload)
        self.server.register_snapshot(
            Evt.FLASH_QUEUE, lambda: self.flashes.status() if self.flashes else None
        )
        self.server.register_snapshot(
            Evt.UTILITY_UPDATED, lambda: self.utility.status() if self.utility else None
        )
        self.server.register_snapshot(
            Evt.BACKUP_STATUS, lambda: self.backup.status() if self.backup else None
        )
        self.server.register_snapshot(
            Evt.INTAN_STATUS, lambda: self.intan.status_json() if self.intan else None
        )

    def start(self) -> None:
        self.db.connect()
        if self._first_start:
            # After the wiring record was seeded: from here a lost record holds.
            self.db.set_mark(wiring_store.FIRST_START_MARK)
        # scipy is NOT imported here: `__main__._run` preloads it before the
        # parent-watch thread exists, and importing it any later than that
        # deadlocks the frozen build (`DATA.md#the-mat-mirror`).
        self._log_rig_wiring()
        # Every generated folder rebuilt before anything can flash one
        # (`RigDefinition.rebuild_at_startup` says why).
        pinned, regenerated = self.rig_definition.rebuild_at_startup()
        if pinned or regenerated:
            self.sketches.rescan_now()
            log.info(
                "%d bundled sketch(es) and %d task profile(s) rebuilt at startup",
                pinned,
                regenerated,
            )
        loop = asyncio.get_running_loop()
        self.backup = BackupManager(
            loop=loop,
            db=self.db,
            cohort_roots=self._cohort_roots,
            broadcast=self.server.broadcast,
        )
        # Every commit marks the database for backup — no write path can forget
        # to, and `session_animal_runs` written overnight counts just as much as
        # a cohort edit (`DATA.md#the-database-copy`).
        self.db.on_commit(self.backup.mark_db_dirty)
        self.backup.start()
        self.archive = CohortArchive(
            db=self.db,
            cohorts=self.cohorts,
            sessions=self.sessions,
            rig=_LifecycleRig(self),
            on_changed=self._archive_changed,
            sketch_lookup=self.sketches.path_for_name,
            broadcast=self.server.broadcast,
        )
        self.analytics = AnalyticsService(
            db=self.db,
            cohorts=self.cohorts,
            sessions=self.sessions,
            broadcast=self.server.broadcast,
            archive=self.archive,
            sketch_lookup=self.sketches.path_for_name,
        )
        # A move a crash interrupted is finished or undone before anything can
        # read the archive (`DATA.md#moving-animals-between-cohorts`). Never
        # fatal: the journal stays, and the next start tries again.
        try:
            move_apply.resume(self.db)
        except Exception:  # noqa: BLE001
            log.exception("couldn't finish an interrupted move of animals")
        # Likewise a data-folder relocate (`DATA.md#data-folder`).
        try:
            relocate.resume(self.db)
        except Exception:  # noqa: BLE001
            log.exception("couldn't finish an interrupted data-folder move")
        self.logbook = LogbookService(
            db=self.db,
            cohorts=self.cohorts,
            sessions=self.sessions,
            profiles=self.profiles,
            archive=self.archive,
            broadcast=self.server.broadcast,
            enqueue_backup=self.backup.enqueue,
        )
        self.ports = PortManager(
            loop=loop,
            tool=self.tool,
            on_state_change=self._handle_state_change,
            on_output=self._handle_output,
            on_presence=self._handle_presence,
            open_serial=self._open_serial,
        )
        self.ports.start()
        self.flashes = FlashQueue(
            loop=loop,
            ports=self.ports,
            discovery=lambda: self.sketches.current,
            broadcast=self.server.broadcast,
            reading=self.rig_definition.reading,
            on_flashed=self._on_flashed,
        )
        self.utility = UtilityBaseline(
            loop=loop,
            ports=self.ports,
            discovery=lambda: self.sketches.current,
            broadcast=self.server.broadcast,
            flashes=self.flashes,
            wiring_problem=self.rig_definition.wiring_problem,
        )
        self.runner = SessionRunner(
            loop=loop,
            ports=self.ports,
            broadcast=self.server.broadcast,
            on_animal_ended=lambda run, reason: self.require_lifecycle().animal_ended(run, reason),
            backup=self.backup,
        )
        self.intan = IntanService(
            loop=loop,
            broadcast=self.server.broadcast,
            settings=self.settings,
            rig_has_sync=lambda: rig_registry.channels().unique_of_kind("sync") is not None,
        )
        self.intan.start()
        self.intan.on_tether = self._tether_note
        # The runner's three taps. They run on a port's session thread, which
        # is why the service's side of each is a `call_soon_threadsafe`.
        self.runner.recording_fields = self.intan.recording_fields
        self.runner.recording_positions = self.intan.recording_positions
        self.runner.on_box_started = self.intan.box_started
        self.runner.on_strobe_tap = self.intan.on_strobe
        self.lifecycle = SessionLifecycle(
            db=self.db,
            sessions=self.sessions,
            cohorts=self.cohorts,
            runner=self.runner,
            intan=self.intan,
            utility=self.utility,
            profiles=self.profiles,
            logbook=self.logbook,
            rig_reading=self.rig_definition.reading,
            broadcast=self.server.broadcast,
            carried=self.ports.carried,
            flashes=self.flashes,
            wiring_problem=self.rig_definition.wiring_problem,
        )
        if self.archive is not None:
            # A recording's runs are aligned when it stops, through the archive
            # (`RECORDING.md#alignment-at-session-end`).
            self.lifecycle.align_runs = self.archive.align_recorded

    async def stop(self) -> None:
        # First, and it only closes OUR sockets: a recording in progress belongs
        # to RHX and outlives the sidecar (`RECORDING.md#when-rhx-goes-away`).
        if self.intan is not None:
            await self.intan.stop()
        # Before the ports go: a lit box has a console open that must be closed
        # through the state machine rather than yanked out from under it.
        # A flash in progress is abandoned with the process; nothing queued
        # behind it may start once the ports begin closing.
        if self.flashes is not None:
            await self.flashes.stop()
        if self.utility is not None:
            await self.utility.stop()
        if self.ports is not None:
            await self.ports.stop()
        # After ports: nothing may be mid-flash once the manager has stopped,
        # so the daemon child (if the gRPC backend is active) can go too.
        await self.tool.close()
        # Before backup stops, so the last notes.md it writes is still mirrored.
        if self.logbook is not None:
            await self.logbook.drain()
        if self.backup is not None:
            await self.backup.stop()
        self.db.close()

    async def _after_rebuild(self, tasks: int, pinned: int) -> None:
        if tasks:
            await self.broadcast_tasks()
        # The box utility was rebuilt with the rest, so every idle box is
        # carrying an old build of it — old pins, old codes, old channel names.
        if pinned and self.utility is not None:
            self.utility.rebuilt()

    def _log_rig_wiring(self) -> None:
        """Say once, at startup, which wiring is in force.

        The pin numbers this names are the ones written into every task
        profile's generated firmware, so a box running the wrong wiring is a
        real failure with no other symptom -- the valves simply fire on pins
        nothing is plumbed to. The log line is the cheapest place to catch it.
        """
        from ephymeris_sidecar.rig.registry import active_pinout_id, channels

        problem = self.rig_definition.wiring_problem()
        if problem:
            # Never "the shipped pinout": the registry composes it meanwhile, but
            # the rig's own wiring is what failed to load or is held, and no box
            # may start until it is saved or reset
            # (`TASKS.md#the-channel-set-and-the-pin-map`).
            log.error("wiring: the stored rig wiring is not in force. %s", problem)
            return
        status = self.hardware_store.status()
        wiring = (
            f"this rig's own wiring (derived from {status.derived_from or 'the shipped pinout'})"
            if status.custom
            else f"the shipped pinout {active_pinout_id()}"
        )
        log.info("wiring: %s, %s", wiring, channels().content_hash())

    def _cohort_roots(self) -> list[str]:
        """Every cohort's data folder — the anchors for mirror paths
        (`DATA.md#mirror-layout`).

        Archived cohorts are included deliberately: archival is a bookkeeping
        state, and their data is exactly as worth protecting as anyone else's.
        """
        return [c.data_folder for c in self.cohorts.list_cohorts()]

    def _sweep_parts(self) -> None:
        """Remove the `.part`s an earlier run's interrupted writes left
        (`DATA.md#built-once-at-the-end`). On its own daemon thread, once per
        process: no command or session waits on it, and it never holds up exit."""
        try:
            roots = [*self._cohort_roots()]
            if self.settings.data_directory:
                roots.append(self.settings.data_directory)
            skip = [self.settings.backup_directory] if self.settings.backup_directory else []
            sweep_parts([Path(root) for root in roots], started=self._started, skip=[Path(p) for p in skip])
        except Exception:  # noqa: BLE001
            log.exception("couldn't sweep earlier runs' .part files")

    def require_ports(self) -> PortManager:
        if self.ports is None:
            raise NotRunning("hardware layer isn't running")
        return self.ports

    # --- snapshots (`server.register_snapshot`) ---------------------------

    def _port_states(self) -> list[dict[str, Any]] | None:
        """One payload per box. Its `prev` is its state: what a client that
        connects now missed is not a transition."""
        if self.ports is None:
            return None
        return [
            {"box": box, "state": state.value, "prev": state.value, "reason": "initial state"}
            for box, state in self.ports.current_states().items()
        ]

    def _presence(self) -> dict[str, Any] | None:
        return {"boards": self.ports.presence_json()} if self.ports is not None else None

    async def tasks_payload(self) -> dict[str, Any]:
        return {"tasks": await asyncio.to_thread(self.task_store.list_entries)}

    async def cohorts_payload(self) -> dict[str, Any]:
        cohorts = await asyncio.to_thread(self.cohorts.list_cohorts)
        return {"cohorts": [c.to_summary() for c in cohorts]}

    async def prefixes_payload(self) -> dict[str, Any]:
        prefixes = await asyncio.to_thread(self.sessions.list_prefixes)
        return {"prefixes": [p.to_json() for p in prefixes]}

    # --- hardware callbacks ----------------------------------------------

    def _handle_state_change(
        self, box: int, previous: PortState, current: PortState, reason: str
    ) -> None:
        """Always runs on the loop thread — `PortHandler` guarantees it."""
        asyncio.create_task(
            self.server.broadcast(
                event(
                    Evt.PORT_STATE,
                    {
                        "box": box,
                        "state": current.value,
                        "prev": previous.value,
                        "reason": reason,
                    },
                )
            )
        )
        # A board lost mid-run is the runner's to finalize, and it hears of it
        # from its own claim on the port (`ARCHITECTURE.md#board-drop`).
        # `ARCHITECTURE.md#when-a-restore-happens`: a box that has just become
        # nobody's is a box that should go back
        # to baseline. Driving this off the transition rather than off each
        # command means every way a port can fall idle — a run ending, a
        # console closing, an error acknowledged — is covered by one hook.
        if current == PortState.IDLE and self.utility is not None:
            self.utility.ensure([box])
        # A queued flash may have been waiting on exactly this port.
        if self.flashes is not None:
            self.flashes.port_changed(box)
        # A hand-started task is only being listened to while the console is
        # open; a reset or a flash has rebooted the board besides.
        if current != PortState.PASSTHROUGH:
            closing = self.debug_runs.drop(box)
            if closing is not None:
                asyncio.create_task(
                    self.server.broadcast(event(Evt.PORT_TELEMETRY, closing))
                )

    async def _handle_output(self, box: int, lines: list[OutputLine]) -> None:
        await self.server.broadcast(
            event(Evt.PORT_OUTPUT, {"box": box, "lines": [line.to_json() for line in lines]})
        )
        # After the lines themselves, so a client never holds a metric for a
        # trial whose strobes it has not been shown yet.
        scored = self.debug_runs.offer(box, lines)
        if scored is not None:
            await self.server.broadcast(event(Evt.PORT_TELEMETRY, scored))

    async def _handle_presence(self, boards: list[dict[str, object]]) -> None:
        await self.server.broadcast(event(Evt.BOARDS_PRESENCE, {"boards": boards}))
        if self.utility is not None:
            # This is also the startup path: the first poll that finds the rig
            # is what triggers the first baseline restore
            # (`ARCHITECTURE.md#when-a-restore-happens`).
            self.utility.note_presence(
                str(b.get("hardwareId")) for b in boards if b.get("hardwareId")
            )
            self.utility.ensure()
            await self.utility.publish()

    # --- handlers ---------------------------------------------------------

    async def _settings_push(self, args: Args) -> dict[str, Any]:
        """Accept the shell's settings and answer with the library's state.

        The bundled library no longer depends on anything in the settings, but
        the reply still carries its status so a client learns it on connect
        without a second round trip — the same moment it used to learn the old
        directory validation.
        """
        self.settings = SidecarSettings.from_payload(args["settings"])
        log.info(
            "settings received (defaultBaud=%d, backupDirectory=%r)",
            self.settings.default_baud,
            self.settings.backup_directory,
        )
        self.tool.set_binary(self.settings.arduino_cli_path)
        if not self._parts_swept:
            # The first push is when the data and backup directories are known.
            self._parts_swept = True
            threading.Thread(target=self._sweep_parts, name="part-sweep", daemon=True).start()
        if self.backup is not None:
            await self.backup.configure(self.settings.backup_directory)
        if self.ports is not None:
            self.ports.update_settings(self.settings)
            # Bindings may have changed, so the boxId on each board can differ
            # even when the detected set didn't.
            await self._handle_presence(self.ports.presence_json())

        # Rescan unconditionally, even though the library path can't be
        # reconfigured: an install can still lose files underneath a running
        # app, and a dev checkout restages between pushes. Not mid-rebuild.
        async with self.rig_definition.reading():
            await self.sketches.rescan()
        # After the rescan, so a newly-chosen utility sketch resolves against
        # the library as it is now rather than as it was one push ago.
        if self.intan is not None:
            self.intan.update_settings(self.settings)
        if self.utility is not None:
            self.utility.update_settings(self.settings)
            self.utility.ensure()
            await self.utility.publish()
        return {"library": self.sketches.current.library.to_json()}

    def require_flashes(self) -> FlashQueue:
        if self.flashes is None:
            raise NotRunning("hardware layer isn't running")
        return self.flashes

    def _on_flashed(self, box: int, sketch_path: str, origin: Origin) -> None:
        """Every flash that landed, from the queue, before anything yields.

        A session or Debug flash is news to the baseline: a Debug flash is one
        the operator asked for by hand, and it is pinned (`utility/baseline.py`). This
        port is about to fall IDLE, the idle hook is about to ask for a
        restore, and without the pin that restore overwrote the task within
        seconds of it landing. A restore reports its own outcome.
        """
        if origin != "baseline" and self.utility is not None:
            self.utility.note_flashed(box, sketch_path, pin=origin == "debug")
            asyncio.create_task(self.utility.publish())
        # Flashing is precisely what changes a board's interpreter baud, so the
        # cached detection result dies with the old firmware.
        hardware_id = self.settings.hardware_id_for(box)
        if hardware_id is not None:
            self._board_bauds.pop(hardware_id, None)

    def require_utility(self) -> UtilityBaseline:
        if self.utility is None:
            raise NotRunning("hardware layer isn't running")
        return self.utility

    async def broadcast_cohorts(self) -> None:
        await self.server.publish(Evt.COHORTS_UPDATED)

    async def _archive_changed(self, change: ArchiveChange) -> None:
        """Everyone who hears an archive write (`DATA.md#the-cohort-archive`),
        once it is done: the backup mirror, the cohort list, the Dashboard's
        dock and the session log of each cohort it touched."""
        if self.backup is not None and change.files_to_back_up:
            self.backup.enqueue(*change.files_to_back_up)
        if change.cohort_ids:
            await self.broadcast_cohorts()
            # Stale and set-up rows may have gone from the dock.
            if self.lifecycle is not None:
                await self.lifecycle.announce()
        if self.logbook is not None:
            for cohort_id in sorted(change.cohort_ids):
                await self.logbook.refresh(cohort_id)
            # A move's source session whose every note moved away has none left
            # to be found by, but still a stale notes.md.
            for session_id in sorted(change.session_ids):
                self.logbook.schedule_mirror(session_id)

    async def broadcast_tasks(self) -> None:
        await self.server.publish(Evt.TASKS_UPDATED)

    def require_archive(self) -> CohortArchive:
        if self.archive is None:
            raise NotRunning("analytics isn't running")
        return self.archive

    def require_analytics(self) -> AnalyticsService:
        if self.analytics is None:
            raise NotRunning("analytics isn't running")
        return self.analytics

    def require_lifecycle(self) -> SessionLifecycle:
        if self.lifecycle is None:
            raise NotRunning("session runner isn't running")
        return self.lifecycle

    def require_logbook(self) -> LogbookService:
        if self.logbook is None:
            raise NotRunning("the session log isn't running")
        return self.logbook

    def require_intan(self) -> IntanService:
        if self.intan is None:
            raise NotRunning("the recording layer isn't running")
        return self.intan

    def align_later(self, archive: CohortArchive, run_file: str) -> None:
        """Fill one viewed run's sync counts and recording-clock times, in the
        background (`RECORDING.md#alignment-at-session-end`). Never raises: a
        busy archive or a running box leaves it for the next view."""

        async def fill() -> None:
            try:
                await archive.align_recorded([run_file])
            except Exception as exc:  # noqa: BLE001
                log.info("%s was not aligned in its files now: %s", run_file, exc)

        task = asyncio.create_task(fill())
        self._aligning.add(task)
        task.add_done_callback(self._aligning.discard)

    async def _tether_note(self, session_id: str, box: int, state: str, since: str) -> None:
        """A tether alarm goes in the session log as a box note, dated from
        when its evidence began, so the session says which stretch of data to
        distrust (`RECORDING.md#tether-alarm`)."""
        what = (
            "every site went silent — check the tether and headstage"
            if state == "silent"
            else "every site turned noisy — check the ground, connector and tether"
        )
        await self.logbook.add_note(
            session_id,
            {"tag": "hardware", "at": since, "body": f"Tether alarm: {what}.", "scope": {"kind": "box", "box": box}},
        )
