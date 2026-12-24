"""Rig wiring and moving the channel set between machines (`hardware.*` on the wire)."""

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
    Shape(
        "RigProblem",
        obj(
            f("location", STR, doc="`channels.left_well.kind`, `pins.odor_port`, or a rule's registry file."),
            f("message", STR),
            f(
                "code",
                nullable(STR),
                doc="The wiring rule, when one produced it — RIG101 through RIG108. "
                "Null for a schema violation, which has no rule number because it "
                "is caught before the halves are composed.",
            ),
        ),
        doc="One thing wrong with a wiring document, located. Every problem is "
        "reported rather than the first, because fixing new wiring should be one "
        "pass rather than a game of whack-a-mole.",
    ),
    Shape(
        "RigStatus",
        obj(
            f(
                "custom",
                BOOL,
                doc="Of the wiring IN FORCE: false ⇒ this rig runs the wiring its "
                "build shipped with, which includes while its stored wiring did not "
                "load or is held because the record cannot vouch for it: nobody "
                "saved or confirmed it on this machine, or a save after it did not "
                "finish (`notices` says so).",
            ),
            f("derivedFrom", STR, doc="The shipped pinout the wiring in force started as."),
            f("board", STR),
            f("editedAt", nullable(STR)),
            f(
                "pinoutHash",
                STR,
                doc="The composed wiring's hash, over the fields that can change a "
                "compiled byte. Prose and pin notes are excluded: it answers "
                "'could these two produce different firmware?', so a reworded "
                "rationale must not move it.",
            ),
            f(
                "channelSetHash",
                STR,
                doc="The channel set's hash: what every channel is (type, role, "
                "edges and their code names) and the order they are declared in, "
                "never where it is. Labels and prose are excluded, and so is every "
                "pin, so two machines sharing one channel set agree on it whatever "
                "their pin maps (`TASKS.md#registry-rules`). Always by the current "
                "rule, `CHANNEL_SET_HASH_VERSION`.",
            ),
            f(
                "notices",
                ListOf(Ref("RigProblem")),
                doc="Where the wiring in force and the stored files part ways: stored "
                "wiring that did not load, or that is held because the record "
                "cannot vouch for it (the shipped pins are in force and "
                "every box is refused); a file changed on disk since it was "
                "installed; or an older layout copied in beside `wiring.json`, "
                "which is not read. Each says what is in force, what the editor "
                "shows, what is blocked, and what a restart does. About the RIG, "
                "never the draft: they stand through every edit, and do not stop "
                "a save, which is how most are cleared.",
            ),
            f(
                "canReset",
                BOOL,
                doc="Reset would change something: the rig has wiring of its own in "
                "force or on disk, or a notice offers Reset as the way out.",
            ),
            f(
                "resetReplaces",
                ListOf(STR),
                doc="The absolute path of every file Reset would remove, for the "
                "dialog that confirms it. Empty when there is none.",
            ),
            f(
                "canSave",
                BOOL,
                doc="Whether `hardware.save` of THIS draft would be taken: the "
                "draft the reply describes (the one previewed, or the one served) "
                "has no problems, differs from the served draft or would clear a "
                "notice (a copy beside `wiring.json` is not cleared by a save), and "
                "the rig's state allows a save. False while stored "
                "wiring that did not load has nothing to repair (only Reset "
                "replaces it), and while RIG108 asks for the pins to be "
                "confirmed. The frontend renders it; it never decides it.",
            ),
            f(
                "needsPinConfirmation",
                BOOL,
                doc="The draft is a stored file that is not in force and that the "
                "record cannot vouch for -- copied in, changed outside the app, not "
                "loaded (even once repaired in the editor), a pin map not written "
                "with its channel set, or saved here when a save after it did not "
                "finish -- so nobody has checked its "
                "pins here: offer the operator a way to confirm them, sent as "
                "`confirmedPins`. A restart never confirms them "
                "(`TASKS.md#the-channel-set-and-the-pin-map`).",
            ),
        ),
    ),
    Shape(
        "RigDocument",
        obj(
            f(
                "document",
                ANY,
                doc="The draft the editor opens — `{rig_version, channels, pins}`, "
                "validated against rig/schema/rig_hardware.v1.json. A stored file "
                "that is not in force, when there is one (held, copied in, changed "
                "outside the app, or not loaded, even broken), so the operator can "
                "check its pins or repair it; else the wiring in force, or the "
                "shipped pins when there is nothing stored to show. "
                "`status.notices` says which.",
            ),
            f("status", Ref("RigStatus")),
            f("problems", ListOf(Ref("RigProblem"))),
            f(
                "reservedPins",
                ListOf(Ref("RigReservedPin")),
                doc="Pins inside `pin_range` that no channel may take: the board's "
                "serial pins (`rig/board.py`, `TASKS.md#wiring-rules`). Adding a "
                "channel and the board map leave them out; RIG102 refuses a "
                "channel on one.",
            ),
        ),
        doc="The draft, plus everything wrong with it. `document` is served even "
        "when `problems` is non-empty: an editor that refused to show a broken "
        "document would be refusing to show the one that needs fixing. "
        "`problems` are the draft's; what is wrong with the rig is "
        "`status.notices`.",
    ),
    Shape(
        "RigReservedPin",
        obj(
            f("pin", INT),
            f("name", STR, doc="The board's name for it: `RX0`, `TX0`."),
        ),
        doc="A pin the board has that no channel may take: one of the Mega's "
        "USB serial pins, the link the box streams strobes over.",
    ),
    Shape(
        "RigImpact",
        obj(
            f("specId", STR),
            f("label", nullable(STR)),
            f(
                "codes",
                ListOf(STR),
                doc="What this wiring would newly break this task profile with. "
                "Empty when the profile was already failing for its own reasons.",
            ),
        ),
        doc="A task this wiring change would break. Computed BEFORE the write.",
    ),
    Shape(
        "RigAllocation",
        obj(
            f("channel", STR, doc="The channel whose edge gets the code."),
            f(
                "edge",
                STR,
                doc="The edge the code announces: `enter`/`exit` on an input, "
                "`on`/`off` on an output.",
            ),
            f(
                "name",
                STR,
                doc="The code's name, `<CHANNEL>_<EDGE>`, with a numeric suffix "
                "when that name was ever issued to something else. Never derived "
                "again: a renamed channel keeps it.",
            ),
            f("code", INT, doc="The vocabulary number it is issued, the lowest free one."),
        ),
        doc="One strobe code a channel-set save issues "
        "(`TASKS.md#edge-codes`). Appended to the vocabulary inside the same rig "
        "definition write as the wiring, never renumbered after.",
    ),
    Shape(
        "RigSaved",
        obj(
            f("status", Ref("RigStatus")),
            f("problems", ListOf(Ref("RigProblem"))),
            f(
                "breaks",
                ListOf(Ref("RigImpact")),
                doc="Task profiles that generate today and would not after this "
                "change. Non-empty does NOT mean the save was refused — see the "
                "command.",
            ),
            f(
                "allocations",
                ListOf(Ref("RigAllocation")),
                doc="The edge codes this document needs and the channel set does "
                "not yet name: what a save WOULD issue, from `hardware.preview`, "
                "and what it DID issue, from `hardware.save`. Empty when every "
                "edge already has its code.",
            ),
        ),
    ),
    Shape(
        "ChannelSetConflict",
        obj(
            f(
                "kind",
                STR,
                doc="`vocabulary` (one name with two codes, one code with two names, "
                "or a code this machine cannot issue), `not_here` (a channel the file "
                "has and this rig lacks, given no pin in `pins`), `pin` (a pin given "
                "for a channel the import does not add, or one outside this board's "
                "`pin_range`), `only_here` (a "
                "channel this rig has and the file lacks), `order` (a channel both "
                "have, declared at another position: declaration order is the odor "
                "index, `TASKS.md#order-is-meaning`), `no_code` (an edge the "
                "file names no code for), `rule` (a wiring rule, RIG101–RIG107 or RIG109, that the "
                "imported channel set breaks here, judged against the merged "
                "vocabulary), or `hash` (the file changed after it was exported).",
            ),
            f("channel", nullable(STR), doc="The channel it is about, when it is about one."),
            f("message", STR, doc="The difference, in words, naming both sides."),
        ),
        doc="One way another machine's channel set disagrees with this one "
        "(`TASKS.md#moving-the-channel-set-between-machines`). Any one refuses "
        "the whole import.",
    ),
    Shape(
        "ChannelSetNewChannel",
        obj(
            f("channel", STR, doc="The channel's name, as the file declares it."),
            f("kind", nullable(STR), doc="Its `kind`, from the file's entry."),
            f("type", nullable(STR), doc="Its `type`, from the file's entry."),
            f(
                "pin",
                nullable(INT),
                doc="The pin `hardware.importChannelSet` was given for it in `pins`; "
                "null while it has none, which is a `not_here` conflict.",
            ),
            f(
                "freePins",
                ListOf(INT),
                doc="This board's pins (its `pin_range`) that no channel this rig "
                "keeps is on, ascending; for a `pwm_out`, only the timer-driven pins, "
                "less Timer2's while the channel set has a `tone_out` (RIG109). Not narrowed by the other new channels' pins: two on one "
                "pin come back as a `rule` conflict (RIG103).",
            ),
        ),
        doc="A channel the imported channel set adds here, with what a pin picker "
        "needs (`TASKS.md#moving-the-channel-set-between-machines`).",
    ),
    Shape(
        "ChannelSetImportPlan",
        obj(
            f(
                "conflicts",
                ListOf(Ref("ChannelSetConflict")),
                doc="Every disagreement, not the first. Non-empty means the import "
                "is refused whole and nothing is written.",
            ),
            f(
                "vocabulary",
                Ref("StrobeImportPlan"),
                doc="The vocabulary half: the codes the import adds and retires here.",
            ),
            f(
                "changed",
                ListOf(STR),
                doc="Channels on both sides whose entry the import replaces.",
            ),
            f(
                "newChannels",
                ListOf(Ref("ChannelSetNewChannel")),
                doc="Every channel the file has and this rig lacks, in the file's "
                "declaration order, pinned or not.",
            ),
            f(
                "breaks",
                ListOf(Ref("RigImpact")),
                doc="Saved tasks the import would newly break. Applying needs "
                "`confirm` when non-empty.",
            ),
            f("hereHash", STR, doc="This rig's `channelSetHash` now, by the current rule."),
            f(
                "importedHash",
                STR,
                doc="This rig's `channelSetHash` after a clean import: computed here, "
                "by the current rule, over the file's channel set. It equals "
                "`fileHash` only when the file was made by the current rule.",
            ),
            f(
                "fileHash",
                STR,
                doc="The hash the file states, `channel_set_hash`, made by the rule "
                "`fileHashVersion` names. Checked by that rule (a `hash` conflict "
                "when it does not match), never compared with `importedHash`.",
            ),
            f(
                "fileHashVersion",
                INT,
                doc="The rule that made `fileHash` (`TASKS.md#registry-rules`): 2 "
                "covers declaration order, 1 ignored it. 1 for a file from a build "
                "before the hash had a version.",
            ),
            f(
                "identical",
                BOOL,
                doc="The two machines already agree: applying writes nothing.",
            ),
        ),
        doc="What importing another machine's channel set and vocabulary would "
        "do here. The pin map is never imported: a channel the file adds takes "
        "the pin given for it here.",
    ),
)

