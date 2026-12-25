#!/usr/bin/env bash
# Generate every bundled sketch and compile each for the Mega 2560:
#   scripts/compile-firmware.sh <python with the sidecar installed>
# The box utility is built again for a rig with a PWM, a tone and a pulse-train output, so each
# drive's code is compiled too.
set -euo pipefail
cd "$(dirname "$0")/.."

python=$1
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT

(cd sidecar && "$python" - "$out") <<'PY'
import sys
from pathlib import Path
from ephymeris_sidecar.taskdef.bundled import repin_all
from tests.fixtures import rig

out = Path(sys.argv[1])
assert repin_all(out / "sketches"), "no sketches generated"
rig.install(*rig.issued_rig(driven=True))
assert repin_all(out / "driven"), "no sketches generated for driven outputs"
PY

status=0
for sketch in "$out"/sketches/*/*/ "$out"/driven/Utility/*/; do
  echo "== ${sketch#"$out"/}"
  arduino-cli compile --fqbn arduino:avr:mega --warnings all --libraries firmware/libraries "$sketch" || status=1
done
exit "$status"
