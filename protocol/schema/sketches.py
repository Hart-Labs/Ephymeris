"""The sketch library."""

from __future__ import annotations

from wire_dsl import (
    BOOL,
    Command,
    ErrorCode,
    Event,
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
    Shape(
        "LibraryState",
        lit("ok", "empty", "damaged"),
        doc="The three bundled-sketch-library states (`TASKS.md#sketch-library`). There is "
        "no `not_configured`: sketches ship with the app, so there is nothing to "
        "configure and no first-run state to be in.",
    ),
    Shape(
        "SketchLibraryStatus",
        obj(
            f("state", Ref("LibraryState")),
            f("path", nullable(STR)),
            f("message", nullable(STR), doc='Populated when state != "ok".'),
            f(
                "source",
                lit("bundled", "override"),
                doc="`override` when $EPHYMERIS_SKETCH_LIBRARY points elsewhere — a "
                "developer facility, never reachable from the UI.",
            ),
        ),
        doc="Every non-ok state means a broken or partial INSTALL rather than a "
        "wrong setting, which is why the messages point at reinstalling and not "
        "at a picker.",
    ),
    Shape(
        "SketchEntry",
        obj(
            f("category", STR),
            f("name", STR),
            f("path", STR),
            f(
                "source",
                lit("bundled", "rig"),
                doc="`rig` when the app generated the folder from one of this rig's "
                "saved task definitions, so it is rebuilt on every save and wiring "
                "change; `bundled` otherwise, including a bundled sketch rebuilt "
                "against this rig's wiring (`TASKS.md#library-roots`).",
            ),
            f(
                "decodeOnly",
                BOOL,
                doc="Kept so the runs it recorded still decode, but never offered at "
                "mapping or in Debug Mode, and refused with `SKETCH_DECODE_ONLY` if named "
                "(`TASKS.md#decode-only-sketches`). Its `task.json` says `decodeOnly`.",
            ),
        ),
    ),
    Shape(
        "SkippedEntry",
        obj(f("path", STR), f("reason", STR)),
        doc="Carried in full so a missing sketch is inspectable, not silent.",
    ),
    Shape(
        "SketchDiscovery",
        obj(
            f("library", Ref("SketchLibraryStatus")),
            f("sketches", ListOf(Ref("SketchEntry"))),
            f("skipped", ListOf(Ref("SkippedEntry"))),
            f("skippedCount", INT, doc='Drives the "Partial" note (`TASKS.md#sketch-library`).'),
            f("libraries", ListOf(STR)),
            f("librariesPath", nullable(STR)),
        ),
        doc="The full result of a library scan (`TASKS.md#sketch-library`): the "
        "bundled sketches plus this rig's saved task profiles.",
    ),
)

COMMANDS = (
    Command(
        "sketches.refresh",
        result=Ref("SketchDiscovery"),
        doc="Re-run discovery now (Debug Mode's Refresh, and on its mount) "
        "(`TASKS.md#sketch-library`). Also broadcasts `sketches.updated`. "
        "Long-running; the client raises its reply timeout. "
        "Waits for a rig definition write in progress (`TASKS.md#the-rig-definition`).",
    ),
)

EVENTS = (
    Event(
        "sketches.updated",
        Ref("SketchDiscovery"),
        doc="Pushed whenever discovery re-runs for any reason; replayed on "
        "connect. THE signal to drop a cached `tasks.getProfile` answer: "
        "discovery re-runs after every task save or delete and after every "
        "wiring or vocabulary write, which rewrites the bundled sketches' "
        "profiles (the box utility's among them) as well as the stored tasks', "
        "and changes the `strobes` map every profile is loaded with.",
    ),
)

ERRORS = (
    ErrorCode(
        "SKETCH_UNKNOWN",
        "`flash.enqueue` or `port.sendStart` named a path outside the current "
        "discovery result. The bundled library and saved task profiles are the "
        "only flashable sketches, enforced here and not just by the picker.",
    ),
    ErrorCode(
        "SKETCH_DECODE_ONLY",
        "`flash.enqueue`, `port.sendStart` or `sessions.confirmMapping` named a decode-only "
        "sketch (`TASKS.md#decode-only-sketches`): it is bundled so its runs decode, and is "
        "never flashed or started. A mapping's refusal names the box.",
    ),
)
