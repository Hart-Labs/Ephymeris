#!/usr/bin/env bash
# Every check CI runs on Linux, side by side, in one command:
#   npm run check:all
# Needs sidecar/.venv and node_modules. The firmware compile also
# needs arduino-cli with the arduino:avr core, and says so when it is skipped.
# All of them run even if one fails; only a failure's output is printed. CI adds Windows.
set -u
cd "$(dirname "$0")/.." || exit 1

root=$PWD
python=$root/sidecar/.venv/bin/python
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT

frontend() { node scripts/check-install.mjs && npm run check; }

sidecar() { cd sidecar && "$python" -m pytest -q -n 4 --dist worksteal; }

host() { sh firmware/libraries/BehaviorBox/extras/host_test/run.sh; }

compile() { bash scripts/compile-firmware.sh "$python"; }

names=() pids=()
start() { "$1" >"$logs/$1.log" 2>&1 & names+=("$1"); pids+=("$!"); }

start frontend
start sidecar
start host
if arduino-cli core list 2>/dev/null | grep -q '^arduino:avr'; then
  start compile
else
  echo "skipped compile: no arduino-cli with the arduino:avr core (CI runs it)"
fi

failed=()
for i in "${!names[@]}"; do
  if wait "${pids[$i]}"; then echo "passed  ${names[$i]}"; else echo "FAILED  ${names[$i]}"; failed+=("${names[$i]}"); fi
done
[ "${#failed[@]}" -eq 0 ] && { echo "All checks passed."; exit 0; }

for name in "${failed[@]}"; do echo; echo "== $name"; tail -n 80 "$logs/$name.log"; done
exit 1
