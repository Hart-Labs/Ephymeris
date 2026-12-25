"""Scores, trial tables, and archive upkeep."""

class SessionListItem:
    """One session, from sessions.list or inside a summary."""

    id: str
    cohortId: str
    prefixName: str
    sessionNumber: str
    date: str
    startedAt: str
    endedAt: str | None
    clockStartedAt: str
    """When the session actually began running: the first round's start, or `startedAt` before any round ran.
    `startedAt` is when Step 1 created the record. Elapsed time and note offsets count from this."""
    clockEndedAt: str | None
    """The last round's end once every round is closed, else `endedAt`; null while the session is open. For a
    session recovered from files, the latest run's start plus its stream's span, once the index has read the
    files — derived, so shown as `~`."""
    status: SessionStatus
    folderPath: str
    ordinal: int
    """1-based chronological position from (date, startedAt) — never from sessionNumber, which is free text
    and would sort "10" before "9"."""
    runCount: NotRequired[int]
    rounds: list[Round]
    """The rounds it ran, so Step 1 can offer to continue one of today's sessions with another
    (`sessions.resume`)."""

class DiskSession:
    """One session folder found on disk, identified by name alone (`sessions/paths.py`). What the archive can
    assert without opening a file: identity and date, never runs or animals."""

    cohortId: str
    cohortName: str
    prefixName: str
    sessionNumber: str
    date: str
    """ISO YYYY-MM-DD, parsed from the folder name — legacy spellings normalized."""
    folderPath: str
    recorded: bool
    """True when this machine's database knows the folder — a session row, or adopted runs from a rescan,
    which writes no session row on purpose. False only for a folder another Ephymeris machine wrote that no
    rescan here has adopted."""

class MetricSummary:
    """One metric's whole-session result."""

    id: str
    label: str
    pSession: float | None
    """Whole-session P(hit) — what every panel plots. `null` means no trials scored, which is a different
    claim from zero."""
    pWindow: float | None
    """Rolling P at the authored window, for continuity with Mission Control. Not interchangeable with
    pSession."""
    hits: int
    """Counted trials this metric scored a hit on. Present so two conditions can be POOLED exactly — sum hits,
    sum counted — rather than by averaging their proportions, which would weight a 20-trial condition like a
    200-trial one."""
    counted: int
    triggered: int
    excluded: int
    windowSize: int
    wilsonLow: float | None
    wilsonHigh: float | None
    lowConfidence: bool
    answerSide: AnswerSide | None
    """Which answer this condition rewards, read off its metric's `successCode`. Null whenever the profile
    cannot prove one — never guessed, and never taken from `alternateCode`, which on a no-go metric means 'any
    port will do'. This is what lets the strategy plane fold N conditions onto two axes without knowing
    anything about odors."""

class TrialOutcomes:
    """What actually happened per trial. Distinct from the declared metrics, which are reward-*unconditional*
    — they score a detected poke whether or not the fluid hold cleared."""

    trials: int
    """Every trial boundary seen — one per odor onset."""
    administered: int
    """Odor sampled to completion; the denominator for both accuracies. A trial the animal never engaged with
    is not evidence about discrimination."""
    rewarded: int
    """Fluid actually delivered."""
    holdFailed: int
    """Correct well reached, released before the hold cleared — the right choice, no drop earned."""
    wrongWell: int
    noResponse: int
    """Administered, but no well was ever answered."""
    aborted: int
    """Never administered — odor port left early, or never poked."""
    pRewarded: float | None
    """rewarded / administered. Conservative: a hold failure counts against it."""
    pSide: float | None
    """(rewarded + holdFailed) / administered — the correct side was chosen whether or not the hold earned the
    drop. Always ≥ pRewarded; the gap between them is the consummatory hold-failure rate."""
    rewardedLow: float | None
    rewardedHigh: float | None
    sideLow: float | None
    sideHigh: float | None
    unpaid: int
    """A right answer whose reward was drawn against. No run fills it yet: always 0."""
    withheld: int
    """A stream-grammar-2 run's no-go withhold, a hit; 0 on a grammar-1 run, which cannot tell it from no
    response."""
    falseAlarm: int
    """A stream-grammar-2 run's no-go false alarm, a miss; 0 on a grammar-1 run."""
    responded: int
    """Every answer, right or wrong: rewarded + holdFailed + unpaid + withheld + wrongWell + falseAlarm. No
    response and aborts are left out."""
    pResponse: float | None
    """Response accuracy, legacy P(hit)'s figure on both kinds of run: the right well first, hold or not, over
    `responded`. Null when nothing was answered."""
    responseLow: float | None
    responseHigh: float | None

