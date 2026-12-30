"""Intan RHX recording."""

class RecordingBox:
    box: int
    digitalIn: int
    """The controller input this box's sync line reaches, 1–16."""
    port: str
    """Headstage port letter, A–H."""
    channels: list[str]
    """Native channel names recorded for this box."""
    probeMap: str | None
    """File name of the probe map copied beside the data."""

class RecordingRun:
    """One round's recording. A session records once per round, because the animals — and so the ports and
    probes — change between rounds."""

    label: NotRequired[str | None]
    """Present only on a recording made before rounds existed: the name of the group recorded, as
    `Round.label`."""
    path: str
    """The directory handed to RHX as `Filename.Path`."""
    baseFilename: str
    fileTimestamp: str | None
    """RHX's own `YYMMDD_HHMMSS` suffix, read back after the recording started — it names the folder and files
    RHX actually created."""
    fileFormat: str
    sampleRate: int
    startedAt: str | None
    endedAt: str | None
    boxes: list[RecordingBox]

class SessionRecording:
    runs: list[RecordingRun]

class RecordingBoxConfig:
    box: int
    port: str
    firstChannel: int
    lastChannel: int
    probeMapPath: NotRequired[str | None]

class RecordingThreshold:
    mode: Literal["keep", "absolute", "rms"]
    """`keep` leaves RHX's thresholds as the operator set them there."""
    microvolts: int
    """Absolute threshold, −5000…5000 µV."""
    rmsMultiple: float
    """3.0…20.0 × each channel's RMS noise."""
    negative: bool
    """Polarity of the RMS-relative threshold."""

class RecordingConfig:
    """Everything the recording walkthrough collects."""

    saveDirectory: str
    fileFormat: Literal["Traditional", "OneFilePerSignalType", "OneFilePerChannel"]
    saveWideband: bool
    saveSpikes: bool
    saveSpikeSnapshots: bool
    snapshotPreMs: int
    """0…3, stored positive; RHX takes it negated."""
    snapshotPostMs: int
    """1…6."""
    saveLowpass: bool
    lowpassDownsample: int
    """1, 2, 4 … 128."""
    saveHighpass: bool
    newFileMinutes: NotRequired[int]
    """Traditional format only; 1…999."""
    threshold: RecordingThreshold
    boxes: list[RecordingBoxConfig]

IntanState = Literal["disconnected", "idle", "configured", "recording", "stopping", "error"]

class IntanSyncStat:
    """How well a box's sync edges are pairing with its strobes. A climbing `unmatchedStrobes` with zero
    `matched` is a sync line that is not connected."""

    box: int
    matched: int
    spuriousEdges: int
    unmatchedStrobes: int

class IntanTetherStat:
    """One recording box's tether, judged against its own baseline."""

    box: int
    state: Literal["learning", "ok", "silent", "noisy"]
    """`learning` its baseline; `silent`/`noisy` an alarm."""
    since: str | None
    """While alarmed: when the evidence began (UTC ISO)."""
    acknowledged: bool
    """The operator has seen this alarm; it stays until the box recovers."""
    watchesSilence: bool
    """False when the box's baseline is too quiet to tell silence from quiet."""

class IntanStatus:
    state: IntanState
    message: str | None
    """Why, when the state alone does not say."""
    connected: bool
    controller: str | None
    """RHX's `Type`, e.g. ControllerRecordUSB3."""
    version: str | None
    sampleRate: int | None
    synthetic: bool
    """RHX is generating data; no controller is attached."""
    headstagePresent: bool
    runMode: str | None
    ports: dict[str, int]
    """Port letter → amplifier channels present."""
    confirmsWrites: bool | None
    """False when this RHX does not answer a `get` that rides a batch, so a refused command cannot be
    detected. The values that matter are read back either way."""
    rigHasSync: bool
    """This rig's wiring declares a `sync` channel."""
    liveStreams: bool
    """RHX's waveform and spike sockets are both open: the sync check and the live firing map are fed."""
    recording: RecordingRun | None
    waitingOn: list[int]
    """While `stopping`: boxes still finishing their trial."""
    sync: list[IntanSyncStat]
    tether: list[IntanTetherStat]
    """Every running recording box's tether."""
    tetherAllSilent: bool
    """Every judged box went silent at once: upstream of the tethers (RHX, the controller), so no box
    alarms."""

class ImpedanceSite:
    """One electrode site's impedance at the measurement's frequency."""

    ohms: float
    phaseDeg: float

class ImpedanceMeasurement:
    """One animal's sites, measured once."""

    animalId: str
    measuredAt: str
    """UTC ISO; identifies the measurement for this animal."""
    box: int
    sessionId: str | None
    frequencyHz: float
    """What RHX measured at, which can differ from 1 kHz asked."""
    file: str | None
    """RHX's own CSV, saved beside the recording."""
    sites: dict[str, ImpedanceSite]
    """Native channel name → impedance, for the channels the box records."""

class ImpedanceComparison:
    current: ImpedanceMeasurement
    previous: ImpedanceMeasurement | None
    """The animal's measurement before `current`, what a change is judged against."""

