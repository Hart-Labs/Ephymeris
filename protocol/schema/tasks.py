"""Task profiles and definitions."""

class ConfigField:
    """One operator-tunable parameter. Everything past `default` is optional presentation metadata, so a
    three-field profile and a forty-field one share one code path."""

    metadataKey: str
    """The `.json`/`.mat` field name the form collects under."""
    wireKey: str
    """The `SET` command token."""
    label: str
    type: ConfigFieldType
    default: Any
    group: NotRequired[str]
    """Section heading the form files this field under; absent = ungrouped. Part of `profile_hash`, so
    re-filing a field splits a task's recorded runs from its future ones."""
    unit: NotRequired[str]
    """Suffix shown after the input, e.g. "ms"."""
    min: NotRequired[int | float]
    """Inclusive bound the form clamps to."""
    max: NotRequired[int | float]
    """Inclusive bound the form clamps to."""
    step: NotRequired[int | float]
    """Stepper increment; presentation only."""
    help: NotRequired[str]
    """One-line explanation shown with the field."""
    advanced: NotRequired[bool]
    """Collapsed behind a disclosure by default. For fields a session should rarely need to touch."""

class LiveMetric:
    id: str
    label: str
    triggerCode: int
    successCode: int
    alternateCode: int
    """The first (often the only) code that scores a miss."""
    alternateCodes: NotRequired[list[int]]
    """Every code that scores a miss, present only when there are several: a no-go type is wrong at any
    response port. `alternateCode` repeats the first."""
    windowSize: int

ProfileKind = Literal["behavior", "utility"]
"""A scored IN_SESSION task, or a PASSTHROUGH tool. A behavior profile uses `config`/`strobes`/`liveMetrics`;
a utility profile uses `controls`/`telemetry`/`identify`."""

class ControlOption:
    label: str
    command: str

class SettingOption:
    """One value a grid row's setting can take."""

    label: str
    """What the operator reads, e.g. `50%` or `2 kHz`."""
    value: str
    """The value the board reports under the setting's `state` key once this option is in force, so the
    current one can be shown."""
    command: str
    """Command that sets it, e.g. `DUTY house 128`."""

class ControlSetting:
    """A driven output's one setting in Debug Mode: a PWM line's duty, a tone's pitch, a train's rate."""

    label: str
    """What the setting is: `Duty`, `Pitch` or `Rate`."""
    state: str
    """Telemetry key holding the board's current value, e.g. `house.duty`."""
    options: list[SettingOption]
    """The values offered, each with its command; never empty."""

class ControlChannel:
    """One row of a `grid` control — a named piece of hardware with its own commands and its own live state
    key."""

    label: str
    state: NotRequired[str]
    """Telemetry key whose 0/1 value lights this row's indicator."""
    toggle: NotRequired[str]
    """Command that latches this channel."""
    pulse: NotRequired[str]
    """Command that pulses this channel."""
    kind: NotRequired[str]
    """The rig channel kind behind the row (`emitter`, `reward`, `cue`, `vacuum`): the colour family it is
    drawn in. Always set by a generated utility profile."""
    setting: NotRequired[ControlSetting]
    """A driven output's one setting. Absent on a level line."""

class Control:
    """A utility control rendered in Debug Mode. Sends over `port.send` — no command of its own."""

    id: str
    label: str
    type: Literal["button", "select", "grid"]
    command: NotRequired[str]
    """`button` controls only."""
    options: NotRequired[list[ControlOption]]
    """`select` controls only."""
    channels: NotRequired[list[ControlChannel]]
    """`grid` controls only — one row per channel. Exists because a box has 18 controllable outputs, and 36
    flat buttons is not a control surface."""

class TelemetryField:
    key: str
    label: str

class TelemetrySpec:
    """How to parse a utility sketch's non-persisted STATUS lines out of `port.output`. Parsed client-side —
    nothing here is stored."""

    match: str
    fields: list[TelemetryField]

class IdentifySpec:
    """The two commands that make a box announce itself — a trial light, a buzzer, whatever the rig has.
    Declared by the sketch so the app never has to know that a Hart-lab box says `ON trial_light`."""

    on: str
    off: str

