"""Prefixes, sessions and running boxes."""

class Prefix:
    """Global — shared across cohorts."""

    id: str
    name: str

SessionStatus = Literal["configuring", "running", "completed", "aborted"]

class Round:
    """One set of animals run together in a session. Which animals, in which boxes, is on the session's run
    records."""

    order: int
    """0-based position in the session's sequence of rounds."""
    startedAt: str
    """When its first box started."""
    endedAt: str | None
    """Null while the round is open."""
    label: str | None
    """Set only on a round recorded before rounds existed: the name of the group that ran. Null on every round
    recorded since."""

class Session:
    id: str
    cohortId: str
    prefixId: str
    prefixName: str
    sessionNumber: str
    """Free text, not strictly numeric — never sort by it."""
    date: str
    """ISO `YYYY-MM-DD`."""
    startedAt: str
    endedAt: str | None
    clockStartedAt: str
    """When the session actually began running: the first round's start, or `startedAt` before any round ran.
    `startedAt` is when Step 1 created the record. Elapsed time and note offsets count from this."""
    clockEndedAt: str | None
    """The last round's end once every round is closed, else `endedAt`; null while the session is open. For a
    session recovered from files, the latest run's start plus its stream's span, once the index has read the
    files — derived, so shown as `~`."""
    status: SessionStatus
    folderPath: str
    rounds: list[Round]
    durationMinutes: int | None
    """Per-box time limit: the sidecar sends STOP to a box this many minutes after that box's own start. Null
    means no limit."""
    recording: SessionRecording | None
    """Set when the session is also an Intan recording: one entry per round recorded. Null = behavior only."""

ConfigFieldType = Literal["int", "float", "bool", "string"]

class SessionBoxMapping:
    """One box's session-local mapping + task config."""

    box: int
    animalId: str
    sketchPath: str
    config: dict[str, Any]
    """Keyed by `metadataKey`, per the Task Profile."""

class SessionBox:
    """One box as the runner sees it — the source Mission Control renders."""

    box: int
    animalId: str
    animalName: str
    sketchName: str
    sketchPath: str
    running: bool
    startedAt: str | None
    """When this box's current run began; null unless running. What lets a reloaded Mission Control resume its
    elapsed clocks."""
    ended: bool
    """This box's run in the round on the rig has finished and been recorded, and the box has not been started
    again. Cleared by a new mapping and by the box's next start. What lets a reloaded Mission Control tell a
    finished round from one never started."""

class TelemetryMetric:
    """One live metric: its rolling value, and its whole-run totals. The totals only grow within a run."""

    id: str
    value: float | None
    """P(hit) over the rolling window; null until a trial counts."""
    n: int
    """Counted (hit-or-miss) trials in the window — a window length, not a trial count."""
    triggered: int
    """Trials of this condition offered so far in the run: every arrival of its trigger, the open trial
    included."""
    counted: int
    """Those that ended as a hit or a miss. `triggered` minus this is the trials with no scored response, and
    the one open."""
    hits: int
    """Hits among `counted`: `hits / counted` is whole-run P(hit)."""

class BoxTelemetry:
    box: int
    animalId: str
    metrics: list[TelemetryMetric]

class AnimalEnded:
    box: int
    animalId: str
    stopReason: str
    filePath: str | None

class RunnerSession:
    """The runner-held session: the session and boxes of a `sessions.status` reply."""

    session: Session
    boxes: list[SessionBox]
    """The round on the rig. Empty when the runner holds no mapping: before one is confirmed, and between
    rounds."""

