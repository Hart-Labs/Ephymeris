#!/usr/bin/env python3
"""Stop hook: a session that changed the sidecar, firmware or protocol cannot
finish while the gate tests fail. In a cloud session, where nobody is watching,
any change on the branch, committed or not, has to pass every check instead
(`npm run check:all`), with three tries before the session may stop and say so.

Exit 2 with the failure on stderr blocks the stop and hands Claude the output;
pytest's own exit 1 would let the session finish. Stdlib only.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

WATCHED = ("sidecar", "firmware", "protocol")
GATE = (
    "tests/test_golden.py",
    "tests/test_structure.py",
    "tests/test_legacy_pin.py",
    "tests/test_analytics_stream_is_pure.py",
    "tests/test_recovery.py",
    "tests/test_writer.py",
    "tests/test_run_document.py",
)
TAIL = 60
TRIES = 3


def git(cwd, *args):
    out = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=30)
    return out.stdout.strip() if out.returncode == 0 else ""


def venv_python(*checkouts):
    for checkout in checkouts:
        for relative in (".venv/bin/python", ".venv/Scripts/python.exe"):
            candidate = checkout / "sidecar" / relative
            if candidate.exists():
                return candidate
    return None


def branch_state(top):
    """The tree of the branch with uncommitted work included, or '' if that is what main already has."""
    with tempfile.TemporaryDirectory() as scratch:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}
        for args in (["read-tree", "HEAD"], ["add", "-A"]):
            subprocess.run(["git", "-C", top, *args], env=env, capture_output=True, check=True, timeout=60)
        tree = subprocess.run(["git", "-C", top, "write-tree"], env=env, capture_output=True, text=True).stdout.strip()
    base = git(top, "merge-base", "HEAD", "origin/main") or "HEAD"
    return "" if tree == git(top, "rev-parse", f"{base}^{{tree}}") else tree


def cloud_gate(top):
    state = branch_state(top)
    record = Path(tempfile.gettempdir()) / "ephymeris-stop-gate.json"
    try:
        seen = json.loads(record.read_text())
    except (OSError, ValueError):
        seen = {}
    if not state or seen.get("passed") == state:
        return 0
    run = subprocess.run(["bash", "scripts/check-all.sh"], cwd=top, capture_output=True, text=True)
    if run.returncode == 0:
        record.write_text(json.dumps({"passed": state}))
        return 0
    tries = seen.get("tries", 0) + 1
    if tries > TRIES:
        record.unlink(missing_ok=True)
        print(json.dumps({"systemMessage": f"npm run check:all still fails after {TRIES} tries"}))
        return 0
    record.write_text(json.dumps({"tries": tries}))
    print("stop_gate: npm run check:all fails. Fix the code, not the tests or their fixtures. If a check "
          "is wrong or you can't reach something, don't work around it: say what blocks you.", file=sys.stderr)
    print((run.stdout + run.stderr)[-8000:], file=sys.stderr)
    return 2


def main():
    try:
        cwd = json.load(sys.stdin).get("cwd") or "."
    except ValueError:
        cwd = "."
    top = git(cwd, "rev-parse", "--show-toplevel")
    if top and os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return cloud_gate(top)
    if not top or not git(top, "status", "--porcelain", "--", *WATCHED):
        return 0
    root = Path(top)
    main_checkout = Path(git(top, "rev-parse", "--path-format=absolute", "--git-common-dir")).parent
    python = venv_python(root, main_checkout)
    if python is None:
        print("stop_gate: no sidecar venv found, gate tests not run", file=sys.stderr)
        return 0
    run = subprocess.run(
        [str(python), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *GATE],
        cwd=root / "sidecar", capture_output=True, text=True,
    )
    if run.returncode == 0:
        return 0
    lines = (run.stdout + run.stderr).splitlines()
    print("stop_gate: the gate tests fail; fix the code, not the tests or their fixtures.", file=sys.stderr)
    print("\n".join(lines[-TAIL:]), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