class TrialEngagement:
    """How far each offered trial got before the animal dropped out. Delimited on the trial light, not on odor
    onset — the firmware only strobes odor-on after the animal has poked and held, so every other count in a
    run summary is silently conditioned on engagement and none of them can measure it. A ladder, not a
    partition: presented >= poked >= odorDelivered by construction."""

    presented: int
    """Every trial the box offered — one per trial light."""
    poked: int
    """Of those, the ones the animal poked the odor port on."""
    odorDelivered: int
    """Of those, the ones that reached odor delivery. Equals TrialOutcomes.trials on a well-formed stream —
    the same trials counted from the other end."""
    noPoke: int
    """presented - poked. The animal never engaged the odor port (LAZY_RAT), plus at most one window a stop or
    drop truncated."""
    pokeAborted: int
    """poked - odorDelivered. Engaged, then let go before the pre-odor hold cleared, so no odor was ever
    delivered. Distinct from TrialOutcomes.aborted, which received odor and left during sampling."""
    pEngaged: float | None
    """poked / presented."""
    pDelivered: float | None
    """odorDelivered / presented."""
    engagedLow: float | None
    engagedHigh: float | None

class ConditionOutcomes:
    """TrialOutcomes restricted to one declared condition, in authored liveMetrics order; the entries
    partition `RunSummary.outcomes` field for field. Answers 'how many trials of this kind were administered,
    and how many of those paid out'."""

    metricId: str
    label: str
    triggerCode: int | None
    """The code that opens this condition's trials — what splits the tally. Two metrics sharing one
    legitimately cover the same trials."""
    outcomes: TrialOutcomes
    answerSide: str | None
    """Always null: a condition's side is its metric's `answerSide`."""

RunStatus = Literal["ok", "no-metrics", "missing", "unreadable"]
"""Why a run has numbers or not."""

ProfileSource = Literal["snapshot", "sketch-current", "inferred", "unavailable"]
"""How much the decoding can be trusted. Four states — `sketch-current` means the profile may have changed
since the run; `inferred` means no profile resolved at all and the conditions were read out of the recorded
stream itself, sound because the strobe registry is append-only but blind to conditions the animal never
met."""

class RunSummary:
    runId: str
    sessionId: str
    animalId: str
    boxNumber: int | None
    """Null for an adopted orphan — a filename carries no box."""
    startedAt: str
    endedAt: str | None
    sketchPath: str
    sketchName: str
    """The program this run RECORDS having been run on — the `sketch` field of its own file, falling back to
    the last segment of `sketchPath`. Not the same question as `sketchPath`, which is where THIS machine found
    a `task.json` to decode with and is empty for a file copied from another rig. Empty only when the file
    named no sketch at all."""
    profileHash: str | None
    paramsHash: str | None
    """Hash of the task parameters this run used. Comparability is the PAIR with `profileHash` — that one
    covers the profile declaration, which is identical across every run of a sketch however it was tuned. Null
    when the run recorded no parameters."""
    profileSource: ProfileSource
    stale: bool
    """The file is gone but this is its last known-good summary."""
    falseStart: bool
    """Set aside as a false start: restarted and short, or ruled so by hand. Such a run arrives in
    `AnalyticsSummary.falseStarts`, never in `runs`."""
    falseStartSource: Literal["automatic", "marked", "restored"] | None
    """Why: `automatic` (the rule), `marked` (a person set it aside), `restored` (the rule would, a person
    said count it). Null for an ordinary run."""
    restartedBy: str | None
    """The next run of the same animal in the same session, if any."""
    status: RunStatus
    metrics: list[MetricSummary]
    overall: MetricSummary | None
    """Accuracy pooled across every metric — the only single number that can tell learning from a side
    bias."""
    outcomes: TrialOutcomes | None
    """Null when the profile declares no reward vocabulary — absent rather than zeroed, since 'this task has
    no notion of a reward delivery' is not 'this animal earned nothing'."""
    conditions: list[ConditionOutcomes]
    """Empty — not null — whenever `outcomes` is null: there is no separate claim to make about a task that
    can't express an outcome at all."""
    engagement: TrialEngagement | None
    """How many trials the box offered and how far each got — the layer above every other count here. Null
    when the profile declares no trial light, on the same rule as `outcomes`: a zeroed ladder would read as an
    animal that never engaged rather than as a task that can't say."""
    totalEvents: int
    durationMs: float | None
    stopReason: str | None
    clean: bool
    seed: int | None
    detail: str | None
    excludedByDefault: bool

