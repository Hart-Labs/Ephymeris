"""Cohorts, animals and implants."""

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
    union,
)

NUMBER = union(INT, FLOAT)

_COHORT = obj(f("cohort", Ref("Cohort")))

SHAPES = (
    # Cohorts (DATA.md#cohorts-and-animals)
    Shape("Sex", lit("M", "F", "unknown")),
    Shape(
        "ImplantTarget",
        obj(
            f("name", STR, doc="The lab's short name for the target, such as `OFC`; unique in the implant."),
            f("region", STR, doc="The brain region in words; may be empty."),
            f("hemisphere", lit("left", "right", "midline"), doc="Which side of the brain it is in."),
            f("apMm", NUMBER, doc="Anterior-posterior coordinate, mm."),
            f("mlMm", NUMBER, doc="Medial-lateral coordinate, mm."),
            f(
                "dvMm",
                NUMBER,
                doc="Depth at surgery, mm. The depth on a later date adds every "
                "lowering by then (`DATA.md#implants`).",
            ),
            f(
                "channels",
                STR,
                doc="Its channels **on the device**, never RHX's native names: a "
                "range (`0-15`), a list (`0,2,4`) or both. No two targets of one "
                "implant may claim the same channel.",
            ),
        ),
        doc="A group of a device's channels at one place in the brain (`GLOSSARY.md#target`).",
    ),
    Shape(
        "ImplantLowering",
        obj(
            f("date", STR, doc="The day the drive was turned, `YYYY-MM-DD`; never before the surgery."),
            f(
                "mm",
                NUMBER,
                doc="How far, mm: positive is deeper. One drive carries the whole "
                "electrode, so it moves every target.",
            ),
        ),
        doc="One turn of an implant's drive (`DATA.md#implants`).",
    ),
    Shape(
        "Implant",
        obj(
            f("device", STR, doc="What was implanted, such as `custom 32-channel electrode`."),
            f("surgeryDate", STR, doc="The day it went in, `YYYY-MM-DD`."),
            f(
                "probeMapPath",
                nullable(STR),
                doc="The device's probe-map file, when it has one; null for a "
                "device without one, such as the lab's custom electrode.",
            ),
            f("targets", ListOf(Ref("ImplantTarget")), doc="At least one."),
            f("lowerings", ListOf(Ref("ImplantLowering")), doc="The drive's history, in date order."),
        ),
        doc="An animal's implant, entered once on the animal (`DATA.md#implants`).",
    ),
    Shape(
        "Animal",
        obj(
            f("id", STR),
            f("name", STR),
            f(
                "boxNumber",
                nullable(INT),
                doc="The usual box, 1–6: what session set-up offers first for "
                "this animal, and nothing more. Animals may share one; the box "
                "a run used is `RunSummary.boxNumber`.",
            ),
            f(
                "cage",
                nullable(INT),
                doc="Home-cage number — cagemates share one. A grouping label "
                "validated as ≥ 1 and nothing else; null means unassigned.",
            ),
            f("sex", nullable(Ref("Sex"))),
            f("idNumber", nullable(STR)),
            f("notes", nullable(STR)),
            f(
                "implant",
                nullable(Ref("Implant")),
                optional=True,
                doc="The animal's implant (`DATA.md#implants`); null for none. When "
                "posting a roster, null removes it and leaving the key out keeps "
                "whatever is stored.",
            ),
        ),
    ),
    Shape(
        "CohortAppearance",
        obj(
            f(
                "type",
                STR,
                doc="`rocky` | `gas` | `ice` | `ocean` | `lava`. Selects which "
                "surface the planet shader draws; unknown values fall back to "
                "`rocky` rather than rendering nothing.",
            ),
            f("hue", NUMBER, doc="0–360. Rotates the palette, nothing else."),
            f("ring", BOOL),
            f(
                "seed",
                NUMBER,
                doc="Shifts the noise field and only that — a re-roll changes "
                "the world's weather, never its type, hue or size.",
            ),
        ),
        doc="How a cohort's world looks (`ARCHITECTURE.md#frontend`). **Null is the normal "
        "state**: an untouched cohort derives every field from a hash of its "
        "`id`, so it already has a stable, distinct planet and the column that "
        "stores this carries no data for it.",
    ),
    Shape(
        "Cohort",
        obj(
            f("id", STR),
            f("name", STR),
            f(
                "dataFolder",
                STR,
                doc="Resolved once at creation and persisted verbatim; renaming the "
                "cohort never moves it (`DATA.md#cohorts-and-animals`).",
            ),
            f("animals", ListOf(Ref("Animal")), doc="The roster: active members only."),
            f("archivedAt", nullable(STR)),
            f("createdAt", STR),
            f("updatedAt", STR),
            f(
                "appearance",
                nullable(Ref("CohortAppearance")),
                doc="Null until the operator tunes it, and null is not a gap: "
                "the whole record is derived from `id` when absent.",
            ),
            f(
                "formerAnimals",
                ListOf(Ref("FormerAnimal")),
                doc="Animals with history in this cohort that are no longer on "
                "its roster (`DATA.md#former-members`). Never posted back: a "
                "former member is restored by posting its id in `animals`.",
            ),
        ),
        doc="The full record, fetched only when a cohort is opened.",
    ),
    Shape(
        "FormerAnimal",
        obj(
            f("id", STR),
            f(
                "name",
                nullable(STR),
                doc="Null only for an id named by notes alone, with no file to "
                "read a name from.",
            ),
            f(
                "source",
                lit("removed", "files"),
                doc="`removed`: taken off the roster and kept. `files`: an id "
                "this cohort's history names with no row anywhere — a removal "
                "from before former members were kept — named from its files' "
                "stems at read time and never stored.",
            ),
            f("removedAt", nullable(STR), doc="Null for `files`: nothing recorded when."),
            f("runCount", INT, doc="Recorded plus adopted runs this cohort holds for it."),
            f("sex", nullable(Ref("Sex"))),
            f("idNumber", nullable(STR)),
            f("cage", nullable(INT)),
            f("notes", nullable(STR)),
            f(
                "implant",
                nullable(Ref("Implant")),
                optional=True,
                doc="Its implant, kept while it is off the roster (`DATA.md#implants`).",
            ),
        ),
        doc="An animal with history in a cohort but no place on its roster "
        "(`DATA.md#former-members`).",
    ),
    Shape(
        "CohortSummary",
        obj(
            f("id", STR),
            f("name", STR),
            f("animalCount", INT),
            f(
                "assignedBoxes",
                ListOf(INT),
                doc="Distinct box numbers this cohort's animals hold. Animal "
                "detail the summary carries so the browser can flag a cohort "
                "whose boxes no longer exist on this machine without fetching "
                "every cohort in full.",
            ),
            f(
                "cageCount",
                INT,
                doc="Distinct home cages, and the second piece of animal detail "
                "the summary carries, on the same argument: the cohort browser "
                "draws one orbiting ship per cage, and deriving that from the "
                "roster would cost a full `cohorts.get` per planet on every "
                "route mount. A count, not the numbers — which animals share a "
                "cage is the editor's business.",
            ),
            f("archived", BOOL),
            f("createdAt", STR),
            f("updatedAt", STR),
            f("appearance", nullable(Ref("CohortAppearance"))),
        ),
        doc="Enough for the cohort browser and the dashboard tile, no "
        "per-animal detail.",
    ),
    Shape(
        "CohortPatch",
        obj(
            f("name", STR, optional=True),
            f("animals", ListOf(Ref("Animal")), optional=True, doc="Replaced wholesale."),
            f(
                "appearance",
                nullable(Ref("CohortAppearance")),
                optional=True,
                doc="Replaced wholesale. Explicit null resets the world to the "
                "one derived from the cohort's id.",
            ),
        ),
    ),
    Shape(
        "AnimalMoveAnimal",
        obj(
            f("animalId", STR, doc="Its id in the source cohort."),
            f("name", STR),
            f(
                "status",
                lit("active", "former", "files"),
                doc="On the source's roster, a former member, or an id known "
                "only from its files (`DATA.md#former-members`).",
            ),
            f(
                "outcome",
                lit("joins", "carried"),
                doc="`joins`: the destination already has an animal of this "
                "name, and its history becomes that animal's. `carried`: it "
                "arrives under its own id — on the roster if it was on one, "
                "else as a former member.",
            ),
            f("destinationAnimalId", STR),
            f("runs", INT, doc="Recorded plus recovered runs that move."),
            f("files", INT),
        ),
    ),
    Shape(
        "AnimalMoveSession",
        obj(
            f("sessionId", STR, doc="The source record."),
            f("label", STR),
            f("date", STR),
            f(
                "kind",
                lit("whole", "split"),
                doc="`whole`: only moved animals ran in it, so the record "
                "itself moves. `split`: animals that stay ran in it too, so "
                "the destination gets a record of its own.",
            ),
            f(
                "joinsExisting",
                BOOL,
                doc="The destination already has this prefix, number and date; "
                "the runs join that record.",
            ),
            f("notesMoved", INT),
            f("notesCopied", INT, doc="Notes about the whole session, or a shared box."),
        ),
    ),
    Shape(
        "AnimalMoveFiles",
        obj(
            f("count", INT, doc="Files that move."),
            f("bytes", INT),
            f(
                "alreadyThere",
                INT,
                doc="An identical copy is already at the destination — moved "
                "on the other lab machine, or by an interrupted move.",
            ),
            f(
                "missing",
                INT,
                doc="Runs whose file is in neither folder. Their records move all "
                "the same; nothing is lost that wasn't already.",
            ),
        ),
    ),
    Shape(
        "AnimalMoveRefusal",
        obj(
            f("code", STR),
            f("message", STR, doc="Says what to do about it."),
        ),
    ),
    Shape(
        "AnimalMovePlan",
        obj(
            f("sourceCohortId", STR),
            f("destinationCohortId", STR),
            f("applied", BOOL, doc="False for a preview; true once the move is made."),
            f("animals", ListOf(Ref("AnimalMoveAnimal"))),
            f("sessions", ListOf(Ref("AnimalMoveSession"))),
            f(
                "recoveredSessions",
                INT,
                doc="Sessions known only from files whose runs move; they need "
                "no record, so they are only counted.",
            ),
            f("files", Ref("AnimalMoveFiles")),
            f(
                "refused",
                ListOf(Ref("AnimalMoveRefusal")),
                doc="Why it can't be done. Empty means an apply would go ahead.",
            ),
        ),
        doc="What moving animals between cohorts does, or did "
        "(`DATA.md#moving-animals-between-cohorts`).",
    ),
    Shape("CohortsUpdatedData", obj(f("cohorts", ListOf(Ref("CohortSummary"))))),
)

