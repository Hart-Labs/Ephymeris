"""The wire schema — the single source of truth for every command, event,
error code and payload shape on the WebSocket between frontend and sidecar.

Everything else is generated from this package: the two code mirrors
(`sidecar/ephymeris_sidecar/wire/protocol.py`, `src/lib/ws/protocol.ts`) and the
human-readable reference `docs/PROTOCOL.md`. Every `doc=` here is rendered into
that reference, so a command's behaviour, refusals and reasons belong in its
`doc=`. The rules that govern the wire (connection lifecycle, the envelope,
replay on connect, box numbers rather than ports) are in
`docs/ARCHITECTURE.md#wire-protocol`.

Each feature declares its own shapes, commands, events and error codes in its own
module here; an error any command can answer with is in `connection.py`.

To change the wire:
    1. Edit the feature's module.
    2. Run `npm run gen:protocol` (or `python protocol/generate.py`).
    3. Commit the regenerated mirrors and reference with your change —
       `sidecar/tests/test_protocol_contract.py` fails if they are stale, or if
       a command, event or error code has no `doc=`.

Shape conventions, matching what the sidecar actually emits:
  - `optional` (key may be absent) is distinct from `nullable` (key present,
    value may be null). The validator enforces the difference.
  - Timestamps are ISO-8601 strings; `ts` on the envelope is float seconds.
  - `box` is always a box number 1–6, never a port address
    (`docs/ARCHITECTURE.md#wire-protocol`).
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
