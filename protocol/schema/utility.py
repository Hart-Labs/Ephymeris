"""The box utility baseline."""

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
    # Hardware utility baseline (ARCHITECTURE.md#hardware-utility-baseline)
    Shape(
        "UtilityBaselineState",
        lit("unknown", "restoring", "ready", "busy", "held", "pinned", "unavailable", "failed"),
        doc="What the sidecar believes about one box's baseline firmware. "
        "`busy` (the port has another owner), `held` (a confirmed session "
        "mapping owns the rig) and `pinned` (the operator flashed another "
        "sketch here from Debug Mode, and it stays until they ask for the "
        "baseline back) are all 'not now' rather than 'not working' — "
        "the distinction is the whole reason a restore never fights the user. "
        "Only `failed` is a fault. A pin holds through every AUTOMATIC "
        "restore trigger and is released by any `utility.ensure` naming the "
        "box, a session releasing the rig, the board vanishing, a changed "
        "utility sketch, or flashing the utility sketch by hand.",
    ),
    Shape(
        "UtilityBoxState",
        obj(
            f("box", INT),
            f("state", Ref("UtilityBaselineState")),
            f("detail", nullable(STR), doc="Why, when the state isn't `ready`."),
            f("identifying", BOOL, doc="This box is currently lit by utility.identify."),
        ),
    ),
    Shape(
        "UtilityStatus",
        obj(
            f(
                "configured",
                BOOL,
                doc="The install's library has a box utility. Not a setting: the "
                "app finds it (`TASKS.md#the-box-utility`).",
            ),
            f(
                "sketchPath",
                nullable(STR),
                doc="Where the copy rebuilt for this rig lives — an "
                "install-specific fact, informational only.",
            ),
            f("sketchName", nullable(STR), doc="The box utility's folder name."),
            f(
                "canIdentify",
                BOOL,
                doc="The utility's profile declares an `identify` pair (generated on "
                "the rig's first level cue, never a tone or a train; a rig whose cues "
                "are all driven has none). "
                "False means placement can still run, just without lights.",
            ),
            f(
                "held",
                BOOL,
                doc="Restores are suspended because a confirmed session mapping "
                "owns the boxes — reflashing then would erase the task sketch.",
            ),
            f(
                "message",
                nullable(STR),
                doc="Why the baseline isn't operating at all (no sketch set, a "
                "name not in the bundled library, a non-utility profile).",
            ),
            f("boxes", ListOf(Ref("UtilityBoxState"))),
        ),
        doc="The whole baseline picture — one snapshot, shared by the command "
        "and the event, so a client never merges two shapes.",
    ),
)

COMMANDS = (
    Command(
        "utility.ensure",
        args=obj(
            f("boxes", ListOf(INT), optional=True, doc="Default: every bound box."),
            f(
                "force",
                BOOL,
                optional=True,
                doc="Reflash even a box already believed to be at baseline. For "
                "the Rig tab's button; the automatic paths never set it.",
            ),
        ),
        result=Ref("UtilityStatus"),
        doc="Restore the baseline now rather than at the next board or session "
        "event (`ARCHITECTURE.md#hardware-utility-baseline`). **Returns as "
        "soon as the work is scheduled** — flashing six boxes outlasts any "
        "reply timeout, so progress arrives on `utility.updated`. Never touches "
        "a box that isn't `IDLE`, nor any box while a confirmed session mapping "
        "holds the rig. Arriving over the wire means a person asked, so it "
        "also **releases the pin** on the boxes it names. `UTILITY_UNAVAILABLE` "
        "when the box utility can't be used at all; a box-level problem is a "
        "`state` in the snapshot, not an error.",
        section="Utility baseline",
    ),
    Command(
        "utility.identify",
        args=obj(f("box", INT), f("on", BOOL)),
        result=obj(f("delivered", BOOL), f("state", Ref("UtilityBoxState"))),
        doc="Make one box point at itself with the utility profile's `identify` "
        "pair, for the placement walk. Opens `PASSTHROUGH` if the box is `IDLE` "
        "and closes it again on the matching `off`; a console the user already "
        "has open keeps it. Delivery is confirmed by waiting for the sketch's "
        "own telemetry line. `delivered: false` is the ordinary answer for a "
        "box not at baseline or a port with another owner — the caller carries "
        "on by box number rather than failing. `off` never raises. "
        "`UTILITY_UNAVAILABLE` when the configured sketch declares no "
        "`identify` pair.",
    ),
)

EVENTS = (
    Event(
        "utility.updated",
        Ref("UtilityStatus"),
        doc="The utility baseline's whole picture, on connect and whenever any "
        "box's belief changes — a restore starting or finishing, a hold going "
        "on or off, an identify light. The only progress channel "
        "`utility.ensure` has, since that command returns before flashing "
        "starts.",
    ),
)

ERRORS = (
    ErrorCode(
        "UTILITY_UNAVAILABLE",
        "A `utility.*` command when the box utility can't be used at all — "
        "the install's sketch library has none, or its profile is unreadable "
        "or not a utility profile; for `utility.identify`, also a profile with no "
        "`identify` pair. A box-level problem never raises this: it is that "
        "box's `state` in the snapshot, because 'box 4 has no board' is a fact "
        "about the rig, not a failure of the command.",
    ),
)
