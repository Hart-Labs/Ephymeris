"""Serial ports, detected boards, and the flash queue."""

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

SHAPES = (
    # Hardware / discovery
    Shape(
        "PortStateName",
        lit("IDLE", "PASSTHROUGH", "FLASHING", "RESETTING", "IN_SESSION", "ERROR"),
        doc="Per-port state machine names (`ARCHITECTURE.md#port-state-machine`). One owner at a "
        "time: FLASHING, RESETTING and IN_SESSION are each exclusive, and the "
        "first two force-release PASSTHROUGH and auto-resume it afterward.",
    ),
    Shape(
        "OutputLine",
        obj(
            f("dir", lit("rx", "tx"), doc="Sent commands interleave as `tx`, so scrollback stays chronological."),
            f("text", STR),
            f("ts", FLOAT),
        ),
        doc="One passthrough console line. Debug output, never persisted beyond "
        "the sidecar's capped in-memory ring buffer.",
    ),
    Shape(
        "DetectedBoard",
        obj(
            f("hardwareId", STR),
            f("address", STR),
            f("fqbn", nullable(STR)),
            f("boxId", nullable(INT), doc="`null` for a board no box is bound to."),
        ),
        doc="A board the out-of-band `arduino-cli board list` poll has seen.",
    ),
    # The flash queue (ARCHITECTURE.md#the-flash-queue)
    Shape(
        "FlashOrigin",
        lit("baseline", "session", "debug"),
        doc="Who asked for a flash, which fixes how it runs: `baseline` is a "
        "utility restore (never waits, only takes an `IDLE` port), `session` "
        "flashes the held mapping's sketch and lands in `IDLE` for the runner, "
        "`debug` is the operator's own choice and is **pinned** against "
        "automatic restores (`UtilityBaselineState`).",
    ),
    Shape(
        "FlashJobState",
        lit("queued", "waiting", "flashing", "done", "failed"),
        doc="`waiting` = its turn came but its port has another owner; it waits "
        "up to three minutes. A port in `ERROR`, or a box with no board, fails "
        "at once.",
    ),
    Shape(
        "FlashJobStatus",
        obj(
            f("origin", Ref("FlashOrigin")),
            f("sketchPath", nullable(STR)),
            f("sketchName", nullable(STR)),
            f("state", Ref("FlashJobState")),
            f(
                "detail",
                nullable(STR),
                doc="Why it waits or failed, the parsed `arduino-cli` message "
                "included; for a landed `debug` flash, whether its console opened.",
            ),
        ),
        doc="The last flash queued for one box. It stays after it ends, until "
        "another flash of that box replaces it or a cancel clears it.",
    ),
    Shape(
        "FlashBoxStatus",
        obj(
            f("box", INT),
            f(
                "job",
                nullable(Ref("FlashJobStatus")),
                doc="Null when nothing was queued for it. A restore appears only "
                "once it decides to flash; `utility.updated` covers the rest.",
            ),
            f(
                "carries",
                nullable(obj(f("path", STR), f("name", STR))),
                doc="The sketch this process last flashed to the board now bound "
                "here (`ARCHITECTURE.md#what-a-board-carries`). Null when that is "
                "not known: after a restart, a failed flash, or a replug.",
            ),
        ),
    ),
    Shape(
        "FlashQueueStatus",
        obj(f("boxes", ListOf(Ref("FlashBoxStatus")))),
        doc="The whole flash queue, every box — one snapshot, shared by the "
        "commands and the `flash.queue` event.",
    ),
    Shape(
        "PortTelemetry",
        obj(
            f("box", INT),
            f(
                "running",
                BOOL,
                doc="A task started with `port.sendStart` is still running. Goes "
                "false when the board emits its `END_SESSION` strobe or the port "
                "leaves PASSTHROUGH — observed by the sidecar, never assumed.",
            ),
            f("metrics", ListOf(Ref("TelemetryMetric"))),
        ),
        doc="Debug Mode's counterpart to `BoxTelemetry`. No `animalId`: a task "
        "started by hand from the console is nobody's run and records nothing.",
    ),
    Shape(
        "PortStateData",
        obj(
            f("box", INT),
            f("state", Ref("PortStateName")),
            f("prev", Ref("PortStateName")),
            f("reason", STR),
        ),
    ),
    Shape("PortOutputData", obj(f("box", INT), f("lines", ListOf(Ref("OutputLine"))))),
    Shape("BoardsPresenceData", obj(f("boards", ListOf(Ref("DetectedBoard"))))),
    Shape(
        "FlashProgressData",
        obj(
            f("box", INT),
            f("phase", lit("compile", "upload")),
            f("stream", lit("stdout", "stderr")),
            f("text", STR),
        ),
    ),
)

