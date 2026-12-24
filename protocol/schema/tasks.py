"""Task profiles and definitions."""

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
    NULL,
    Ref,
    STR,
    Shape,
    f,
    lit,
    nullable,
    obj,
    union,
)

NUMBER = union(INT, FLOAT)

SHAPES = (
    Shape(
        "ConfigField",
        obj(
            f("metadataKey", STR, doc="The `.json`/`.mat` field name the form collects under."),
            f("wireKey", STR, doc="The `SET` command token (`TASKS.md#the-start-line`)."),
            f("label", STR),
            f("type", Ref("ConfigFieldType")),
            f("default", ANY),
            f(
                "group",
                STR,
                optional=True,
                doc="Section heading the form files this field under; absent = "
                "ungrouped. Part of `profile_hash`, so "
                "re-filing a field splits a task's recorded runs from its future ones "
                "(`TASKS.md#profile-and-params-hashes`).",
            ),
            f("unit", STR, optional=True, doc='Suffix shown after the input, e.g. "ms".'),
            f("min", NUMBER, optional=True, doc="Inclusive bound the form clamps to."),
            f("max", NUMBER, optional=True, doc="Inclusive bound the form clamps to."),
            f("step", NUMBER, optional=True, doc="Stepper increment; presentation only."),
            f("help", STR, optional=True, doc="One-line explanation shown with the field."),
            f(
                "advanced",
                BOOL,
                optional=True,
                doc="Collapsed behind a disclosure by default. For fields a "
                "session should rarely need to touch.",
            ),
        ),
        doc="One operator-tunable parameter. Everything past `default` is "
        "optional presentation metadata, so a three-field profile and a "
        "forty-field one share one code path.",
    ),
    Shape(
        "LiveMetric",
        obj(
            f("id", STR),
            f("label", STR),
            f("triggerCode", INT),
            f("successCode", INT),
            f(
                "alternateCode",
                INT,
                doc="The first (often the only) code that scores a miss.",
            ),
            f(
                "alternateCodes",
                ListOf(INT),
                optional=True,
                doc="Every code that scores a miss, present only when there are "
                "several: a no-go type is wrong at any response port "
                "(`ANALYTICS.md#trials-hits-misses-and-exclusions`). "
                "`alternateCode` repeats the first.",
            ),
            f("windowSize", INT),
        ),
    ),
    Shape(
        "ProfileKind",
        lit("behavior", "utility"),
        doc="A scored IN_SESSION task, or a PASSTHROUGH tool (`TASKS.md#task-profile`). "
        "A behavior profile uses `config`/`strobes`/`liveMetrics`; a utility "
        "profile uses `controls`/`telemetry`/`identify`.",
    ),
    Shape("ControlOption", obj(f("label", STR), f("command", STR))),
    Shape(
        "SettingOption",
        obj(
            f("label", STR, doc="What the operator reads, e.g. `50%` or `2 kHz`."),
            f(
                "value",
                STR,
                doc="The value the board reports under the setting's `state` key once "
                "this option is in force, so the current one can be shown.",
            ),
            f("command", STR, doc="Command that sets it, e.g. `DUTY house 128`."),
        ),
        doc="One value a grid row's setting can take.",
    ),
    Shape(
        "ControlSetting",
        obj(
            f("label", STR, doc="What the setting is: `Duty`, `Pitch` or `Rate`."),
            f(
                "state",
                STR,
                doc="Telemetry key holding the board's current value, e.g. `house.duty`.",
            ),
            f(
                "options",
                ListOf(Ref("SettingOption")),
                doc="The values offered, each with its command; never empty.",
            ),
        ),
        doc="A driven output's one setting in Debug Mode: a PWM line's duty, a tone's "
        "pitch, a train's rate (`TASKS.md#the-box-utility`).",
    ),
    Shape(
        "ControlChannel",
        obj(
            f("label", STR),
            f(
                "state",
                STR,
                optional=True,
                doc="Telemetry key whose 0/1 value lights this row's indicator.",
            ),
            f("toggle", STR, optional=True, doc="Command that latches this channel."),
            f("pulse", STR, optional=True, doc="Command that pulses this channel."),
            f(
                "kind",
                STR,
                optional=True,
                doc="The rig channel kind behind the row (`emitter`, `reward`, `cue`, "
                "`vacuum`): the colour family it is drawn in. Always set by a generated "
                "utility profile.",
            ),
            f(
                "setting",
                Ref("ControlSetting"),
                optional=True,
                doc="A driven output's one setting. Absent on a level line.",
            ),
        ),
        doc="One row of a `grid` control — a named piece of hardware with its "
        "own commands and its own live state key.",
    ),
    Shape(
        "Control",
        obj(
            f("id", STR),
            f("label", STR),
            f("type", lit("button", "select", "grid")),
            f("command", STR, optional=True, doc="`button` controls only."),
            f("options", ListOf(Ref("ControlOption")), optional=True, doc="`select` controls only."),
            f(
                "channels",
                ListOf(Ref("ControlChannel")),
                optional=True,
                doc="`grid` controls only — one row per channel. Exists because a "
                "box has 18 controllable outputs, and 36 flat buttons is not a "
                "control surface.",
            ),
        ),
        doc="A utility control rendered in Debug Mode (`TASKS.md#task-profile`). "
        "Sends over `port.send` — no command of its own.",
    ),
    Shape("TelemetryField", obj(f("key", STR), f("label", STR))),
    Shape(
        "TelemetrySpec",
        obj(f("match", STR), f("fields", ListOf(Ref("TelemetryField")))),
        doc="How to parse a utility sketch's non-persisted STATUS lines out of "
        "`port.output` (`TASKS.md#task-profile`). Parsed client-side — nothing "
        "here is stored.",
    ),
    Shape(
        "IdentifySpec",
        obj(f("on", STR), f("off", STR)),
        doc="The two commands that make a box announce itself — a trial light, "
        "a buzzer, whatever the rig has (`ARCHITECTURE.md#hardware-utility-baseline`). "
        "Declared by the sketch so the app never has to know that a Hart-lab "
        "box says `ON trial_light`.",
    ),
    Shape(
        "TaskProfile",
        obj(
            f("taskName", STR),
            f("kind", Ref("ProfileKind")),
            f("config", ListOf(Ref("ConfigField"))),
            f(
                "strobes",
                MapOf(STR),
                doc="code → name, string-keyed to match the authored task.json. "
                "Display/debug only — metrics use raw codes.",
            ),
            f("liveMetrics", ListOf(Ref("LiveMetric"))),
            f("controls", ListOf(Ref("Control")), doc="Utility profiles only."),
            f(
                "legacyNames",
                ListOf(STR),
                doc="Names older software wrote for this same task, so the archive "
                "walk can decode historical runs (`TASKS.md#task-profile`). Declared, "
                "never inferred.",
            ),
            f("telemetry", Ref("TelemetrySpec"), optional=True, doc="Utility profiles only."),
            f(
                "identify",
                Ref("IdentifySpec"),
                optional=True,
                doc="Utility profiles only — absent means this sketch can't be "
                "asked to point at its own box, which the placement walk "
                "degrades around rather than refusing.",
            ),
            f(
                "exposed",
                ListOf(STR),
                optional=True,
                doc="The parameters a generated task shows in its editor and offers in the "
                "Start dialog, by `metadataKey` (`TASKS.md#parameters`); the rest stay at "
                "their defaults, unseen, and still ride the `SET` lines. Absent on a "
                "hand-written profile, which offers every field. Never hashed.",
            ),
            f(
                "trialTypes",
                ListOf(MapOf(ANY)),
                optional=True,
                doc="A generated task's trial types, one per row of the table the board "
                "runs (`TASKS.md#trial-types-in-the-profile`): `slot`, `name`, `onset` (a "
                "strobe name), `side` (`left`, `right` or `no_go`), `weightKey` and, on a "
                "go row, `rewardKey`. What a run's odors table is built from. Absent on a "
                "hand-written profile. Never hashed.",
            ),
        ),
        doc="Parsed from the sketch's `task.json` sibling "
        "(`TASKS.md#task-profile`); passed through verbatim — the sidecar "
        "validates shape but doesn't reinterpret.",
    ),
    #
    # A task profile is the operator's task: the trial table, how the next trial
    # is chosen, the ramp, and the numbers. Saving one WRITES A SKETCH — the
    # generated folder under `<data_dir>/tasks/` is an ordinary discovered
    # sketch from that moment, which is why nothing below has a flashing
    # command of its own. `flash.enqueue` and `sessions.flash` already take it.
    Shape(
        "TaskDiagnostic",
        obj(
            f("location", STR, doc="`trials[1].rewardChannel`, `stages[2].trials`."),
            f("message", STR),
            f(
                "code",
                STR,
                doc="TSK101–TSK111, TSK113 and TSK114 from the sidecar; TSK112 is derived "
                "on the Task tab. Each names a failure that is silent without it.",
            ),
            f(
                "target",
                Ref("TaskTarget"),
                doc="What the problem is about, for the editor to show it there. Read off `location`.",
            ),
        ),
    ),
    Shape(
        "TaskTarget",
        obj(
            f(
                "kind",
                lit("row", "stage", "session", "vocabulary", "task"),
                doc="A trial table's `row` or ramp `stage`, by `index`; or the session's trial "
                "cap, the strobe vocabulary or the task as a whole.",
            ),
            f("index", nullable(INT), doc="Its index in the definition's list, for the indexed kinds."),
        ),
        doc="Where a task diagnostic belongs on the editor.",
    ),
    Shape(
        "TaskImportConflict",
        obj(
            f(
                "kind",
                STR,
                doc="`not_here` (a channel the task names and this rig lacks), `differs` "
                "(a channel the task names whose kind, type, role, input settings, "
                "the port it serves, well, port slot, onset code or edge codes "
                "differ here), `order` (two "
                "channels the task names declared in the other order: declaration "
                "order is the odor index, `TASKS.md#order-is-meaning`), `code` (a code "
                "the task strobes that the file numbers otherwise than this "
                "vocabulary, that is not live here, or that the file does not number), "
                "`bundled_name` (a sketch that ships with Ephymeris has the task's "
                "name) or `name_taken` (another saved task has it, case-folded).",
            ),
            f("channel", nullable(STR), doc="The channel it is about, when it is about one."),
            f("message", STR, doc="The difference, in words, naming both sides."),
        ),
        doc="One way another machine's task disagrees with this machine "
        "(`TASKS.md#moving-a-task-between-machines`). Any one refuses the whole "
        "import.",
    ),
    Shape(
        "TaskImportPlan",
        obj(
            f(
                "conflicts",
                ListOf(Ref("TaskImportConflict")),
                doc="Every disagreement, not the first. Non-empty means the import is "
                "refused whole and nothing is written.",
            ),
            f("taskId", STR, doc="The imported task's id: its file here is `<taskId>.json`."),
            f("name", STR, doc="The imported task's name."),
            f(
                "replaces",
                BOOL,
                doc="A task with this id is saved here; applying replaces it, and "
                "needs `confirm`.",
            ),
            f(
                "replacesName",
                nullable(STR),
                doc="The name of the saved task it replaces, which may differ from "
                "the file's; null when it replaces none or its file will not read.",
            ),
            f(
                "replacesUnreadable",
                BOOL,
                doc="The file stored under this id will not read. It is still "
                "replaced only with `confirm`.",
            ),
            f(
                "identical",
                BOOL,
                doc="The task saved here under this id already is the file's "
                "definition: applying writes nothing.",
            ),
            f(
                "sameChannelSet",
                BOOL,
                doc="This rig's whole channel set hashes, by the file's rule, to the "
                "file's `channel_set_hash`. Informative: only the channels the task "
                "names must agree.",
            ),
            f("hereHash", STR, doc="This rig's `channelSetHash`, by the rule `fileHashVersion` names."),
            f("fileHash", STR, doc="The channel-set hash the file states."),
            f("fileHashVersion", INT, doc="The rule that made `fileHash` (`TASKS.md#registry-rules`)."),
            f(
                "diagnostics",
                ListOf(Ref("TaskDiagnostic")),
                doc="The definition judged on this rig, as `tasks.get` reports them. A "
                "task with diagnostics still imports, as it still saves.",
            ),
        ),
        doc="What importing another machine's task would do here "
        "(`TASKS.md#moving-a-task-between-machines`).",
    ),
    Shape(
        "TaskEntry",
        obj(
            f("id", STR),
            f("name", STR, doc="Also the generated sketch's folder name."),
            f(
                "unreadable",
                nullable(STR),
                doc="Why the stored file will not read as a definition (not JSON, "
                "or a category or name that is not a safe folder name, "
                "`TASKS.md#what-a-definition-holds`), or null. Such an entry has "
                "no folder: `path` is empty and the counts are 0.",
            ),
            f("category", STR),
            f("path", STR, doc="The generated sketch folder — what a flash takes."),
            f("label", STR),
            f("editedAt", nullable(STR), doc="ISO-8601."),
            f(
                "problems",
                INT,
                doc="How many diagnostics it currently trips. A COUNT, not the "
                "list: this reply is drawn on every route mount and would "
                "otherwise grow with the library.",
            ),
            # The three facts a task card states without opening the document.
            # Counts rather than the arrays themselves, for the same reason
            # `problems` is a count: this reply is drawn on every route mount.
            f("trials", INT, doc="Rows in the trial table — how many conditions it presents."),
            f("stages", INT, doc="Rows in the shaping ramp. 1 means no ramp."),
            f(
                "selectionMode",
                lit("antibias", "pool", "weighted"),
                doc="How the next trial is drawn: a side against recent bias then "
                "a type uniformly; a block-shuffled weighted pool; or the side "
                "draw with a weighted pick within it.",
            ),
        ),
        doc="A row in the profile list, and everything a task card states "
        "before the definition is opened. A stored task that will not read is "
        "listed too, with `unreadable` set.",
    ),
    Shape(
        "TaskSaved",
        obj(
            f("entry", Ref("TaskEntry")),
            f("diagnostics", ListOf(Ref("TaskDiagnostic"))),
            f(
                "sketchPath",
                nullable(STR),
                doc="The generated folder, or null when the bundled root sketch "
                "could not be read — the profile is stored either way and simply "
                "has nothing to flash yet.",
            ),
        ),
    ),
    Shape(
        "TaskPreview",
        obj(
            f("diagnostics", ListOf(Ref("TaskDiagnostic"))),
            f("profile", Ref("TaskProfile"), doc="What this definition compiles to."),
            f(
                "catalogueDefaults",
                MapOf(ANY),
                doc="`metadataKey` → the value this field has with NO override, "
                "keyed the same way `profile.config[].default` is. The editor "
                "needs both to know which values this profile actually pins: a "
                "definition stores only divergences, so a value merely EQUAL to "
                "the catalogue's must not be written into it — that would freeze "
                "it against a later correction to the range or the default.",
            ),
        ),
        doc="A pure compile of an unsaved definition. Writes nothing.",
    ),
    Shape(
        "TasksUpdatedData",
        obj(f("tasks", ListOf(Ref("TaskEntry")))),
    ),
)

