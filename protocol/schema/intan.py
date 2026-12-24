"""Intan RHX recording."""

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

SHAPES = (
    # Intan recording (RECORDING.md)
    Shape(
        "RecordingBox",
        obj(
            f("box", INT),
            f("digitalIn", INT, doc="The controller input this box's sync line reaches, 1–16."),
            f("port", STR, doc="Headstage port letter, A–H."),
            f("channels", ListOf(STR), doc="Native channel names recorded for this box."),
            f("probeMap", nullable(STR), doc="File name of the probe map copied beside the data."),
        ),
    ),
    Shape(
        "RecordingRun",
        obj(
            f(
                "label",
                nullable(STR),
                optional=True,
                doc="Present only on a recording made before rounds existed: "
                "the name of the group recorded, as `Round.label`.",
            ),
            f("path", STR, doc="The directory handed to RHX as `Filename.Path`."),
            f("baseFilename", STR),
            f(
                "fileTimestamp",
                nullable(STR),
                doc="RHX's own `YYMMDD_HHMMSS` suffix, read back after the recording "
                "started — it names the folder and files RHX actually created.",
            ),
            f("fileFormat", STR),
            f("sampleRate", INT),
            f("startedAt", nullable(STR)),
            f("endedAt", nullable(STR)),
            f("boxes", ListOf(Ref("RecordingBox"))),
        ),
        doc="One round's recording. A session records once per round, "
        "because the animals — and so the ports and probes — change between rounds.",
    ),
    Shape("SessionRecording", obj(f("runs", ListOf(Ref("RecordingRun"))))),
    Shape(
        "RecordingBoxConfig",
        obj(
            f("box", INT),
            f("port", STR),
            f("firstChannel", INT),
            f("lastChannel", INT),
            f("probeMapPath", nullable(STR), optional=True),
        ),
    ),
    Shape(
        "RecordingThreshold",
        obj(
            f(
                "mode",
                lit("keep", "absolute", "rms"),
                doc="`keep` leaves RHX's thresholds as the operator set them there.",
            ),
            f("microvolts", INT, doc="Absolute threshold, −5000…5000 µV."),
            f("rmsMultiple", FLOAT, doc="3.0…20.0 × each channel's RMS noise."),
            f("negative", BOOL, doc="Polarity of the RMS-relative threshold."),
        ),
    ),
    Shape(
        "RecordingConfig",
        obj(
            f("saveDirectory", STR),
            f("fileFormat", lit("Traditional", "OneFilePerSignalType", "OneFilePerChannel")),
            f("saveWideband", BOOL),
            f("saveSpikes", BOOL),
            f("saveSpikeSnapshots", BOOL),
            f("snapshotPreMs", INT, doc="0…3, stored positive; RHX takes it negated."),
            f("snapshotPostMs", INT, doc="1…6."),
            f("saveLowpass", BOOL),
            f("lowpassDownsample", INT, doc="1, 2, 4 … 128."),
            f("saveHighpass", BOOL),
            f("newFileMinutes", INT, optional=True, doc="Traditional format only; 1…999."),
            f("threshold", Ref("RecordingThreshold")),
            f("boxes", ListOf(Ref("RecordingBoxConfig"))),
        ),
        doc="Everything the recording walkthrough collects "
        "(`RECORDING.md#recording-walkthrough`).",
    ),
    Shape(
        "IntanState",
        lit("disconnected", "idle", "configured", "recording", "stopping", "error"),
    ),
    Shape(
        "IntanSyncStat",
        obj(
            f("box", INT),
            f("matched", INT),
            f("spuriousEdges", INT),
            f("unmatchedStrobes", INT),
        ),
        doc="How well a box's sync edges are pairing with its strobes. A climbing "
        "`unmatchedStrobes` with zero `matched` is a sync line that is not connected.",
    ),
    Shape(
        "IntanTetherStat",
        obj(
            f("box", INT),
            f(
                "state",
                lit("learning", "ok", "silent", "noisy"),
                doc="`learning` its baseline; `silent`/`noisy` an alarm "
                "(`RECORDING.md#tether-alarm`).",
            ),
            f("since", nullable(STR), doc="While alarmed: when the evidence began (UTC ISO)."),
            f("acknowledged", BOOL, doc="The operator has seen this alarm; it stays until the box recovers."),
            f(
                "watchesSilence",
                BOOL,
                doc="False when the box's baseline is too quiet to tell silence from quiet.",
            ),
        ),
        doc="One recording box's tether, judged against its own baseline.",
    ),
    Shape(
        "IntanStatus",
        obj(
            f("state", Ref("IntanState")),
            f("message", nullable(STR), doc="Why, when the state alone does not say."),
            f("connected", BOOL),
            f("controller", nullable(STR), doc="RHX's `Type`, e.g. ControllerRecordUSB3."),
            f("version", nullable(STR)),
            f("sampleRate", nullable(INT)),
            f("synthetic", BOOL, doc="RHX is generating data; no controller is attached."),
            f("headstagePresent", BOOL),
            f("runMode", nullable(STR)),
            f("ports", MapOf(INT), doc="Port letter → amplifier channels present."),
            f(
                "confirmsWrites",
                nullable(BOOL),
                doc="False when this RHX does not answer a `get` that rides a batch, "
                "so a refused command cannot be detected (`RECORDING.md#talking-to-rhx`). "
                "The values that matter are read back either way.",
            ),
            f("rigHasSync", BOOL, doc="This rig's wiring declares a `sync` channel."),
            f(
                "liveStreams",
                BOOL,
                doc="RHX's waveform and spike sockets are both open: the sync check "
                "and the live firing map are fed (`RECORDING.md#data-sockets`).",
            ),
            f("recording", nullable(Ref("RecordingRun"))),
            f(
                "waitingOn",
                ListOf(INT),
                doc="While `stopping`: boxes still finishing their trial.",
            ),
            f("sync", ListOf(Ref("IntanSyncStat"))),
            f("tether", ListOf(Ref("IntanTetherStat")), doc="Every running recording box's tether."),
            f(
                "tetherAllSilent",
                BOOL,
                doc="Every judged box went silent at once: upstream of the tethers "
                "(RHX, the controller), so no box alarms.",
            ),
        ),
    ),
    Shape(
        "ImpedanceSite",
        obj(f("ohms", FLOAT), f("phaseDeg", FLOAT)),
        doc="One electrode site's impedance at the measurement's frequency.",
    ),
    Shape(
        "ImpedanceMeasurement",
        obj(
            f("animalId", STR),
            f("measuredAt", STR, doc="UTC ISO; identifies the measurement for this animal."),
            f("box", INT),
            f("sessionId", nullable(STR)),
            f("frequencyHz", FLOAT, doc="What RHX measured at, which can differ from 1 kHz asked."),
            f("file", nullable(STR), doc="RHX's own CSV, saved beside the recording."),
            f(
                "sites",
                MapOf(Ref("ImpedanceSite")),
                doc="Native channel name → impedance, for the channels the box records.",
            ),
        ),
        doc="One animal's sites, measured once (`RECORDING.md#impedance-tracking`).",
    ),
    Shape(
        "ImpedanceComparison",
        obj(
            f("current", Ref("ImpedanceMeasurement")),
            f(
                "previous",
                nullable(Ref("ImpedanceMeasurement")),
                doc="The animal's measurement before `current`, what a change is judged against.",
            ),
        ),
    ),
    Shape(
        "RunYield",
        obj(
            f("runId", STR),
            f("sessionId", STR),
            f("box", INT),
            f("startedAt", nullable(STR)),
            f(
                "countedSeconds",
                FLOAT,
                doc="How much of the run RHX's spike stream covered; less than "
                "`runSeconds` means a gap, and every site reads quieter than it was.",
            ),
            f("runSeconds", FLOAT, doc="START to the run's end."),
            f(
                "threshold",
                nullable(MapOf(ANY)),
                doc="The recording's `RecordingConfig.threshold`: counts under different "
                "thresholds do not compare.",
            ),
            f("counts", MapOf(INT), doc="Native channel name → threshold crossings, every recorded site."),
        ),
        doc="One recorded run's spike counts per site, the basis of active-site yield "
        "(`RECORDING.md#active-site-yield`).",
    ),
    Shape(
        "EventPsthSite",
        obj(
            f("channel", STR),
            f("counts", ListOf(ListOf(INT)), doc="Per group, spikes per bin from −preMs to +postMs, summed over trials."),
            f("deltaHz", nullable(FLOAT), doc="Mean change in rate, `responseMs` after vs before each event."),
            f("t", nullable(FLOAT), doc="That change over its standard error, capped at ±99.9; null under 5 trials."),
            f("responsive", lit("up", "down", "none"), doc="|t| ≥ 3 — a first look, not a significance test."),
        ),
    ),
    Shape(
        "EventPsth",
        obj(
            f("runPath", STR),
            f("eventsFile", nullable(STR), doc="The run's events on the recording's clock, written beside the session."),
            f(
                "sync",
                obj(f("matched", INT), f("missed", INT), f("stray", INT), f("tickPulsed", BOOL)),
                doc="The offline match of strobes to sync edges, over the whole run.",
            ),
            f(
                "events",
                ListOf(obj(f("code", INT), f("name", STR), f("count", INT), f("placed", INT))),
                doc="Every event the run has: how many, and how many found their sync edge.",
            ),
            f("code", nullable(INT), doc="The event this PSTH is aligned to; null when the run has none."),
            f("preMs", INT),
            f("postMs", INT),
            f("binMs", INT),
            f("responseMs", INT),
            f("split", lit("none", "condition", "outcome")),
            f("groups", ListOf(obj(f("label", STR), f("trials", INT))), doc="In `counts` order."),
            f("sites", ListOf(Ref("EventPsthSite")), doc="Every channel the run's box recorded."),
            f("rasterChannel", nullable(STR)),
            f(
                "rasters",
                nullable(ListOf(ListOf(ListOf(FLOAT)))),
                doc="Per group, per trial, `rasterChannel`'s spikes in ms from the event.",
            ),
        ),
        doc="One recorded run's spikes around one named event (`RECORDING.md#event-psth`).",
    ),
    Shape(
        "IntanSpikes",
        obj(
            f("box", INT),
            f(
                "counts",
                MapOf(INT),
                doc="Native channel name → spikes RHX detected since the last send. "
                "Only channels that fired; never an empty map.",
            ),
            f(
                "lagMs",
                nullable(FLOAT),
                doc="The slowest of these spikes: from RHX's clock reaching its sample to "
                "the sidecar reading it. Reads about 10 ms low, since `currenttimestamp` "
                "trails RHX's TCP output (`RECORDING.md#live-firing-map`). Null until "
                "RHX's clock has been read.",
            ),
            f(
                "sentAt",
                FLOAT,
                doc="Epoch milliseconds when sent, so the webview can time its own leg "
                "(same machine, same clock).",
            ),
        ),
    ),
)

