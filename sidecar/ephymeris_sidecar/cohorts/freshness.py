"""Carrying a file's freshness key (mtime, size) across a transfer, for `run_metrics_cache`,
`adopted_runs` and `strobe_scan_cache`.

A coarser volume rounds mtimes, so a row left with the original's key would miss, and an adopted run
would be matched to an animal by name again, which a rename breaks.

Only a row that was fresh for the original moves: otherwise the copy would vouch for a summary of
content the file no longer has.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Iterable

#: (mtime_ns, size), as the keyed tables store it.
Stat = tuple[int, int]

#: Every table keyed on a file's (path, mtime, size).
KEYED_TABLES = ("run_metrics_cache", "adopted_runs", "strobe_scan_cache")


def stat_of(path: str | Path | None) -> Stat | None:
    if path is None:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def carry(conn: sqlite3.Connection, moved: Iterable[tuple[str, Stat | None]]) -> None:
    """Re-key the rows for each transferred file.

    `moved` pairs each file's path, spelled as the records now store it, with
    the original's stat from before the transfer — None when there was no
    original to compare with, which leaves the rows for the next read to
    decide. Never commits.
    """
    for path, before in moved:
        if before is None:
            continue
        after = stat_of(path)
        if after is None or after == before:
            continue
        for table in KEYED_TABLES:
            conn.execute(
                f"UPDATE {table} SET file_mtime_ns = ?, file_size = ?"
                " WHERE file_path = ? AND file_mtime_ns = ? AND file_size = ?",
                (*after, path, *before),
            )
