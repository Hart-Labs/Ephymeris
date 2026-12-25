"""Cohorts, animals and implants."""

Sex = Literal["M", "F", "unknown"]

class ImplantTarget:
    """A group of a device's channels at one place in the brain."""

    name: str
    """The lab's short name for the target, such as `OFC`; unique in the implant."""
    region: str
    """The brain region in words; may be empty."""
    hemisphere: Literal["left", "right", "midline"]
    """Which side of the brain it is in."""
    apMm: int | float
    """Anterior-posterior coordinate, mm."""
    mlMm: int | float
    """Medial-lateral coordinate, mm."""
    dvMm: int | float
    """Depth at surgery, mm. The depth on a later date adds every lowering by then."""
    channels: str
    """Its channels **on the device**, never RHX's native names: a range (`0-15`), a list (`0,2,4`) or both.
    No two targets of one implant may claim the same channel."""

class ImplantLowering:
    """One turn of an implant's drive."""

    date: str
    """The day the drive was turned, `YYYY-MM-DD`; never before the surgery."""
    mm: int | float
    """How far, mm: positive is deeper. One drive carries the whole electrode, so it moves every target."""

class Implant:
    """An animal's implant, entered once on the animal."""

    device: str
    """What was implanted, such as `custom 32-channel electrode`."""
    surgeryDate: str
    """The day it went in, `YYYY-MM-DD`."""
    probeMapPath: str | None
    """The device's probe-map file, when it has one; null for a device without one, such as the lab's custom
    electrode."""
    targets: list[ImplantTarget]
    """At least one."""
    lowerings: list[ImplantLowering]
    """The drive's history, in date order."""

class Animal:
    id: str
    name: str
    boxNumber: int | None
    """The usual box, 1–6: what session set-up offers first for this animal, and nothing more. Animals may
    share one; the box a run used is `RunSummary.boxNumber`."""
    cage: int | None
    """Home-cage number — cagemates share one. A grouping label validated as ≥ 1 and nothing else; null means
    unassigned."""
    sex: Sex | None
    idNumber: str | None
    notes: str | None
    implant: NotRequired[Implant | None]
    """The animal's implant; null for none. When posting a roster, null removes it and leaving the key out
    keeps whatever is stored."""

class CohortAppearance:
    """How a cohort's world looks. **Null is the normal state**: an untouched cohort derives every field from
    a hash of its `id`, so it already has a stable, distinct planet and the column that stores this carries no
    data for it."""

    type: str
    """`rocky` | `gas` | `ice` | `ocean` | `lava`. Selects which surface the planet shader draws; unknown
    values fall back to `rocky` rather than rendering nothing."""
    hue: int | float
    """0–360. Rotates the palette, nothing else."""
    ring: bool
    seed: int | float
    """Shifts the noise field and only that — a re-roll changes the world's weather, never its type, hue or
    size."""

class Cohort:
    """The full record, fetched only when a cohort is opened."""

    id: str
    name: str
    dataFolder: str
    """Resolved once at creation and persisted verbatim; renaming the cohort never moves it."""
    animals: list[Animal]
    """The roster: active members only."""
    archivedAt: str | None
    createdAt: str
    updatedAt: str
    appearance: CohortAppearance | None
    """Null until the operator tunes it, and null is not a gap: the whole record is derived from `id` when
    absent."""
    formerAnimals: list[FormerAnimal]
    """Animals with history in this cohort that are no longer on its roster. Never posted back: a former
    member is restored by posting its id in `animals`."""

class FormerAnimal:
    """An animal with history in a cohort but no place on its roster."""

    id: str
    name: str | None
    """Null only for an id named by notes alone, with no file to read a name from."""
    source: Literal["removed", "files"]
    """`removed`: taken off the roster and kept. `files`: an id this cohort's history names with no row
    anywhere — a removal from before former members were kept — named from its files' stems at read time and
    never stored."""
    removedAt: str | None
    """Null for `files`: nothing recorded when."""
    runCount: int
    """Recorded plus adopted runs this cohort holds for it."""
    sex: Sex | None
    idNumber: str | None
    cage: int | None
    notes: str | None
    implant: NotRequired[Implant | None]
    """Its implant, kept while it is off the roster."""