class AnalyticsAnimal:
    id: str
    name: str
    boxNumber: int | None
    """The usual box, same field as Animal.boxNumber."""
    cage: int | None
    """Home-cage number, same field as Animal.cage."""
    former: bool
    """A former member, listed after the roster and only when it has runs in this summary. Its `boxNumber` is
    null."""

AnswerSide = Literal["left", "right", "withhold", "port"]
"""The kind of answer a condition rewards. `port` is a rig whose response ports carry no side in their strobe
names, so it keeps a slot number instead of being called left or right."""

class ProfileMetricInfo:
    id: str
    label: str
    windowSize: int
    answerSide: AnswerSide | None
    """See `MetricSummary.answerSide`. Carried on the group as well so a panel can work out its axes before
    opening a run."""

class ProfileGroup:
    """A comparability set: two runs share axes only if they share a hash."""

    hash: str
    taskName: str | None
    kind: str | None
    metrics: list[ProfileMetricInfo]
    runCount: int

class AnalyticsWarning:
    code: str
    runId: str
    message: str

class AnalyticsCounts:
    runs: int
    decoded: int
    noProfile: int
    missing: int
    unreadable: int
    falseStarts: int
    """Runs set aside; not included in the other counts."""

class AnalyticsSummary:
    """The whole cohort table in one call; selections filter it client-side."""

    cohortId: str
    dataFolder: str
    """The cohort's data folder, verbatim. The Observatory's open-folder button wants exactly this string, and
    the handler has the cohort in hand already — fetching the full cohort (roster and all) client-side for one
    path would be the wrong shape of call."""
    sessions: list[SessionListItem]
    animals: list[AnalyticsAnimal]
    runs: list[RunSummary]
    """Flat, not a matrix — two runs really can share one (animal, session). False starts excluded: every
    metric reads this list."""
    falseStarts: list[RunSummary]
    """Runs set aside as false starts. Listed where runs are listed, muted; counted nowhere."""
    profileGroups: list[ProfileGroup]
    counts: AnalyticsCounts
    warnings: list[AnalyticsWarning]
    minCountedTrials: int

class MetricSeries:
    id: str
    label: str
    values: list[float]
    n: list[int]
    """Sample size behind each point — the *window* length, capped at windowSize, not a cumulative count. What
    a confidence band must use."""
    windowSize: int

class StrategyPoint:
    """One sample of the within-session strategy walk."""

    trial: int
    """Counted trials resolved across *both* conditions at this sample — the only shared clock the two metrics
    have."""
    x: float
    """Rolling P pooled over every condition answered at one well. The axes are SIDES, not conditions."""
    y: float
    """The same for the conditions answered at the other well."""
    n: int
    """The smaller of the two rolling window lengths."""

class TrialRecord:
    """One classified trial — the same classification pass the outcome tallies come from, kept as a sequence
    instead of being summed away."""

    index: int
    """0-based position in the stream's trial order."""
    triggerCode: int
    """The condition code that opened this trial — one of `boundaries_for`'s union, so a
    `ConditionOutcomes.triggerCode` matches it directly."""
    outcome: Literal[
        "rewarded", "hold-failed", "wrong-well", "no-response", "aborted", "withheld", "false-alarm",
    ]
    """The last two only on a stream-grammar-2 run, whose no-go trials say which they were."""
    atMs: int | None
    """Trial open, in ms from the run's first recorded timestamp. Null when the file carries no usable
    clock."""
    latencyMs: int | None
    """Trial open → the code that settled the outcome. Null for no-response/aborted trials, which nothing
    settles."""

