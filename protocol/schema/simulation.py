"""Simulating a task."""

class SimulatedAnimal:
    """The animal a simulation runs against. It senses only the light, the odor and water, and never a task
    parameter. A field left out takes a trained animal's value."""

    followsOdor: NotRequired[float]
    """How often it answers by the odor at the session's start, 0 to 1."""
    followsOdorEnd: NotRequired[float]
    """How often it answers by the odor once it has learned."""
    learningTrials: NotRequired[int]
    """Sampled trials over which it moves from `followsOdor` to `followsOdorEnd`; 0 is at `followsOdorEnd`
    from the first trial."""
    fallback: NotRequired[Literal["side", "winStay", "alternate", "repeat"]]
    """What it does when it is not answering by the odor: a side by `sideBias`, the last well if it paid and
    the other if not, the other well, or the same well."""
    sideBias: NotRequired[float]
    """-1 is always left, 1 always right."""
    initiates: NotRequired[float]
    """How often it pokes the odor port when the trial light comes on."""
    satiatesAfter: NotRequired[int]
    """Rewards after which it starts to stop initiating, reaching never at one and a half times this; 0 is
    never sated."""
    answers: NotRequired[float]
    """How often it goes to a well once it has sampled."""
    leavesEarly: NotRequired[float]
    """How often it pulls out of the odor port on impulse."""
    dropsHold: NotRequired[float]
    """How often it leaves a well before water could come."""
    holdMs: NotRequired[int]
    """About how long it can hold a poke."""
    reactionMs: NotRequired[int]
    """About how long it takes to act."""

class SimulationTelemetry:
    """The live metrics as a running box's `session.telemetry` would have carried them at one strobe of a
    simulated session."""

    strobe: int
    """The index in `strobes` of the strobe that moved the metrics."""
    metrics: list[TelemetryMetric]

class SimulationSummary:
    """A simulated session as the scorer summarises a run: `RunSummary`'s scored fields, without the ones that
    say which recorded run it is."""

    status: RunStatus
    metrics: list[MetricSummary]
    overall: MetricSummary | None
    outcomes: TrialOutcomes | None
    conditions: list[ConditionOutcomes]
    engagement: TrialEngagement | None
    totalEvents: int
    durationMs: float | None
    stopReason: str | None
    clean: bool
    seed: int | None
    detail: str | None
    excludedByDefault: bool

class SimulatedWater:
    rewards: int
    """Trials that were paid."""
    ms: int
    """How long the fluid lines were open in all."""

class TaskSimulation:
    """One simulated session."""

    seed: int
    """The trial seed the session ran on; it seeds the animal too."""
    limitMs: int
    endedBy: Literal["trials", "timeLimit", "cutOff"]
    """The trial cap, the `STOP` sent at the time limit, or a session that ran half an hour past its limit
    without reaching a trial boundary."""
    durationMs: int
    """The last strobe's timestamp."""
    animal: SimulatedAnimal
    """The animal as run, every field filled."""
    strobes: list[list[int]]
    """`[code, ms]` pairs, as the firmware printed them: this machine's codes, ms since `START_SESSION`."""
    telemetry: list[SimulationTelemetry]
    """One entry per strobe at which a live metric changed."""
    summary: SimulationSummary
    trialTable: TrialTable | None
    water: SimulatedWater

class StressSession:
    seed: int
    endedBy: Literal["trials", "timeLimit", "cutOff"]
    durationMs: int
    presented: int
    """Trials in the trial table, repeats included."""
    scored: int
    """Trials P(correct) counts."""
    correct: int
    rewards: int
    waterMs: int
    accuracy: float | None
    """The run's pooled P(correct); null with nothing counted."""

class StressAnimal:
    """One animal's sessions in a stress test, and their means."""

    label: str
    animal: SimulatedAnimal
    sessions: list[StressSession]
    meanAccuracy: float | None
    meanRewards: float | None
    meanWaterMs: float | None
    meanPresented: float | None
    meanDurationMs: float | None
    rewardsPerHour: float | None

class TaskStressTest:
    """Several animals over the same sessions of one task."""

    seeds: list[int]
    """The seeds every animal ran on, so two rows differ by the animal alone."""
    limitMs: int
    animals: list[StressAnimal]

@command("tasks.simulate")
def _(
    definition: Any,
    animal: SimulatedAnimal,
    seed: NotRequired[int],  # Omitted: a fresh seed, reported in the result.
    limitMs: NotRequired[int],  # The session time limit, 1 ms to 24 h. Default 60 min.
) -> TaskSimulation:
    """Run an unsaved definition's firmware on this computer against a simulated animal and score it as
    Analytics scores a run. The task runs at its own parameter values. Nothing is flashed, recorded or
    written. `SIMULATION_REFUSED` for a task with no presentable trial, an animal, seed or limit out of range,
    or while a box is running; `SIMULATOR_UNAVAILABLE` when this computer has no simulator."""

@command("tasks.stressTest")
def _(
    definition: Any,
    animals: list[{"label": str, "animal": SimulatedAnimal}],  # 1 to 12 animals.
    sessions: NotRequired[int],  # Sessions per animal, 1 to 50. Default 10.
    seed: NotRequired[int],  # The first session's seed; the rest follow from it. Omitted: a fresh one.
    limitMs: NotRequired[int],  # Each session's time limit. Default 60 min.
) -> TaskStressTest:
    """Simulate the task against several animals over the same seeds. Refused as `tasks.simulate` is."""

error("SIMULATION_REFUSED")
"""`tasks.simulate` or `tasks.stressTest` that cannot run as asked: a task with no presentable trial, an
animal, seed or limit out of range, parameters the firmware would not take, or a box running."""

error("SIMULATOR_UNAVAILABLE")
"""This computer has no task simulator: an install built without one, or a source checkout with no C++
compiler."""