class CohortSummary:
    """Enough for the cohort browser and the dashboard tile, no per-animal detail."""

    id: str
    name: str
    animalCount: int
    assignedBoxes: list[int]
    """Distinct box numbers this cohort's animals hold. Animal detail the summary carries so the browser can
    flag a cohort whose boxes no longer exist on this machine without fetching every cohort in full."""
    cageCount: int
    """Distinct home cages, and the second piece of animal detail the summary carries, on the same argument:
    the cohort browser draws one orbiting ship per cage, and deriving that from the roster would cost a full
    `cohorts.get` per planet on every route mount. A count, not the numbers — which animals share a cage is
    the editor's business."""
    archived: bool
    createdAt: str
    updatedAt: str
    appearance: CohortAppearance | None

class CohortPatch:
    name: NotRequired[str]
    animals: NotRequired[list[Animal]]
    """Replaced wholesale."""
    appearance: NotRequired[CohortAppearance | None]
    """Replaced wholesale. Explicit null resets the world to the one derived from the cohort's id."""

class AnimalMoveAnimal:
    animalId: str
    """Its id in the source cohort."""
    name: str
    status: Literal["active", "former", "files"]
    """On the source's roster, a former member, or an id known only from its files."""
    outcome: Literal["joins", "carried"]
    """`joins`: the destination already has an animal of this name, and its history becomes that animal's.
    `carried`: it arrives under its own id — on the roster if it was on one, else as a former member."""
    destinationAnimalId: str
    runs: int
    """Recorded plus recovered runs that move."""
    files: int

class AnimalMoveSession:
    sessionId: str
    """The source record."""
    label: str
    date: str
    kind: Literal["whole", "split"]
    """`whole`: only moved animals ran in it, so the record itself moves. `split`: animals that stay ran in it
    too, so the destination gets a record of its own."""
    joinsExisting: bool
    """The destination already has this prefix, number and date; the runs join that record."""
    notesMoved: int
    notesCopied: int
    """Notes about the whole session, or a shared box."""

class AnimalMoveFiles:
    count: int
    """Files that move."""
    bytes: int
    alreadyThere: int
    """An identical copy is already at the destination — moved on the other lab machine, or by an interrupted
    move."""
    missing: int
    """Runs whose file is in neither folder. Their records move all the same; nothing is lost that wasn't
    already."""

class AnimalMoveRefusal:
    code: str
    message: str
    """Says what to do about it."""

class AnimalMovePlan:
    """What moving animals between cohorts does, or did."""

    sourceCohortId: str
    destinationCohortId: str
    applied: bool
    """False for a preview; true once the move is made."""
    animals: list[AnimalMoveAnimal]
    sessions: list[AnimalMoveSession]
    recoveredSessions: int
    """Sessions known only from files whose runs move; they need no record, so they are only counted."""
    files: AnimalMoveFiles
    refused: list[AnimalMoveRefusal]
    """Why it can't be done. Empty means an apply would go ahead."""

class CohortsUpdatedData:
    cohorts: list[CohortSummary]

# All cohort state lives in the sidecar's SQLite database. Every mutating command below broadcasts
# `cohorts.updated`.

@command("cohorts.list")
def _() -> {"cohorts": list[CohortSummary]}:
    """Every cohort, archived included; the client filters."""

@command("cohorts.get")
def _(id: str) -> {"cohort": Cohort}:
    """One cohort's full record, roster included — fetched when a cohort is opened, since `CohortSummary`
    carries no per-animal detail. `COHORT_NOT_FOUND` for an unknown id."""

@command("cohorts.create")
def _(
    name: str,
    # An explicit folder wins. Omitted, it is derived from the configured `dataDirectory` and the name,
    # suffixed until unused.
    dataFolder: NotRequired[str],
    # The roster to create the cohort with, so the editor's Create is one call rather than a create plus a
    # patch that could fail on its own and leave a named, empty cohort. Validated before the data folder is
    # made — a rejected roster leaves nothing behind.
    animals: NotRequired[list[Animal]],
) -> {"cohort": Cohort}:
    """Create a cohort and its data folder. The record is written before the folder, so a duplicate name
    (`COHORT_NAME_TAKEN`) or an invalid roster (`COHORT_INVALID`) creates no directory; a folder that can't be
    made (`DATA_FOLDER_INVALID`) rolls the record back."""

