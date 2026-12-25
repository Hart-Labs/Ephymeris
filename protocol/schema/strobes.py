"""The strobe vocabulary."""

class StrobeCode:
    name: str
    code: int
    origin: str
    """History, not authority: `firmware` (numbered by the lab's recorded sessions before the app),
    `ephymeris` (declared by the app), `operator` (added on the Strobes page), `channel_set` (issued to a
    channel's edge by a wiring save)."""
    emittedOn: NotRequired[str]
    rationale: NotRequired[str]
    portSlot: NotRequired[int]
    """The response-port slot that reports with this code. Such a code can be neither retired nor removed."""

class RetiredStrobe:
    """A code a recorded session contains and nothing may emit any more. Reserved forever: reissuing one would
    merge two unrelated event types in any analysis spanning the change."""

    name: str
    code: int
    rationale: NotRequired[str]
    seenIn: NotRequired[str]
    retiredAt: NotRequired[str]
    """ISO-8601 UTC; absent on codes retired before the app recorded it."""

class StrobeVocabulary:
    """This machine's strobe vocabulary — the one source of every code. Codes are never renumbered or
    repurposed: recorded sessions carry them, and reissuing one silently merges two unrelated event types in
    any analysis spanning the change."""

    version: int
    codeMin: int
    codeMax: int
    r"""999 — a wire-format limit. The host parser is ^\d{1,3}\t\d+$."""
    reserved: list[list[int]]
    """Inclusive [lo, hi] pairs inside the bounds that are never issued."""
    freeRanges: list[list[int]]
    """Inclusive [lo, hi] pairs a new code may come from. Derived, never stored."""
    nextFree: int | None
    contentHash: str
    """Digest of names, codes and slots — what the generated headers are stamped with."""
    codes: list[StrobeCode]
    retired: list[RetiredStrobe]
    portSlots: dict[str, dict[str, str]]
    """Slot number → its six per-port code names."""
    editable: bool
    """False when this machine's document is unreadable: the app decodes with the shipped default and refuses
    every edit, since a code issued against the default could reissue one this machine added."""
    problem: str | None
    """Why `editable` is false."""

class StrobeFirmwareRef:
    path: str
    """Relative to the root it was found under."""
    kind: Literal["library", "sketch", "task"]
    """`library`: a shared library every sketch includes — retiring or removing the code would stop every
    sketch compiling, so both are refused."""

class StrobeArchiveCoverage:
    """What the archive scan could see. Only this machine: another rig's archive is never checked, and the UI
    says so."""

    files: int
    """Recorded files read (or answered from the scan cache)."""
    unreadable: int
    roots: list[str]
    """Every cohort data folder the scan was pointed at."""
    unreachableRoots: list[str]
    """Of those, the ones that could not be reached."""

class StrobeSessions:
    count: int
    """Recorded files containing the code."""
    sample: list[str]
    """Up to five of them."""
    scanned: StrobeArchiveCoverage

class StrobeUsage:
    """Everything a retire or remove is judged against, computed by the sidecar so the page never predicts a
    refusal."""

    name: str
    code: int
    status: Literal["live", "retired"]
    firmware: list[StrobeFirmwareRef]
    portSlot: int | None
    breaks: list[RigImpact]
    """Saved tasks that generate today and would not with the code retired or removed."""
    sessions: StrobeSessions | None
    """Null unless `scan` was asked for."""
    retireBlocker: str | None
    """Why `strobes.retire` would refuse outright; null when it would proceed (with `confirm` if `breaks` or
    `firmware` is non-empty)."""
    removeBlocker: str | None
    """Why `strobes.remove` would refuse outright. Always set when `sessions.count` > 0. Null with `sessions`
    null means not yet known — the scan decides."""

class StrobeImportPlan:
    """What importing another machine's vocabulary would do. A union, never a replacement; any conflict
    refuses the whole import."""

    adds: list[{"name": str, "code": int, "retired": bool}]
    retires: list[{"name": str, "code": int}]
    """Live here, retired there — retired here too."""
    conflicts: list[{"name": str, "code": int, "message": str}]
    onlyHere: list[str]
    """Codes this machine has and the file does not. Never removed by an import."""

class StrobeScanProgress:
    done: int
    total: int

# Every mutating command below refuses with `STROBE_SESSION_RUNNING` while a session is set up or a box is
# running, runs as a rig definition write, writes the machine's vocabulary document, regenerates every stored
# task profile and bundled sketch (their `TaskPins.h` carries the codes), and broadcasts `strobes.updated`
# with `sketches.updated` / `tasks.updated` from the rebuild. `STROBE_VOCABULARY_UNREADABLE` from any of them
# while the document is damaged.