class ActiveSessions:
    """Everything unfinished, discoverable with no prior knowledge of ids. Also the session.lifecycle payload
    — one shape, one emitter."""

    running: RunnerSession | None
    """Keyed off the live runner, never a bare DB status query — a 'running' row with no live runner is a
    crash orphan. A held session with no boxes is BETWEEN ROUNDS, awaiting the next mapping or an end."""
    configuring: list[Session]
    """Setup never finished; legitimately resumable into the mapping flow."""
    stale: list[Session]
    """DB says 'running' but no runner holds them — a crash or a closed app. The .tsv on disk is the record; a
    same-day one can be continued with another round (`sessions.resume`), never mid-round."""
    confirmations: int
    """How many mappings `sessions.confirmMapping` has confirmed since the sidecar started. Nothing else in
    this payload is guaranteed to change when the same mapping is confirmed again, so this is how a client
    learns a new round is set up: a value it has not seen means clear every box's live run. Per process, not
    persisted."""

class PrefixesUpdatedData:
    prefixes: list[Prefix]

# Prefixes and session records live in the same SQLite database as cohorts. The per-strobe file writing
# happens sidecar-side and is not a command.

@command("port.startSession")
def _(box: int) -> {"state": PortStateName}:
    """Start one box of the confirmed mapping: open the port (the Mega DTR-resets), await `READY` (and the
    `INTERP=<n>` before it), send the `SET` lines built at `sessions.confirmMapping` (each block opened by
    `BEGIN`) one at a time and hold the board's `PARAMS <n> <crc32>` and any `CLAMPED <key>` against what was
    sent, then send `START SEED=<n>`, capture an optional `SEED`, and parse strobes. Requires `IDLE`. The
    reply returns at the claim, before the board answers: a start the board's answer refuses
    (`PARAMS_MISMATCH`, `PARAMS_CLAMPED`, `FIRMWARE_OUTDATED`) arrives as a `sidecar.error` event for the box,
    with `START` never sent and the port in `ERROR`. On a recording session RHX recording begins first and an
    `INTAN_*` refusal comes before the box starts. Opens the round and marks the session `running` if this is
    the round's first box. `SESSION_INVALID` for a box with no confirmed mapping, and, with `detail.boxes`,
    for a box whose board does not carry its mapped sketch's current build; both come before RHX or the box
    starts. Long-running on a recording session; the client raises its reply timeout."""

@command("port.stopSession")
def _(box: int) -> {"state": PortStateName}:
    """Sends the literal `STOP` line and does **not** force the transition: the firmware ends the run at its
    next trial boundary with its own end-of-session strobe, and the port leaves `IN_SESSION` when the sidecar
    sees it. A box that isn't running is a no-op (its run already ended, or never began). `ILLEGAL_TRANSITION`
    with `detail.box` when a running box's port did not take `STOP` -- it left the session, or the write
    failed -- so the box is not stopping."""

@command("prefixes.list")
def _() -> {"prefixes": list[Prefix]}:
    """Every session prefix. Prefixes are global, shared across all cohorts."""

@command("prefixes.create")
def _(name: str) -> {"prefix": Prefix}:
    """Name-unique; rejected with `PREFIX_NAME_TAKEN`. Broadcasts `prefixes.updated`."""

@command("prefixes.delete")
def _(id: str) -> {"deleted": bool}:
    """Removes the prefix from the list only — never touches folders already written under the name.
    Broadcasts `prefixes.updated`."""

@command("sessions.suggestNumber")
def _(prefixId: str) -> {
    # The prefix's highest numeric session number + 1; null when it has no numeric history.
    "suggestion": str | None,
    # Numbers already used for this prefix today. Drives the **soft** reuse warning — reuse is legal, never
    # blocked.
    "sameDayNumbers": list[str],
}:
    """The session-number pre-fill for the setup step. Aborted sessions count toward neither field: they never
    wrote data, so their numbers stay claimable."""

@command("sessions.create")
def _(
    cohortId: str,
    prefixId: str,
    sessionNumber: str,  # Free text; required and non-blank.
    # Optional per-box time limit, a positive whole number of minutes. The sidecar sends `STOP` to each box
    # that long after *that box's* start — per box, because boxes can be started individually. Omitted means
    # the session runs until stopped.
    durationMinutes: NotRequired[int],
    # True makes the session an Intan recording as well: `Session.recording` is then `{runs: []}` rather than
    # null, and starting a round refuses unless `intan.configure` has run for it.
    recording: NotRequired[bool],
) -> {"session": Session}:
    """Create a session in status `configuring` and make its folder. `SESSION_NOT_READY` if the cohort has no
    animals; `SESSION_INVALID` for an unknown cohort or prefix, a blank number, a bad duration, or a folder
    that can't be created. Broadcasts `session.lifecycle`."""

