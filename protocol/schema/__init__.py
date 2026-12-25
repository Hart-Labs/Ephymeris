"""The wire schema: every command, event, error code and payload shape between frontend and sidecar,
one module per feature. An error any command can answer with is in `connection.py`.

To change the wire, edit the feature's module, run `npm run gen:protocol` and commit the regenerated
mirrors. The modules are parsed (`protocol/parse.py`), never run:

    class Payload:                          an object; the string under a field describes it
    Name = Literal["a", "b"]                any other named type
    @command("port.send")                   its arguments are the function's, its reply the return type
    event("port.state", PortStateData)      the string under it describes it, as it does an error
    error("PORT_NOT_BOUND")

Every command, event and error needs a description. `NotRequired` (the key may be absent) is distinct from
`| None` (the value may be null). Timestamps are ISO-8601 strings, but `ts` on the envelope is float
seconds. `box` is always a box number 1–6, never a port address.
"""

from __future__ import annotations

from pathlib import Path

from parse import read

VERSION = 1

#: The order the generated files list them in.
FEATURES = (
    "connection", "ports", "sketches", "utility", "rig", "strobes", "cohorts",
    "sessions", "tasks", "simulation", "backup", "analytics", "intan", "logbook",
)

PROTOCOL = read(Path(__file__).parent, FEATURES, VERSION)
