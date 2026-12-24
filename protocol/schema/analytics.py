"""Scores, trial tables, and archive upkeep."""

from __future__ import annotations

from wire_dsl import (
    BOOL,
    Command,
    ErrorCode,
    Event,
    FLOAT,
    INT,
    ListOf,
    Ref,
    STR,
    Shape,
    f,
    lit,
    nullable,
    obj,
)

SHAPES = (
    # Analytics (DATA.md#analytics-views)
    Shape(
        "SessionListItem",
        obj(
            f("id", STR),
            f("cohortId", STR),
            f("prefixName", STR),
            f("sessionNumber", STR),
            f("date", STR),
            f("startedAt", STR),
            f("endedAt", nullable(STR)),
            f(
                "clockStartedAt",
                STR,
                doc="When the session actually began running: the first "
                "round's start, or `startedAt` before any round ran "
                "(`DATA.md#the-session-clock`). `startedAt` is when Step 1 "
                "created the record. Elapsed time and note offsets count from this.",
            ),
            f(
                "clockEndedAt",
                nullable(STR),
                doc="The last round's end once every round is closed, else "
                "`endedAt`; null while the session is open. For a session "
                "recovered from files, the latest run's start plus its stream's "
                "span, once the index has read the files "
                "(`DATA.md#the-session-clock`) — derived, so shown as `~`.",
            ),
            f("status", Ref("SessionStatus")),
            f("folderPath", STR),
            f(
                "ordinal",
                INT,
                doc="1-based chronological position from (date, startedAt) — never "
                'from sessionNumber, which is free text and would sort "10" before "9".',
            ),
            f("runCount", INT, optional=True),
            f(
                "rounds",
                ListOf(Ref("Round")),
                doc="The rounds it ran, so Step 1 can offer to continue one of "
                "today's sessions with another (`sessions.resume`).",
            ),
        ),
        doc="One session, from sessions.list or inside a summary.",
    ),
    Shape(
        "DiskSession",
        obj(
            f("cohortId", STR),
            f("cohortName", STR),
            f("prefixName", STR),
            f("sessionNumber", STR),
            f("date", STR, doc="ISO YYYY-MM-DD, parsed from the folder name — legacy spellings normalized."),
            f("folderPath", STR),
            f(
                "recorded",
                BOOL,
                doc="True when this machine's database knows the folder — a session row, or "
                "adopted runs from a rescan, which writes no session row on purpose "
                "(`DATA.md#reading-the-archive`). False only "
                "for a folder another Ephymeris machine wrote that no rescan here has adopted.",
            ),
        ),
        doc="One session folder found on disk, identified by name alone (`sessions/paths.py`). "
        "What the archive can assert without opening a file: identity and date, never runs or animals.",
    ),
    Shape(
        "MetricSummary",
        obj(
            f("id", STR),
            f("label", STR),
            f(
                "pSession",
                nullable(FLOAT),
                doc="Whole-session P(hit) — what every panel plots. `null` means "
                "no trials scored, which is a different claim from zero.",
            ),
            f(
                "pWindow",
                nullable(FLOAT),
                doc="Rolling P at the authored window, for continuity with Mission "
                "Control. Not interchangeable with pSession.",
            ),
            f(
                "hits",
                INT,
                doc="Counted trials this metric scored a hit on. Present so two "
                "conditions can be POOLED exactly — sum hits, sum counted — "
                "rather than by averaging their proportions, which would weight "
                "a 20-trial condition like a 200-trial one.",
            ),
            f("counted", INT),
            f("triggered", INT),
            f("excluded", INT),
            f("windowSize", INT),
            f("wilsonLow", nullable(FLOAT)),
            f("wilsonHigh", nullable(FLOAT)),
            f("lowConfidence", BOOL),
            f(
                "answerSide",
                nullable(Ref("AnswerSide")),
                doc="Which answer this condition rewards, read off its metric's "
                "`successCode` (`TASKS.md#derived-state-machine`). Null whenever the profile "
                "cannot prove one — never guessed, and never taken from "
                "`alternateCode`, which on a no-go metric means 'any port will "
                "do'. This is what lets the strategy plane fold N conditions "
                "onto two axes without knowing anything about odors.",
            ),
        ),
        doc="One metric's whole-session result (`ANALYTICS.md#how-a-strobe-stream-is-scored`).",
    ),
    Shape(
        "TrialOutcomes",
        obj(
            f("trials", INT, doc="Every trial boundary seen — one per odor onset."),
            f(
                "administered",
                INT,
                doc="Odor sampled to completion; the denominator for both "
                "accuracies. A trial the animal never engaged with is not "
                "evidence about discrimination.",
            ),
            f("rewarded", INT, doc="Fluid actually delivered."),
            f(
                "holdFailed",
                INT,
                doc="Correct well reached, released before the hold cleared — "
                "the right choice, no drop earned.",
            ),
            f("wrongWell", INT),
            f("noResponse", INT, doc="Administered, but no well was ever answered."),
            f("aborted", INT, doc="Never administered — odor port left early, or never poked."),
            f(
                "pRewarded",
                nullable(FLOAT),
                doc="rewarded / administered. Conservative: a hold failure counts against it.",
            ),
            f(
                "pSide",
                nullable(FLOAT),
                doc="(rewarded + holdFailed) / administered — the correct side was "
                "chosen whether or not the hold earned the drop. Always ≥ pRewarded; "
                "the gap between them is the consummatory hold-failure rate.",
            ),
            f("rewardedLow", nullable(FLOAT)),
            f("rewardedHigh", nullable(FLOAT)),
            f("sideLow", nullable(FLOAT)),
            f("sideHigh", nullable(FLOAT)),
            f("unpaid", INT, doc="A right answer whose reward was drawn against. No run fills it yet: always 0."),
            f("withheld", INT, doc="A stream-grammar-2 run's no-go withhold, a hit; 0 on a grammar-1 run, which "
              "cannot tell it from no response."),
            f("falseAlarm", INT, doc="A stream-grammar-2 run's no-go false alarm, a miss; 0 on a grammar-1 run."),
            f("responded", INT, doc="Every answer, right or wrong: rewarded + holdFailed + unpaid + withheld + "
              "wrongWell + falseAlarm. No response and aborts are left out."),
            f(
                "pResponse",
                nullable(FLOAT),
                doc="Response accuracy, legacy P(hit)'s figure on both kinds of run: the right well first, hold or "
                "not, over `responded` (`ANALYTICS.md#rewarded-and-response-accuracy`). Null when nothing was answered.",
            ),
            f("responseLow", nullable(FLOAT)),
            f("responseHigh", nullable(FLOAT)),
        ),
        doc="What actually happened per trial (`ANALYTICS.md#how-a-strobe-stream-is-scored`). Distinct "
        "from the declared metrics, which are reward-*unconditional* — they "
        "score a detected poke whether or not the fluid hold cleared.",
    ),
    Shape(
        "TrialEngagement",
        obj(
            f("presented", INT, doc="Every trial the box offered — one per trial light."),
            f("poked", INT, doc="Of those, the ones the animal poked the odor port on."),
            f(
                "odorDelivered",
                INT,
                doc="Of those, the ones that reached odor delivery. Equals "
                "TrialOutcomes.trials on a well-formed stream — the same trials "
                "counted from the other end.",
            ),
            f(
                "noPoke",
                INT,
                doc="presented - poked. The animal never engaged the odor port "
                "(LAZY_RAT), plus at most one window a stop or drop truncated.",
            ),
            f(
                "pokeAborted",
                INT,
                doc="poked - odorDelivered. Engaged, then let go before the "
                "pre-odor hold cleared, so no odor was ever delivered. Distinct "
                "from TrialOutcomes.aborted, which received odor and left during "
                "sampling.",
            ),
            f("pEngaged", nullable(FLOAT), doc="poked / presented."),
            f("pDelivered", nullable(FLOAT), doc="odorDelivered / presented."),
            f("engagedLow", nullable(FLOAT)),
            f("engagedHigh", nullable(FLOAT)),
        ),
        doc="How far each offered trial got before the animal dropped out "
        "(`ANALYTICS.md#how-a-strobe-stream-is-scored`). Delimited on the trial light, not on odor "
        "onset — the firmware only strobes odor-on after the animal has poked "
        "and held, so every other count in a run summary is silently "
        "conditioned on engagement and none of them can measure it. A ladder, "
        "not a partition: presented >= poked >= odorDelivered by construction.",
    ),
    Shape(
        "ConditionOutcomes",
        obj(
            f("metricId", STR),
            f("label", STR),
            f(
                "triggerCode",
                nullable(INT),
                doc="The code that opens this condition's trials — what splits "
                "the tally. Two metrics sharing one legitimately cover the "
                "same trials.",
            ),
            f("outcomes", Ref("TrialOutcomes")),
            f(
                "answerSide",
                nullable(STR),
                doc="Always null: a condition's side is its metric's `answerSide`.",
            ),
        ),
        doc="TrialOutcomes restricted to one declared condition "
        "(`ANALYTICS.md#how-a-strobe-stream-is-scored`), in authored liveMetrics order; the "
        "entries partition `RunSummary.outcomes` field for field. Answers 'how many trials of this "
        "kind were administered, and how many of those paid out'.",
    ),
    Shape(
        "RunStatus",
        lit("ok", "no-metrics", "missing", "unreadable"),
        doc="Why a run has numbers or not (`ANALYTICS.md#why-a-run-has-no-numbers`).",
    ),
    Shape(
        "ProfileSource",
        lit("snapshot", "sketch-current", "inferred", "unavailable"),
        doc="How much the decoding can be trusted (`DATA.md#reading-the-archive`). Four states — "
        "`sketch-current` means the profile may have changed since the run; "
        "`inferred` means no profile resolved at all and the conditions were "
        "read out of the recorded stream itself, sound because the strobe "
        "registry is append-only but blind to conditions the animal never met.",
    ),
    Shape(
        "RunSummary",
        obj(
            f("runId", STR),
            f("sessionId", STR),
            f("animalId", STR),
            f(
                "boxNumber",
                nullable(INT),
                doc="Null for an adopted orphan (`DATA.md#reading-the-archive`) — a "
                "filename carries no box.",
            ),
            f("startedAt", STR),
            f("endedAt", nullable(STR)),
            f("sketchPath", STR),
            f(
                "sketchName",
                STR,
                doc="The program this run RECORDS having been run on — the "
                "`sketch` field of its own file, falling back to the last "
                "segment of `sketchPath`. Not the same question as "
                "`sketchPath`, which is where THIS machine found a `task.json` "
                "to decode with and is empty for a file copied from another "
                "rig (`DATA.md#reading-the-archive`). Empty only when the file named no "
                "sketch at all.",
            ),
            f("profileHash", nullable(STR)),
            f(
                "paramsHash",
                nullable(STR),
                doc="Hash of the task parameters this run used "
                "(`TASKS.md#profile-and-params-hashes`). Comparability is the PAIR with `profileHash` — that one "
                "covers the profile declaration, which is identical across every "
                "run of a sketch however it was tuned. Null when the run "
                "recorded no parameters.",
            ),
            f("profileSource", Ref("ProfileSource")),
            f("stale", BOOL, doc="The file is gone but this is its last known-good summary."),
            f(
                "falseStart",
                BOOL,
                doc="Set aside as a false start (`ANALYTICS.md#false-starts`): restarted "
                "and short, or ruled so by hand. Such a run arrives in "
                "`AnalyticsSummary.falseStarts`, never in `runs`.",
            ),
            f(
                "falseStartSource",
                nullable(lit("automatic", "marked", "restored")),
                doc="Why: `automatic` (the rule), `marked` (a person set it aside), "
                "`restored` (the rule would, a person said count it). Null for an "
                "ordinary run.",
            ),
            f(
                "restartedBy",
                nullable(STR),
                doc="The next run of the same animal in the same session, if any.",
            ),
            f("status", Ref("RunStatus")),
            f("metrics", ListOf(Ref("MetricSummary"))),
            f(
                "overall",
                nullable(Ref("MetricSummary")),
                doc="Accuracy pooled across every metric — the only single number "
                "that can tell learning from a side bias (`ANALYTICS.md#how-a-strobe-stream-is-scored`).",
            ),
            f(
                "outcomes",
                nullable(Ref("TrialOutcomes")),
                doc="Null when the profile declares no reward vocabulary "
                "(`ANALYTICS.md#how-a-strobe-stream-is-scored`) — "
                "absent rather than zeroed, since 'this task has no notion of a "
                "reward delivery' is not 'this animal earned nothing'.",
            ),
            f(
                "conditions",
                ListOf(Ref("ConditionOutcomes")),
                doc="Empty — not null — whenever `outcomes` is null: there is no "
                "separate claim to make about a task that can't express an "
                "outcome at all.",
            ),
            f(
                "engagement",
                nullable(Ref("TrialEngagement")),
                doc="How many trials the box offered and how far each got "
                "(`ANALYTICS.md#how-a-strobe-stream-is-scored`) — the layer above every other count here. Null when "
                "the profile declares no trial light, on the same rule as "
                "`outcomes`: a zeroed ladder would read as an animal that never "
                "engaged rather than as a task that can't say.",
            ),
            f("totalEvents", INT),
            f("durationMs", nullable(FLOAT)),
            f("stopReason", nullable(STR)),
            f("clean", BOOL),
            f("seed", nullable(INT)),
            f("detail", nullable(STR)),
            f("excludedByDefault", BOOL),
        ),
    ),
    Shape(
        "AnalyticsAnimal",
        obj(
            f("id", STR),
            f("name", STR),
            f("boxNumber", nullable(INT), doc="The usual box, same field as Animal.boxNumber."),
            f("cage", nullable(INT), doc="Home-cage number, same field as Animal.cage."),
            f(
                "former",
                BOOL,
                doc="A former member (`DATA.md#former-members`), listed after "
                "the roster and only when it has runs in this summary. Its "
                "`boxNumber` is null.",
            ),
        ),
    ),
    Shape(
        "AnswerSide",
        lit("left", "right", "withhold", "port"),
        doc="The kind of answer a condition rewards. `port` is a rig whose "
        "response ports carry no side in their strobe names, so it keeps a slot "
        "number instead of being called left or right.",
    ),
    Shape(
        "ProfileMetricInfo",
        obj(
            f("id", STR),
            f("label", STR),
            f("windowSize", INT),
            f(
                "answerSide",
                nullable(Ref("AnswerSide")),
                doc="See `MetricSummary.answerSide`. Carried on the group as "
                "well so a panel can work out its axes before opening a run.",
            ),
        ),
    ),
    Shape(
        "ProfileGroup",
        obj(
            f("hash", STR),
            f("taskName", nullable(STR)),
            f("kind", nullable(STR)),
            f("metrics", ListOf(Ref("ProfileMetricInfo"))),
            f("runCount", INT),
        ),
        doc="A comparability set: two runs share axes only if they share a hash "
        "(`TASKS.md#profile-and-params-hashes`).",
    ),
    Shape("AnalyticsWarning", obj(f("code", STR), f("runId", STR), f("message", STR))),
    Shape(
        "AnalyticsCounts",
        obj(
            f("runs", INT),
            f("decoded", INT),
            f("noProfile", INT),
            f("missing", INT),
            f("unreadable", INT),
            f("falseStarts", INT, doc="Runs set aside; not included in the other counts."),
        ),
    ),
    Shape(
        "AnalyticsSummary",
        obj(
            f("cohortId", STR),
            f(
                "dataFolder",
                STR,
                doc="The cohort's data folder, verbatim. The Observatory's "
                "open-folder button wants exactly this string, and the handler "
                "has the cohort in hand already — fetching the full cohort "
                "(roster and all) client-side for one path would be the wrong "
                "shape of call.",
            ),
            f("sessions", ListOf(Ref("SessionListItem"))),
            f("animals", ListOf(Ref("AnalyticsAnimal"))),
            f(
                "runs",
                ListOf(Ref("RunSummary")),
                doc="Flat, not a matrix — two runs really can share one (animal, "
                "session). False starts excluded: every metric reads this list.",
            ),
            f(
                "falseStarts",
                ListOf(Ref("RunSummary")),
                doc="Runs set aside as false starts (`ANALYTICS.md#false-starts`). Listed "
                "where runs are listed, muted; counted nowhere.",
            ),
            f("profileGroups", ListOf(Ref("ProfileGroup"))),
            f("counts", Ref("AnalyticsCounts")),
            f("warnings", ListOf(Ref("AnalyticsWarning"))),
            f("minCountedTrials", INT),
        ),
        doc="The whole cohort table in one call; selections filter it client-side.",
    ),
    Shape(
        "MetricSeries",
        obj(
            f("id", STR),
            f("label", STR),
            f("values", ListOf(FLOAT)),
            f(
                "n",
                ListOf(INT),
                doc="Sample size behind each point — the *window* length, capped at "
                "windowSize, not a cumulative count. What a confidence band must use.",
            ),
            f("windowSize", INT),
        ),
    ),
    Shape(
        "StrategyPoint",
        obj(
            f(
                "trial",
                INT,
                doc="Counted trials resolved across *both* conditions at this "
                "sample — the only shared clock the two metrics have.",
            ),
            f(
                "x",
                FLOAT,
                doc="Rolling P pooled over every condition answered at one "
                "well. The axes are SIDES, not conditions.",
            ),
            f("y", FLOAT, doc="The same for the conditions answered at the other well."),
            f("n", INT, doc="The smaller of the two rolling window lengths."),
        ),
        doc="One sample of the within-session strategy walk (`DATA.md#analytics-views`).",
    ),
    Shape(
        "TrialRecord",
        obj(
            f("index", INT, doc="0-based position in the stream's trial order."),
            f(
                "triggerCode",
                INT,
                doc="The condition code that opened this trial — one of "
                "`boundaries_for`'s union, so a `ConditionOutcomes.triggerCode` "
                "matches it directly.",
            ),
            f(
                "outcome",
                lit("rewarded", "hold-failed", "wrong-well", "no-response", "aborted",
                    "withheld", "false-alarm"),
                doc="The last two only on a stream-grammar-2 run, whose no-go trials say "
                "which they were (`ANALYTICS.md#stream-grammar-2`).",
            ),
            f(
                "atMs",
                nullable(INT),
                doc="Trial open, in ms from the run's first recorded timestamp. "
                "Null when the file carries no usable clock.",
            ),
            f(
                "latencyMs",
                nullable(INT),
                doc="Trial open → the code that settled the outcome. Null for "
                "no-response/aborted trials, which nothing settles.",
            ),
        ),
        doc="One classified trial (`ANALYTICS.md#how-a-strobe-stream-is-scored`) — the same classification "
        "pass the outcome tallies come from, kept as a sequence instead of "
        "being summed away.",
    ),
    Shape(
        "InputCount",
        obj(f("phase", INT), f("channel", STR), f("count", INT)),
        doc="Watched rises of one input channel during one phase of a trial.",
    ),
    Shape(
        "ConditionScore",
        obj(
            f("condition", STR, doc="The legacy condition's id (its `liveMetrics` id)."),
            f("correct", nullable(BOOL), doc="A hit, a miss, or null for excluded."),
        ),
        doc="A legacy trial's verdict under one condition its onset opens.",
    ),
    Shape(
        "ReplayTrial",
        obj(
            f("index", INT, doc="0-based, in the run's order."),
            f(
                "atMs",
                nullable(INT),
                doc="The trial's start: ms from the run's earliest strobe. Null only on a file "
                "with no usable clock.",
            ),
            f("block", nullable(STR), doc="The block's id, when the table can say."),
            f("row", nullable(STR), doc="The row's id, when the table can say."),
            f("rowName", nullable(STR)),
            f("level", nullable(FLOAT)),
            f(
                "phaseEntries",
                ListOf(nullable(INT)),
                doc="Always empty: no table names phases (`TrialTable.gaps`).",
            ),
            f("response", nullable(STR), doc="The strobe that decided the trial's verdict."),
            f("responseEdge", nullable(lit("rise", "fall"))),
            f("responseMs", nullable(INT)),
            f("latencyMs", nullable(INT), doc="Response ms minus `atMs`."),
            f("outcome", nullable(STR), doc="Its outcome class; null when it reached none, or when "
              "a legacy no-go trial's strobes cannot say (`TrialTable.gaps`)."),
            f("outcomeMs", nullable(INT), doc="When the outcome was settled."),
            f("correct", nullable(BOOL), doc="Right, wrong, or null for a trial P(correct) "
              "excludes (no class, or an abort)."),
            f("rewarded", BOOL),
            f("rewardLine", nullable(STR), doc="The reward strobe that paid."),
            f("rewardMs", nullable(INT), doc="How long the line was open."),
            f("correction", nullable(BOOL), doc="A correction trial; null when the run cannot say."),
            f("inputCounts", ListOf(Ref("InputCount")), doc="Always empty: no table counts inputs "
              "(`TrialTable.gaps`)."),
            f("counterN", nullable(INT), doc="Always null: no task has a counter."),
            f("complete", BOOL, doc="Always true."),
            f("presented", BOOL, doc="The trial opens a presentation on the engagement ladder."),
            f("scores", ListOf(Ref("ConditionScore")), doc="The trial's verdict under every "
              "condition its onset opens."),
        ),
        doc="One trial of a run, read off its strobes (`ANALYTICS.md#the-trial-table`).",
    ),
    Shape(
        "TrialTable",
        obj(
            f("kind", lit("legacy", "grammar2"),
              doc="Read by the legacy decoder, or off a stream-grammar-2 run's "
              "headers and outcome codes (`ANALYTICS.md#stream-grammar-2`)."),
            f("phases", ListOf(STR), doc="Always empty: no table names phases."),
            f(
                "gaps",
                ListOf(STR),
                doc="The columns this table cannot fill, so empty means unknown rather than "
                "none: `phase-entries`, `input-counts`, `no-go-outcomes`, `outcomes`, "
                "`presentations` (`ANALYTICS.md#how-a-legacy-run-becomes-a-trial-table`).",
            ),
            f("trials", ListOf(Ref("ReplayTrial"))),
        ),
        doc="A run's trial table (`ANALYTICS.md#the-trial-table`).",
    ),
    Shape(
        "RunSeries",
        obj(
            f("runId", STR),
            f("mode", lit("rolling", "cumulative")),
            f("metrics", ListOf(Ref("MetricSeries"))),
            f(
                "trail",
                ListOf(Ref("StrategyPoint")),
                doc="The joint walk through the strategy plane. Always rolling, "
                "whatever `mode` is — 'what strategy is running right now' is a "
                "rolling question. Empty when the profile's conditions can't be "
                "split into two opposing sides (`stream.strategy_axes`). Starts "
                "only once both windows hold enough counted trials, since a "
                "one-trial proportion pins the walk to a corner. Cannot be "
                "assembled client-side from `metrics`: those are indexed by each "
                "metric's own counted trials, which interleave.",
            ),
            f(
                "trials",
                ListOf(Ref("TrialRecord")),
                doc="Every trial in stream order. Empty when the profile can't "
                "express outcomes, on the same rule as `RunSummary.outcomes`. "
                "Tallying this list reproduces the run's `TrialOutcomes` and, "
                "grouped by `triggerCode`, its `ConditionOutcomes` — pinned by "
                "test, so the tape and the tallies can never disagree.",
            ),
            f(
                "trialTable",
                nullable(Ref("TrialTable")),
                doc="The run's trial table, computed on each request and never cached "
                "(`DATA.md#caching`). Null for a run nothing decodes.",
            ),
        ),
    ),
    Shape(
        "SeriesResult",
        obj(f("series", ListOf(Ref("RunSeries"))), f("warnings", ListOf(Ref("AnalyticsWarning")))),
    ),
    Shape(
        "RescanOrphan",
        obj(
            f("path", STR),
            f(
                "animalId",
                nullable(STR),
                doc="Matched by name against the roster, never guessed "
                "(`DATA.md#reading-the-archive`).",
            ),
            f(
                "animalName",
                nullable(STR),
                doc="The animal name the *document* carries, reported as written "
                "even when it is what failed to match.",
            ),
            f(
                "animalSource",
                nullable(lit("document", "filename")),
                doc="Which recording of the animal `animalId` came from. "
                "`filename` means the document's `rat` field matched no animal "
                "and the file stem did — an exact match against the roster on a "
                "second recording of the same fact, never a guess. Null "
                "when the run is unattributed.",
            ),
            f("date", nullable(STR)),
            f("status", STR),
            f("reason", nullable(STR)),
        ),
    ),
    Shape(
        "RescanPruned",
        obj(
            f("runs", INT, doc="Recorded `session_animal_runs` rows dropped."),
            f(
                "sessions",
                INT,
                doc="Sessions dropped once nothing was left pointing at them — "
                "their folder is gone and no run of theirs survived.",
            ),
            f("adopted", INT, doc="`adopted_runs` rows dropped."),
        ),
        doc="What the rescan removed because the disk no longer has it "
        "(`DATA.md#reading-the-archive`). "
        "Bookkeeping only — the rescan never deletes a file.",
    ),
    Shape(
        "RescanLogs",
        obj(
            f("files", INT, doc="Session folders that had a `log.json`."),
            f(
                "unreadable",
                INT,
                doc="Of those, the ones that could not be read: damaged, or "
                "written by a newer build. Left exactly as they are.",
            ),
            f(
                "sessions",
                INT,
                doc="Session records made, for sessions another machine ran and "
                "this database had no record of.",
            ),
            f("notes", INT, doc="Notes added, brought up to date or deleted."),
            f("logs", INT, doc="Sessions whose operator and summary were taken."),
            f("weighIns", INT, doc="Weigh-ins added or brought up to date."),
            f(
                "unknownAnimals",
                ListOf(STR),
                doc="Animals a note or a weigh-in names that this cohort does not "
                "have. Their notes are kept, their weigh-ins are not.",
            ),
        ),
        doc="What a rescan took in from the session folders' log files "
        "(`DATA.md#the-log-file`). All zero for folders that have none.",
    ),
    Shape(
        "RescanResult",
        obj(
            f("scanned", INT),
            f(
                "adopted",
                INT,
                doc="What this scan **decided** — not how many adopted rows the "
                "cohort has. A file already adopted from that same path and "
                "unchanged since is carried forward unread, so a rescan that "
                "changed nothing reports 0.",
            ),
            f(
                "pruned",
                Ref("RescanPruned"),
                doc="Records reconciled away. Only ever counts paths that are "
                "**reachable and absent** — a path under an unreachable root is "
                "left alone, so an unplugged drive can't erase history.",
            ),
            f(
                "rehomed",
                INT,
                doc="Records re-pointed, before the prune, from a folder this "
                "cohort was moved out of to the files now under its own "
                "(`DATA.md#data-folder`) — the repair for a relocate that once "
                "moved the files and left the records behind.",
            ),
            f(
                "duplicates",
                INT,
                doc="Extra copies of an already-seen run, skipped. A hand-managed "
                "archive often keeps a consolidated copy beside the per-prefix "
                "originals; adopting both would double every animal.",
            ),
            f("orphans", ListOf(Ref("RescanOrphan"))),
            f(
                "logs",
                Ref("RescanLogs"),
                doc="What the session folders' log files brought in: sessions "
                "another machine ran, with their notes and weigh-ins.",
            ),
            f("cohortId", STR),
            f("dataFolder", STR),
            f(
                "folderMissing",
                BOOL,
                doc="The cohort's data folder isn't on disk — an unplugged drive "
                "or a re-lettered volume. Distinguishes 'nothing there' from "
                "'nowhere to look'.",
            ),
        ),
    ),
    Shape(
        "AnalyticsProgress",
        obj(f("cohortId", STR), f("phase", lit("reading", "walking")), f("done", INT), f("total", INT)),
    ),
    Shape(
        "RecoveredTsv",
        obj(
            f("tsvPath", STR),
            f("jsonPath", nullable(STR), doc="Null when recovery failed."),
            f("status", lit("recovered", "failed")),
            f("nEvents", INT, doc="Recomputed from the lines actually parsed, never copied from a footer."),
            f(
                "stopReason",
                nullable(STR),
                doc="The footer's recorded reason when the .tsv has one (a "
                "finalized run whose best-effort .json write failed); "
                "'recovered after crash' for a footer-less log; 'recovered from a "
                "legacy log' for the pre-Ephymeris dialect, which never had a "
                "footer. Null on failure.",
            ),
            f("reason", nullable(STR), doc="Why recovery failed, when it did."),
        ),
        doc="One orphaned write-ahead log the crash-recovery backfill processed.",
    ),
    Shape(
        "RecoverResult",
        obj(
            f("scanned", INT, doc="Orphaned .tsv files found — write-ahead logs with no .json sibling."),
            f("recovered", INT),
            f("failed", INT),
            f("entries", ListOf(Ref("RecoveredTsv"))),
            f("cohortId", STR),
            f("dataFolder", STR),
            f("folderMissing", BOOL, doc="Same distinction as RescanResult's: 'nothing there' vs 'nowhere to look'."),
        ),
    ),
    Shape(
        "RederivedRun",
        obj(
            f("jsonPath", STR, doc="The run's `.json`; its `.mat` is the sibling in the session's mat folder."),
            f(
                "status",
                lit("rewritten", "skipped", "failed"),
                doc="`rewritten`: its `.json` was rewritten with this build's table, or its `.mat` "
                "held another table and was written from the `.json`. `skipped`: nothing was "
                "written, because a newer build derived its table, or its `.mat` can be written by no build (an "
                "animal name outside the BMP). `failed`: something went wrong and nothing was "
                "written. A current run is counted, never listed.",
            ),
            f("reason", nullable(STR), doc="Why it was skipped or failed, when it was."),
            f(
                "matError",
                nullable(STR),
                doc="Why its `.mat` could not be written, when it could not. Never holds the "
                "`.json` back; the next Re-derive finds the `.mat`'s table stale and writes it.",
            ),
        ),
        doc="One run Re-derive rewrote or could not (`DATA.md#re-derive`).",
    ),
    Shape(
        "RederiveResult",
        obj(
            f(
                "scanned",
                INT,
                doc="Stream-grammar-2 runs found. Grammar-1 runs are never derived, so never counted.",
            ),
            f("rewritten", INT, doc="Runs whose `.json` and `.mat` were rewritten with this build's table."),
            f("current", INT, doc="Runs whose stored block already equals what this build derives: left untouched."),
            f(
                "skipped",
                INT,
                doc="Runs left alone, each listed with why: a newer build derived their table "
                "(two lab machines on different builds can share one archive), or their `.mat` "
                "can be written by no build.",
            ),
            f("failed", INT, doc="Runs that could not be decoded or written; each is listed with why."),
            f("entries", ListOf(Ref("RederivedRun")), doc="The rewritten and failed runs."),
            f("cohortId", STR, doc="The cohort asked about."),
            f("dataFolder", STR, doc="The cohort's data folder, walked as `analytics.rescan` walks it."),
            f("folderMissing", BOOL, doc="Same distinction as RescanResult's: 'nothing there' vs 'nowhere to look'."),
        ),
        doc="What `sessions.rederive` did to a cohort's runs (`DATA.md#re-derive`).",
    ),
    Shape(
        "TidySession",
        obj(
            f("sessionId", STR),
            f("label", STR, doc="`<prefix>_<number>`, as the folder names it."),
            f("date", STR),
            f("status", Ref("SessionStatus")),
            f("startedAt", STR),
            f(
                "runCount",
                INT,
                doc="Recorded runs plus recovered files attributed to it. On an "
                "applied merge's `keep`, the merged day's total.",
            ),
            f(
                "roundLabels",
                ListOf(nullable(STR)),
                doc="One entry per round, in order: `Round.label`, null on "
                "every round recorded since groups were removed.",
            ),
        ),
        doc="One session record as the tidy preview names it "
        "(`DATA.md#reading-the-archive`).",
    ),
    Shape(
        "TidyMerge",
        obj(
            f("keep", Ref("TidySession"), doc="The earliest record holding data — the day's session."),
            f("absorb", ListOf(Ref("TidySession")), doc="Folded into `keep`: runs re-parented, rows deleted."),
        ),
    ),
    Shape(
        "TidyEmpty",
        obj(
            f("session", Ref("TidySession")),
            f(
                "removesFolder",
                BOOL,
                doc="The folder exists and holds no file, so it is removed too. "
                "A folder with any file in it is never touched.",
            ),
        ),
    ),
    Shape(
        "TidySkipped",
        obj(f("session", Ref("TidySession")), f("reason", STR)),
    ),
    Shape(
        "TidyPlan",
        obj(
            f("cohortId", STR),
            f("applied", BOOL, doc="False for a preview; true once the changes are made."),
            f("merges", ListOf(Ref("TidyMerge"))),
            f("empty", ListOf(Ref("TidyEmpty"))),
            f(
                "skipped",
                ListOf(Ref("TidySkipped")),
                doc="Records sharing a folder with the held session or a set-up "
                "started today — left whole, and said so.",
            ),
        ),
    ),
)