@command("cohorts.update")
def _(id: str, patch: CohortPatch) -> {"cohort": Cohort}:
    """Patch name, roster or appearance. Renaming never moves the data folder; that is
    `cohorts.setDataFolder`."""

@command("cohorts.archive")
def _(id: str) -> {"cohort": Cohort}:
    """Soft delete: the record and its data folder stay intact, and an archived cohort no longer reserves its
    name."""

@command("cohorts.restore")
def _(id: str) -> {"cohort": Cohort}:
    """Un-archive. `COHORT_NAME_TAKEN` if an active cohort claimed the name while it was archived."""

@command("cohorts.delete")
def _(
    id: str,
    confirm: bool,  # Must be literally true, or `BAD_MESSAGE`.
) -> {"deleted": bool}:
    """Permanent delete of the bookkeeping only. `COHORT_NOT_ARCHIVED` unless archived first — the deliberate
    two-step guard. **Never touches the data folder on disk.**"""

@command("cohorts.setDataFolder")
def _(
    id: str,
    path: str,
    # Selects between two intents. True moves the cohort's data and refuses (`DATA_FOLDER_INVALID`) a
    # destination that isn't empty — merging two archives can silently collide filenames. False writes nothing
    # and re-points the cohort, so a full destination is expected: that is how a cohort attaches to an
    # existing archive.
    moveExisting: bool,
) -> {"cohort": Cohort}:
    """The explicit relocate, distinct from renaming. Moving the contents moves the records' stored paths with
    the files, journalled so a crash is finished or undone at the next start; refused (`RIG_IN_USE`) while a
    session is set up or running, and `ARCHIVE_BUSY` while another archive write runs. Broadcasts
    `cohorts.updated` and `session.lifecycle`, and `logbook.updated` for the cohort. Long-running; the client
    raises its reply timeout."""

@command("cohorts.moveAnimals")
def _(
    cohortId: str,  # The source cohort.
    # Roster animals, former members, or ids known only from files (`Cohort.formerAnimals`).
    animalIds: list[str],
    destinationCohortId: str,
    apply: NotRequired[bool],  # Default false: a preview that changes nothing.
) -> AnimalMovePlan:
    """Move animals, their files and their history to another cohort. The files move into the destination's
    data folder; run records, recovered runs and notes about the animals follow, and notes about a session
    both cohorts ran are copied. An apply re-plans rather than replaying the preview, and is crash-safe:
    interrupted, it is finished or undone at the next start. `ANIMAL_MOVE_REFUSED` (with the plan in `detail`)
    when the apply's plan has refusals, a session set up or running anywhere among them; `ARCHIVE_BUSY` while
    another archive write runs. Broadcasts `cohorts.updated`, `session.lifecycle` and `logbook.updated` after
    an apply. Long-running; the client raises its reply timeout."""

event("cohorts.updated", CohortsUpdatedData)
"""The full cohort list, pushed whenever it changes and replayed on connect — keeps every window in sync
without polling."""

error("COHORT_NOT_FOUND")
"""No cohort with that id."""

error("COHORT_NAME_TAKEN")
"""Name already used by an **active** cohort. Archived cohorts don't reserve names, so this can also reject a
`cohorts.restore`."""

error("COHORT_INVALID")
"""A cohort validation failure. `detail` carries per-field errors so the editor can show them inline."""

error("COHORT_NOT_ARCHIVED")
"""`cohorts.delete` on a cohort that wasn't archived first — the deliberate two-step guard."""

error("ANIMAL_MOVE_REFUSED")
"""`cohorts.moveAnimals` with `apply` whose fresh plan can't go ahead, or whose records changed while the
files were being copied. Nothing was moved. `detail` carries the `AnimalMovePlan` with its `refused`
reasons."""

error("DATA_FOLDER_INVALID")
"""A data folder couldn't be created, or a `cohorts.setDataFolder` destination isn't empty **while
`moveExisting` is true**. A non-empty destination with `moveExisting: false` is legal and expected."""
