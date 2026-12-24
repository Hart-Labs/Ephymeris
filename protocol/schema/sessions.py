"""Prefixes, sessions and running boxes."""

from __future__ import annotations

from wire_dsl import (
    ANY,
    BOOL,
    Command,
    ErrorCode,
    Event,
    FLOAT,
    INT,
    ListOf,
    MapOf,
    Ref,
    STR,
    Shape,
    f,
    lit,
    nullable,
    obj,
)

_STATE = obj(f("state", Ref("PortStateName")))

_SESSION = obj(f("session", Ref("Session")))

SHAPES = (
    # Prefixes, sessions, Task Profiles (DATA.md#sessions-and-runs)
    Shape("Prefix", obj(f("id", STR), f("name", STR)), doc="Global — shared across cohorts."),
    Shape("SessionStatus", lit("configuring", "running", "completed", "aborted")),
    Shape(
        "Round",
        obj(
            f("order", INT, doc="0-based position in the session's sequence of rounds."),
            f("startedAt", STR, doc="When its first box started."),
            f("endedAt", nullable(STR), doc="Null while the round is open."),
            f(
                "label",
                nullable(STR),
                doc="Set only on a round recorded before rounds existed: the "
                "name of the group that ran. Null on every round recorded since.",
            ),
        ),
        doc="One set of animals run together in a session (`GLOSSARY.md#round`). "
        "Which animals, in which boxes, is on the session's run records.",
    ),
    Shape(
        "Session",
        obj(
            f("id", STR),
            f("cohortId", STR),
            f("prefixId", STR),
            f("prefixName", STR),
            f("sessionNumber", STR, doc="Free text, not strictly numeric — never sort by it."),
            f("date", STR, doc="ISO `YYYY-MM-DD`."),
            f("startedAt", STR),
            f("endedAt", nullable(STR)),
            f(
                "clockStartedAt",
                STR,
                doc="When the session actually began running: the first "
                "round's start, or `startedAt` before any round ran "
                "(`DATA.md#the-session-clock`). `startedAt` is when Step 1 "
                "created the record. Elapsed time and note offsets count from this.",
            ),
            f(
                "clockEndedAt",
                nullable(STR),
                doc="The last round's end once every round is closed, else "
                "`endedAt`; null while the session is open. For a session "
                "recovered from files, the latest run's start plus its stream's "
                "span, once the index has read the files "
                "(`DATA.md#the-session-clock`) — derived, so shown as `~`.",
            ),
            f("status", Ref("SessionStatus")),
            f("folderPath", STR),
            f("rounds", ListOf(Ref("Round"))),
            f(
                "durationMinutes",
                nullable(INT),
                doc="Per-box time limit: the sidecar sends STOP to a box this "
                "many minutes after that box's own start. Null means no limit.",
            ),
            f(
                "recording",
                nullable(Ref("SessionRecording")),
                doc="Set when the session is also an Intan recording "
                "(`RECORDING.md#what-is-written`): one entry per round "
                "recorded. Null = behavior only.",
            ),
        ),
    ),
    Shape("ConfigFieldType", lit("int", "float", "bool", "string")),
    Shape(
        "SessionBoxMapping",
        obj(
            f("box", INT),
            f("animalId", STR),
            f("sketchPath", STR),
            f("config", MapOf(ANY), doc="Keyed by `metadataKey`, per the Task Profile."),
        ),
        doc="One box's session-local mapping + task config "
        "(`ARCHITECTURE.md#session-lifecycle`).",
    ),
    Shape(
        "SessionBox",
        obj(
            f("box", INT),
            f("animalId", STR),
            f("animalName", STR),
            f("sketchName", STR),
            f("sketchPath", STR),
            f("running", BOOL),
            f(
                "startedAt",
                nullable(STR),
                doc="When this box's current run began; null unless running. "
                "What lets a reloaded Mission Control resume its elapsed clocks.",
            ),
            f(
                "ended",
                BOOL,
                doc="This box's run in the round on the rig has finished and been "
                "recorded, and the box has not been started again. Cleared by a "
                "new mapping and by the box's next start. What lets a reloaded "
                "Mission Control tell a finished round from one never started "
                "(`ARCHITECTURE.md#running-boxes`).",
            ),
        ),
        doc="One box as the runner sees it — the source Mission Control renders.",
    ),
    Shape(
        "TelemetryMetric",
        obj(
            f("id", STR),
            f("value", nullable(FLOAT), doc="P(hit) over the rolling window; null until a trial counts."),
            f("n", INT, doc="Counted (hit-or-miss) trials in the window — a window length, not a trial count."),
            f(
                "triggered",
                INT,
                doc="Trials of this condition offered so far in the run: every "
                "arrival of its trigger, the open trial included.",
            ),
            f(
                "counted",
                INT,
                doc="Those that ended as a hit or a miss. `triggered` minus "
                "this is the trials with no scored response, and the one open.",
            ),
            f("hits", INT, doc="Hits among `counted`: `hits / counted` is whole-run P(hit)."),
        ),
        doc="One live metric: its rolling value, and its whole-run totals "
        "(`ARCHITECTURE.md#live-session-views`). The totals only grow within a run.",
    ),
    Shape(
        "BoxTelemetry",
        obj(f("box", INT), f("animalId", STR), f("metrics", ListOf(Ref("TelemetryMetric")))),
    ),
    Shape(
        "AnimalEnded",
        obj(
            f("box", INT),
            f("animalId", STR),
            f("stopReason", STR, doc="One of the stop reasons in `ARCHITECTURE.md#session-lifecycle`."),
            f("filePath", nullable(STR)),
        ),
    ),
    Shape(
        "RunnerSession",
        obj(
            f("session", Ref("Session")),
            f(
                "boxes",
                ListOf(Ref("SessionBox")),
                doc="The round on the rig. Empty when the runner holds no "
                "mapping: before one is confirmed, and between rounds.",
            ),
        ),
        doc="The runner-held session: the session and boxes of a `sessions.status` reply.",
    ),
    Shape(
        "ActiveSessions",
        obj(
            f(
                "running",
                nullable(Ref("RunnerSession")),
                doc="Keyed off the live runner, never a bare DB status query — a "
                "'running' row with no live runner is a crash orphan. A held session "
                "with no boxes is BETWEEN ROUNDS, awaiting the next mapping or an end.",
            ),
            f(
                "configuring",
                ListOf(Ref("Session")),
                doc="Setup never finished; legitimately resumable into the mapping flow.",
            ),
            f(
                "stale",
                ListOf(Ref("Session")),
                doc="DB says 'running' but no runner holds them — a crash or a closed "
                "app. The .tsv on disk is the record; a same-day one can be continued "
                "with another round (`sessions.resume`), never mid-round.",
            ),
            f(
                "confirmations",
                INT,
                doc="How many mappings `sessions.confirmMapping` has confirmed since "
                "the sidecar started. Nothing else in this payload is guaranteed to "
                "change when the same mapping is confirmed again, so this is how a "
                "client learns a new round is set up: a value it has not seen "
                "means clear every box's live run "
                "(`ARCHITECTURE.md#live-session-views`). Per process, not persisted.",
            ),
        ),
        doc="Everything unfinished, discoverable with no prior knowledge of ids. "
        "Also the session.lifecycle payload — one shape, one emitter.",
    ),
    Shape("PrefixesUpdatedData", obj(f("prefixes", ListOf(Ref("Prefix"))))),
)

