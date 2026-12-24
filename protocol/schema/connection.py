"""Connecting, settings, and the errors any command can answer with."""

from __future__ import annotations

from wire_dsl import (
    ANY,
    BOOL,
    Command,
    ErrorCode,
    Event,
    INT,
    ListOf,
    MapOf,
    Ref,
    STR,
    Shape,
    f,
    nullable,
    obj,
)

SHAPES = (
    # Settings (pushed shell → sidecar; the shell owns them — ARCHITECTURE.md#settings)
    Shape(
        "BoxBinding",
        obj(
            f("box", INT),
            f("hardwareId", nullable(STR), doc="USB serial number — stable across COM renumbering."),
            f("label", STR),
            f(
                "intanDigitalIn",
                nullable(INT),
                optional=True,
                doc="Which of the recording controller's digital inputs this box's "
                "sync line is wired to, 1–16 (`RECORDING.md#the-sync-line`). Null = the box is "
                "not wired for recording. A binding like `hardwareId`, and for the "
                "same reason a setting rather than part of the rig document: it "
                "describes a cable between two instruments, not the box.",
            ),
        ),
    ),
    Shape(
        "IntanSettings",
        obj(
            f("commandPort", INT),
            f("waveformPort", INT),
            f("spikePort", INT),
        ),
        doc="Where Intan RHX's three TCP servers listen. The host is not a "
        "setting: Ephymeris only ever talks to an RHX on this machine.",
    ),
    Shape(
        "EphymerisSettings",
        obj(
            f("dataDirectory", nullable(STR)),
            f("backupDirectory", nullable(STR)),
            f("arduinoCliPath", nullable(STR)),
            f("defaultBaud", INT),
            f("boxes", ListOf(Ref("BoxBinding"))),
            f(
                "intan",
                Ref("IntanSettings"),
                optional=True,
                doc="May be absent; both ends then fall back to RHX's default "
                "ports (5000/5001/5002).",
            ),
            f(
                "recordingDefaults",
                MapOf(ANY),
                optional=True,
                doc="The last recording setup the operator confirmed, offered as "
                "the next one's starting point. Shell-only.",
            ),
            f("reducedMotion", BOOL),
            f(
                "constellation",
                nullable(STR),
                doc="Zodiac layout id for the box-status constellation; null = "
                "the fixed default layout. Shell-only — the sidecar ignores it.",
            ),
            f(
                "constellationSlots",
                MapOf(INT),
                doc="Box number (string key, JSON) → star index in the chosen "
                "constellation. Shell-only.",
            ),
            f(
                "taskDefaults",
                MapOf(MapOf(ANY)),
                doc="Sketch folder name → this rig's default task parameters for "
                "it, keyed by `metadataKey` — the middle layer of the "
                "three-layer merge (`TASKS.md#the-start-line`). Keyed by NAME, "
                "not path, because the name is what the session file records. "
                "Shell-only — the frontend merges these under the profile's own "
                "defaults and sends the result as each box's `config` at "
                "`sessions.confirmMapping`, so there is exactly one place a "
                "value can enter a `SET` line and the sidecar never reads "
                "these.",
            ),
        ),
        doc="The shell-side store's schema; the store is the source of truth "
        "(`ARCHITECTURE.md#settings`). The sidecar reads `dataDirectory`, "
        "`backupDirectory`, `arduinoCliPath`, "
        "`defaultBaud`, `boxes` and `intan`, and ignores the rest — including "
        "keys a stale store still carries — so adding a setting the sidecar "
        "doesn't consume is deliberately a non-event.",
    ),
    # Event-only envelope payloads
    Shape("ServerHello", obj(f("protocolVersion", INT), f("sidecarVersion", STR))),
    Shape(
        "SidecarErrorData",
        obj(f("code", STR), f("message", STR), f("detail", ANY)),
        doc="Failures with no command to attribute them to.",
    ),
)

COMMANDS = (
    Command(
        "auth",
        args=obj(f("token", STR)),
        result=obj(f("authenticated", BOOL)),
        doc="Must be the connection's first frame. A bad or missing token, any "
        "other first message, or `AUTH_TIMEOUT_S` (`wire/server.py`) of silence "
        "closes the connection with code 1008 "
        "(`ARCHITECTURE.md#wire-protocol`). Consumed by the server's "
        "authentication step and never dispatched to a handler.",
        section="Connection and settings",
    ),
    Command(
        "settings.push",
        args=obj(f("settings", Ref("EphymerisSettings"))),
        result=obj(f("library", Ref("SketchLibraryStatus"))),
        doc="Sent on every connect and every change, shell → sidecar only; the "
        "sidecar is never the settings source of truth "
        "(`ARCHITECTURE.md#settings`). Each push rescans the sketch library and "
        "re-applies the backup directory, box bindings and utility baseline. "
        "The reply carries the bundled library's state so a client learns it "
        "on connect without a second round trip. "
        "Waits for a rig definition write in progress (`TASKS.md#the-rig-definition`).",
    ),
)

EVENTS = (
    Event(
        "server.hello",
        Ref("ServerHello"),
        doc="First frame on every connection, before `auth`.",
    ),
    Event(
        "sidecar.error",
        Ref("SidecarErrorData"),
        doc="A failure with no command to attribute it to. Emitted by the "
        "session runner when a mid-session `.tsv` write fails (disk full, "
        "permissions) with `code: \"INTERNAL\"`, a message naming the box, and "
        "`detail: {box}` (`DATA.md#crash-safety`); and when a box's start is "
        "refused after its click, with `PARAMS_MISMATCH`, `PARAMS_CLAMPED` or "
        "`FIRMWARE_OUTDATED`, the reason in words, and `detail: {box, reason}` "
        "(`ARCHITECTURE.md#entering-in_session`).",
    ),
)

ERRORS = (
    ErrorCode(
        "BAD_MESSAGE",
        "Malformed JSON, a non-object frame, or args that don't match the "
        "command's declaration here: checked before any handler runs, with "
        "`detail.problems` listing each mismatch. Also a value the schema "
        "can't describe, such as a box number outside 1–6 or a blank id.",
    ),
    ErrorCode("UNKNOWN_COMMAND", "Unrecognized `cmd`."),
    ErrorCode("UNAUTHORIZED", "Missing or invalid token, or a first message that isn't `auth`."),
    ErrorCode(
        "PROTOCOL_VERSION_MISMATCH",
        "`v` does not match the sidecar's protocol version; rejected rather "
        "than parsed best-effort.",
    ),
    ErrorCode(
        "INTERNAL",
        "Unhandled sidecar exception, or a subsystem that isn't running. Also "
        "the code `sidecar.error` carries for a mid-session write failure. Every "
        "other refusal has its own code (`ARCHITECTURE.md#dispatch`).",
    ),
)
