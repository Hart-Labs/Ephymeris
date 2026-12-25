"""Connecting, settings, and the errors any command can answer with."""

class BoxBinding:
    box: int
    hardwareId: str | None
    """USB serial number — stable across COM renumbering."""
    label: str
    intanDigitalIn: NotRequired[int | None]
    """Which of the recording controller's digital inputs this box's sync line is wired to, 1–16. Null = the
    box is not wired for recording. A binding like `hardwareId`, and for the same reason a setting rather than
    part of the rig document: it describes a cable between two instruments, not the box."""

class IntanSettings:
    """Where Intan RHX's three TCP servers listen. The host is not a setting: Ephymeris only ever talks to an
    RHX on this machine."""

    commandPort: int
    waveformPort: int
    spikePort: int

class EphymerisSettings:
    """The shell-side store's schema; the store is the source of truth. The sidecar reads `dataDirectory`,
    `backupDirectory`, `arduinoCliPath`, `defaultBaud`, `boxes` and `intan`, and ignores the rest — including
    keys a stale store still carries — so adding a setting the sidecar doesn't consume is deliberately a
    non-event."""

    dataDirectory: str | None
    backupDirectory: str | None
    arduinoCliPath: str | None
    defaultBaud: int
    boxes: list[BoxBinding]
    intan: NotRequired[IntanSettings]
    """May be absent; both ends then fall back to RHX's default ports (5000/5001/5002)."""
    recordingDefaults: NotRequired[dict[str, Any]]
    """The last recording setup the operator confirmed, offered as the next one's starting point.
    Shell-only."""
    reducedMotion: bool
    constellation: str | None
    """Zodiac layout id for the box-status constellation; null = the fixed default layout. Shell-only — the
    sidecar ignores it."""
    constellationSlots: dict[str, int]
    """Box number (string key, JSON) → star index in the chosen constellation. Shell-only."""
    taskDefaults: dict[str, dict[str, Any]]
    """Sketch folder name → this rig's default task parameters for it, keyed by `metadataKey` — the middle
    layer of the three-layer merge. Keyed by NAME, not path, because the name is what the session file
    records. Shell-only — the frontend merges these under the profile's own defaults and sends the result as
    each box's `config` at `sessions.confirmMapping`, so there is exactly one place a value can enter a `SET`
    line and the sidecar never reads these."""

class ServerHello:
    protocolVersion: int
    sidecarVersion: str

class SidecarErrorData:
    """Failures with no command to attribute them to."""

    code: str
    message: str
    detail: Any

@command("auth")
def _(token: str) -> {"authenticated": bool}:
    """Must be the connection's first frame. A bad or missing token, any other first message, or
    `AUTH_TIMEOUT_S` (`wire/server.py`) of silence closes the connection with code 1008. Consumed by the
    server's authentication step and never dispatched to a handler."""

@command("settings.push")
def _(settings: EphymerisSettings) -> {"library": SketchLibraryStatus}:
    """Sent on every connect and every change, shell → sidecar only; the sidecar is never the settings source
    of truth. Each push rescans the sketch library and re-applies the backup directory, box bindings and
    utility baseline. The reply carries the bundled library's state so a client learns it on connect without a
    second round trip. Waits for a rig definition write in progress."""

event("server.hello", ServerHello)
"""First frame on every connection, before `auth`."""

event("sidecar.error", SidecarErrorData)
"""A failure with no command to attribute it to. Emitted by the session runner when a mid-session `.tsv` write
fails (disk full, permissions) with `code: "INTERNAL"`, a message naming the box, and `detail: {box}`; and
when a box's start is refused after its click, with `PARAMS_MISMATCH`, `PARAMS_CLAMPED` or
`FIRMWARE_OUTDATED`, the reason in words, and `detail: {box, reason}`."""

error("BAD_MESSAGE")
"""Malformed JSON, a non-object frame, or args that don't match the command's declaration here: checked before
any handler runs, with `detail.problems` listing each mismatch. Also a value the schema can't describe, such
as a box number outside 1–6 or a blank id."""

error("UNKNOWN_COMMAND")
"""Unrecognized `cmd`."""

error("UNAUTHORIZED")
"""Missing or invalid token, or a first message that isn't `auth`."""

error("PROTOCOL_VERSION_MISMATCH")
"""`v` does not match the sidecar's protocol version; rejected rather than parsed best-effort."""

error("INTERNAL")
"""Unhandled sidecar exception, or a subsystem that isn't running. Also the code `sidecar.error` carries for a
mid-session write failure. Every other refusal has its own code."""
