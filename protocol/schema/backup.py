"""The backup mirror."""

BackupState = Literal["disabled", "pending", "ok", "deferred", "failed"]
"""`pending` = directory set but no pass has completed yet, distinct from `ok` (a pass succeeded) and `failed`
(the last pass didn't) — a freshly set, unreachable network path must not read as healthy before its first
pass. `deferred` = no failure, but a database copy deferred behind an open write is still owed."""

class BackupStatus:
    configured: bool
    directory: str | None
    state: BackupState
    pending: int
    """Finalized files queued for their one-shot copy."""
    tracking: int
    """Live .tsv files mirrored each pass."""
    mirroredFiles: int
    """Copies made this sidecar lifetime."""
    lastSuccessAt: str | None
    lastError: str | None
    syncing: bool
    """A backup.syncNow walk is running."""
    intervalSeconds: float

class SyncResult:
    """What `backup.syncNow` did."""

    copied: int
    skipped: int
    """Already current — not an error."""
    failed: int
    deferred: int
    """Copies postponed rather than failed: the database copy behind an open write, which a later pass makes.
    Never counted in `failed` or listed in `errors`."""
    errors: list[str]
    """The first few failed copies; a deferral is not one."""
    directory: str

@command("backup.syncNow")
def _() -> SyncResult:
    """The explicit backfill: walks every cohort data folder, mirrors anything missing or stale, then backs up
    `ephymeris.db`. Mirroring itself takes no command — it runs off `backupDirectory` — and setting a
    directory deliberately does **not** backfill, since that could start an unannounced multi-gigabyte copy to
    a network share; this is the deliberate version, and the way to prove a target works. `BACKUP_UNAVAILABLE`
    with no directory set or a sync already running. Long-running; the client raises its reply timeout."""

event("backup.status", BackupStatus)
"""Backup mirroring's state: on connect, on a settings push that changes the directory, and when the state
changes or something is actually copied — deliberately not every quiet tick. An ordinary mirroring failure
surfaces only here, as `state: "failed"`; there is no command to attribute it to."""

error("BACKUP_UNAVAILABLE")
"""`backup.syncNow` with no `backupDirectory` set, or with a sync already running. An ordinary mirroring
failure is never a command error; it appears on `backup.status`."""
