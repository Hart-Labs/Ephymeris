"""The wire schema: every command, event, error code and payload shape between frontend and sidecar,
one module per feature. An error any command can answer with is in `connection.py`.

To change the wire, edit the feature's module, run `npm run gen:protocol` and commit the regenerated
mirrors. Each `doc=` becomes a doc comment in both, and every command, event and error needs one.

`optional` (key may be absent) is distinct from `nullable` (value may be null). Timestamps are
ISO-8601 strings, but `ts` on the envelope is float seconds. `box` is always a box number 1–6, never
a port address.
"""

from __future__ import annotations

from wire_dsl import Protocol

from . import (
    analytics,
    backup,
    cohorts,
    connection,
    intan,
    logbook,
    ports,
    rig,
    sessions,
    simulation,
    sketches,
    strobes,
    tasks,
    utility,
)

VERSION = 1

#: The order the generated files list them in.
FEATURES = (
    connection,
    ports,
    sketches,
    utility,
    rig,
    strobes,
    cohorts,
    sessions,
    tasks,
    simulation,
    backup,
    analytics,
    intan,
    logbook,
)


def _all(kind: str) -> tuple:
    return tuple(entry for feature in FEATURES for entry in getattr(feature, kind, ()))


PROTOCOL = Protocol(
    version=VERSION,
    shapes=_all("SHAPES"),
    commands=_all("COMMANDS"),
    events=_all("EVENTS"),
    errors=_all("ERRORS"),
)