COMMANDS = (
    #
    # RHX MAY BE SLOW, ABSENT OR DEAD AND NONE OF THAT MAY STALL OR FAIL A
    # BEHAVIOR SESSION -- the Backup mirror's rule, restated. The one exception
    # is starting: a recording that cannot start refuses before any box does.
    Command(
        "intan.status",
        result=Ref("IntanStatus"),
        doc="The current recording snapshot (`RECORDING.md#talking-to-rhx`). "
        "Also replayed on connect and pushed as the `intan.status` event.",
        section="Intan recording",
    ),
    Command(
        "intan.connect",
        result=Ref("IntanStatus"),
        doc="Open RHX's command socket now rather than at the next background "
        "attempt. `INTAN_UNAVAILABLE` says what to click in RHX: Network → "
        "Remote TCP Control → Connect, on the Commands tab. That is the only "
        "manual step; the sidecar opens the waveform and spike sockets itself.",
    ),
    Command(
        "intan.disconnect",
        result=Ref("IntanStatus"),
        doc="Close the sockets. `INTAN_NOT_READY` while recording: closing "
        "them would not stop RHX, but it would blind the app to it.",
    ),
    Command(
        "intan.configure",
        args=obj(f("sessionId", STR), f("config", Ref("RecordingConfig"))),
        result=Ref("IntanStatus"),
        doc="Apply a recording setup to RHX **for one round** — animals, "
        "and so ports and probes, change between rounds "
        "(`RECORDING.md#recording-walkthrough`). Connects first if needed. The "
        "three values a recording cannot be wrong about — file format, save "
        "path, base filename — are read back and refused on a mismatch "
        "(`INTAN_COMMAND_FAILED`), which is the only thing that catches RHX "
        "accepting a path and storing it cut at its first space. An RHX left "
        "in Run is stopped (saving parameters are ignored while it runs); one "
        "already recording is refused and not touched. `INTAN_NOT_READY` names "
        "the first problem: the rig's wiring declares no `sync` channel, a box "
        "with no digital input, a port with no headstage, two boxes claiming "
        "one channel, or nothing selected to save. `SESSION_INVALID` for a "
        "session that is not a recording, and, with `detail.boxes`, for boxes "
        "the confirmed mapping doesn't have (all of them unless the "
        "held session is this one), before RHX is "
        "touched. The setup is for the mapping as confirmed now: confirming it "
        "again makes Start refuse until this runs again. Long-running; the "
        "client raises its reply timeout.",
    ),
    Command(
        "intan.parseProbeMap",
        args=obj(f("path", STR)),
        result=obj(f("probeMap", ANY)),
        doc="Parse an Intan probe-map XML for the setup preview. RHX has no "
        "TCP command to load a probe map, so Ephymeris reads the same file "
        "the operator would have loaded there. Inheriting attributes are "
        "resolved here; coordinates pass through **unflipped** (Intan's y is "
        "up — flipping is the renderer's job). `INTAN_NOT_READY` for a file "
        "that can't be parsed.",
    ),
    Command(
        "intan.probeMap",
        args=obj(f("box", INT)),
        result=obj(f("probeMap", ANY)),
        doc="The probe map configured for this box in the current recording, "
        "or null: what the live firing map draws (`RECORDING.md#live-firing-map`).",
    ),
    Command(
        "intan.measureImpedance",
        args=obj(
            f("sessionId", STR),
            f("saveDirectory", STR, doc="Where RHX saves its CSV: the recording's save location."),
            f(
                "boxes",
                ListOf(obj(f("box", INT), f("port", STR), f("firstChannel", INT), f("lastChannel", INT))),
            ),
        ),
        result=obj(
            f(
                "measurements",
                MapOf(Ref("ImpedanceComparison")),
                doc="Animal id → this measurement and the one before it.",
            )
        ),
        doc="Measure every electrode's impedance in RHX and keep each box's "
        "sites under its animal (`RECORDING.md#impedance-tracking`). Animals "
        "come from the held session's confirmed mapping, as for `intan.configure` "
        "(`SESSION_INVALID` with `detail.boxes` for boxes it lacks). RHX must "
        "not be recording; one left in Run is stopped. `INTAN_NOT_READY` for "
        "no headstage, a running recording, or a CSV RHX did not write. "
        "Long-running: up to a minute on a full rig.",
    ),
    Command(
        "intan.impedanceHistory",
        args=obj(f("animalIds", ListOf(STR))),
        result=obj(
            f(
                "latest",
                MapOf(Ref("ImpedanceComparison")),
                doc="Animal id → its most recent measurement and the one before; "
                "an animal never measured is absent.",
            )
        ),
        doc="Each animal's latest impedances, for the Record step to show "
        "before anything is measured (`RECORDING.md#impedance-tracking`).",
    ),
    Command(
        "intan.yieldHistory",
        args=obj(
            f("animalIds", ListOf(STR)),
            f("limit", INT, optional=True, doc="Runs per animal, most recent; default 10."),
        ),
        result=obj(
            f(
                "history",
                MapOf(ListOf(Ref("RunYield"))),
                doc="Animal id → its counted runs, oldest first; an animal with none is absent.",
            )
        ),
        doc="Each animal's recent recorded runs with their spike counts per site, "
        "for the Record step's yield trend (`RECORDING.md#active-site-yield`).",
    ),
    Command(
        "intan.acknowledgeTether",
        args=obj(f("box", INT)),
        result=Ref("IntanStatus"),
        doc="The operator has seen this box's tether alarm: it stays until the "
        "box recovers, only less loudly (`RECORDING.md#tether-alarm`). A box "
        "with no alarm is left as it is.",
    ),
    Command(
        "intan.recordedRuns",
        args=obj(f("sessionId", STR)),
        result=obj(f("runIds", ListOf(STR), doc="The session's runs whose file names an Intan recording.")),
        doc="Which of a session's runs were recorded, read from their files' headers; "
        "nothing is loaded (`RECORDING.md#event-psth`).",
    ),
    Command(
        "intan.eventPsth",
        args=obj(
            f("runId", STR),
            f("code", nullable(INT), optional=True, doc="Omitted or unknown: the run's first event by name."),
            f("preMs", INT),
            f("postMs", INT),
            f("binMs", INT),
            f("split", lit("none", "condition", "outcome")),
            f("rasterChannel", nullable(STR), optional=True),
        ),
        result=Ref("EventPsth"),
        doc="A recorded run's PSTH around one named event, every site, from RHX's "
        "saved files and the run's strobes (`RECORDING.md#event-psth`). The first "
        "call for a run reads its whole recording and writes its events file; "
        "later ones are served from memory until a file changes. "
        "`RECORDING_UNREADABLE` says why a run has no PSTH.",
    ),
    Command(
        "intan.forceStop",
        result=obj(f("ok", BOOL)),
        doc="Stop waiting for boxes to finish their trials during a graceful "
        "end; the recording is then stopped at once.",
    ),
)

