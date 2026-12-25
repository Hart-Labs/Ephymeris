"""The sketch library."""

LibraryState = Literal["ok", "empty", "damaged"]
"""The three bundled-sketch-library states. There is no `not_configured`: sketches ship with the app, so there
is nothing to configure and no first-run state to be in."""

class SketchLibraryStatus:
    """Every non-ok state means a broken or partial INSTALL rather than a wrong setting, which is why the
    messages point at reinstalling and not at a picker."""

    state: LibraryState
    path: str | None
    message: str | None
    """Populated when state != "ok"."""
    source: Literal["bundled", "override"]
    """`override` when $EPHYMERIS_SKETCH_LIBRARY points elsewhere — a developer facility, never reachable from
    the UI."""

class SketchEntry:
    category: str
    name: str
    path: str
    source: Literal["bundled", "rig"]
    """`rig` when the app generated the folder from one of this rig's saved task definitions, so it is rebuilt
    on every save and wiring change; `bundled` otherwise, including a bundled sketch rebuilt against this
    rig's wiring."""
    decodeOnly: bool
    """Kept so the runs it recorded still decode, but never offered at mapping or in Debug Mode, and refused
    with `SKETCH_DECODE_ONLY` if named. Its `task.json` says `decodeOnly`."""

class SkippedEntry:
    """Carried in full so a missing sketch is inspectable, not silent."""

    path: str
    reason: str

class SketchDiscovery:
    """The full result of a library scan: the bundled sketches plus this rig's saved task profiles."""

    library: SketchLibraryStatus
    sketches: list[SketchEntry]
    skipped: list[SkippedEntry]
    skippedCount: int
    """Drives the "Partial" note."""
    libraries: list[str]
    librariesPath: str | None

@command("sketches.refresh")
def _() -> SketchDiscovery:
    """Re-run discovery now (Debug Mode's Refresh, and on its mount). Also broadcasts `sketches.updated`.
    Long-running; the client raises its reply timeout. Waits for a rig definition write in progress."""

event("sketches.updated", SketchDiscovery)
"""Pushed whenever discovery re-runs for any reason; replayed on connect. THE signal to drop a cached
`tasks.getProfile` answer: discovery re-runs after every task save or delete and after every wiring or
vocabulary write, which rewrites the bundled sketches' profiles (the box utility's among them) as well as the
stored tasks', and changes the `strobes` map every profile is loaded with."""

error("SKETCH_UNKNOWN")
"""`flash.enqueue` or `port.sendStart` named a path outside the current discovery result. The bundled library
and saved task profiles are the only flashable sketches, enforced here and not just by the picker."""

error("SKETCH_DECODE_ONLY")
"""`flash.enqueue`, `port.sendStart` or `sessions.confirmMapping` named a decode-only sketch: it is bundled so
its runs decode, and is never flashed or started. A mapping's refusal names the box."""