@command("sessions.abandon")
def _(sessionId: str) -> {"session": Session}:
    """Discard a session still in `configuring` (the mapping step's Back): marks it `aborted`, clears any
    confirmed-but-unstarted mapping from the runner, drops an unstarted recording setup, and hands the rig
    back to the utility baseline. Nothing on disk is touched. A recording Start All began before any box
    started is stopped, and its run is kept on the aborted session, since RHX's files exist: the reply can
    then take RHX's stop, about 16 s at worst. `SESSION_INVALID` once a round has run."""

@command("sessions.confirmMapping")
def _(sessionId: str, boxes: list[SessionBoxMapping]) -> {"ok": bool}:
    """Load one round's box → animal → sketch mapping into the runner and build each box's `SET` lines from
    its sketch's Task Profile and `config`. `TASK_PROFILE_INVALID` when a parameter cannot be sent, naming the
    box and the reason: a value of the wrong type for its field (the board would read `4.9` as 4), or one too
    long for a `SET` line (`SET_LINE_MAX`), which the board could not report. `SESSION_INVALID` for a mapping
    missing its box, sketch, or an animal of this cohort, or naming a box or an animal twice; any animal of
    the cohort may take any box. From here until the session lets go the rig is **held**: no baseline restore
    runs. Broadcasts `session.lifecycle`. Waits for a rig definition write in progress."""

@command("sessions.flash")
def _(
    sessionId: str,
    boxes: list[int],  # Queued in this order — the placement walk's.
) -> FlashQueueStatus:
    """Queue the held mapping's sketches onto these boxes. **Returns once they are queued**; progress arrives
    on `flash.queue`, so leaving the Boxes step or reloading loses nothing. Each box's sketch is read from the
    mapping when its flash runs, so a mapping confirmed again in between gets its own sketch, and a box it no
    longer maps is skipped. Lands in `IDLE` for the runner; never pinned. `SESSION_INVALID` unless this
    session holds the rig and every box is in its mapping and not running. A new `sessions.confirmMapping`,
    `sessions.endRound`, `sessions.end` or `sessions.abandon` drops what is still queued."""

@command("sessions.status")
def _(sessionId: str) -> {
    "session": Session,
    # The round on the rig. Empty before a mapping is confirmed, between rounds, and for any session that does
    # not hold the rig.
    "boxes": list[SessionBox],
    # Animals with a recorded run in this session, so the Boxes step can offer the ones still to run. A run is
    # recorded when it ends.
    "ranAnimalIds": list[str],
}:
    """What Mission Control renders. The runner is the authority on the confirmed mapping and which boxes are
    live, so a reopened window asks rather than trusting a stale copy."""

@command("sessions.startAll")
def _(sessionId: str) -> {"session": Session}:
    """Enter `IN_SESSION` on every box of the confirmed mapping not already running, open the round, and mark
    the session `running`. On a recording session RHX recording begins **before any box starts**, and an
    `INTAN_*` refusal (no recording configured for this round, RHX unreachable) leaves every box untouched — a
    session quietly missing its electrophysiology cannot be re-run. Every box not running must carry its
    mapped sketch's current build first: otherwise `SESSION_INVALID` with `detail.boxes` naming each one,
    before RHX or any box starts. A box whose board then refuses its parameters is reported per box as
    `sidecar.error`, as for `port.startSession`. Broadcasts `session.lifecycle`. Long-running on a recording
    session; the client raises its reply timeout."""

