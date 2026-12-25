"""Board discovery and flashing through `arduino-cli`, one process per command.

pyserial's port listing says *when* the plugged-in set changed; `arduino-cli board list` alone says
*what* is plugged in, because box bindings are stored as the hardware ids it reports.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import signal
from pathlib import Path
from typing import Any

from serial.tools import list_ports

from .tool import BoardTool, DetectedBoard, FlashFailed, ProgressLine, StallWatch, failure_line

log = logging.getLogger(__name__)

DEFAULT_BINARY = "arduino-cli"
#: Set by the packaged shell: the bundled arduino-cli binary, and the
#: read-only `arduino:avr` data seed shipped in the app's resources. Absent in
#: development, where PATH resolution keeps working exactly as before.
BUNDLED_CLI_ENV = "EPHYMERIS_BUNDLED_ARDUINO_CLI"
BUNDLED_SEED_ENV = "EPHYMERIS_BUNDLED_ARDUINO_DATA_SEED"
#: Written into the data-dir copy after a complete seed copy. A crash mid-copy
#: leaves the marker absent, so the next launch re-copies instead of running a
#: half-written toolchain.
SEED_MARKER = ".seed-complete"

LIST_TIMEOUT_S = 10.0
#: First compile on a machine also builds the core; generous on purpose.
COMPILE_TIMEOUT_S = 300.0
UPLOAD_TIMEOUT_S = 120.0
#: The longest line of compiler output taken whole; asyncio's own limit is 64 KiB.
LINE_LIMIT = 1 << 20

#: arduino-cli's own closing line, which says only that the tool it ran failed.
_EXIT_STATUS = re.compile(r"exit status \S+$")


def _default_binary() -> str:
    """The bundled binary when the shell shipped one, else PATH resolution."""
    return os.environ.get(BUNDLED_CLI_ENV) or DEFAULT_BINARY


class ArduinoCliError(Exception):
    pass


class ArduinoCliTool(BoardTool):
    def __init__(self, binary: str | None = None, app_data_dir: Path | None = None) -> None:
        self._binary = binary or _default_binary()
        #: Where the writable copy of the bundled data seed lives (beside
        #: ephymeris.db). None in tests and bare construction — then no seed
        #: handling happens at all.
        self._app_data_dir = app_data_dir
        self._env: dict[str, str] | None = None
        self._env_lock = asyncio.Lock()
        #: The boards last listed, and the USB ports they were listed for. None
        #: when that listing can't be reused.
        self._boards: list[DetectedBoard] = []
        self._listed: frozenset[tuple[str, str]] | None = None

    def set_binary(self, binary: str | None) -> None:
        """Apply the `arduino-cli` path override from Settings.

        Settings wins over the bundled binary on purpose: the override exists
        precisely for "use this specific install instead of what shipped".
        """
        binary = binary or _default_binary()
        if binary != self._binary:
            self._binary, self._listed = binary, None

    async def _invocation_env(self) -> dict[str, str]:
        """Environment for arduino-cli subprocesses, seeding data on first use.

        The bundled seed ships inside the install directory, which may be
        read-only and is replaced wholesale on update — but arduino-cli needs
        a writable data dir (it maintains an inventory there and unpacks tool
        downloads). So the seed is copied once into the app data dir and every
        invocation points ARDUINO_DIRECTORIES_* at the copy. Without a seed
        (development), arduino-cli uses its own default directories.
        """
        # A text-format command otherwise ends by asking the network for a newer arduino-cli.
        env = {**os.environ, "ARDUINO_UPDATER_ENABLE_NOTIFICATION": "false"}
        seed = os.environ.get(BUNDLED_SEED_ENV)
        if not seed or self._app_data_dir is None:
            return env

        async with self._env_lock:
            if self._env is not None:
                return self._env

            target = self._app_data_dir / "arduino-data"
            marker = target / SEED_MARKER
            if not marker.exists():
                log.info("copying bundled arduino data seed to %s", target)
                # Worker thread: the copy is a few hundred MB on first launch,
                # and blocking the loop would stall the WebSocket with it.
                await asyncio.to_thread(
                    shutil.copytree, seed, target, dirs_exist_ok=True
                )
                marker.touch()
                log.info("arduino data seed ready")

            self._env = {
                **env,
                "ARDUINO_DIRECTORIES_DATA": str(target),
                "ARDUINO_DIRECTORIES_DOWNLOADS": str(target / "staging"),
            }
            return self._env

    # --- discovery --------------------------------------------------------

    async def list_boards(self) -> list[DetectedBoard]:
        ports = await asyncio.to_thread(_usb_ports)
        if ports != self._listed:
            payload = await self._board_list()
            self._boards = _parse_board_list(payload)
            # A port arduino-cli did not report yet is still settling: ask again next time.
            settled = {address for address, _ in ports} <= _addresses(payload)
            self._listed = ports if settled else None
        return self._boards

    async def _board_list(self) -> Any:
        proc = await asyncio.create_subprocess_exec(
            self._binary, "board", "list", "--format", "json",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=await self._invocation_env(),
            start_new_session=True,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=LIST_TIMEOUT_S)
        except TimeoutError:
            raise ArduinoCliError(f"`{self._binary} board list` timed out") from None
        finally:
            await _end(proc)
        if proc.returncode != 0:
            raise ArduinoCliError(
                stderr.decode(errors="replace").strip() or f"`{self._binary}` exited {proc.returncode}"
            )
        try:
            return json.loads(stdout.decode(errors="replace") or "{}")
        except ValueError as exc:
            raise ArduinoCliError(f"couldn't parse arduino-cli output: {exc}") from exc

    # --- flashing ---------------------------------------------------------

    async def compile(
        self,
        sketch_dir: str,
        fqbn: str,
        libraries_path: str | None,
        on_line: ProgressLine,
    ) -> None:
        libraries = ["--libraries", libraries_path] if libraries_path else []
        await self._flash_step(
            "compile", ["--fqbn", fqbn, *libraries, "--no-color", sketch_dir], COMPILE_TIMEOUT_S, on_line
        )

    async def upload(
        self,
        sketch_dir: str,
        fqbn: str,
        address: str,
        on_line: ProgressLine,
    ) -> None:
        watch = StallWatch(on_line)

        def heard(stream: str, text: str) -> None:
            watch(stream, text)
            if watch.stalled:
                raise watch.failure()

        # `--verify` reads the flash back: without it avrdude runs with `-V`, and
        # an upload whose writes never landed exits 0.
        await self._flash_step(
            "upload", ["-p", address, "--fqbn", fqbn, "--verify", "--no-color", sketch_dir], UPLOAD_TIMEOUT_S, heard
        )

    async def _flash_step(self, phase: str, options: list[str], timeout: float, on_line: ProgressLine) -> None:
        """Run `arduino-cli <phase>`, passing each line on as it is printed. However this ends,
        nothing it started is left running: a compiler or avrdude left behind would hold the port."""
        args = [phase, *options]
        on_line("stdout", _command_echo(self._binary, args))
        try:
            proc = await asyncio.create_subprocess_exec(
                self._binary, *args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=await self._invocation_env(),
                limit=LINE_LIMIT,
                start_new_session=True,
            )
        except OSError as exc:
            raise FlashFailed(phase, f"couldn't run `{self._binary}`: {exc}") from exc

        errors: list[str] = []

        async def forward(stream: str, reader: asyncio.StreamReader) -> None:
            while line := await reader.readline():
                text = line.decode(errors="replace").rstrip()
                if text:
                    if stream == "stderr":
                        errors.append(text)
                    on_line(stream, text)

        assert proc.stdout is not None and proc.stderr is not None
        try:
            await asyncio.wait_for(
                asyncio.gather(forward("stdout", proc.stdout), forward("stderr", proc.stderr), proc.wait()),
                timeout=timeout,
            )
        except TimeoutError:
            raise FlashFailed(phase, f"{phase} timed out after {timeout:.0f}s") from None
        finally:
            await _end(proc)

        if proc.returncode != 0:
            raise FlashFailed(
                phase,
                _failure_message(phase, errors, proc.returncode),
                detail="\n".join(errors)[-4000:] or None,
            )


async def _end(proc: asyncio.subprocess.Process) -> None:
    """Kill a command still running, with everything it started."""
    if proc.returncode is not None:
        return
    if os.name == "nt":
        killer = await asyncio.create_subprocess_exec(
            "taskkill", "/T", "/F", "/PID", str(proc.pid),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await killer.wait()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    await proc.wait()


def _usb_ports() -> frozenset[tuple[str, str]]:
    """Every USB serial port's address and USB description. Opens nothing."""
    return frozenset((port.device, port.hwid) for port in list_ports.comports() if port.vid is not None)