COMMANDS = (
    Command(
        "port.startSession",
        args=obj(f("box", INT)),
        result=_STATE,
        doc="Start one box of the confirmed mapping: open the port (the Mega "
        "DTR-resets), await `READY` (and the `INTERP=<n>` before it), send the "
        "`SET` lines built at `sessions.confirmMapping` (each block opened by "
        "`BEGIN`) one at a time and hold "
        "the board's `PARAMS <n> <crc32>` and any `CLAMPED <key>` against what "
        "was sent, then send `START SEED=<n>`, capture an optional `SEED`, and "
        "parse strobes (`TASKS.md#confirming-the-parameters`, "
        "`ARCHITECTURE.md#session-lifecycle`). Requires `IDLE`. The reply "
        "returns at the claim, before the board answers: a start the board's "
        "answer refuses (`PARAMS_MISMATCH`, `PARAMS_CLAMPED`, "
        "`FIRMWARE_OUTDATED`) arrives as a `sidecar.error` event for the box, "
        "with `START` never sent and the port in `ERROR`. On a "
        "recording session RHX recording begins first and an `INTAN_*` "
        "refusal comes before the box starts. Opens the round and marks "
        "the session `running` if this is the round's first box. "
        "`SESSION_INVALID` for a box with no confirmed mapping, and, with "
        "`detail.boxes`, for a box whose board does not carry its mapped "
        "sketch's current build (`ARCHITECTURE.md#what-a-board-carries`); "
        "both come before RHX or the box starts. Long-running on a recording "
        "session; the client raises its reply timeout.",
    ),
    Command(
        "port.stopSession",
        args=obj(f("box", INT)),
        result=_STATE,
        doc="Sends the literal `STOP` line and does **not** force the "
        "transition: the firmware ends the run at its next trial boundary with "
        "its own end-of-session strobe, and the port leaves `IN_SESSION` when "
        "the sidecar sees it. A box that isn't running is a no-op (its run "
        "already ended, or never began). `ILLEGAL_TRANSITION` with "
        "`detail.box` when a running box's port did not take `STOP` -- it left "
        "the session, or the write failed -- so the box is not stopping.",
    ),
    #
    # Prefixes and session records live in the same SQLite database as
    # cohorts. The per-strobe file writing happens sidecar-side and is not a
    # command (`DATA.md#crash-safety`).
    Command(
        "prefixes.list",
        result=obj(f("prefixes", ListOf(Ref("Prefix")))),
        doc="Every session prefix. Prefixes are global, shared across all "
        "cohorts (`DATA.md#sessions-and-runs`).",
        section="Prefixes and sessions",
    ),
    Command(
        "prefixes.create",
        args=obj(f("name", STR)),
        result=obj(f("prefix", Ref("Prefix"))),
        doc="Name-unique; rejected with `PREFIX_NAME_TAKEN`. Broadcasts "
        "`prefixes.updated`.",
    ),
    Command(
        "prefixes.delete",
        args=obj(f("id", STR)),
        result=obj(f("deleted", BOOL)),
        doc="Removes the prefix from the list only — never touches folders "
        "already written under the name. Broadcasts `prefixes.updated`.",
    ),
    Command(
        "sessions.suggestNumber",
        args=obj(f("prefixId", STR)),
        result=obj(
            f(
                "suggestion",
                nullable(STR),
                doc="The prefix's highest numeric session number + 1; null when "
                "it has no numeric history.",
            ),
            f(
                "sameDayNumbers",
                ListOf(STR),
                doc="Numbers already used for this prefix today. Drives the "
                "**soft** reuse warning — reuse is legal, never blocked.",
            ),
        ),
        doc="The session-number pre-fill for the setup step. Aborted sessions "
        "count toward neither field: they never wrote data, so their numbers "
        "stay claimable.",
    ),
    Command(
        "sessions.create",
        args=obj(
            f("cohortId", STR),
            f("prefixId", STR),
            f("sessionNumber", STR, doc="Free text; required and non-blank."),
            f(
                "durationMinutes",
                INT,
                optional=True,
                doc="Optional per-box time limit, a positive whole number of "
                "minutes. The sidecar sends `STOP` to each box that long after "
                "*that box's* start — per box, because boxes can be started "
                "individually. Omitted means the session runs until stopped.",
            ),
            f(
                "recording",
                BOOL,
                optional=True,
                doc="True makes the session an Intan recording as well "
                "(`RECORDING.md#start-and-end`): `Session.recording` is then "
                "`{runs: []}` rather than null, and starting a round refuses "
                "unless `intan.configure` has run for it.",
            ),
        ),
        result=_SESSION,
        doc="Create a session in status `configuring` and make its folder. "
        "`SESSION_NOT_READY` if the cohort has no animals; `SESSION_INVALID` for an unknown cohort or prefix, a blank "
        "number, a bad duration, or a folder that can't be created. Broadcasts "
        "`session.lifecycle`.",
    ),
    Command(
        "sessions.abandon",
        args=obj(f("sessionId", STR)),
        result=_SESSION,
        doc="Discard a session still in `configuring` (the mapping step's "
        "Back): marks it `aborted`, clears any confirmed-but-unstarted mapping "
        "from the runner, drops an unstarted recording setup, and hands the "
        "rig back to the utility baseline. Nothing on disk is touched. A "
        "recording Start All began before any box started is stopped, and its "
        "run is kept on the aborted session, since RHX's files exist "
        "(`RECORDING.md`): the reply can then take RHX's stop, about 16 s at "
        "worst. `SESSION_INVALID` once a round has run.",
    ),
    Command(
        "sessions.confirmMapping",
        args=obj(f("sessionId", STR), f("boxes", ListOf(Ref("SessionBoxMapping")))),
        result=obj(f("ok", BOOL)),
        doc="Load one round's box → animal → sketch mapping into the runner and "
        "build each box's `SET` lines from its sketch's Task Profile and "
        "`config`. `TASK_PROFILE_INVALID` when a parameter cannot be sent, "
        "naming the box and the reason: a value of the wrong type for its "
        "field (the board would read `4.9` as 4), or one too long for a "
        "`SET` line (`SET_LINE_MAX`), which the board could not report "
        "(`TASKS.md#the-length-cap`). `SESSION_INVALID` for a mapping missing "
        "its box, sketch, or an animal of this cohort, or naming a box or an "
        "animal twice; any animal of the cohort may take any box. From here until the "
        "session lets go the rig is **held**: no baseline restore runs. "
        "Broadcasts `session.lifecycle`. "
        "Waits for a rig definition write in progress (`TASKS.md#the-rig-definition`).",
    ),
    Command(
        "sessions.flash",
        args=obj(
            f("sessionId", STR),
            f("boxes", ListOf(INT), doc="Queued in this order — the placement walk's."),
        ),
        result=Ref("FlashQueueStatus"),
        doc="Queue the held mapping's sketches onto these boxes "
        "(`ARCHITECTURE.md#flash-sequence`). **Returns once they are queued**; "
        "progress arrives on `flash.queue`, so leaving the Boxes step or "
        "reloading loses nothing. Each box's sketch is read from the mapping "
        "when its flash runs, so a mapping confirmed again in between gets its "
        "own sketch, and a box it no longer maps is skipped. Lands in `IDLE` "
        "for the runner; never pinned. `SESSION_INVALID` unless this session "
        "holds the rig and every box is in its mapping and not running. A new "
        "`sessions.confirmMapping`, `sessions.endRound`, `sessions.end` or "
        "`sessions.abandon` drops what is still queued.",
    ),
    Command(
        "sessions.status",
        args=obj(f("sessionId", STR)),
        result=obj(
            f("session", Ref("Session")),
            f(
                "boxes",
                ListOf(Ref("SessionBox")),
                doc="The round on the rig. Empty before a mapping is confirmed, "
                "between rounds, and for any session that does not hold the rig.",
            ),
            f(
                "ranAnimalIds",
                ListOf(STR),
                doc="Animals with a recorded run in this session, so the Boxes "
                "step can offer the ones still to run "
                "(`ARCHITECTURE.md#mapping-and-the-placement-walk`). A run is "
                "recorded when it ends.",
            ),
        ),
        doc="What Mission Control renders. The runner is the authority on the "
        "confirmed mapping and which boxes are live, so a reopened window asks "
        "rather than trusting a stale copy.",
    ),
    Command(
        "sessions.startAll",
        args=obj(f("sessionId", STR)),
        result=_SESSION,
        doc="Enter `IN_SESSION` on every box of the confirmed mapping not "
        "already running, open the round, and mark the session "
        "`running`. On a recording session RHX recording begins **before any "
        "box starts**, and an `INTAN_*` refusal (no recording configured for "
        "this round, RHX unreachable) leaves every box untouched — a session "
        "quietly missing its electrophysiology cannot be re-run. Every box not "
        "running must carry its mapped sketch's current build first "
        "(`ARCHITECTURE.md#what-a-board-carries`): otherwise `SESSION_INVALID` "
        "with `detail.boxes` naming each one, before RHX or any box starts. "
        "A box whose board then refuses its parameters is reported per box as "
        "`sidecar.error`, as for `port.startSession`. "
        "Broadcasts `session.lifecycle`. Long-running on a recording session; the client "
        "raises its reply timeout.",
    ),
    Command(
        "sessions.endRound",
        args=obj(f("sessionId", STR)),
        result=_SESSION,
        doc="End the current round's runs, close its `rounds` entry, clear "
        "the runner's mapping and hand the rig back to the utility baseline — "
        "leaving the session **between rounds**: still `running` and held, "
        "with no boxes. The sidecar never finalizes here; the operator maps "
        "the next round (any animals, one that already ran included, in any "
        "boxes) or ends the session with `sessions.end`. Stops "
        "boxes as `sessions.end` does, gracefully on a recording.",
    ),
    Command(
        "sessions.resume",
        args=obj(f("sessionId", STR)),
        result=_SESSION,
        doc="Continue one of **today's** sessions with another round — a "
        "crash-orphaned `running` one (the app closed between rounds) or a "
        "`completed` one ended too early. Closes any round a crash left "
        "open, sets `running`, and re-holds the session in the between-rounds "
        "state `sessions.endRound` leaves. Nothing resumes mid-round. "
        "`SESSION_INVALID` for another day's session (its folder is named for "
        "that date), one that never ran a round, or while a different session "
        "is held.",
    ),
    Command(
        "sessions.end",
        args=obj(f("sessionId", STR)),
        result=_SESSION,
        doc="Finish the session: stop every box, finalize files, close the "
        "open round, mark it `completed`, and release the rig to the "
        "utility baseline. A behavior-only session sends `STOP` and waits only "
        "briefly, cutting the trial in flight; a **recording** waits for each "
        "box's own end strobe (`intan.status.waitingOn`, cut short by "
        "`intan.forceStop`), then post-rolls and stops RHX "
        "(`RECORDING.md#start-and-end`). Only the **held** session's boxes are "
        "stopped: closing out a crash orphan while another session runs marks "
        "the orphan and touches nothing live. The only command that finishes a "
        "session. Long-running on a recording; the client raises its reply "
        "timeout.",
    ),
    Command(
        "sessions.active",
        result=Ref("ActiveSessions"),
        doc="The global 'what is running?' query — argument-free, so a client "
        "with no prior knowledge of ids (the Launch page, a reconnecting "
        "window) can discover the running session. The `running` slot comes "
        "from the live runner; `configuring` and `stale` come from the "
        "database. The same payload is broadcast as `session.lifecycle`.",
    ),
)