EVENTS = (
    Event(
        "intan.status",
        Ref("IntanStatus"),
        doc="The recording subsystem's full snapshot, on every change and on "
        "connect. A lost command socket mid-recording is `state: \"error\"`, "
        "never a session failure — RHX keeps recording on its own when the "
        "socket drops.",
    ),
    Event(
        "intan.spikes",
        Ref("IntanSpikes"),
        doc="One box's spikes, batched every `SPIKES_PUBLISH_S` while RHX streams "
        "them (`RECORDING.md#live-firing-map`). Sent only for a box with spikes "
        "to report. Never persisted: RHX's own files are the durable copy.",
    ),
)

ERRORS = (
    ErrorCode(
        "INTAN_UNAVAILABLE",
        "RHX is not reachable: not running, its Remote TCP Control command "
        "server not opened, or the socket died. The message says what to click.",
    ),
    ErrorCode(
        "RECORDING_UNREADABLE",
        "A run has no recording Ephymeris can read: it was not recorded, RHX's "
        "folder is not where the run says, or the format saved no spikes. The "
        "message says which.",
    ),
    ErrorCode(
        "INTAN_NOT_READY",
        "RHX is reachable but this cannot be done now — RHX is already "
        "recording, no recording is configured for this round as its mapping "
        "was last confirmed, a box has no "
        "digital input, or the rig's wiring has no sync channel. The message is "
        "the operator's next step.",
    ),
    ErrorCode(
        "INTAN_COMMAND_FAILED",
        "RHX refused a command, or **accepted it and stored something else** "
        "(a read-back mismatch — the save-location-with-a-space case). "
        "`detail.command` carries what was sent.",
    ),
)