COMMANDS = (
    #
    # THE WIRING IS NOT A SETTING, and these commands are why. Settings are
    # shell-owned, pushed one-directionally, leniently parsed and silently
    # defaulting to a working value — right for a directory path, catastrophic
    # for a pin number, which has no safe default and fails by firing the wrong
    # valve. So the wiring is a sidecar-owned DOCUMENT instead
    # (`<data_dir>/hardware/wiring.json`): validated on the way in, refused when it
    # is the wrong shape, and every problem located on the field that caused it.
    Command(
        "hardware.get",
        result=Ref("RigDocument"),
        doc="This rig's wiring and everything wrong with it "
        "(`TASKS.md#rig-wiring`). A rig never edited gets the shipped pinout "
        "as an editable document, so the editor always opens something real "
        "rather than a blank form.",
        section="Rig wiring",
    ),
    Command(
        "hardware.preview",
        args=obj(
            f("document", ANY),
            f(
                "confirmedPins",
                BOOL,
                optional=True,
                doc="The operator confirmed every pin of a draft read from a stored "
                "file that is not in force (`status.needsPinConfirmation`, RIG108): "
                "copied in, changed outside the app, not loaded, or a pin map not "
                "written with its channel set. An explicit act, sent with the "
                "request: the sidecar refuses such a save without it "
                "(`RIG_SAVE_BLOCKED`), edited or not. The save records the wiring "
                "as confirmed on this machine, so later restarts put it in force. "
                "Ignored otherwise.",
            ),
        ),
        result=Ref("RigSaved"),
        doc="Validate a wiring document and cost it, writing nothing. The "
        "editor calls it as the operator types, so a schema violation or a "
        "wiring rule (RIG101–RIG106) lands against the field that caused it; "
        "and it is what the save preflight shows, because `breaks` is the "
        "honest form of 'this applies to every task'. A well-formed document "
        "describing an impossible box is a successful reply carrying "
        "`problems`; `RIG_INVALID` only when it is not a document at all.",
    ),
    Command(
        "hardware.save",
        args=obj(
            f("document", ANY),
            f(
                "confirm",
                BOOL,
                doc="False ⇒ refuse with `RIG_WOULD_BREAK_TASKS` if the change "
                "would newly stop a saved task profile generating. True ⇒ write "
                "anyway. Rewiring a box is the operator's call and the app does "
                "not veto it — but it must not let it happen unnoticed.",
            ),
            f(
                "confirmedPins",
                BOOL,
                optional=True,
                doc="The operator confirmed every pin of a draft read from a stored "
                "file that is not in force (`status.needsPinConfirmation`, RIG108): "
                "copied in, changed outside the app, not loaded, or a pin map not "
                "written with its channel set. An explicit act, sent with the "
                "request: the sidecar refuses such a save without it "
                "(`RIG_SAVE_BLOCKED`), edited or not. The save records the wiring "
                "as confirmed on this machine, so later restarts put it in force. "
                "Ignored otherwise.",
            ),
        ),
        result=Ref("RigSaved"),
        doc="Validate, then write: a document that fails validation is never "
        "written, so the file on disk is never one the app refuses. On success "
        "the cached channel map is cleared, **every stored task profile and "
        "every bundled sketch that opts into rig pins is regenerated** before "
        "the reply (pins are compiled into `TaskPins.h`, so a stale folder "
        "would flash the old pins and still compile), and `hardware.updated` "
        "is broadcast, with `sketches.updated` and `tasks.updated` from the "
        "rebuild. "
        "Refused with `RIG_IN_USE` while a session is set up or a box is running. "
        "A rig definition write: it waits for flashes already in progress, and "
        "everything that reads a generated folder waits for it "
        "(`TASKS.md#the-rig-definition`).",
    ),
    Command(
        "hardware.reset",
        result=Ref("RigDocument"),
        doc="Discard this rig's document and go back to the shipped wiring. A "
        "wiring change like any other: regenerates every profile and "
        "broadcasts `hardware.updated`, as `hardware.save` does. Replies in "
        "`hardware.get`'s shape so the editor re-renders from one shape. "
        "Refused with `RIG_IN_USE` while a session is set up or a box is running. "
        "A rig definition write: it waits for flashes already in progress, and "
        "everything that reads a generated folder waits for it "
        "(`TASKS.md#the-rig-definition`).",
    ),
    Command(
        "hardware.exportChannelSet",
        result=obj(
            f(
                "document",
                ANY,
                doc="`{channel_set_export_version, channel_set_hash, "
                "channel_set_hash_version, channel_set, vocabulary}`: the channel "
                "set in force, with no pins, and this machine's whole vocabulary. "
                "An import reads a file with no `channel_set_hash_version` as "
                "version 1, whose hash ignored declaration order.",
            ),
            f("filename", STR, doc="`channel-set-<YYYY-MM-DD>.json`, the save dialog's default."),
        ),
        doc="The channel set and the vocabulary as they travel to the other lab "
        "machine (`TASKS.md#moving-the-channel-set-between-machines`). "
        "`CHANNEL_SET_INVALID` while an edge has no code yet (save the wiring "
        "first); `RIG_WIRING_UNLOADED` while the stored wiring did not load or is held; "
        "`STROBE_VOCABULARY_UNREADABLE` while the vocabulary will not read.",
    ),
    Command(
        "hardware.importChannelSet",
        args=obj(
            f("document", ANY, doc="Another machine's `hardware.exportChannelSet` document."),
            f("apply", BOOL, doc="False ⇒ plan only, write nothing."),
            f(
                "confirm",
                BOOL,
                optional=True,
                doc="As `hardware.save`'s: needed to apply a plan with `breaks`.",
            ),
            f(
                "pins",
                MapOf(INT),
                optional=True,
                doc="Channel name → pin, for each channel the file has and this rig "
                "lacks (`ChannelSetImportPlan.newChannels`). Judged by the wiring "
                "rules as a save's pins are; every other pin stays this rig's own.",
            ),
        ),
        result=obj(
            f("plan", Ref("ChannelSetImportPlan")),
            f(
                "applied",
                BOOL,
                doc="Something was written. False for a plan, and for an identical import.",
            ),
        ),
        doc="Make this machine's channel set and vocabulary the other machine's, "
        "keeping this machine's pins and taking `pins` for the channels it adds. "
        "One rig definition write: the vocabulary "
        "union, then the wiring, then one rebuild, broadcasting "
        "`strobes.updated` (when the vocabulary changed) and `hardware.updated`. "
        "`CHANNEL_SET_IMPORT_CONFLICT` applying a plan with conflicts "
        "(`detail.conflicts`); `CHANNEL_SET_INVALID` for a file that is not an "
        "export; `RIG_WOULD_BREAK_TASKS` without `confirm`; `RIG_IN_USE`, "
        "`RIG_WIRING_UNLOADED` and `RIG_SAVE_BLOCKED` as for `hardware.save`. "
        "Nothing is written on any of them.",
    ),
)