COMMANDS = (
    #
    # NOTHING HERE FLASHES. Saving generates a sketch folder under
    # `<data_dir>/tasks/` that `discovery` then finds, so a flash takes it
    # by path like any other — which is what keeps the session flow,
    # `taskDefaults` and Analytics free of a special case for a profile-backed
    # run.
    Command(
        "tasks.getProfile",
        args=obj(f("sketchPath", STR)),
        result=union(Ref("TaskProfile"), obj(f("profile", NULL))),
        doc="Read the `task.json` beside a sketch's `.ino` "
        "(`TASKS.md#task-profile`). A sketch with none returns "
        "`{profile: null}` — fully supported (one bare `SET`, raw strobe log). "
        "`TASK_PROFILE_INVALID` when the file exists but is malformed. Works "
        "the same on a bundled sketch and on one generated from a saved task. "
        "Waits for a rig definition write in progress (`TASKS.md#the-rig-definition`).",
        section="Task profiles",
    ),
    Command(
        "tasks.list",
        result=obj(f("tasks", ListOf(Ref("TaskEntry")))),
        doc="This rig's saved task profiles (`TASKS.md#task-definitions`). "
        "Reads and validates each definition, never generates, so the list "
        "stays cheap however many exist.",
    ),
    Command(
        "tasks.get",
        args=obj(f("taskId", STR)),
        result=obj(
            f("definition", ANY, doc="The definition document, verbatim."),
            f("diagnostics", ListOf(Ref("TaskDiagnostic"))),
        ),
        doc="One definition and everything currently wrong with it. The "
        "diagnostics are recomputed rather than stored, because most of them "
        "depend on the WIRING — a task saved clean can be broken by a rewiring "
        "it never saw. `TASK_NOT_FOUND` for an unknown id.",
    ),
    Command(
        "tasks.preview",
        args=obj(f("definition", ANY)),
        result=Ref("TaskPreview"),
        doc="Compile an unsaved definition and say what is wrong with it, "
        "writing nothing. The editor calls it as the operator types, so a "
        "problem lands against the field that caused it. `TASK_INVALID` only "
        "when the document is not a definition.",
    ),
    Command(
        "tasks.save",
        args=obj(f("definition", ANY)),
        result=Ref("TaskSaved"),
        doc="Write the definition and regenerate its sketch. **Always saves, "
        "even with diagnostics** — a half-finished task must be savable, and "
        "the gate is flashing, not saving. Refused with `TASK_INVALID` only "
        "when the name collides with a bundled sketch or another saved task "
        "(case-insensitively): two sketches with one name make the picker "
        "ambiguous, and two tasks would share one folder. Broadcasts "
        "`tasks.updated` and `sketches.updated`, since a saved profile is also "
        "a sketch. "
        "Refused with `RIG_IN_USE` while a session is set up or a box is running. "
        "A rig definition write: it waits for flashes already in progress, and "
        "everything that reads a generated folder waits for it "
        "(`TASKS.md#the-rig-definition`).",
    ),
    Command(
        "tasks.delete",
        args=obj(f("taskId", STR)),
        result=obj(f("deleted", BOOL)),
        doc="Remove the definition and its generated sketch folder. "
        "Idempotent: deleting what is already gone is a successful "
        "`{deleted: false}`, because two clients racing on one task is not an "
        "error. "
        "Refused with `RIG_IN_USE` while a session is set up or a box is running. "
        "A rig definition write: it waits for flashes already in progress, and "
        "everything that reads a generated folder waits for it "
        "(`TASKS.md#the-rig-definition`).",
    ),
    Command(
        "tasks.export",
        args=obj(f("taskId", STR)),
        result=obj(
            f(
                "document",
                ANY,
                doc="`{task_export_version, channel_set_hash, channel_set_hash_version, "
                "channels, codes, definition}`: the stored definition verbatim, what "
                "each channel it names is on this rig (no pin), and this "
                "vocabulary's number for each code it strobes.",
            ),
            f("filename", STR, doc="`task-<taskId>-<YYYY-MM-DD>.json`, the save dialog's default."),
        ),
        doc="One task as it travels to the other lab machine "
        "(`TASKS.md#moving-a-task-between-machines`). `TASK_NOT_FOUND` for an "
        "unknown or unreadable task; `TASK_TRANSFER_INVALID` while it names a "
        "channel this rig lacks or strobes a code this vocabulary does not hold "
        "live; `RIG_WIRING_UNLOADED` while the stored wiring did not load or is "
        "held.",
    ),
    Command(
        "tasks.import",
        args=obj(
            f("document", ANY, doc="Another machine's `tasks.export` document."),
            f("apply", BOOL, doc="False ⇒ plan only, write nothing."),
            f(
                "confirm",
                BOOL,
                optional=True,
                doc="Needed to apply a plan that `replaces` a saved task.",
            ),
        ),
        result=obj(
            f("plan", Ref("TaskImportPlan")),
            f(
                "applied",
                BOOL,
                doc="Something was written. False for a plan, and for an identical import.",
            ),
        ),
        doc="Save another machine's task here, its definition verbatim, and "
        "generate its sketch against this rig's pins. It never writes the "
        "channel set or the vocabulary. `TASK_IMPORT_CONFLICT` applying a plan "
        "with conflicts (`detail.conflicts`); `TASK_TRANSFER_INVALID` for a "
        "file that is not an export; `TASK_IMPORT_REPLACES` replacing a saved "
        "task without `confirm`; `RIG_WIRING_UNLOADED` while the stored wiring "
        "did not load or is held; `RIG_IN_USE` while a session is set up or a "
        "box is running. Nothing is written on any of them. A rig definition "
        "write, as `tasks.save` is (`TASKS.md#the-rig-definition`), "
        "broadcasting `tasks.updated`.",
    ),
)