class InputCount:
    """Watched rises of one input channel during one phase of a trial."""

    phase: int
    channel: str
    count: int

class ConditionScore:
    """A legacy trial's verdict under one condition its onset opens."""

    condition: str
    """The legacy condition's id (its `liveMetrics` id)."""
    correct: bool | None
    """A hit, a miss, or null for excluded."""

class ReplayTrial:
    """One trial of a run, read off its strobes."""

    index: int
    """0-based, in the run's order."""
    atMs: int | None
    """The trial's start: ms from the run's earliest strobe. Null only on a file with no usable clock."""
    block: str | None
    """The block's id, when the table can say."""
    row: str | None
    """The row's id, when the table can say."""
    rowName: str | None
    level: float | None
    phaseEntries: list[int | None]
    """Always empty: no table names phases (`TrialTable.gaps`)."""
    response: str | None
    """The strobe that decided the trial's verdict."""
    responseEdge: Literal["rise", "fall"] | None
    responseMs: int | None
    latencyMs: int | None
    """Response ms minus `atMs`."""
    outcome: str | None
    """Its outcome class; null when it reached none, or when a legacy no-go trial's strobes cannot say
    (`TrialTable.gaps`)."""
    outcomeMs: int | None
    """When the outcome was settled."""
    correct: bool | None
    """Right, wrong, or null for a trial P(correct) excludes (no class, or an abort)."""
    rewarded: bool
    rewardLine: str | None
    """The reward strobe that paid."""
    rewardMs: int | None
    """How long the line was open."""
    correction: bool | None
    """A correction trial; null when the run cannot say."""
    inputCounts: list[InputCount]
    """Always empty: no table counts inputs (`TrialTable.gaps`)."""
    counterN: int | None
    """Always null: no task has a counter."""
    complete: bool
    """Always true."""
    presented: bool
    """The trial opens a presentation on the engagement ladder."""
    scores: list[ConditionScore]
    """The trial's verdict under every condition its onset opens."""

class TrialTable:
    """A run's trial table."""

    kind: Literal["legacy", "grammar2"]
    """Read by the legacy decoder, or off a stream-grammar-2 run's headers and outcome codes."""
    phases: list[str]
    """Always empty: no table names phases."""
    gaps: list[str]
    """The columns this table cannot fill, so empty means unknown rather than none: `phase-entries`,
    `input-counts`, `no-go-outcomes`, `outcomes`, `presentations`."""
    trials: list[ReplayTrial]

class RunSeries:
    runId: str
    mode: Literal["rolling", "cumulative"]
    metrics: list[MetricSeries]
    trail: list[StrategyPoint]
    """The joint walk through the strategy plane. Always rolling, whatever `mode` is — 'what strategy is
    running right now' is a rolling question. Empty when the profile's conditions can't be split into two
    opposing sides (`stream.strategy_axes`). Starts only once both windows hold enough counted trials, since a
    one-trial proportion pins the walk to a corner. Cannot be assembled client-side from `metrics`: those are
    indexed by each metric's own counted trials, which interleave."""
    trials: list[TrialRecord]
    """Every trial in stream order. Empty when the profile can't express outcomes, on the same rule as
    `RunSummary.outcomes`. Tallying this list reproduces the run's `TrialOutcomes` and, grouped by
    `triggerCode`, its `ConditionOutcomes` — pinned by test, so the tape and the tallies can never
    disagree."""
    trialTable: TrialTable | None
    """The run's trial table, computed on each request and never cached. Null for a run nothing decodes."""

class SeriesResult:
    series: list[RunSeries]
    warnings: list[AnalyticsWarning]

class RescanOrphan:
    path: str
    animalId: str | None
    """Matched by name against the roster, never guessed."""
    animalName: str | None
    """The animal name the *document* carries, reported as written even when it is what failed to match."""
    animalSource: Literal["document", "filename"] | None
    """Which recording of the animal `animalId` came from. `filename` means the document's `rat` field matched
    no animal and the file stem did — an exact match against the roster on a second recording of the same
    fact, never a guess. Null when the run is unattributed."""
    date: str | None
    status: str
    reason: str | None