def _addresses(payload: Any) -> set[str]:
    """Every port address in a `board list` reply, boards or not."""
    detected = payload.get("detected_ports") if isinstance(payload, dict) else None
    return {
        entry["port"].get("address")
        for entry in detected or []
        if isinstance(entry, dict) and isinstance(entry.get("port"), dict)
    }


def _command_echo(binary: str, args: list[str]) -> str:
    """The command about to run, as one pasteable line built from the real argv, so the flash
    console can never disagree with what ran. Quoted for reading, never re-parsed by a shell."""
    return "$ " + " ".join(f'"{part}"' if " " in part else part for part in [binary, *args])


def _failure_message(phase: str, errors: list[str], rc: int) -> str:
    """The line that explains the failure, never arduino-cli's closing "exit status 1" when the
    compiler or avrdude said more."""
    said = [line for line in errors if not _EXIT_STATUS.search(line)]
    return failure_line(phase, said) or failure_line(phase, errors) or f"{phase} failed (arduino-cli exited {rc})"


def _parse_board_list(payload: Any) -> list[DetectedBoard]:
    """Extract real boards from `board list` output.

    The raw list includes every serial port the OS knows about — Bluetooth
    endpoints, debug consoles — so entries are filtered on the presence of USB
    VID/PID properties and a hardware id. Anything without a stable hardware id
    is unbindable by definition, since box bindings key on exactly that.

    Deliberately *not* filtered against an allow-list of Arduino vendor IDs: a
    clone Mega with a CH340 or FTDI bridge is still a board the lab may be
    running, and silently hiding it would be worse than showing it with no FQBN.
    """
    boards: list[DetectedBoard] = []
    detected = payload.get("detected_ports") if isinstance(payload, dict) else None
    if not isinstance(detected, list):
        return boards

    for entry in detected:
        if not isinstance(entry, dict):
            continue
        port = entry.get("port")
        if not isinstance(port, dict) or port.get("protocol") != "serial":
            continue

        properties = port.get("properties")
        properties = properties if isinstance(properties, dict) else {}

        hardware_id = port.get("hardware_id") or properties.get("serialNumber")
        if not isinstance(hardware_id, str) or not hardware_id.strip():
            continue
        if not properties.get("vid"):
            continue

        address = port.get("address")
        if not isinstance(address, str) or not address:
            continue

        matching = entry.get("matching_boards")
        fqbn = None
        label = None
        if isinstance(matching, list) and matching and isinstance(matching[0], dict):
            fqbn = matching[0].get("fqbn")
            label = matching[0].get("name")

        boards.append(
            DetectedBoard(
                hardware_id=hardware_id,
                address=address,
                fqbn=fqbn if isinstance(fqbn, str) else None,
                label=label if isinstance(label, str) else None,
            )
        )

    return boards
