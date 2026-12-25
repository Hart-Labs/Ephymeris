"""Serial ports, detected boards, and the flash queue."""

PortStateName = Literal["IDLE", "PASSTHROUGH", "FLASHING", "RESETTING", "IN_SESSION", "ERROR"]
"""Per-port state machine names. One owner at a time: FLASHING, RESETTING and IN_SESSION are each exclusive,
and the first two force-release PASSTHROUGH and auto-resume it afterward."""

class OutputLine:
    """One passthrough console line. Debug output, never persisted beyond the sidecar's capped in-memory ring
    buffer."""

    dir: Literal["rx", "tx"]
    """Sent commands interleave as `tx`, so scrollback stays chronological."""
    text: str
    ts: float

class DetectedBoard:
    """A board the out-of-band `arduino-cli board list` poll has seen."""

    hardwareId: str
    address: str
    fqbn: str | None
    boxId: int | None
    """`null` for a board no box is bound to."""

FlashOrigin = Literal["baseline", "session", "debug"]
"""Who asked for a flash, which fixes how it runs: `baseline` is a utility restore (never waits, only takes an
`IDLE` port), `session` flashes the held mapping's sketch and lands in `IDLE` for the runner, `debug` is the
operator's own choice and is **pinned** against automatic restores (`UtilityBaselineState`)."""

FlashJobState = Literal["queued", "waiting", "flashing", "done", "failed"]
"""`waiting` = its turn came but its port has another owner; it waits up to three minutes. A port in `ERROR`,
or a box with no board, fails at once."""

class FlashJobStatus:
    """The last flash queued for one box. It stays after it ends, until another flash of that box replaces it
    or a cancel clears it."""

    origin: FlashOrigin
    sketchPath: str | None
    sketchName: str | None
    state: FlashJobState
    detail: str | None
    """Why it waits or failed, the parsed `arduino-cli` message included; for a landed `debug` flash, whether
    its console opened."""

class FlashBoxStatus:
    box: int
    job: FlashJobStatus | None
    """Null when nothing was queued for it. A restore appears only once it decides to flash; `utility.updated`
    covers the rest."""
    carries: {"path": str, "name": str} | None
    """The sketch this process last flashed to the board now bound here. Null when that is not known: after a
    restart, a failed flash, or a replug."""

class FlashQueueStatus:
    """The whole flash queue, every box — one snapshot, shared by the commands and the `flash.queue` event."""

    boxes: list[FlashBoxStatus]

class PortTelemetry:
    """Debug Mode's counterpart to `BoxTelemetry`. No `animalId`: a task started by hand from the console is
    nobody's run and records nothing."""

    box: int
    running: bool
    """A task started with `port.sendStart` is still running. Goes false when the board emits its
    `END_SESSION` strobe or the port leaves PASSTHROUGH — observed by the sidecar, never assumed."""
    metrics: list[TelemetryMetric]

class PortStateData:
    box: int
    state: PortStateName
    prev: PortStateName
    reason: str

class PortOutputData:
    box: int
    lines: list[OutputLine]

class BoardsPresenceData:
    boards: list[DetectedBoard]

class FlashProgressData:
    box: int
    phase: Literal["compile", "upload"]
    stream: Literal["stdout", "stderr"]
    text: str

@command("port.passthrough.open")
def _(
    box: int,
    baud: NotRequired[int],  # Omitted means the configured `defaultBaud`.
) -> {"state": PortStateName}:
    """Open the box's serial console: `IDLE` → `PASSTHROUGH`. Output then arrives as `port.output`.
    `PORT_NOT_BOUND` for a box with no bound board, `PORT_OPEN_FAILED` when the board is absent or the port
    busy."""

@command("port.passthrough.close")
def _(box: int) -> {"state": PortStateName}:
    """Close the console: `PASSTHROUGH` → `IDLE`. An idle port then becomes eligible for a utility-baseline
    restore."""

@command("port.send")
def _(
    box: int,
    text: str,
    lineEnding: NotRequired[Literal["none", "lf", "cr", "crlf"]],  # Default `lf`.
) -> {"bytesWritten": int}:
    """Write one line to the open console. The sent text is echoed into `port.output` as `dir: "tx"`. Rejected
    with `SEND_NOT_PASSTHROUGH` unless the port is in `PASSTHROUGH`."""

