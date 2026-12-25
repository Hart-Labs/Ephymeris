"""The session log."""

NoteTag = Literal["observation", "intervention", "hardware", "animal-health", "protocol-deviation"]
"""What kind of entry a note is. Closed so the log, its PDF and `notes.md` can group and colour by it."""

class NoteScope:
    """What a note is about. A session-wide note marks every animal's trial tape; an animal or box note marks
    only that run's."""

    kind: Literal["session", "animal", "box"]
    animalId: str | None
    """Set only for `kind: animal`."""
    box: int | None
    """Set only for `kind: box`; 1–6."""

class SessionNote:
    """One timestamped log entry. A deleted note is never sent."""

    id: str
    sessionId: str
    cohortId: str
    at: str
    """The moment the note is about, UTC ISO. Defaults to when it was written; editable afterwards."""
    createdAt: str
    editedAt: str | None
    tag: NoteTag
    scope: NoteScope
    body: str
    offsetMs: int | None
    """`at` minus the session's `clockStartedAt` — the T+ the log shows. Derived on every read, never stored.
    Null when `at` falls outside the session's running window, e.g. a note written the next morning."""
    carryForward: bool
    """Flagged for the next session: surfaces in Step 1 and on the running session until resolved."""
    resolvedAt: str | None
    resolvedInSessionId: str | None
    """The session a flag was resolved during. Null when it was resolved outside one, or that session has
    since been tidied away."""

class SessionLog:
    """A session's free fields. Absent from `LogbookCohort.logs` for a session nobody has filled in."""

    sessionId: str
    operator: str | None
    summary: str | None
    updatedAt: str | None

class ValueChange:
    from_: Any
    to: Any

class ParamChange:
    key: str
    """The parameter's `metadataKey`."""
    from_: Any
    """Null when the previous run did not have the key."""
    to: Any
    """Null when this run does not have the key."""

class RunChange:
    """What differs between a run and the same animal's previous run, recorded and recovered alike."""

    runId: str
    sessionId: str
    animalId: str
    box: int | None
    """Null for a recovered run: its file names only the OS port it used, and ports renumber, so the box is
    unknown rather than guessed."""
    task: str
    """This run's task name."""
    recovered: bool
    """Adopted from a file this database never recorded; compared from what the file records."""
    previousRunId: str | None
    previousSessionId: str | None
    first: bool
    """The animal's first run on record; nothing to compare."""
    taskChange: ValueChange | None
    """Task names, `from` → `to`. Equal names mean the same task with a revised definition (a different
    profile hash)."""
    boxChange: ValueChange | None
    """Only between two runs that both know their box."""
    params: list[ParamChange]
    paramsKnown: bool
    """False when either run carries no parameters — a run from before they were recorded, or a recovered file
    too old to hold them, or one the analytics index has not read yet. Unknown, never reported as changed."""
    falseStart: bool
    """Set aside: compared with nothing and never the previous run of the next one, which is compared with the
    run before this instead."""
    falseStartSource: Literal["automatic", "marked", "restored"] | None
    """As `RunSummary.falseStartSource`."""

class HealthEntry:
    """One animal's weigh-in on one day. Keyed by animal and day, never by session: two sessions on one day
    share it."""

    animalId: str
    date: str
    """The day weighed, `YYYY-MM-DD`: a session's `date`, not a moment."""
    weightG: float
    """Body weight in grams."""
    baseline: bool
    """Marked as the animal's reference weight. A later weigh-in is read against the latest one marked at or
    before its day; with none marked there is no percentage, only the change since the weigh-in before."""
    recordedAt: str
    """When it was last written, UTC ISO."""

class SiteSignal:
    """One electrode site's signal over a recorded run. Raw measurements only: the webview judges."""

    channel: str
    """RHX's native name, e.g. `A-016`."""
    crossings: int | None
    """Threshold crossings counted live over `RunSignal.countedSeconds`. Null when the run kept no live
    count."""
    spikes: int | None
    """Spikes RHX saved for the site over `RunSignal.recordedSeconds`, artifacts included. Null when no
    waveforms were measured."""
    artifacts: int | None
    """Of `spikes`, those set aside as artifacts: flagged by RHX, coincident across the animal's sites, or
    past the amplitude cap."""
    noiseUv: float | None
    """The site's noise, µV: a robust standard deviation of the samples each snapshot keeps before its
    spike."""
    snrCounts: list[int] | None
    """The site's spikes that are not artifacts, by amplitude over `noiseUv`: one count per bin of
    `RunSignal.snrEdges`, the last bin open-ended. A spike under the first edge is in none."""