class RescanPruned:
    """What the rescan removed because the disk no longer has it. Bookkeeping only — the rescan never deletes
    a file."""

    runs: int
    """Recorded `session_animal_runs` rows dropped."""
    sessions: int
    """Sessions dropped once nothing was left pointing at them — their folder is gone and no run of theirs
    survived."""
    adopted: int
    """`adopted_runs` rows dropped."""

class RescanLogs:
    """What a rescan took in from the session folders' log files. All zero for folders that have none."""

    files: int
    """Session folders that had a `log.json`."""
    unreadable: int
    """Of those, the ones that could not be read: damaged, or written by a newer build. Left exactly as they
    are."""
    sessions: int
    """Session records made, for sessions another machine ran and this database had no record of."""
    notes: int
    """Notes added, brought up to date or deleted."""
    logs: int
    """Sessions whose operator and summary were taken."""
    weighIns: int
    """Weigh-ins added or brought up to date."""
    unknownAnimals: list[str]
    """Animals a note or a weigh-in names that this cohort does not have. Their notes are kept, their
    weigh-ins are not."""

class RescanResult:
    scanned: int
    adopted: int
    """What this scan **decided** — not how many adopted rows the cohort has. A file already adopted from that
    same path and unchanged since is carried forward unread, so a rescan that changed nothing reports 0."""
    pruned: RescanPruned
    """Records reconciled away. Only ever counts paths that are **reachable and absent** — a path under an
    unreachable root is left alone, so an unplugged drive can't erase history."""
    rehomed: int
    """Records re-pointed, before the prune, from a folder this cohort was moved out of to the files now under
    its own — the repair for a relocate that once moved the files and left the records behind."""
    duplicates: int
    """Extra copies of an already-seen run, skipped. A hand-managed archive often keeps a consolidated copy
    beside the per-prefix originals; adopting both would double every animal."""
    orphans: list[RescanOrphan]
    logs: RescanLogs
    """What the session folders' log files brought in: sessions another machine ran, with their notes and
    weigh-ins."""
    cohortId: str
    dataFolder: str
    folderMissing: bool
    """The cohort's data folder isn't on disk — an unplugged drive or a re-lettered volume. Distinguishes
    'nothing there' from 'nowhere to look'."""

class AnalyticsProgress:
    cohortId: str
    phase: Literal["reading", "walking"]
    done: int
    total: int

class RecoveredTsv:
    """One orphaned write-ahead log the crash-recovery backfill processed."""

    tsvPath: str
    jsonPath: str | None
    """Null when recovery failed."""
    status: Literal["recovered", "failed"]
    nEvents: int
    """Recomputed from the lines actually parsed, never copied from a footer."""
    stopReason: str | None
    """The footer's recorded reason when the .tsv has one (a finalized run whose best-effort .json write
    failed); 'recovered after crash' for a footer-less log; 'recovered from a legacy log' for the
    pre-Ephymeris dialect, which never had a footer. Null on failure."""
    reason: str | None
    """Why recovery failed, when it did."""

class RecoverResult:
    scanned: int
    """Orphaned .tsv files found — write-ahead logs with no .json sibling."""
    recovered: int
    failed: int
    entries: list[RecoveredTsv]
    cohortId: str
    dataFolder: str
    folderMissing: bool
    """Same distinction as RescanResult's: 'nothing there' vs 'nowhere to look'."""

class RederivedRun:
    """One run Re-derive rewrote or could not."""

    jsonPath: str
    """The run's `.json`; its `.mat` is the sibling in the session's mat folder."""
    status: Literal["rewritten", "skipped", "failed"]
    """`rewritten`: its `.json` was rewritten with this build's table, or its `.mat` held another table and
    was written from the `.json`. `skipped`: nothing was written, because a newer build derived its table, or
    its `.mat` can be written by no build (an animal name outside the BMP). `failed`: something went wrong and
    nothing was written. A current run is counted, never listed."""
    reason: str | None
    """Why it was skipped or failed, when it was."""
    matError: str | None
    """Why its `.mat` could not be written, when it could not. Never holds the `.json` back; the next
    Re-derive finds the `.mat`'s table stale and writes it."""