class ChannelThreshold:
    """One recorded channel's spike threshold against the noise it was measured in."""

    box: int
    channel: str
    thresholdUv: int
    """As RHX holds it, sign and all."""
    noiseUv: float | None
    """Robust SD of the highpass signal, so spikes barely move it (RHX's own RMS counts them). Null for a
    flat channel."""

class RunYield:
    """One recorded run's spike counts per site, the basis of active-site yield."""

    runId: str
    sessionId: str
    box: int
    startedAt: str | None
    countedSeconds: float
    """How much of the run RHX's spike stream covered; less than `runSeconds` means a gap, and every site
    reads quieter than it was."""
    runSeconds: float
    """START to the run's end."""
    threshold: dict[str, Any] | None
    """The recording's `RecordingConfig.threshold`: counts under different thresholds do not compare."""
    counts: dict[str, int]
    """Native channel name → threshold crossings, every recorded site."""

class EventPsthSite:
    channel: str
    counts: list[list[int]]
    """Per group, spikes per bin from −preMs to +postMs, summed over trials."""
    deltaHz: float | None
    """Mean change in rate, `responseMs` after vs before each event."""
    t: float | None
    """That change over its standard error, capped at ±99.9; null under 5 trials."""
    responsive: Literal["up", "down", "none"]
    """|t| ≥ 3 — a first look, not a significance test."""

class EventPsth:
    """One recorded run's spikes around one named event."""

    runPath: str
    sync: {"matched": int, "missed": int, "stray": int, "tickPulsed": bool}
    """The offline match of strobes to sync edges, over the whole run."""
    events: list[{"code": int, "name": str, "count": int, "placed": int}]
    """Every event the run has: how many, and how many found their sync edge."""
    code: int | None
    """The event this PSTH is aligned to; null when the run has none."""
    preMs: int
    postMs: int
    binMs: int
    responseMs: int
    split: Literal["none", "condition", "outcome"]
    groups: list[{"label": str, "trials": int}]
    """In `counts` order."""
    sites: list[EventPsthSite]
    """Every channel the run's box recorded."""
    rasterChannel: str | None
    rasters: list[list[list[float]]] | None
    """Per group, per trial, `rasterChannel`'s spikes in ms from the event."""

class IntanSpikes:
    box: int
    counts: dict[str, int]
    """Native channel name → spikes RHX detected since the last send. Only channels that fired; never an empty
    map."""
    lagMs: float | None
    """The slowest of these spikes: from RHX's clock reaching its sample to the sidecar reading it. Reads
    about 10 ms low, since `currenttimestamp` trails RHX's TCP output. Null until RHX's clock has been
    read."""
    sentAt: float
    """Epoch milliseconds when sent, so the webview can time its own leg (same machine, same clock)."""

# RHX MAY BE SLOW, ABSENT OR DEAD AND NONE OF THAT MAY STALL OR FAIL A BEHAVIOR SESSION -- the Backup mirror's
# rule, restated. The one exception is starting: a recording that cannot start refuses before any box does.

@command("intan.status")
def _() -> IntanStatus:
    """The current recording snapshot. Also replayed on connect and pushed as the `intan.status` event."""

@command("intan.connect")
def _() -> IntanStatus:
    """Open RHX's command socket now rather than at the next background attempt. `INTAN_UNAVAILABLE` says what
    to click in RHX: Network → Remote TCP Control → Connect, on the Commands tab. That is the only manual
    step; the sidecar opens the waveform and spike sockets itself."""

@command("intan.disconnect")
def _() -> IntanStatus:
    """Close the sockets. `INTAN_NOT_READY` while recording: closing them would not stop RHX, but it would
    blind the app to it."""

@command("intan.configure")
def _(sessionId: str, config: RecordingConfig) -> IntanStatus:
    """Apply a recording setup to RHX **for one round** — animals, and so ports and probes, change between
    rounds. Connects first if needed. The three values a recording cannot be wrong about — file format, save
    path, base filename — are read back and refused on a mismatch (`INTAN_COMMAND_FAILED`), which is the only
    thing that catches RHX accepting a path and storing it cut at its first space. An RHX left in Run is
    stopped (saving parameters are ignored while it runs); one already recording is refused and not touched.
    `INTAN_NOT_READY` names the first problem: the rig's wiring declares no `sync` channel, a box with no
    digital input, a port with no headstage, two boxes claiming one channel, or nothing selected to save.
    `SESSION_INVALID` for a session that is not a recording, and, with `detail.boxes`, for boxes the confirmed
    mapping doesn't have (all of them unless the held session is this one), before RHX is touched. The setup
    is for the mapping as confirmed now: confirming it again makes Start refuse until this runs again.
    Long-running; the client raises its reply timeout."""