COMMANDS = (
    #
    # A corrupt or missing file is DATA, NOT AN ERROR: it yields a run with a
    # non-ok status plus a warning, and the command still succeeds. One
    # unreadable `.json` must never blank a year of history.
    Command(
        "sessions.list",
        args=obj(f("cohortId", STR), f("includeAborted", BOOL, optional=True)),
        result=obj(f("sessions", ListOf(Ref("SessionListItem")))),
        doc="A cohort's sessions in chronological order, including the "
        "payload-only sessions that adopted archive runs are grouped under. "
        "**Never touches the filesystem**, so selectors populate instantly "
        "while `analytics.summary` is still reading files.",
        section="Analytics",
    ),
    Command(
        "analytics.summary",
        args=obj(
            f("cohortId", STR),
            f("sessionIds", ListOf(STR), optional=True),
            f("animalIds", ListOf(STR), optional=True),
            f("minCountedTrials", INT, optional=True),
        ),
        result=Ref("AnalyticsSummary"),
        doc="The whole cohort table in **one** call (`DATA.md#analytics-views`): "
        "sessions, animals, run summaries, profile groups, counts and "
        "warnings. Every later session or animal selection filters it "
        "client-side rather than costing a round trip. A cold first index "
        "reads every historical run and publishes `analytics.progress`; "
        "long-running, so the client raises its reply timeout. A corrupt or "
        "missing file is a run with a non-ok `status` plus a warning, never a "
        "failed command. `COHORT_NOT_FOUND` for an unknown cohort.",
    ),
    Command(
        "analytics.setFalseStart",
        args=obj(
            f("cohortId", STR),
            f("runId", STR),
            f(
                "falseStart",
                nullable(BOOL),
                doc="True sets the run aside, false counts it whatever the rule "
                "says, null hands it back to the rule.",
            ),
        ),
        result=obj(f("runId", STR)),
        doc="A person's ruling on one run (`ANALYTICS.md#false-starts`), stored in "
        "`run_flags`. Broadcasts `logbook.updated` for the run's session, since "
        "what changed is recomputed around it; the client refetches "
        "`analytics.summary`. `BAD_MESSAGE` for a run the cohort does not hold.",
    ),
    Command(
        "analytics.series",
        args=obj(
            f(
                "runIds",
                ListOf(STR),
                doc="Non-empty. Plural so one session's animals are one call; "
                "more than `MAX_SERIES_RUNS` (`analytics/service.py`) is "
                "`BAD_MESSAGE`.",
            ),
            f("mode", lit("rolling", "cumulative"), optional=True, doc="Default `rolling`."),
            f("metricIds", ListOf(STR), optional=True),
        ),
        result=Ref("SeriesResult"),
        doc="Per-run learning-curve data (`ANALYTICS.md#how-a-strobe-stream-is-scored`), plus each "
        "run's strategy-plane `trail` and per-trial `trials` tape, which ride "
        "here because the file is already open and decoded. The x-axis is "
        "the counted-trial index and is implicit.",
    ),
    Command(
        "analytics.rescan",
        args=obj(
            f(
                "cohortId",
                STR,
            ),
            f(
                "adoptOrphans",
                BOOL,
                optional=True,
                doc="Defaults true. False makes the scan **read-only**: nothing "
                "is adopted and nothing is pruned, so a caller can ask what the "
                "walk sees without changing the index.",
            ),
        ),
        result=Ref("RescanResult"),
        doc="The explicit archive walk (`DATA.md#reading-the-archive`) — "
        "expensive reconciliation is a deliberate user action, never a side "
        "effect of opening a view. Reconciles **both ways**: files no record "
        "points at are adopted, and records pointing at files the disk no "
        "longer has are pruned — after records an earlier relocate left at "
        "the old folder are re-pointed (`rehomed`). Then each session folder's "
        "`log.json` is read into the log (`logs`, `DATA.md#the-log-file`). Publishes "
        "`analytics.progress`. `ARCHIVE_BUSY` while another archive write "
        "runs; `RIG_IN_USE` while any box is running, since a run finishing "
        "during the walk would be found twice. Broadcasts `cohorts.updated`, "
        "`session.lifecycle` and `logbook.updated` when it adopted, pruned, "
        "re-pointed or read in anything. Long-running; the client raises its reply "
        "timeout.",
    ),
    Command(
        "analytics.recentSessions",
        args=obj(
            f(
                "limit",
                INT,
                optional=True,
                doc="Default `DEFAULT_RECENT_LIMIT` (`analytics/service.py`).",
            )
        ),
        result=obj(f("sessions", ListOf(Ref("DiskSession")))),
        doc="The N most recent session folders across every active cohort's "
        "archive, by folder-name date. **Directory names only — no file is "
        "ever opened**, which keeps this cheap enough for the Dashboard where "
        "the rescan is not. Sees sessions another Ephymeris machine wrote into "
        "a shared archive, which `sessions.list` (this machine's database) "
        "cannot; `DiskSession.recorded` says which.",
    ),
    Command(
        "sessions.recover",
        args=obj(f("cohortId", STR)),
        result=Ref("RecoverResult"),
        doc="The crash-recovery backfill (`DATA.md#crash-recovery`): rebuilds "
        "`.json`/`.mat` from orphaned write-ahead `.tsv` files, using the same "
        "traversal as `analytics.rescan` and the same explicit-action "
        "discipline. A `.tsv` with a footer keeps its recorded stop reason; a "
        "footer-less (crashed) one gets 'recovered after crash'; a "
        "pre-Ephymeris log, which never had a footer, gets 'recovered from a "
        "legacy log'. "
        "A `.json` that does not parse counts as missing. `RIG_IN_USE` while "
        "any box is running — a live run's `.tsv` has no `.json` yet and is "
        "not an orphan; `ARCHIVE_BUSY` while another archive write runs. "
        "Queues what it wrote for backup. Long-running; the client raises its "
        "reply timeout.",
    ),
    Command(
        "sessions.rederive",
        args=obj(f("cohortId", STR)),
        result=Ref("RederiveResult"),
        doc="Re-derive (`DATA.md#re-derive`): decode every stream-grammar-2 run under the "
        "cohort's data folder and, where the derived trial table its `.json` "
        "carries differs from what this build derives (a `REPLAY_VERSION` "
        "change, a missing block, a hand edit), rewrite the `.json` and `.mat` "
        "with the new one. Every other key is written back as it was read; "
        "the `.tsv` is never opened. Grammar-1 runs are skipped. The app never "
        "reads the derived table, so no number in Analytics changes. "
        "`RIG_IN_USE` while any box is running; `ARCHIVE_BUSY` while another "
        "archive write runs. Queues what it wrote for backup. Long-running; "
        "the client raises its reply timeout.",
    ),
    Command(
        "sessions.tidy",
        args=obj(
            f("cohortId", STR),
            f("apply", BOOL, optional=True, doc="Default false: a preview that changes nothing."),
        ),
        result=Ref("TidyPlan"),
        doc="Merge session records that share prefix, number and date — one "
        "folder, split by a day that went wrong — into the earliest record "
        "holding data, and delete records with no run, recording or file "
        "behind them (`DATA.md#reading-the-archive`). An apply re-plans rather "
        "than replaying the preview. **Database only**, except the empty "
        "folder of a deleted record. Never touches the held session (or its "
        "folder-mates) nor a set-up from today; those are listed in "
        "`skipped`. Broadcasts `cohorts.updated`, `session.lifecycle` and "
        "`logbook.updated` after an apply. `ARCHIVE_BUSY` while another "
        "archive write runs.",
    ),
)

EVENTS = (
    Event(
        "analytics.progress",
        Ref("AnalyticsProgress"),
        doc="Progress of a long analytics read (`walking` during a rescan, "
        "`reading` while indexing runs), so a cold index over a network-mounted "
        "archive reads as working rather than hung. Published on phase change "
        "and every few files — never per file.",
    ),
)

ERRORS = (
    ErrorCode(
        "ARCHIVE_BUSY",
        "A scan, tidy, recover, re-derive, data-folder move or move of animals "
        "already holds the archive (`analytics.rescan`, `sessions.tidy`, "
        "`sessions.recover`, `sessions.rederive`, `cohorts.setDataFolder`, "
        "`cohorts.moveAnimals`). "
        "Nothing was done; try again when it finishes.",
    ),
)