class TaskProfile:
    """Parsed from the sketch's `task.json` sibling; passed through verbatim — the sidecar validates shape but
    doesn't reinterpret."""

    taskName: str
    kind: ProfileKind
    config: list[ConfigField]
    strobes: dict[str, str]
    """code → name, string-keyed to match the authored task.json. Display/debug only — metrics use raw
    codes."""
    liveMetrics: list[LiveMetric]
    controls: list[Control]
    """Utility profiles only."""
    legacyNames: list[str]
    """Names older software wrote for this same task, so the archive walk can decode historical runs.
    Declared, never inferred."""
    telemetry: NotRequired[TelemetrySpec]
    """Utility profiles only."""
    identify: NotRequired[IdentifySpec]
    """Utility profiles only — absent means this sketch can't be asked to point at its own box, which the
    placement walk degrades around rather than refusing."""
    exposed: NotRequired[list[str]]
    """The parameters a generated task shows in its editor and offers in the Start dialog, by `metadataKey`;
    the rest stay at their defaults, unseen, and still ride the `SET` lines. Absent on a hand-written profile,
    which offers every field. Never hashed."""
    trialTypes: NotRequired[list[dict[str, Any]]]
    """A generated task's trial types, one per row of the table the board runs: `slot`, `name`, `onset` (a
    strobe name), `side` (`left`, `right` or `no_go`), `weightKey` and, on a go row, `rewardKey`. What a run's
    odors table is built from. Absent on a hand-written profile. Never hashed."""

class TaskDiagnostic:
    location: str
    """`trials[1].rewardChannel`, `stages[2].trials`."""
    message: str
    code: str
    """TSK101–TSK111, TSK113 and TSK114 from the sidecar; TSK112 is derived on the Task tab. Each names a
    failure that is silent without it."""
    target: TaskTarget
    """What the problem is about, for the editor to show it there. Read off `location`."""

class TaskTarget:
    """Where a task diagnostic belongs on the editor."""

    kind: Literal["row", "stage", "session", "vocabulary", "task"]
    """A trial table's `row` or ramp `stage`, by `index`; or the session's trial cap, the strobe vocabulary or
    the task as a whole."""
    index: int | None
    """Its index in the definition's list, for the indexed kinds."""

class TaskImportConflict:
    """One way another machine's task disagrees with this machine. Any one refuses the whole import."""

    kind: str
    """`not_here` (a channel the task names and this rig lacks), `differs` (a channel the task names whose
    kind, type, role, input settings, the port it serves, well, port slot, onset code or edge codes differ
    here), `order` (two channels the task names declared in the other order: declaration order is the odor
    index), `code` (a code the task strobes that the file numbers otherwise than this vocabulary, that is not
    live here, or that the file does not number), `bundled_name` (a sketch that ships with Ephymeris has the
    task's name) or `name_taken` (another saved task has it, case-folded)."""
    channel: str | None
    """The channel it is about, when it is about one."""
    message: str
    """The difference, in words, naming both sides."""

class TaskImportPlan:
    """What importing another machine's task would do here."""

    conflicts: list[TaskImportConflict]
    """Every disagreement, not the first. Non-empty means the import is refused whole and nothing is
    written."""
    taskId: str
    """The imported task's id: its file here is `<taskId>.json`."""
    name: str
    """The imported task's name."""
    replaces: bool
    """A task with this id is saved here; applying replaces it, and needs `confirm`."""
    replacesName: str | None
    """The name of the saved task it replaces, which may differ from the file's; null when it replaces none or
    its file will not read."""
    replacesUnreadable: bool
    """The file stored under this id will not read. It is still replaced only with `confirm`."""
    identical: bool
    """The task saved here under this id already is the file's definition: applying writes nothing."""
    sameChannelSet: bool
    """This rig's whole channel set hashes, by the file's rule, to the file's `channel_set_hash`. Informative:
    only the channels the task names must agree."""
    hereHash: str
    """This rig's `channelSetHash`, by the rule `fileHashVersion` names."""
    fileHash: str
    """The channel-set hash the file states."""
    fileHashVersion: int
    """The rule that made `fileHash`."""
    diagnostics: list[TaskDiagnostic]
    """The definition judged on this rig, as `tasks.get` reports them. A task with diagnostics still imports,
    as it still saves."""