COMMANDS = (
    Command(
        "port.passthrough.open",
        args=obj(
            f(
                "box",
                INT,
            ),
            f(
                "baud",
                INT,
                optional=True,
                doc="Omitted means the configured `defaultBaud`.",
            ),
        ),
        result=_STATE,
        doc="Open the box's serial console: `IDLE` → `PASSTHROUGH` "
        "(`ARCHITECTURE.md#flashing-reset-and-passthrough`). Output then "
        "arrives as `port.output`. `PORT_NOT_BOUND` for a box with no bound "
        "board, `PORT_OPEN_FAILED` when the board is absent or the port busy.",
        section="Ports",
    ),
    Command(
        "port.passthrough.close",
        args=obj(f("box", INT)),
        result=_STATE,
        doc="Close the console: `PASSTHROUGH` → `IDLE`. An idle port then "
        "becomes eligible for a utility-baseline restore.",
    ),
    Command(
        "port.send",
        args=obj(
            f("box", INT),
            f("text", STR),
            f("lineEnding", lit("none", "lf", "cr", "crlf"), optional=True, doc="Default `lf`."),
        ),
        result=obj(f("bytesWritten", INT)),
        doc="Write one line to the open console. The sent text is echoed into "
        "`port.output` as `dir: \"tx\"`. Rejected with `SEND_NOT_PASSTHROUGH` "
        "unless the port is in `PASSTHROUGH`.",
    ),
    Command(
        "port.sendStart",
        args=obj(
            f("box", INT),
            f("sketchPath", STR, doc="The sketch believed to be on the board; its Task Profile shapes the line."),
            f("config", MapOf(ANY), optional=True, doc="Keyed by `metadataKey`, exactly as in a session mapping."),
        ),
        result=obj(
            f("command", STR, doc="The `START` line as sent, for the console's record."),
            f("bytesWritten", INT, doc="Of the `START` line alone."),
        ),
        doc="Debug Mode's **Send START**: builds the parameter block from the "
        "named sketch's Task Profile exactly as `sessions.confirmMapping` does "
        "(a sketch with no profile gets a bare `SET`), sends it as `SET` lines "
        "and holds the board's `PARAMS` reply against what was sent. Only a "
        "confirmed block is followed by a bare `START`, and then live scoring "
        "is armed, reported as `port.telemetry`. "
        "No `SEED` token and nothing recorded: this is not a run. "
        "`SKETCH_UNKNOWN` for an undiscovered path; `TASK_PROFILE_INVALID` "
        "when a parameter cannot be sent: a value of the wrong type for its "
        "field (the message names the field) or one too long for a `SET` line "
        "(`TASKS.md#the-length-cap`); "
        "`PARAMS_MISMATCH`, `PARAMS_CLAMPED` or `FIRMWARE_OUTDATED` when the "
        "board's reply refuses the start, with nothing started; "
        "`SEND_NOT_PASSTHROUGH` unless the port "
        "is in `PASSTHROUGH`. To end the run, send `STOP` with `port.send` and "
        "wait for `port.telemetry.running` to go false — the board ends it. "
        "Waits for a rig definition write in progress (`TASKS.md#the-rig-definition`).",
    ),
    Command(
        "port.reset",
        args=obj(f("box", INT)),
        result=obj(f("state", Ref("PortStateName")), f("resumedPassthrough", BOOL)),
        doc="DTR toggle through `RESETTING`, with the same passthrough "
        "release-and-resume as a flash "
        "(`ARCHITECTURE.md#flashing-reset-and-passthrough`).",
    ),
    Command(
        "flash.enqueue",
        args=obj(
            f("boxes", ListOf(INT), doc="Flashed in this order, one at a time."),
            f("sketchPath", STR, doc="Must be a path in the current discovery result."),
            f(
                "baud",
                INT,
                optional=True,
                doc="Open the console at this baud once a box lands, unless the "
                "flash already resumed one it took. Without it the box lands in "
                "`IDLE`.",
            ),
        ),
        result=Ref("FlashQueueStatus"),
        doc="Queue a Debug Mode flash of one sketch onto these boxes "
        "(`ARCHITECTURE.md#the-flash-queue`). **Returns once they are queued**; "
        "progress arrives on `flash.queue` and `flash.progress`, and survives "
        "the dialog closing or the window reloading. Each box waits its turn "
        "and for its port — taking a console it finds open and resuming it "
        "after — and is **pinned** against automatic baseline restores once "
        "flashed (`UtilityBaselineState`). One box failing does not stop the "
        "rest. `SKETCH_UNKNOWN` for a path outside discovery — the bundled "
        "library and saved task profiles are the only flashable sketches, "
        "enforced here and not just by the picker.",
    ),
    Command(
        "flash.cancel",
        args=obj(f("boxes", ListOf(INT), optional=True, doc="Default: every box.")),
        result=Ref("FlashQueueStatus"),
        doc="Drop queued session and Debug flashes. A flash already under way "
        "finishes: stopping an upload part-way leaves a board nobody can name. "
        "Never touches a baseline restore.",
    ),
    Command(
        "flash.status",
        result=Ref("FlashQueueStatus"),
        doc="The flash queue as it stands. Also replayed on connect as "
        "`flash.queue`; this exists for a window that attaches later.",
    ),
    Command(
        "port.error.ack",
        args=obj(f("box", INT)),
        result=_STATE,
        doc="`ERROR` → `IDLE`. The only way out of `ERROR`: a board dropping "
        "mid-session is a hard stop that a person clears, never an automatic "
        "recovery (`ARCHITECTURE.md#port-state-machine`).",
    ),
)