EVENTS = (
    Event(
        "hardware.updated",
        Ref("RigStatus"),
        doc="Broadcast after a successful `hardware.save` or `hardware.reset`. "
        "Every client must drop any cached copy of the channel map: the wiring "
        "is a fact about this rig that an operator can change between two "
        "reads, not a fact about the build. Cached task profiles are dropped "
        "on the `sketches.updated` that arrives with it, not on this.",
    ),
)

ERRORS = (
    ErrorCode(
        "RIG_INVALID",
        "The wiring document is not a wiring document — wrong shape, or too "
        "large. NOT a wiring MISTAKE: a document that is well-formed and "
        "describes an impossible box is a successful `hardware.preview` reply "
        "carrying located problems.",
    ),
    ErrorCode(
        "RIG_IN_USE",
        "`hardware.save`, `hardware.reset`, `tasks.save`, `tasks.import` or `tasks.delete` while "
        "a session is set up or a box is running. Each regenerates sketch "
        "folders a box was or will be flashed from, under a session whose "
        "profiles were read from the old ones (`TASKS.md#the-rig-definition`). "
        "Also an archive write the rig refuses (`DATA.md#the-cohort-archive`): "
        "`cohorts.setDataFolder` moving the contents while a session is set up "
        "or a box is running, and `analytics.rescan`, `sessions.recover` or "
        "`sessions.rederive` while a box is running.",
    ),
    ErrorCode(
        "RIG_WOULD_BREAK_TASKS",
        "`hardware.save` without `confirm` on a change that would stop a saved "
        "task profile generating. `detail.breaks` lists them. Retry with "
        "`confirm: true` to proceed — the app does not veto a rewiring, it "
        "refuses to let one happen unnoticed.",
    ),
    ErrorCode(
        "RIG_WIRING_UNLOADED",
        "`port.startSession`, `sessions.startAll`, `sessions.flash`, `flash.enqueue`, "
        "`utility.identify`, `tasks.export` or `tasks.import` while the wiring in force is the shipped one because "
        "the rig's stored wiring was not put in force when it was installed: it "
        "did not load (unreadable, unparseable, out of shape, a channel without a "
        "pin, a wiring rule broken, or an older layout that disagrees with itself), "
        "or it is held because the record cannot vouch for it (copied in, changed "
        "by hand, or saved here when a save after it did not finish). A box started, flashed or identified "
        "would drive pins the operator never declared. `hardware.get` names the "
        "problem. Saving the wiring (its pins confirmed) or resetting it clears "
        "it; a file fixed by hand meanwhile does not, and a restart does only "
        "onto the wiring last saved here (`TASKS.md#the-channel-set-and-the-pin-map`).",
    ),
    ErrorCode(
        "RIG_SAVE_BLOCKED",
        "`hardware.save` that the rig's state does not allow yet: stored wiring "
        "that did not load and has nothing to repair (unreadable, unparseable, "
        "not a JSON object, or one half of a two-file pair alone), which only "
        "`hardware.reset` replaces; a draft read from a stored file not in force, "
        "sent without `confirmedPins`; or a draft with a wiring-rule problem "
        "(RIG101–RIG107, RIG109), which the editor holds Save on too. Nothing was written "
        "and no code was issued (`TASKS.md#the-channel-set-and-the-pin-map`).",
    ),
    ErrorCode(
        "CHANNEL_SET_INVALID",
        "`hardware.importChannelSet` with a file that is not an exported channel "
        "set (another version, no vocabulary, a channel set out of shape), or "
        "`hardware.exportChannelSet` while an edge has no code yet. Nothing was "
        "written.",
    ),
    ErrorCode(
        "CHANNEL_SET_IMPORT_CONFLICT",
        "`hardware.importChannelSet` applied with a plan that has conflicts. "
        "Nothing was written; `detail.conflicts` lists every one "
        "(`ChannelSetConflict`).",
    ),
)