@command("intan.parseProbeMap")
def _(path: str) -> {"probeMap": Any}:
    """Parse an Intan probe-map XML for the setup preview. RHX has no TCP command to load a probe map, so
    Ephymeris reads the same file the operator would have loaded there. Inheriting attributes are resolved
    here; coordinates pass through **unflipped** (Intan's y is up — flipping is the renderer's job).
    `INTAN_NOT_READY` for a file that can't be parsed."""

@command("intan.probeMap")
def _(box: int) -> {"probeMap": Any}:
    """The probe map configured for this box in the current recording, or null: what the live firing map
    draws."""

@command("intan.measureImpedance")
def _(
    sessionId: str,
    saveDirectory: str,  # Where RHX saves its CSV: the recording's save location.
    boxes: list[{"box": int, "port": str, "firstChannel": int, "lastChannel": int}],
) -> {
    "measurements": dict[str, ImpedanceComparison],  # Animal id → this measurement and the one before it.
}:
    """Measure every electrode's impedance in RHX and keep each box's sites under its animal. Animals come
    from the held session's confirmed mapping, as for `intan.configure` (`SESSION_INVALID` with `detail.boxes`
    for boxes it lacks). RHX must not be recording; one left in Run is stopped. `INTAN_NOT_READY` for no
    headstage, a running recording, or a CSV RHX did not write. Long-running: up to a minute on a full rig."""

@command("intan.checkThresholds")
def _() -> {"channels": list[ChannelThreshold]}:
    """Read every recorded channel's spike threshold and measure its noise, before anything is recorded. RHX
    reports no noise, so it is run (never recorded) for a few seconds while its highpass signal is read, then
    stopped; no threshold changes. `INTAN_NOT_READY` unless a recording is configured and not started, or when
    RHX sends no signal. Long-running: about five seconds."""

@command("intan.setThresholds")
def _(
    thresholds: dict[str, int],  # Native channel name → microvolts, −5000…5000, not 0.
) -> {"ok": bool}:
    """Set single channels' spike thresholds in RHX, each read back; the rest keep theirs. `INTAN_NOT_READY`
    unless a recording is configured and not started, or for a channel it does not record."""

@command("intan.impedanceHistory")
def _(animalIds: list[str]) -> {
    # Animal id → its most recent measurement and the one before; an animal never measured is absent.
    "latest": dict[str, ImpedanceComparison],
}:
    """Each animal's latest impedances, for the Record step to show before anything is measured."""

@command("intan.yieldHistory")
def _(
    animalIds: list[str],
    limit: NotRequired[int],  # Runs per animal, most recent; default 10.
) -> {
    # Animal id → its counted runs, oldest first; an animal with none is absent.
    "history": dict[str, list[RunYield]],
}:
    """Each animal's recent recorded runs with their spike counts per site, for the Record step's yield
    trend."""

@command("intan.acknowledgeTether")
def _(box: int) -> IntanStatus:
    """The operator has seen this box's tether alarm: it stays until the box recovers, only less loudly. A box
    with no alarm is left as it is."""

@command("intan.recordedRuns")
def _(sessionId: str) -> {
    "runIds": list[str],  # The session's runs whose file names an Intan recording.
}:
    """Which of a session's runs were recorded, read from their files' headers; nothing is loaded."""

@command("intan.eventPsth")
def _(
    runId: str,
    code: NotRequired[int | None],  # Omitted or unknown: the run's first event by name.
    preMs: int,
    postMs: int,
    binMs: int,
    split: Literal["none", "condition", "outcome"],
    rasterChannel: NotRequired[str | None],
) -> EventPsth:
    """A recorded run's PSTH around one named event, every site, from RHX's saved files and the run's strobes.
    The first call for a run reads its whole recording; later ones are served from
    memory until a file changes. `RECORDING_UNREADABLE` says why a run has no PSTH."""

@command("intan.forceStop")
def _() -> {"ok": bool}:
    """Stop waiting for boxes to finish their trials during a graceful end; the recording is then stopped at
    once."""

event("intan.status", IntanStatus)
"""The recording subsystem's full snapshot, on every change and on connect. A lost command socket
mid-recording is `state: "error"`, never a session failure — RHX keeps recording on its own when the socket
drops."""

event("intan.spikes", IntanSpikes)
"""One box's spikes, batched every `SPIKES_PUBLISH_S` while RHX streams them. Sent only for a box with spikes
to report. Never persisted: RHX's own files are the durable copy."""

error("INTAN_UNAVAILABLE")
"""RHX is not reachable: not running, its Remote TCP Control command server not opened, or the socket died.
The message says what to click."""

error("RECORDING_UNREADABLE")
"""A run has no recording Ephymeris can read: it was not recorded, RHX's folder is not where the run says, or
the format saved no spikes. The message says which."""

error("INTAN_NOT_READY")
"""RHX is reachable but this cannot be done now — RHX is already recording, no recording is configured for
this round as its mapping was last confirmed, a box has no digital input, or the rig's wiring has no sync
channel. The message is the operator's next step."""

error("INTAN_COMMAND_FAILED")
"""RHX refused a command, or **accepted it and stored something else** (a read-back mismatch — the
save-location-with-a-space case). `detail.command` carries what was sent."""
