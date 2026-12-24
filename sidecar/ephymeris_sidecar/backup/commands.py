"""Backup: the commands."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..wire.commands import Handler, NotRunning
from ..wire.protocol import Cmd
from ..wire.server import Args

if TYPE_CHECKING:
    from ..app import Application


async def backup_sync_now(app: Application, _args: Args) -> dict[str, Any]:
    """Copy anything the mirror is missing, on demand.

    Setting a backup directory doesn't backfill by itself — that could mean
    an unannounced multi-gigabyte copy the moment someone picks a folder on
    a network share. This is the deliberate version, and it's also how a
    user proves the target works before trusting it.
    """
    if app.backup is None:
        raise NotRunning("backup manager isn't running")
    return await app.backup.sync_now()


HANDLERS: dict[str, Handler] = {
    Cmd.BACKUP_SYNC_NOW: backup_sync_now,
}