class RederiveResult:
    """What `sessions.rederive` did to a cohort's runs."""

    scanned: int
    """Stream-grammar-2 runs found. Grammar-1 runs are never derived, so never counted."""
    rewritten: int
    """Runs whose `.json` and `.mat` were rewritten with this build's table."""
    current: int
    """Runs whose stored block already equals what this build derives: left untouched."""
    skipped: int
    """Runs left alone, each listed with why: a newer build derived their table (two lab machines on different
    builds can share one archive), or their `.mat` can be written by no build."""
    failed: int
    """Runs that could not be decoded or written; each is listed with why."""
    entries: list[RederivedRun]
    """The rewritten and failed runs."""
    cohortId: str
    """The cohort asked about."""
    dataFolder: str
    """The cohort's data folder, walked as `analytics.rescan` walks it."""
    folderMissing: bool
    """Same distinction as RescanResult's: 'nothing there' vs 'nowhere to look'."""

class TidySession:
    """One session record as the tidy preview names it."""

    sessionId: str
    label: str
    """`<prefix>_<number>`, as the folder names it."""
    date: str
    status: SessionStatus
    startedAt: str
    runCount: int
    """Recorded runs plus recovered files attributed to it. On an applied merge's `keep`, the merged day's
    total."""
    roundLabels: list[str | None]
    """One entry per round, in order: `Round.label`, null on every round recorded since groups were
    removed."""

class TidyMerge:
    keep: TidySession
    """The earliest record holding data — the day's session."""
    absorb: list[TidySession]
    """Folded into `keep`: runs re-parented, rows deleted."""

class TidyEmpty:
    session: TidySession
    removesFolder: bool
    """The folder exists and holds no file, so it is removed too. A folder with any file in it is never
    touched."""

class TidySkipped:
    session: TidySession
    reason: str

class TidyPlan:
    cohortId: str
    applied: bool
    """False for a preview; true once the changes are made."""
    merges: list[TidyMerge]
    empty: list[TidyEmpty]
    skipped: list[TidySkipped]
    """Records sharing a folder with the held session or a set-up started today — left whole, and said so."""

# A corrupt or missing file is DATA, NOT AN ERROR: it yields a run with a non-ok status plus a warning, and
# the command still succeeds. One unreadable `.json` must never blank a year of history.

@command("sessions.list")
def _(cohortId: str, includeAborted: NotRequired[bool]) -> {"sessions": list[SessionListItem]}:
    """A cohort's sessions in chronological order, including the payload-only sessions that adopted archive
    runs are grouped under. **Never touches the filesystem**, so selectors populate instantly while
    `analytics.summary` is still reading files."""

@command("analytics.summary")
def _(
    cohortId: str,
    sessionIds: NotRequired[list[str]],
    animalIds: NotRequired[list[str]],
    minCountedTrials: NotRequired[int],
) -> AnalyticsSummary:
    """The whole cohort table in **one** call: sessions, animals, run summaries, profile groups, counts and
    warnings. Every later session or animal selection filters it client-side rather than costing a round trip.
    A cold first index reads every historical run and publishes `analytics.progress`; long-running, so the
    client raises its reply timeout. A corrupt or missing file is a run with a non-ok `status` plus a warning,
    never a failed command. `COHORT_NOT_FOUND` for an unknown cohort."""

@command("analytics.setFalseStart")
def _(
    cohortId: str,
    runId: str,
    # True sets the run aside, false counts it whatever the rule says, null hands it back to the rule.
    falseStart: bool | None,
) -> {"runId": str}:
    """A person's ruling on one run, stored in `run_flags`. Broadcasts `logbook.updated` for the run's
    session, since what changed is recomputed around it; the client refetches `analytics.summary`.
    `BAD_MESSAGE` for a run the cohort does not hold."""

@command("analytics.series")
def _(
    # Non-empty. Plural so one session's animals are one call; more than `MAX_SERIES_RUNS`
    # (`analytics/service.py`) is `BAD_MESSAGE`.
    runIds: list[str],
    mode: NotRequired[Literal["rolling", "cumulative"]],  # Default `rolling`.
    metricIds: NotRequired[list[str]],
) -> SeriesResult:
    """Per-run learning-curve data, plus each run's strategy-plane `trail` and per-trial `trials` tape, which
    ride here because the file is already open and decoded. The x-axis is the counted-trial index and is
    implicit."""