class RunSignal:
    """How much signal one recorded run's electrode sites carried, the basis of the Logbook's unit-like
    estimate."""

    runId: str
    sessionId: str
    animalId: str
    box: int | None
    startedAt: str | None
    countedSeconds: float | None
    """As `RunYield.countedSeconds`: the denominator of `crossings`. Null when the run kept no live count."""
    runSeconds: float | None
    """As `RunYield.runSeconds`."""
    threshold: dict[str, Any] | None
    """As `RunYield.threshold`."""
    recordedSeconds: float | None
    """The span of the recording the waveforms were measured over, the denominator of `snrCounts`. Null when
    none were measured: the recording saved no snapshots, or too short a lead-in to measure noise from, or its
    after-stop pass has not run."""
    snrEdges: list[float]
    """The lower edges of `SiteSignal.snrCounts`' bins, in noise standard deviations, ascending."""
    sites: list[SiteSignal]
    """Every site the run recorded, in RHX's order."""

class LogbookCohort:
    """A cohort's whole session log, flat; the client groups it by `sessionId`. Sessions themselves come from
    `sessions.list`."""

    cohortId: str
    logs: list[SessionLog]
    notes: list[SessionNote]
    """Every live note, oldest first."""
    changes: list[RunChange]
    """One per run, recorded or recovered."""
    health: list[HealthEntry]
    """Every weigh-in of the cohort's animals, former members included, oldest first."""
    signals: list[RunSignal]
    """One per recorded run that kept a live count or had its waveforms measured, oldest first. Empty for a
    cohort never recorded."""

class LogbookUpdated:
    cohortId: str
    sessionIds: list[str]
    """The sessions whose log changed."""

@command("logbook.cohort")
def _(cohortId: str) -> LogbookCohort:
    """A cohort's notes, session fields and what-changed entries. **Database only**, like `sessions.list`.
    `COHORT_NOT_FOUND` for an unknown cohort."""

@command("logbook.addNote")
def _(
    sessionId: str,
    tag: NoteTag,
    body: str,
    scope: NotRequired[NoteScope],  # Default: the whole session.
    carryForward: NotRequired[bool],
    at: NotRequired[str],  # ISO with an offset. Default: now.
) -> {"note": SessionNote}:
    """Add a note to a session, running or finished. `SESSION_INVALID` for an unknown session, a
    recovered-files session (no record to note against), an unknown tag, a blank body, or an animal outside
    the cohort. Broadcasts `logbook.updated`."""

@command("logbook.editNote")
def _(
    noteId: str,
    tag: NotRequired[NoteTag],
    body: NotRequired[str],
    scope: NotRequired[NoteScope],
    carryForward: NotRequired[bool],
    at: NotRequired[str],
) -> {"note": SessionNote}:
    """Change any of a note's fields; an absent field is kept. Stamps `editedAt`. Same refusals as
    `logbook.addNote`, plus an unknown or deleted note. Broadcasts `logbook.updated`."""

@command("logbook.deleteNote")
def _(noteId: str) -> {}:
    """Hide a note. A soft delete: the row stays in the database with `deleted_at` set, and is never sent
    again. Broadcasts `logbook.updated`."""

@command("logbook.resolveFlag")
def _(
    noteId: str,
    resolved: bool,  # False reopens a resolved flag.
    # The session it was dealt with during; null or absent when outside one (Step 1, before the session
    # exists).
    sessionId: NotRequired[str | None],
) -> {"note": SessionNote}:
    """Resolve or reopen a carry-forward flag. `SESSION_INVALID` for a note that is not flagged. Broadcasts
    `logbook.updated`."""

@command("logbook.setSessionLog")
def _(sessionId: str, operator: NotRequired[str | None], summary: NotRequired[str | None]) -> {
    "log": SessionLog,
}:
    """Set a session's operator and/or summary; an absent field is kept, a blank one cleared. Broadcasts
    `logbook.updated`."""

@command("logbook.setHealth")
def _(
    cohortId: str,
    animalId: str,
    date: str,  # `YYYY-MM-DD`.
    weightG: float | None,  # Grams, 1 to 2000. Null removes the day's weigh-in, its baseline mark with it.
    baseline: NotRequired[bool],  # Absent keeps the mark as it is; a new weigh-in starts unmarked.
) -> {
    "entry": HealthEntry | None,  # Null once removed.
}:
    """Write, change or remove one animal's weigh-in for one day. `SESSION_INVALID` for an animal that is
    neither in the cohort nor a former member of it, an unreadable date, or a weight out of range. Broadcasts
    `logbook.updated` naming the cohort's sessions of that day."""

@command("logbook.openFlags")
def _(cohortId: str) -> {"notes": list[SessionNote]}:
    """A cohort's unresolved carry-forward notes, oldest first — what Step 1 and the running session show."""

event("logbook.updated", LogbookUpdated)
"""A session log changed: a note, session field or weigh-in was written, a run finalized (its what-changed
entry appeared), a session ended (its clock closed), a recording's waveforms were measured, or a tidy moved
notes between records. A pointer, not the data — the client refetches `logbook.cohort`. Not replayed on
connect."""
