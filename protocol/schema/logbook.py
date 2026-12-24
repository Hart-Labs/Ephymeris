"""The session log."""

from __future__ import annotations

from wire_dsl import (
    ANY,
    BOOL,
    Command,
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
    # The session log (DATA.md#the-session-log)
    Shape(
        "NoteTag",
        lit("observation", "intervention", "hardware", "animal-health", "protocol-deviation"),
        doc="What kind of entry a note is. Closed so the log, its PDF and "
        "`notes.md` can group and colour by it.",
    ),
    Shape(
        "NoteScope",
        obj(
            f("kind", lit("session", "animal", "box")),
            f("animalId", nullable(STR), doc="Set only for `kind: animal`."),
            f("box", nullable(INT), doc="Set only for `kind: box`; 1–6."),
        ),
        doc="What a note is about. A session-wide note marks every animal's "
        "trial tape; an animal or box note marks only that run's.",
    ),
    Shape(
        "SessionNote",
        obj(
            f("id", STR),
            f("sessionId", STR),
            f("cohortId", STR),
            f(
                "at",
                STR,
                doc="The moment the note is about, UTC ISO. Defaults to when it "
                "was written; editable afterwards.",
            ),
            f("createdAt", STR),
            f("editedAt", nullable(STR)),
            f("tag", Ref("NoteTag")),
            f("scope", Ref("NoteScope")),
            f("body", STR),
            f(
                "offsetMs",
                nullable(INT),
                doc="`at` minus the session's `clockStartedAt` "
                "(`DATA.md#the-session-clock`) — the T+ the log shows. Derived "
                "on every read, never stored. Null when `at` falls outside the "
                "session's running window, e.g. a note written the next morning.",
            ),
            f(
                "carryForward",
                BOOL,
                doc="Flagged for the next session: surfaces in Step 1 and on the "
                "running session until resolved.",
            ),
            f("resolvedAt", nullable(STR)),
            f(
                "resolvedInSessionId",
                nullable(STR),
                doc="The session a flag was resolved during. Null when it was "
                "resolved outside one, or that session has since been tidied away.",
            ),
        ),
        doc="One timestamped log entry (`DATA.md#the-session-log`). A deleted "
        "note is never sent.",
    ),
    Shape(
        "SessionLog",
        obj(
            f("sessionId", STR),
            f("operator", nullable(STR)),
            f("summary", nullable(STR)),
            f("updatedAt", nullable(STR)),
        ),
        doc="A session's free fields. Absent from `LogbookCohort.logs` for a "
        "session nobody has filled in.",
    ),
    Shape(
        "ValueChange",
        obj(f("from", ANY), f("to", ANY)),
    ),
    Shape(
        "ParamChange",
        obj(
            f("key", STR, doc="The parameter's `metadataKey`."),
            f("from", ANY, doc="Null when the previous run did not have the key."),
            f("to", ANY, doc="Null when this run does not have the key."),
        ),
    ),
    Shape(
        "RunChange",
        obj(
            f("runId", STR),
            f("sessionId", STR),
            f("animalId", STR),
            f(
                "box",
                nullable(INT),
                doc="Null for a recovered run: its file names only the OS port it "
                "used, and ports renumber, so the box is unknown rather than guessed.",
            ),
            f("task", STR, doc="This run's task name."),
            f(
                "recovered",
                BOOL,
                doc="Adopted from a file this database never recorded "
                "(`DATA.md#orphan-adoption`); compared from what the file records.",
            ),
            f("previousRunId", nullable(STR)),
            f("previousSessionId", nullable(STR)),
            f("first", BOOL, doc="The animal's first run on record; nothing to compare."),
            f(
                "taskChange",
                nullable(Ref("ValueChange")),
                doc="Task names, `from` → `to`. Equal names mean the same task "
                "with a revised definition (a different profile hash).",
            ),
            f(
                "boxChange",
                nullable(Ref("ValueChange")),
                doc="Only between two runs that both know their box.",
            ),
            f("params", ListOf(Ref("ParamChange"))),
            f(
                "paramsKnown",
                BOOL,
                doc="False when either run carries no parameters — a run from "
                "before they were recorded, or a recovered file too old to hold "
                "them, or one the analytics index has not read yet. Unknown, never "
                "reported as changed.",
            ),
            f(
                "falseStart",
                BOOL,
                doc="Set aside (`ANALYTICS.md#false-starts`): compared with nothing and "
                "never the previous run of the next one, which is compared with "
                "the run before this instead.",
            ),
            f(
                "falseStartSource",
                nullable(lit("automatic", "marked", "restored")),
                doc="As `RunSummary.falseStartSource`.",
            ),
        ),
        doc="What differs between a run and the same animal's previous run, "
        "recorded and recovered alike (`DATA.md#what-changed`).",
    ),
    Shape(
        "HealthEntry",
        obj(
            f("animalId", STR),
            f("date", STR, doc="The day weighed, `YYYY-MM-DD`: a session's `date`, not a moment."),
            f("weightG", FLOAT, doc="Body weight in grams."),
            f(
                "baseline",
                BOOL,
                doc="Marked as the animal's reference weight. A later weigh-in is "
                "read against the latest one marked at or before its day; with "
                "none marked there is no percentage, only the change since the "
                "weigh-in before.",
            ),
            f("recordedAt", STR, doc="When it was last written, UTC ISO."),
        ),
        doc="One animal's weigh-in on one day (`DATA.md#weigh-ins`). Keyed by "
        "animal and day, never by session: two sessions on one day share it.",
    ),
    Shape(
        "SiteSignal",
        obj(
            f("channel", STR, doc="RHX's native name, e.g. `A-016`."),
            f(
                "crossings",
                nullable(INT),
                doc="Threshold crossings counted live over `RunSignal.countedSeconds` "
                "(`RECORDING.md#active-site-yield`). Null when the run kept no live count.",
            ),
            f(
                "spikes",
                nullable(INT),
                doc="Spikes RHX saved for the site over `RunSignal.recordedSeconds`, "
                "artifacts included. Null when no waveforms were measured.",
            ),
            f(
                "artifacts",
                nullable(INT),
                doc="Of `spikes`, those set aside as artifacts: flagged by RHX, "
                "coincident across the animal's sites, or past the amplitude cap.",
            ),
            f(
                "noiseUv",
                nullable(FLOAT),
                doc="The site's noise, µV: a robust standard deviation of the "
                "samples each snapshot keeps before its spike.",
            ),
            f(
                "snrCounts",
                nullable(ListOf(INT)),
                doc="The site's spikes that are not artifacts, by amplitude over "
                "`noiseUv`: one count per bin of `RunSignal.snrEdges`, the last "
                "bin open-ended. A spike under the first edge is in none.",
            ),
        ),
        doc="One electrode site's signal over a recorded run "
        "(`RECORDING.md#unit-like-sites`). Raw measurements only: the webview judges.",
    ),
    Shape(
        "RunSignal",
        obj(
            f("runId", STR),
            f("sessionId", STR),
            f("animalId", STR),
            f("box", nullable(INT)),
            f("startedAt", nullable(STR)),
            f(
                "countedSeconds",
                nullable(FLOAT),
                doc="As `RunYield.countedSeconds`: the denominator of `crossings`. "
                "Null when the run kept no live count.",
            ),
            f("runSeconds", nullable(FLOAT), doc="As `RunYield.runSeconds`."),
            f("threshold", nullable(MapOf(ANY)), doc="As `RunYield.threshold`."),
            f(
                "recordedSeconds",
                nullable(FLOAT),
                doc="The span of the recording the waveforms were measured over, "
                "the denominator of `snrCounts`. Null when none were measured: "
                "the recording saved no snapshots, or too short a lead-in to "
                "measure noise from, or its after-stop pass has not run.",
            ),
            f(
                "snrEdges",
                ListOf(FLOAT),
                doc="The lower edges of `SiteSignal.snrCounts`' bins, in noise "
                "standard deviations, ascending.",
            ),
            f("sites", ListOf(Ref("SiteSignal")), doc="Every site the run recorded, in RHX's order."),
        ),
        doc="How much signal one recorded run's electrode sites carried, the "
        "basis of the Logbook's unit-like estimate (`RECORDING.md#unit-like-sites`).",
    ),
    Shape(
        "LogbookCohort",
        obj(
            f("cohortId", STR),
            f("logs", ListOf(Ref("SessionLog"))),
            f("notes", ListOf(Ref("SessionNote")), doc="Every live note, oldest first."),
            f("changes", ListOf(Ref("RunChange")), doc="One per run, recorded or recovered."),
            f(
                "health",
                ListOf(Ref("HealthEntry")),
                doc="Every weigh-in of the cohort's animals, former members "
                "included, oldest first.",
            ),
            f(
                "signals",
                ListOf(Ref("RunSignal")),
                doc="One per recorded run that kept a live count or had its "
                "waveforms measured, oldest first. Empty for a cohort never recorded.",
            ),
        ),
        doc="A cohort's whole session log, flat; the client groups it by "
        "`sessionId`. Sessions themselves come from `sessions.list`.",
    ),
    Shape(
        "LogbookUpdated",
        obj(
            f("cohortId", STR),
            f("sessionIds", ListOf(STR), doc="The sessions whose log changed."),
        ),
    ),
)