class TaskEntry:
    """A row in the profile list, and everything a task card states before the definition is opened. A stored
    task that will not read is listed too, with `unreadable` set."""

    id: str
    name: str
    """Also the generated sketch's folder name."""
    unreadable: str | None
    """Why the stored file will not read as a definition (not JSON, or a category or name that is not a safe
    folder name), or null. Such an entry has no folder: `path` is empty and the counts are 0."""
    category: str
    path: str
    """The generated sketch folder — what a flash takes."""
    label: str
    editedAt: str | None
    """ISO-8601."""
    problems: int
    """How many diagnostics it currently trips. A COUNT, not the list: this reply is drawn on every route
    mount and would otherwise grow with the library."""
    trials: int
    """Rows in the trial table — how many conditions it presents."""
    stages: int
    """Rows in the shaping ramp. 1 means no ramp."""
    selectionMode: Literal["antibias", "pool", "weighted"]
    """How the next trial is drawn: a side against recent bias then a type uniformly; a block-shuffled
    weighted pool; or the side draw with a weighted pick within it."""

class TaskSaved:
    entry: TaskEntry
    diagnostics: list[TaskDiagnostic]
    sketchPath: str | None
    """The generated folder, or null when the bundled root sketch could not be read — the profile is stored
    either way and simply has nothing to flash yet."""

class TaskPreview:
    """A pure compile of an unsaved definition. Writes nothing."""

    diagnostics: list[TaskDiagnostic]
    profile: TaskProfile
    """What this definition compiles to."""
    catalogueDefaults: dict[str, Any]
    """`metadataKey` → the value this field has with NO override, keyed the same way
    `profile.config[].default` is. The editor needs both to know which values this profile actually pins: a
    definition stores only divergences, so a value merely EQUAL to the catalogue's must not be written into it
    — that would freeze it against a later correction to the range or the default."""

class TasksUpdatedData:
    tasks: list[TaskEntry]

# NOTHING HERE FLASHES. Saving generates a sketch folder under `<data_dir>/tasks/` that `discovery` then
# finds, so a flash takes it by path like any other — which is what keeps the session flow, `taskDefaults` and
# Analytics free of a special case for a profile-backed run.

@command("tasks.getProfile")
def _(sketchPath: str) -> TaskProfile | {"profile": None}:
    """Read the `task.json` beside a sketch's `.ino`. A sketch with none returns `{profile: null}` — fully
    supported (one bare `SET`, raw strobe log). `TASK_PROFILE_INVALID` when the file exists but is malformed.
    Works the same on a bundled sketch and on one generated from a saved task. Waits for a rig definition
    write in progress."""

@command("tasks.list")
def _() -> {"tasks": list[TaskEntry]}:
    """This rig's saved task profiles. Reads and validates each definition, never generates, so the list stays
    cheap however many exist."""

@command("tasks.get")
def _(taskId: str) -> {
    "definition": Any,  # The definition document, verbatim.
    "diagnostics": list[TaskDiagnostic],
}:
    """One definition and everything currently wrong with it. The diagnostics are recomputed rather than
    stored, because most of them depend on the WIRING — a task saved clean can be broken by a rewiring it
    never saw. `TASK_NOT_FOUND` for an unknown id."""

@command("tasks.preview")
def _(definition: Any) -> TaskPreview:
    """Compile an unsaved definition and say what is wrong with it, writing nothing. The editor calls it as
    the operator types, so a problem lands against the field that caused it. `TASK_INVALID` only when the
    document is not a definition."""

@command("tasks.save")
def _(definition: Any) -> TaskSaved:
    """Write the definition and regenerate its sketch. **Always saves, even with diagnostics** — a
    half-finished task must be savable, and the gate is flashing, not saving. Refused with `TASK_INVALID` only
    when the name collides with a bundled sketch or another saved task (case-insensitively): two sketches with
    one name make the picker ambiguous, and two tasks would share one folder. Broadcasts `tasks.updated` and
    `sketches.updated`, since a saved profile is also a sketch. Refused with `RIG_IN_USE` while a session is
    set up or a box is running. A rig definition write: it waits for flashes already in progress, and
    everything that reads a generated folder waits for it."""