COMMANDS = (
    #
    # All cohort state lives in the sidecar's SQLite database. Every mutating
    # command below broadcasts `cohorts.updated`.
    Command(
        "cohorts.list",
        result=obj(f("cohorts", ListOf(Ref("CohortSummary")))),
        doc="Every cohort, archived included; the client filters.",
        section="Cohorts",
    ),
    Command(
        "cohorts.get",
        args=obj(f("id", STR)),
        result=_COHORT,
        doc="One cohort's full record, roster included — fetched when a cohort "
        "is opened, since `CohortSummary` carries no per-animal detail. "
        "`COHORT_NOT_FOUND` for an unknown id.",
    ),
    Command(
        "cohorts.create",
        args=obj(
            f("name", STR),
            f(
                "dataFolder",
                STR,
                optional=True,
                doc="An explicit folder wins. Omitted, it is derived from the "
                "configured `dataDirectory` and the name, suffixed until unused "
                "(`DATA.md#cohorts-and-animals`).",
            ),
            f(
                "animals",
                ListOf(Ref("Animal")),
                optional=True,
                doc="The roster to create the cohort with, so the editor's "
                "Create is one call rather than a create plus a patch that "
                "could fail on its own and leave a named, empty cohort. Validated "
                "before the data folder is made — a rejected roster leaves "
                "nothing behind.",
            ),
        ),
        result=_COHORT,
        doc="Create a cohort and its data folder. The record is written before "
        "the folder, so a duplicate name (`COHORT_NAME_TAKEN`) or an invalid "
        "roster (`COHORT_INVALID`) creates no directory; a folder that can't "
        "be made (`DATA_FOLDER_INVALID`) rolls the record back.",
    ),
    Command(
        "cohorts.update",
        args=obj(f("id", STR), f("patch", Ref("CohortPatch"))),
        result=_COHORT,
        doc="Patch name, roster or appearance. Renaming never moves the data folder; that is "
        "`cohorts.setDataFolder`.",
    ),
    Command(
        "cohorts.archive",
        args=obj(f("id", STR)),
        result=_COHORT,
        doc="Soft delete: the record and its data folder stay intact, and an "
        "archived cohort no longer reserves its name.",
    ),
    Command(
        "cohorts.restore",
        args=obj(f("id", STR)),
        result=_COHORT,
        doc="Un-archive. `COHORT_NAME_TAKEN` if an active cohort claimed the "
        "name while it was archived.",
    ),
    Command(
        "cohorts.delete",
        args=obj(f("id", STR), f("confirm", BOOL, doc="Must be literally true, or `BAD_MESSAGE`.")),
        result=obj(f("deleted", BOOL)),
        doc="Permanent delete of the bookkeeping only. `COHORT_NOT_ARCHIVED` "
        "unless archived first — the deliberate two-step guard. **Never "
        "touches the data folder on disk.**",
    ),
    Command(
        "cohorts.setDataFolder",
        args=obj(
            f("id", STR),
            f("path", STR),
            f(
                "moveExisting",
                BOOL,
                doc="Selects between two intents. True moves the cohort's data "
                "and refuses (`DATA_FOLDER_INVALID`) a destination that isn't "
                "empty — merging two archives can silently collide filenames. "
                "False writes nothing and re-points the cohort, so a full "
                "destination is expected: that is how a cohort attaches to an "
                "existing archive.",
            ),
        ),
        result=_COHORT,
        doc="The explicit relocate, distinct from renaming "
        "(`DATA.md#data-folder`). Moving the contents moves the records' "
        "stored paths with the files, journalled so a crash is finished or "
        "undone at the next start; refused (`RIG_IN_USE`) while a "
        "session is set up or running, and `ARCHIVE_BUSY` while another "
        "archive write runs. Broadcasts `cohorts.updated` and "
        "`session.lifecycle`, and `logbook.updated` for the cohort. "
        "Long-running; the client raises its reply timeout.",
    ),
    Command(
        "cohorts.moveAnimals",
        args=obj(
            f("cohortId", STR, doc="The source cohort."),
            f(
                "animalIds",
                ListOf(STR),
                doc="Roster animals, former members, or ids known only from "
                "files (`Cohort.formerAnimals`).",
            ),
            f("destinationCohortId", STR),
            f("apply", BOOL, optional=True, doc="Default false: a preview that changes nothing."),
        ),
        result=Ref("AnimalMovePlan"),
        doc="Move animals, their files and their history to another cohort "
        "(`DATA.md#moving-animals-between-cohorts`). The files move into the "
        "destination's data folder; run records, recovered runs and notes "
        "about the animals follow, and notes about a session both cohorts ran "
        "are copied. An apply re-plans rather than replaying the preview, and "
        "is crash-safe: interrupted, it is finished or undone at the next "
        "start. `ANIMAL_MOVE_REFUSED` (with the plan in `detail`) when the "
        "apply's plan has refusals, a session set up or running anywhere "
        "among them; `ARCHIVE_BUSY` while another archive write runs. "
        "Broadcasts `cohorts.updated`, `session.lifecycle` and "
        "`logbook.updated` after an apply. "
        "Long-running; the client raises its reply timeout.",
    ),
)