@command("sessions.endRound")
def _(sessionId: str) -> {"session": Session}:
    """End the current round's runs, close its `rounds` entry, clear the runner's mapping and hand the rig
    back to the utility baseline — leaving the session **between rounds**: still `running` and held, with no
    boxes. The sidecar never finalizes here; the operator maps the next round (any animals, one that already
    ran included, in any boxes) or ends the session with `sessions.end`. Stops boxes as `sessions.end` does,
    gracefully on a recording."""

@command("sessions.resume")
def _(sessionId: str) -> {"session": Session}:
    """Continue one of **today's** sessions with another round — a crash-orphaned `running` one (the app
    closed between rounds) or a `completed` one ended too early. Closes any round a crash left open, sets
    `running`, and re-holds the session in the between-rounds state `sessions.endRound` leaves. Nothing
    resumes mid-round. `SESSION_INVALID` for another day's session (its folder is named for that date), one
    that never ran a round, or while a different session is held."""

@command("sessions.end")
def _(sessionId: str) -> {"session": Session}:
    """Finish the session: stop every box, finalize files, close the open round, mark it `completed`, and
    release the rig to the utility baseline. A behavior-only session sends `STOP` and waits only briefly,
    cutting the trial in flight; a **recording** waits for each box's own end strobe
    (`intan.status.waitingOn`, cut short by `intan.forceStop`), then post-rolls and stops RHX. Only the
    **held** session's boxes are stopped: closing out a crash orphan while another session runs marks the
    orphan and touches nothing live. The only command that finishes a session. Long-running on a recording;
    the client raises its reply timeout."""

@command("sessions.active")
def _() -> ActiveSessions:
    """The global 'what is running?' query — argument-free, so a client with no prior knowledge of ids (the
    Launch page, a reconnecting window) can discover the running session. The `running` slot comes from the
    live runner; `configuring` and `stale` come from the database. The same payload is broadcast as
    `session.lifecycle`."""

event("prefixes.updated", PrefixesUpdatedData)
"""The full prefix list, pushed after `prefixes.create` or `prefixes.delete` and replayed on connect — the
`cohorts.updated` pattern."""

event("session.telemetry", BoxTelemetry)
"""Pushed on every strobe that updates a rolling live metric. Not batched like `port.output`: metric updates
are far lower-frequency than raw strobes."""

event("session.animalEnded", AnimalEnded)
"""One animal's run finalized and recorded."""

event("session.lifecycle", ActiveSessions)
"""Broadcast whenever session identity or status changes — create, abandon, confirmMapping, startAll (or a
round's first `port.startSession`), endRound, resume, end, and an applied tidy. A full snapshot, not a delta:
a second window learns 'ended' by seeing `running: null`, with no merge logic to get wrong. Per-box liveness
is deliberately not re-broadcast here — `port.state` is that channel, and `boxes[].running` in the snapshot is
point-in-time."""

error("PREFIX_NAME_TAKEN")
"""A prefix with that name already exists."""

error("SESSION_INVALID")
"""A session command that can't apply: unknown session, cohort or prefix; a mapping naming a box or animal
outside the session; a box with no confirmed mapping; or a lifecycle step from the wrong state (abandoning a
session that ran, resuming another day's, recovering while a box runs)."""

error("SESSION_NOT_READY")
"""`sessions.create` against a cohort with no animals."""

error("PARAMS_MISMATCH")
"""A start refused because the board's `PARAMS <n> <crc32>` reply does not match the parameters the host sent:
`detail.reason` is `count` (the board did not parse every key) or `crc` (a line arrived cut or garbled).
Nothing was started."""

error("PARAMS_CLAMPED")
"""A start refused because the board could not hold a value as sent (`CLAMPED <key>`): its clamp would move
it, it is outside the range its field holds (a 16-bit `int` for a count, 0 to 2^32 - 1 for a duration), or the
board read the text as something else (`4.9` as 4, `abc` as 0). `detail.keys` names them (`*` for more than it
can list). Changing the value fixes it, and reflashing does not. Nothing was started."""

error("FIRMWARE_OUTDATED")
"""A start refused because the board never answered the `SET` lines with `PARAMS`: it carries a sketch older
than this app. Reflash it. Nothing was started."""