COMMANDS = (
    Command(
        "logbook.cohort",
        args=obj(f("cohortId", STR)),
        result=Ref("LogbookCohort"),
        doc="A cohort's notes, session fields and what-changed entries "
        "(`DATA.md#the-session-log`). **Database only**, like `sessions.list`. "
        "`COHORT_NOT_FOUND` for an unknown cohort.",
        section="Session log",
    ),
    Command(
        "logbook.addNote",
        args=obj(
            f("sessionId", STR),
            f("tag", Ref("NoteTag")),
            f("body", STR),
            f("scope", Ref("NoteScope"), optional=True, doc="Default: the whole session."),
            f("carryForward", BOOL, optional=True),
            f("at", STR, optional=True, doc="ISO with an offset. Default: now."),
        ),
        result=obj(f("note", Ref("SessionNote"))),
        doc="Add a note to a session, running or finished. `SESSION_INVALID` "
        "for an unknown session, a recovered-files session (no record to note "
        "against), an unknown tag, a blank body, or an animal outside the "
        "cohort. Broadcasts `logbook.updated`.",
    ),
    Command(
        "logbook.editNote",
        args=obj(
            f("noteId", STR),
            f("tag", Ref("NoteTag"), optional=True),
            f("body", STR, optional=True),
            f("scope", Ref("NoteScope"), optional=True),
            f("carryForward", BOOL, optional=True),
            f("at", STR, optional=True),
        ),
        result=obj(f("note", Ref("SessionNote"))),
        doc="Change any of a note's fields; an absent field is kept. Stamps "
        "`editedAt`. Same refusals as `logbook.addNote`, plus an unknown or "
        "deleted note. Broadcasts `logbook.updated`.",
    ),
    Command(
        "logbook.deleteNote",
        args=obj(f("noteId", STR)),
        result=obj(),
        doc="Hide a note. A soft delete: the row stays in the database with "
        "`deleted_at` set, and is never sent again. Broadcasts `logbook.updated`.",
    ),
    Command(
        "logbook.resolveFlag",
        args=obj(
            f("noteId", STR),
            f("resolved", BOOL, doc="False reopens a resolved flag."),
            f(
                "sessionId",
                nullable(STR),
                optional=True,
                doc="The session it was dealt with during; null or absent when "
                "outside one (Step 1, before the session exists).",
            ),
        ),
        result=obj(f("note", Ref("SessionNote"))),
        doc="Resolve or reopen a carry-forward flag. `SESSION_INVALID` for a "
        "note that is not flagged. Broadcasts `logbook.updated`.",
    ),
    Command(
        "logbook.setSessionLog",
        args=obj(
            f("sessionId", STR),
            f("operator", nullable(STR), optional=True),
            f("summary", nullable(STR), optional=True),
        ),
        result=obj(f("log", Ref("SessionLog"))),
        doc="Set a session's operator and/or summary; an absent field is kept, "
        "a blank one cleared. Broadcasts `logbook.updated`.",
    ),
    Command(
        "logbook.setHealth",
        args=obj(
            f("cohortId", STR),
            f("animalId", STR),
            f("date", STR, doc="`YYYY-MM-DD`."),
            f(
                "weightG",
                nullable(FLOAT),
                doc="Grams, 1 to 2000. Null removes the day's weigh-in, its "
                "baseline mark with it.",
            ),
            f("baseline", BOOL, optional=True, doc="Absent keeps the mark as it is; a new weigh-in starts unmarked."),
        ),
        result=obj(f("entry", nullable(Ref("HealthEntry")), doc="Null once removed.")),
        doc="Write, change or remove one animal's weigh-in for one day "
        "(`DATA.md#weigh-ins`). `SESSION_INVALID` for an animal that is neither "
        "in the cohort nor a former member of it, an unreadable date, or a "
        "weight out of range. Broadcasts `logbook.updated` naming the cohort's "
        "sessions of that day.",
    ),
    Command(
        "logbook.openFlags",
        args=obj(f("cohortId", STR)),
        result=obj(f("notes", ListOf(Ref("SessionNote")))),
        doc="A cohort's unresolved carry-forward notes, oldest first — what "
        "Step 1 and the running session show.",
    ),
)

EVENTS = (
    Event(
        "logbook.updated",
        Ref("LogbookUpdated"),
        doc="A session log changed: a note, session field or weigh-in was "
        "written, a run finalized (its what-changed entry appeared), a session "
        "ended (its clock closed), a recording's waveforms were measured, or a "
        "tidy moved notes between records. A pointer, not "
        "the data — the client refetches `logbook.cohort`. Not replayed on connect.",
    ),
)