EVENTS = (
    Event(
        "cohorts.updated",
        Ref("CohortsUpdatedData"),
        doc="The full cohort list, pushed whenever it changes and replayed on "
        "connect — keeps every window in sync without polling.",
    ),
)

ERRORS = (
    ErrorCode("COHORT_NOT_FOUND", "No cohort with that id."),
    ErrorCode(
        "COHORT_NAME_TAKEN",
        "Name already used by an **active** cohort. Archived cohorts don't "
        "reserve names, so this can also reject a `cohorts.restore`.",
    ),
    ErrorCode(
        "COHORT_INVALID",
        "A cohort validation failure (`DATA.md#cohorts-and-animals`). "
        "`detail` carries per-field errors so the editor can show them inline.",
    ),
    ErrorCode(
        "COHORT_NOT_ARCHIVED",
        "`cohorts.delete` on a cohort that wasn't archived first — the "
        "deliberate two-step guard.",
    ),
    ErrorCode(
        "ANIMAL_MOVE_REFUSED",
        "`cohorts.moveAnimals` with `apply` whose fresh plan can't go ahead, "
        "or whose records changed while the files were being copied. Nothing "
        "was moved. `detail` carries the `AnimalMovePlan` with its `refused` "
        "reasons.",
    ),
    ErrorCode(
        "DATA_FOLDER_INVALID",
        "A data folder couldn't be created, or a `cohorts.setDataFolder` "
        "destination isn't empty **while `moveExisting` is true**. A non-empty "
        "destination with `moveExisting: false` is legal and expected.",
    ),
)
