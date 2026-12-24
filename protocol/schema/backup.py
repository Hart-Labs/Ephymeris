"""The backup mirror."""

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
    # Backup Directory mirroring (DATA.md#backup-mirroring)
    Shape(
        "BackupState",
        lit("disabled", "pending", "ok", "deferred", "failed"),
        doc='`pending` = directory set but no pass has completed yet, distinct '
        "from `ok` (a pass succeeded) and `failed` (the last pass didn't) — a "
        "freshly set, unreachable network path must not read as healthy "
        "before its first pass. `deferred` = no failure, but a database copy "
        "deferred behind an open write is still owed (`DATA.md#failures`).",
    ),
    Shape(
        "BackupStatus",
        obj(
            f("configured", BOOL),
            f("directory", nullable(STR)),
            f("state", Ref("BackupState")),
            f("pending", INT, doc="Finalized files queued for their one-shot copy."),
            f("tracking", INT, doc="Live .tsv files mirrored each pass."),
            f("mirroredFiles", INT, doc="Copies made this sidecar lifetime."),
            f("lastSuccessAt", nullable(STR)),
            f("lastError", nullable(STR)),
            f("syncing", BOOL, doc="A backup.syncNow walk is running."),
            f("intervalSeconds", FLOAT),
        ),
    ),
    Shape(
        "SyncResult",
        obj(
            f("copied", INT),
            f("skipped", INT, doc="Already current — not an error."),
            f("failed", INT),
            f(
                "deferred",
                INT,
                doc="Copies postponed rather than failed: the database copy "
                "behind an open write, which a later pass makes. Never counted "
                "in `failed` or listed in `errors`.",
            ),
            f("errors", ListOf(STR), doc="The first few failed copies; a deferral is not one."),
            f("directory", STR),
        ),
        doc="What `backup.syncNow` did.",
    ),
)

COMMANDS = (
    Command(
        "backup.syncNow",
        result=Ref("SyncResult"),
        doc="The explicit backfill (`DATA.md#backup-mirroring`): walks every "
        "cohort data folder, mirrors anything missing or stale, then backs up "
        "`ephymeris.db`. Mirroring itself takes no command — it runs off "
        "`backupDirectory` — and setting a directory deliberately does **not** "
        "backfill, since that could start an unannounced multi-gigabyte copy "
        "to a network share; this is the deliberate version, and the way to "
        "prove a target works. `BACKUP_UNAVAILABLE` with no directory set or "
        "a sync already running. Long-running; the client raises its reply "
        "timeout.",
        section="Backup",
    ),
)

EVENTS = (
    Event(
        "backup.status",
        Ref("BackupStatus"),
        doc="Backup mirroring's state (`DATA.md#backup-mirroring`): on connect, "
        "on a settings push that changes the directory, and when the state "
        "changes or something is actually copied — deliberately not every "
        "quiet tick. An ordinary mirroring failure surfaces only here, as "
        "`state: \"failed\"`; there is no command to attribute it to.",
    ),
)

ERRORS = (
    ErrorCode(
        "BACKUP_UNAVAILABLE",
        "`backup.syncNow` with no `backupDirectory` set, or with a sync "
        "already running. An ordinary mirroring failure is never a command "
        "error; it appears on `backup.status`.",
    ),
)