EVENTS = (
    Event(
        "tasks.updated",
        Ref("TasksUpdatedData"),
        doc="The stored task list, after a task was saved or deleted or stored "
        "tasks were regenerated by a wiring or vocabulary write. Replayed on "
        "connect and pushed on change, the `sketches.updated` pattern. It "
        "arrives WITH a `sketches.updated`, never instead of one: a saved task "
        "is also a new sketch. Not the signal to drop a cached profile: it is "
        "not sent when a write rebuilt only bundled sketches, so the box "
        "utility's profile changes without it.",
    ),
)

ERRORS = (
    ErrorCode(
        "TASK_PROFILE_INVALID",
        "A sketch's `task.json` exists but is malformed (`detail` carries the "
        "parse error), or one of a profile's parameters cannot be sent: a "
        "value of the wrong type for its field, or one too long for a `SET` "
        "line (`SET_LINE_MAX`). The message names which.",
    ),
    ErrorCode(
        "TASK_NOT_FOUND",
        "No task profile with that id on this rig.",
    ),
    ErrorCode(
        "TASK_TRANSFER_INVALID",
        "`tasks.import` with a file that is not an exported task (another "
        "version, no definition, a definition that will not read, or a channel "
        "the definition names that the file does not describe), or `tasks.export` of a "
        "task naming a channel this rig lacks or a code this vocabulary does "
        "not hold live. Nothing was written.",
    ),
    ErrorCode(
        "TASK_IMPORT_CONFLICT",
        "`tasks.import` applied with a plan that has conflicts. Nothing was "
        "written; `detail.conflicts` lists every one (`TaskImportConflict`).",
    ),
    ErrorCode(
        "TASK_IMPORT_REPLACES",
        "`tasks.import` applied without `confirm` while a task with the same id "
        "is saved here. Nothing was written; retry with `confirm: true` to "
        "replace it.",
    ),
    ErrorCode(
        "TASK_INVALID",
        "The definition is not a definition — wrong shape, too large, an "
        "unusable id, name or category (each becomes a folder, so each must be "
        "one plain folder name), or a name that collides with a bundled sketch "
        "or another saved task. "
        "NOT the same as a task that will not run: a well-formed definition "
        "describing an impossible task is a successful reply carrying located "
        "diagnostics, exactly as a wiring document is.",
    ),
)