EVENTS = (
    Event(
        "prefixes.updated",
        Ref("PrefixesUpdatedData"),
        doc="The full prefix list, pushed after `prefixes.create` or "
        "`prefixes.delete` and replayed on connect — the `cohorts.updated` "
        "pattern.",
    ),
    Event(
        "session.telemetry",
        Ref("BoxTelemetry"),
        doc="Pushed on every strobe that updates a rolling live metric. Not "
        "batched like `port.output`: metric updates are far lower-frequency "
        "than raw strobes.",
    ),
    Event(
        "session.animalEnded",
        Ref("AnimalEnded"),
        doc="One animal's run finalized and recorded.",
    ),
    Event(
        "session.lifecycle",
        Ref("ActiveSessions"),
        doc="Broadcast whenever session identity or status changes — create, "
        "abandon, confirmMapping, startAll (or a round's first "
        "`port.startSession`), endRound, resume, end, and an applied tidy. A "
        "full snapshot, not a delta: a second window learns 'ended' by seeing "
        "`running: null`, with no merge logic to get wrong. Per-box liveness "
        "is deliberately not re-broadcast here — `port.state` is that channel, "
        "and `boxes[].running` in the snapshot is point-in-time.",
    ),
)

ERRORS = (
    ErrorCode("PREFIX_NAME_TAKEN", "A prefix with that name already exists."),
    ErrorCode(
        "SESSION_INVALID",
        "A session command that can't apply: unknown session, cohort or "
        "prefix; a mapping naming a box or animal outside the session; a box "
        "with no confirmed mapping; or a lifecycle step from the wrong state "
        "(abandoning a session that ran, resuming another day's, recovering "
        "while a box runs).",
    ),
    ErrorCode(
        "SESSION_NOT_READY",
        "`sessions.create` against a cohort with no animals.",
    ),
    ErrorCode(
        "PARAMS_MISMATCH",
        "A start refused because the board's `PARAMS <n> <crc32>` reply does "
        "not match the parameters the host sent: `detail.reason` is `count` "
        "(the board did not parse every key) or `crc` (a line arrived cut or "
        "garbled). Nothing was started (`TASKS.md#the-start-line`).",
    ),
    ErrorCode(
        "PARAMS_CLAMPED",
        "A start refused because the board could not hold a value as sent "
        "(`CLAMPED <key>`): its clamp would move it, it is outside the range its "
        "field holds (a 16-bit `int` for a count, 0 to 2^32 - 1 for a duration), "
        "or the board read the text as something else (`4.9` as "
        "4, `abc` as 0). `detail.keys` names them (`*` for more than it can "
        "list). Changing the value fixes it, and reflashing does not. Nothing "
        "was started (`TASKS.md#confirming-the-parameters`).",
    ),
    ErrorCode(
        "FIRMWARE_OUTDATED",
        "A start refused because the board never answered the `SET` lines with "
        "`PARAMS`: it carries a sketch older than this app. Reflash it. "
        "Nothing was started (`TASKS.md#the-start-line`).",
    ),
)