EVENTS = (
    Event(
        "port.state",
        Ref("PortStateData"),
        doc="Emitted on **every** transition, and replayed for all six boxes "
        "on connect (with `prev` equal to `state`). The client renders this and "
        "never predicts a transition.",
    ),
    Event(
        "port.output",
        Ref("PortOutputData"),
        doc="Passthrough console lines, **batched** on a ~20 Hz tick per port "
        "rather than one message per line, with sent commands interleaved as "
        "`tx` so scrollback stays chronological. Never persisted beyond the "
        "sidecar's capped in-memory ring buffer "
        "(`ARCHITECTURE.md#flashing-reset-and-passthrough`).",
    ),
    Event(
        "port.telemetry",
        Ref("PortTelemetry"),
        doc="Live metrics for a task started from Debug Mode with "
        "`port.sendStart`, scored by the **same `MetricSet`** a session uses so "
        "the bench and the session never disagree about what P(hit) means. "
        "Sent when the run is armed, at most once per `port.output` batch "
        "after that, and once more when it ends. Not replayed on connect; "
        "every payload is the whole picture.",
    ),
    Event(
        "boards.presence",
        Ref("BoardsPresenceData"),
        doc="The out-of-band `arduino-cli board list` poll "
        "(`ARCHITECTURE.md#boxes-and-boards`). Never opens a port, so it never "
        "contends with the port state machine. Includes boards bound to no "
        "box (`boxId: null`) so Settings can offer them. Replayed on connect.",
    ),
    Event(
        "flash.progress",
        Ref("FlashProgressData"),
        doc="One line of `arduino-cli` output from a session or Debug flash, "
        "tagged by `box` (no `corr`: the flash outlives the command that "
        "queued it). A baseline restore's output is logged, not sent.",
    ),
    Event(
        "flash.queue",
        Ref("FlashQueueStatus"),
        doc="The flash queue, whenever a job is queued, waits, starts, ends or "
        "is cancelled. Replayed on connect "
        "(`ARCHITECTURE.md#the-flash-queue`).",
    ),
)

ERRORS = (
    ErrorCode(
        "ILLEGAL_TRANSITION",
        "Operation not permitted from the port's current state "
        "(`ARCHITECTURE.md#port-state-machine`). `detail` carries `from` and "
        "`to`. Disabled buttons are a courtesy; this is the enforcement.",
    ),
    ErrorCode(
        "SEND_NOT_PASSTHROUGH",
        "A console write (`port.send`, `port.sendStart`) to a port not in "
        "`PASSTHROUGH`.",
    ),
    ErrorCode(
        "PORT_NOT_BOUND",
        "No board is bound to that box number. An unbound box still exists on "
        "the wire and reports `IDLE`.",
    ),
    ErrorCode("PORT_OPEN_FAILED", "Serial open failed — board absent, port busy, or permissions."),
)