@command("tasks.delete")
def _(taskId: str) -> {"deleted": bool}:
    """Remove the definition and its generated sketch folder. Idempotent: deleting what is already gone is a
    successful `{deleted: false}`, because two clients racing on one task is not an error. Refused with
    `RIG_IN_USE` while a session is set up or a box is running. A rig definition write: it waits for flashes
    already in progress, and everything that reads a generated folder waits for it."""

@command("tasks.export")
def _(taskId: str) -> {
    # `{task_export_version, channel_set_hash, channel_set_hash_version, channels, codes, definition}`: the
    # stored definition verbatim, what each channel it names is on this rig (no pin), and this vocabulary's
    # number for each code it strobes.
    "document": Any,
    "filename": str,  # `task-<taskId>-<YYYY-MM-DD>.json`, the save dialog's default.
}:
    """One task as it travels to the other lab machine. `TASK_NOT_FOUND` for an unknown or unreadable task;
    `TASK_TRANSFER_INVALID` while it names a channel this rig lacks or strobes a code this vocabulary does not
    hold live; `RIG_WIRING_UNLOADED` while the stored wiring did not load or is held."""

@command("tasks.import")
def _(
    document: Any,  # Another machine's `tasks.export` document.
    apply: bool,  # False ⇒ plan only, write nothing.
    confirm: NotRequired[bool],  # Needed to apply a plan that `replaces` a saved task.
) -> {
    "plan": TaskImportPlan,
    "applied": bool,  # Something was written. False for a plan, and for an identical import.
}:
    """Save another machine's task here, its definition verbatim, and generate its sketch against this rig's
    pins. It never writes the channel set or the vocabulary. `TASK_IMPORT_CONFLICT` applying a plan with
    conflicts (`detail.conflicts`); `TASK_TRANSFER_INVALID` for a file that is not an export;
    `TASK_IMPORT_REPLACES` replacing a saved task without `confirm`; `RIG_WIRING_UNLOADED` while the stored
    wiring did not load or is held; `RIG_IN_USE` while a session is set up or a box is running. Nothing is
    written on any of them. A rig definition write, as `tasks.save` is, broadcasting `tasks.updated`."""

event("tasks.updated", TasksUpdatedData)
"""The stored task list, after a task was saved or deleted or stored tasks were regenerated by a wiring or
vocabulary write. Replayed on connect and pushed on change, the `sketches.updated` pattern. It arrives WITH a
`sketches.updated`, never instead of one: a saved task is also a new sketch. Not the signal to drop a cached
profile: it is not sent when a write rebuilt only bundled sketches, so the box utility's profile changes
without it."""

error("TASK_PROFILE_INVALID")
"""A sketch's `task.json` exists but is malformed (`detail` carries the parse error), or one of a profile's
parameters cannot be sent: a value of the wrong type for its field, or one too long for a `SET` line
(`SET_LINE_MAX`). The message names which."""

error("TASK_NOT_FOUND")
"""No task profile with that id on this rig."""

error("TASK_TRANSFER_INVALID")
"""`tasks.import` with a file that is not an exported task (another version, no definition, a definition that
will not read, or a channel the definition names that the file does not describe), or `tasks.export` of a task
naming a channel this rig lacks or a code this vocabulary does not hold live. Nothing was written."""

error("TASK_IMPORT_CONFLICT")
"""`tasks.import` applied with a plan that has conflicts. Nothing was written; `detail.conflicts` lists every
one (`TaskImportConflict`)."""

error("TASK_IMPORT_REPLACES")
"""`tasks.import` applied without `confirm` while a task with the same id is saved here. Nothing was written;
retry with `confirm: true` to replace it."""

error("TASK_INVALID")
"""The definition is not a definition — wrong shape, too large, an unusable id, name or category (each becomes
a folder, so each must be one plain folder name), or a name that collides with a bundled sketch or another
saved task. NOT the same as a task that will not run: a well-formed definition describing an impossible task
is a successful reply carrying located diagnostics, exactly as a wiring document is."""