@command("port.sendStart")
def _(
    box: int,
    sketchPath: str,  # The sketch believed to be on the board; its Task Profile shapes the line.
    config: NotRequired[dict[str, Any]],  # Keyed by `metadataKey`, exactly as in a session mapping.
) -> {
    "command": str,  # The `START` line as sent, for the console's record.
    "bytesWritten": int,  # Of the `START` line alone.
}:
    """Debug Mode's **Send START**: builds the parameter block from the named sketch's Task Profile exactly as
    `sessions.confirmMapping` does (a sketch with no profile gets a bare `SET`), sends it as `SET` lines and
    holds the board's `PARAMS` reply against what was sent. Only a confirmed block is followed by a bare
    `START`, and then live scoring is armed, reported as `port.telemetry`. No `SEED` token and nothing
    recorded: this is not a run. `SKETCH_UNKNOWN` for an undiscovered path; `TASK_PROFILE_INVALID` when a
    parameter cannot be sent: a value of the wrong type for its field (the message names the field) or one too
    long for a `SET` line; `PARAMS_MISMATCH`, `PARAMS_CLAMPED` or `FIRMWARE_OUTDATED` when the board's reply
    refuses the start, with nothing started; `SEND_NOT_PASSTHROUGH` unless the port is in `PASSTHROUGH`. To
    end the run, send `STOP` with `port.send` and wait for `port.telemetry.running` to go false — the board
    ends it. Waits for a rig definition write in progress."""

@command("port.reset")
def _(box: int) -> {"state": PortStateName, "resumedPassthrough": bool}:
    """DTR toggle through `RESETTING`, with the same passthrough release-and-resume as a flash."""

@command("flash.enqueue")
def _(
    boxes: list[int],  # Flashed in this order, one at a time.
    sketchPath: str,  # Must be a path in the current discovery result.
    # Open the console at this baud once a box lands, unless the flash already resumed one it took. Without it
    # the box lands in `IDLE`.
    baud: NotRequired[int],
) -> FlashQueueStatus:
    """Queue a Debug Mode flash of one sketch onto these boxes. **Returns once they are queued**; progress
    arrives on `flash.queue` and `flash.progress`, and survives the dialog closing or the window reloading.
    Each box waits its turn and for its port — taking a console it finds open and resuming it after — and is
    **pinned** against automatic baseline restores once flashed (`UtilityBaselineState`). One box failing does
    not stop the rest. `SKETCH_UNKNOWN` for a path outside discovery — the bundled library and saved task
    profiles are the only flashable sketches, enforced here and not just by the picker."""

@command("flash.cancel")
def _(
    boxes: NotRequired[list[int]],  # Default: every box.
) -> FlashQueueStatus:
    """Drop queued session and Debug flashes. A flash already under way finishes: stopping an upload part-way
    leaves a board nobody can name. Never touches a baseline restore."""

@command("flash.status")
def _() -> FlashQueueStatus:
    """The flash queue as it stands. Also replayed on connect as `flash.queue`; this exists for a window that
    attaches later."""

@command("port.error.ack")
def _(box: int) -> {"state": PortStateName}:
    """`ERROR` → `IDLE`. The only way out of `ERROR`: a board dropping mid-session is a hard stop that a
    person clears, never an automatic recovery."""

event("port.state", PortStateData)
"""Emitted on **every** transition, and replayed for all six boxes on connect (with `prev` equal to `state`).
The client renders this and never predicts a transition."""

event("port.output", PortOutputData)
"""Passthrough console lines, **batched** on a ~20 Hz tick per port rather than one message per line, with
sent commands interleaved as `tx` so scrollback stays chronological. Never persisted beyond the sidecar's
capped in-memory ring buffer."""

event("port.telemetry", PortTelemetry)
"""Live metrics for a task started from Debug Mode with `port.sendStart`, scored by the **same `MetricSet`** a
session uses so the bench and the session never disagree about what P(hit) means. Sent when the run is armed,
at most once per `port.output` batch after that, and once more when it ends. Not replayed on connect; every
payload is the whole picture."""

event("boards.presence", BoardsPresenceData)
"""The out-of-band `arduino-cli board list` poll. Never opens a port, so it never contends with the port state
machine. Includes boards bound to no box (`boxId: null`) so Settings can offer them. Replayed on connect."""

event("flash.progress", FlashProgressData)
"""One line of `arduino-cli` output from a session or Debug flash, tagged by `box` (no `corr`: the flash
outlives the command that queued it). A baseline restore's output is logged, not sent."""

event("flash.queue", FlashQueueStatus)
"""The flash queue, whenever a job is queued, waits, starts, ends or is cancelled. Replayed on connect."""

error("ILLEGAL_TRANSITION")
"""Operation not permitted from the port's current state. `detail` carries `from` and `to`. Disabled buttons
are a courtesy; this is the enforcement."""

error("SEND_NOT_PASSTHROUGH")
"""A console write (`port.send`, `port.sendStart`) to a port not in `PASSTHROUGH`."""

error("PORT_NOT_BOUND")
"""No board is bound to that box number. An unbound box still exists on the wire and reports `IDLE`."""

error("PORT_OPEN_FAILED")
"""Serial open failed — board absent, port busy, or permissions."""