@command("analytics.rescan")
def _(
    cohortId: str,
    # Defaults true. False makes the scan **read-only**: nothing is adopted and nothing is pruned, so a caller
    # can ask what the walk sees without changing the index.
    adoptOrphans: NotRequired[bool],
) -> RescanResult:
    """The explicit archive walk — expensive reconciliation is a deliberate user action, never a side effect
    of opening a view. Reconciles **both ways**: files no record points at are adopted, and records pointing
    at files the disk no longer has are pruned — after records an earlier relocate left at the old folder are
    re-pointed (`rehomed`). Then each session folder's `log.json` is read into the log (`logs`). Publishes
    `analytics.progress`. `ARCHIVE_BUSY` while another archive write runs; `RIG_IN_USE` while any box is
    running, since a run finishing during the walk would be found twice. Broadcasts `cohorts.updated`,
    `session.lifecycle` and `logbook.updated` when it adopted, pruned, re-pointed or read in anything.
    Long-running; the client raises its reply timeout."""

@command("analytics.recentSessions")
def _(
    limit: NotRequired[int],  # Default `DEFAULT_RECENT_LIMIT` (`analytics/service.py`).
) -> {"sessions": list[DiskSession]}:
    """The N most recent session folders across every active cohort's archive, by folder-name date.
    **Directory names only — no file is ever opened**, which keeps this cheap enough for the Dashboard where
    the rescan is not. Sees sessions another Ephymeris machine wrote into a shared archive, which
    `sessions.list` (this machine's database) cannot; `DiskSession.recorded` says which."""

@command("sessions.recover")
def _(cohortId: str) -> RecoverResult:
    """The crash-recovery backfill: rebuilds `.json`/`.mat` from orphaned write-ahead `.tsv` files, using the
    same traversal as `analytics.rescan` and the same explicit-action discipline. A `.tsv` with a footer keeps
    its recorded stop reason; a footer-less (crashed) one gets 'recovered after crash'; a pre-Ephymeris log,
    which never had a footer, gets 'recovered from a legacy log'. A `.json` that does not parse counts as
    missing. `RIG_IN_USE` while any box is running — a live run's `.tsv` has no `.json` yet and is not an
    orphan; `ARCHIVE_BUSY` while another archive write runs. Queues what it wrote for backup. Long-running;
    the client raises its reply timeout."""

@command("sessions.rederive")
def _(cohortId: str) -> RederiveResult:
    """Re-derive: decode every stream-grammar-2 run under the cohort's data folder and, where the derived
    trial table its `.json` carries differs from what this build derives (a `REPLAY_VERSION` change, a missing
    block, a hand edit), rewrite the `.json` and `.mat` with the new one. Every other key is written back as
    it was read; the `.tsv` is never opened. Grammar-1 runs are skipped. The app never reads the derived
    table, so no number in Analytics changes. `RIG_IN_USE` while any box is running; `ARCHIVE_BUSY` while
    another archive write runs. Queues what it wrote for backup. Long-running; the client raises its reply
    timeout."""

@command("sessions.tidy")
def _(
    cohortId: str,
    apply: NotRequired[bool],  # Default false: a preview that changes nothing.
) -> TidyPlan:
    """Merge session records that share prefix, number and date — one folder, split by a day that went wrong —
    into the earliest record holding data, and delete records with no run, recording or file behind them. An
    apply re-plans rather than replaying the preview. **Database only**, except the empty folder of a deleted
    record. Never touches the held session (or its folder-mates) nor a set-up from today; those are listed in
    `skipped`. Broadcasts `cohorts.updated`, `session.lifecycle` and `logbook.updated` after an apply.
    `ARCHIVE_BUSY` while another archive write runs."""

event("analytics.progress", AnalyticsProgress)
"""Progress of a long analytics read (`walking` during a rescan, `reading` while indexing runs), so a cold
index over a network-mounted archive reads as working rather than hung. Published on phase change and every
few files — never per file."""

error("ARCHIVE_BUSY")
"""A scan, tidy, recover, re-derive, data-folder move or move of animals already holds the archive
(`analytics.rescan`, `sessions.tidy`, `sessions.recover`, `sessions.rederive`, `cohorts.setDataFolder`,
`cohorts.moveAnimals`). Nothing was done; try again when it finishes."""