@command("strobes.get")
def _() -> StrobeVocabulary:
    """This machine's vocabulary, for the Strobes page and the trial table's onset-code picker."""

@command("strobes.usage")
def _(
    name: str,
    # Also scan every recorded session this machine can reach. Long-running on a cold cache; publishes
    # `strobes.scanProgress`, and the client raises its reply timeout.
    scan: NotRequired[bool],
) -> StrobeUsage:
    """Where a live or retired code is used, and whether retiring or removing it would be refused. Writes
    nothing except the scan cache. `STROBE_INVALID` for a name the vocabulary does not hold."""

@command("strobes.add")
def _(
    name: str,  # Upper snake case, no `BF_` prefix; new across live AND retired.
    code: int,  # Must be free: in bounds, unreserved, neither live nor retired.
    rationale: str,  # What the code means. Required.
    emittedOn: NotRequired[str],
) -> StrobeVocabulary:
    """Issue a new live code. `STROBE_INVALID` when the name or number cannot be issued."""

@command("strobes.edit")
def _(name: str, rationale: str, emittedOn: NotRequired[str]) -> StrobeVocabulary:
    """Reword a live code's meaning. The name and number never change."""

@command("strobes.retire")
def _(
    name: str,
    # False ⇒ `STROBE_WOULD_BREAK_TASKS` if a saved task or a bundled sketch names the code. True ⇒ retire
    # anyway.
    confirm: bool,
) -> StrobeVocabulary:
    """Move a live code to `retired`: reserved forever, defined by no header. `STROBE_REQUIRED` for a
    port-slot code or one the shared firmware library names."""

@command("strobes.reinstate")
def _(name: str) -> StrobeVocabulary:
    """A retired code back to live under its own name, number and meaning."""

@command("strobes.remove")
def _(
    name: str,
    confirm: bool,  # As `strobes.retire`'s.
) -> StrobeVocabulary:
    """Delete a code, returning its number to the free pool. Scans every recorded session this machine can
    reach first (publishes `strobes.scanProgress`; long-running on a cold cache), and refuses with
    `STROBE_IN_RECORDED_SESSION` if any contains it — the bar is not 'unused', it is 'never recorded'.
    `STROBE_REQUIRED` as for `strobes.retire`."""

@command("strobes.export")
def _() -> {"document": Any, "filename": str}:
    """The vocabulary as it travels to another machine, without this machine's stamps."""

@command("strobes.import")
def _(
    document: Any,  # Another machine's exported vocabulary (v2 or v3).
    apply: bool,  # False ⇒ plan only, write nothing.
) -> {
    "plan": StrobeImportPlan,
    "vocabulary": StrobeVocabulary | None,  # Null unless applied.
}:
    """Merge another machine's codes into this one. `STROBE_INVALID` for a file that is not a vocabulary;
    `STROBE_IMPORT_CONFLICT` when applying a plan with conflicts (`detail.conflicts`)."""

event("strobes.updated", StrobeVocabulary)
"""Broadcast after every successful vocabulary edit. Clients drop any cached copy. Cached task profiles are
dropped on the `sketches.updated` that arrives with it, not on this."""

event("strobes.scanProgress", StrobeScanProgress)
"""Progress of an archive scan for `strobes.usage` or `strobes.remove`, every few dozen files."""

error("STROBE_INVALID")
"""A strobe edit the vocabulary cannot take: a malformed or duplicate name, a code that is not free, a blank
meaning, an unknown name, or an import file that is not a vocabulary."""

error("STROBE_REQUIRED")
"""Retiring or removing a code a response-port slot reports with, or one the shared firmware library names.
Never passable with `confirm`."""

error("STROBE_IN_RECORDED_SESSION")
"""`strobes.remove` on a code a recorded session contains. Never passable: retire it instead. `detail` carries
`count`, `sample` and `scanned`."""

error("STROBE_WOULD_BREAK_TASKS")
"""`strobes.retire` / `strobes.remove` without `confirm` on a code a saved task or bundled sketch names.
`detail.breaks` and `detail.firmware` list them."""

error("STROBE_IMPORT_CONFLICT")
"""`strobes.import` applied with a plan that has conflicts. Nothing was written; `detail.conflicts` lists
them."""

error("STROBE_VOCABULARY_UNREADABLE")
"""This machine's vocabulary document will not read. Every edit is refused until it is repaired: one issued
against the shipped default could reissue a code this machine added."""

error("STROBE_SESSION_RUNNING")
"""A vocabulary edit while a session is set up or a box is running. Every edit regenerates the sketches a box
was or will be flashed from."""
