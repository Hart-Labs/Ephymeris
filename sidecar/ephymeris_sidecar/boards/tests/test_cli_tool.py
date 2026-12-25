"""Discovery and flashing through `arduino-cli`.

Most tests run a real process, the `fake_arduino_cli` stub; the two at the bottom run the real
`arduino-cli` and are skipped where it isn't installed.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from ephymeris_sidecar.boards import cli_tool
from ephymeris_sidecar.boards.cli_tool import ArduinoCliTool, _command_echo, _parse_board_list
from ephymeris_sidecar.boards.tool import (
    STALL_TIMEOUTS,
    STALLED_MESSAGE,
    DetectedBoard,
    FlashFailed,
    StallWatch,
    failure_line,
)

MEGA = "arduino:avr:mega"


def quiet(_stream: str, _text: str) -> None:
    pass


# --- what counts as a board -------------------------------------------------


def entry(address: str = "COM7", *, matching: list[dict] | None = None, **port: object) -> dict:
    return {
        "port": {
            "address": address, "protocol": "serial", "hardware_id": "95530343834351E020C0",
            "properties": {"vid": "0x2341", "pid": "0x0042"}, **port,
        },
        "matching_boards": matching or [],
    }


def test_maps_a_mega_with_its_matching_board() -> None:
    mega = entry(matching=[{"name": "Arduino Mega or Mega 2560", "fqbn": MEGA}])
    assert _parse_board_list({"detected_ports": [mega]}) == [
        DetectedBoard("95530343834351E020C0", "COM7", MEGA, "Arduino Mega or Mega 2560")
    ]


def test_only_a_usb_serial_port_with_a_hardware_id_is_a_board() -> None:
    boards = _parse_board_list({"detected_ports": [
        entry(protocol="network"),
        entry("COM3", properties={}),  # a Bluetooth endpoint or debug console
        entry("COM4", hardware_id=""),  # unbindable: no id anywhere
        entry("COM5", hardware_id="", properties={"vid": "0x1A86", "serialNumber": "CH340SERIAL"}),
        entry("COM6", hardware_id="FTDIX", properties={"vid": "0x0403"}),  # a clone: kept, no FQBN
    ]})
    assert [(b.address, b.hardware_id, b.fqbn) for b in boards] == [
        ("COM5", "CH340SERIAL", None),
        ("COM6", "FTDIX", None),
    ]


# --- when arduino-cli is asked ----------------------------------------------


@pytest.fixture
def usb(monkeypatch: pytest.MonkeyPatch) -> list[SimpleNamespace]:
    """The serial ports the OS reports; edit it to plug and unplug."""
    ports: list[SimpleNamespace] = []
    monkeypatch.setattr(cli_tool.list_ports, "comports", lambda: list(ports))
    return ports


def plugged(address: str, serial: str) -> SimpleNamespace:
    return SimpleNamespace(device=address, hwid=f"USB VID:PID=2341:0042 SER={serial}", vid=0x2341)


async def test_boards_are_listed_again_only_when_a_usb_port_changes(fake_arduino_cli, usb) -> None:  # noqa: ANN001
    tool = ArduinoCliTool(binary=str(fake_arduino_cli.path))

    async def seen(*entries: dict) -> list[tuple[str, str]]:
        fake_arduino_cli.answer("board list", stdout=json.dumps({"detected_ports": list(entries)}))
        return [(b.hardware_id, b.address) for b in await tool.list_boards()]

    assert await seen() == []
    assert await seen() == []
    assert len(fake_arduino_cli.calls) == 1

    usb.append(plugged("COM7", "A"))
    assert await seen(entry("COM7", hardware_id="A")) == [("A", "COM7")]
    assert await seen(entry("COM7", hardware_id="never asked")) == [("A", "COM7")]
    assert len(fake_arduino_cli.calls) == 2

    usb[0] = plugged("COM7", "B")  # another board behind the same address
    assert await seen(entry("COM7", hardware_id="B")) == [("B", "COM7")]
    usb.clear()
    assert await seen() == []
    assert len(fake_arduino_cli.calls) == 4


async def test_a_port_arduino_cli_has_not_reported_yet_is_asked_for_again(fake_arduino_cli, usb) -> None:  # noqa: ANN001
    tool = ArduinoCliTool(binary=str(fake_arduino_cli.path))
    usb.append(plugged("COM7", "A"))
    fake_arduino_cli.answer("board list", stdout='{"detected_ports": []}')
    assert await tool.list_boards() == []

    fake_arduino_cli.answer("board list", stdout=json.dumps({"detected_ports": [entry("COM7", hardware_id="A")]}))
    assert [b.hardware_id for b in await tool.list_boards()] == ["A"]


async def test_a_failed_listing_is_an_error_every_time_and_a_new_binary_is_asked(fake_arduino_cli, usb) -> None:  # noqa: ANN001
    tool = ArduinoCliTool(binary=str(fake_arduino_cli.path))
    fake_arduino_cli.answer("board list", stderr="no core index", rc=1)
    for _ in range(2):
        with pytest.raises(cli_tool.ArduinoCliError, match="no core index"):
            await tool.list_boards()

    fake_arduino_cli.answer("board list", stdout="{}")
    assert await tool.list_boards() == []
    tool.set_binary("/no/such/arduino-cli")
    with pytest.raises(OSError):
        await tool.list_boards()


# --- what a flash says ------------------------------------------------------


async def test_a_flash_echoes_its_command_then_passes_every_line_on(fake_arduino_cli) -> None:  # noqa: ANN001
    fake_arduino_cli.answer("compile", stdout="Sketch uses 9 bytes\n\n  \nlast, unterminated", stderr="warning: unused\n")
    lines: list[tuple[str, str]] = []
    await ArduinoCliTool(binary=str(fake_arduino_cli.path)).compile(
        "/my sketch", MEGA, "/libs", lambda s, t: lines.append((s, t))
    )

    [argv] = fake_arduino_cli.calls
    assert lines[0] == ("stdout", _command_echo(str(fake_arduino_cli.path), argv))
    assert '--libraries /libs' in lines[0][1] and '"/my sketch"' in lines[0][1]
    assert [t for s, t in lines[1:] if s == "stdout"] == ["Sketch uses 9 bytes", "last, unterminated"]
    assert [t for s, t in lines if s == "stderr"] == ["warning: unused"]


async def test_a_failed_compile_names_its_error_line(fake_arduino_cli) -> None:  # noqa: ANN001
    """Not "exit status 1": the line the operator needs."""
    fake_arduino_cli.answer(
        "compile", rc=1,
        stderr="In file included from x\nclean.ino:3:5: error: expected ';'\nError during build: exit status 1\n",
    )
    tool = ArduinoCliTool(binary=str(fake_arduino_cli.path))
    with pytest.raises(FlashFailed) as failed:
        await tool.compile("/sk", MEGA, None, quiet)
    assert (failed.value.phase, failed.value.message) == ("compile", "clean.ino:3:5: error: expected ';'")
    assert failed.value.detail.startswith("In file included from x")


async def test_a_failed_upload_says_its_last_line_else_its_exit_status(fake_arduino_cli) -> None:  # noqa: ANN001
    tool = ArduinoCliTool(binary=str(fake_arduino_cli.path))

    fake_arduino_cli.answer("upload", rc=1, stderr="a\nfinal line\n")
    with pytest.raises(FlashFailed) as failed:
        await tool.upload("/sk", MEGA, "COM7", quiet)
    assert failed.value.message == "final line"

    fake_arduino_cli.answer("upload", rc=2)
    with pytest.raises(FlashFailed) as failed:
        await tool.upload("/sk", MEGA, "COM7", quiet)
    assert failed.value.message == "upload failed (arduino-cli exited 2)"


async def test_a_failed_upload_names_avrdudes_verdict_not_its_first_retry(fake_arduino_cli) -> None:  # noqa: ANN001
    """avrdude reports every retried timeout as an error before the one it gave
    up on: an upload's message is the last `error:` line, a compile's the first."""
    fake_arduino_cli.answer(
        "upload", rc=1,
        stderr="Error: timeout\nError: timeout\nError: flash verification mismatch\nAvrdude done.\n"
               "Failed uploading: uploading error: exit status 1\n",
    )
    tool = ArduinoCliTool(binary=str(fake_arduino_cli.path))
    with pytest.raises(FlashFailed) as failed:
        await tool.upload("/sk", MEGA, "COM7", quiet)
    assert failed.value.message == "Error: flash verification mismatch"

    assert failure_line("compile", ["a.ino:1: error: first", "a.ino:2: error: second"]) == (
        "a.ino:1: error: first"
    )
    assert failure_line("upload", ["  ", "last words"]) == "last words"
    assert failure_line("upload", []) is None


async def test_a_missing_arduino_cli_fails_the_flash() -> None:
    with pytest.raises(FlashFailed, match="couldn't run"):
        await ArduinoCliTool(binary="/no/such/arduino-cli").compile("/sk", MEGA, None, quiet)


async def test_the_upload_verifies(fake_arduino_cli) -> None:  # noqa: ANN001
    """Without `--verify` avrdude runs with `-V`, and an upload whose writes
    never landed exits 0."""
    tool = ArduinoCliTool(binary=str(fake_arduino_cli.path))
    await tool.upload("/sk", MEGA, "COM7", quiet)
    assert "--verify" in fake_arduino_cli.calls[-1]


# --- a stalled upload ---------------------------


def test_the_stall_watch_passes_every_line_and_counts_only_avrdudes_timeouts() -> None:
    seen: list[tuple[str, str]] = []
    watch = StallWatch(lambda s, t: seen.append((s, t)))

    watch("stdout", "$ arduino-cli upload \"/rig/Timeout Task\"")
    for _ in range(STALL_TIMEOUTS - 1):
        watch("stderr", "Error: timeout")
    assert not watch.stalled  # a few recovered timeouts are a working upload
    watch("stderr", "Error: timeout")
    assert watch.stalled
    assert len(seen) == STALL_TIMEOUTS + 1


#: An `arduino-cli` whose avrdude, a process of its own, times out for ever.
_STALLED = """\
import pathlib, subprocess, sys, time
if sys.argv[1:] == ["avrdude"]:
    beat = pathlib.Path(__file__).with_name("beat")
    while True:
        beat.write_text(str(time.time()))
        print("Error: timeout", file=sys.stderr, flush=True)
        time.sleep(0.02)
subprocess.run([sys.executable, __file__, "avrdude"])
"""


async def _assert_avrdude_is_gone(beat: Path) -> None:
    last = beat.read_text()
    await asyncio.sleep(0.3)
    assert beat.read_text() == last, "avrdude was left holding the port"


async def test_a_stalled_upload_is_ended_with_its_avrdude_and_says_what_to_check(fake_arduino_cli) -> None:  # noqa: ANN001
    """Not two minutes of a box shown flashing, and not an avrdude left on the port."""
    folder = fake_arduino_cli.path.parent
    (folder / "stub.py").write_text(_STALLED, encoding="utf-8")
    lines: list[tuple[str, str]] = []
    with pytest.raises(FlashFailed) as failed:
        await ArduinoCliTool(binary=str(fake_arduino_cli.path)).upload(
            "/sk", MEGA, "COM7", lambda s, t: lines.append((s, t))
        )

    assert (failed.value.phase, failed.value.message) == ("upload", STALLED_MESSAGE)
    assert sum(1 for s, _ in lines if s == "stderr") == STALL_TIMEOUTS
    await _assert_avrdude_is_gone(folder / "beat")


async def test_a_cancelled_upload_leaves_no_avrdude(fake_arduino_cli) -> None:  # noqa: ANN001
    folder = fake_arduino_cli.path.parent
    (folder / "stub.py").write_text(_STALLED, encoding="utf-8")
    heard = asyncio.Event()
    upload = asyncio.create_task(ArduinoCliTool(binary=str(fake_arduino_cli.path)).upload(
        "/sk", MEGA, "COM7", lambda s, t: heard.set() if s == "stderr" else None
    ))
    await asyncio.wait_for(heard.wait(), timeout=10)
    upload.cancel()
    with pytest.raises(asyncio.CancelledError):
        await upload
    await _assert_avrdude_is_gone(folder / "beat")


async def test_a_compile_that_never_ends_times_out(fake_arduino_cli, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(cli_tool, "COMPILE_TIMEOUT_S", 0.5)
    (fake_arduino_cli.path.parent / "stub.py").write_text("import time; time.sleep(60)", encoding="utf-8")
    with pytest.raises(FlashFailed, match="compile timed out"):
        await ArduinoCliTool(binary=str(fake_arduino_cli.path)).compile("/sk", MEGA, None, quiet)


# --- integration: the real arduino-cli --------------------------------------

requires_cli = pytest.mark.skipif(
    shutil.which("arduino-cli") is None, reason="arduino-cli not on PATH"
)


def _avr_core_installed() -> bool:
    try:
        out = subprocess.run(
            ["arduino-cli", "core", "list", "--format", "json"],
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout
        payload = json.loads(out or "{}")
        platforms = payload.get("platforms", payload) or []
        return any("arduino:avr" in json.dumps(p) for p in platforms)
    except Exception:  # noqa: BLE001 - no cli, no core, no test
        return False


@requires_cli
async def test_the_real_arduino_cli_lists_boards() -> None:
    boards = await ArduinoCliTool().list_boards()
    # No boards may be plugged into the dev machine: the type is the test.
    assert isinstance(boards, list)
    assert all(board.hardware_id and board.address for board in boards)


@requires_cli
@pytest.mark.skipif(not _avr_core_installed(), reason="arduino:avr core not installed")
async def test_a_real_compile_streams_its_output_and_names_its_error_line(tmp_path: Path) -> None:
    sketch = tmp_path / "Blink"
    sketch.mkdir()
    ino = sketch / "Blink.ino"
    ino.write_text("void setup() { pinMode(13, OUTPUT); }\nvoid loop() { delay(100); }\n", encoding="utf-8")
    lines: list[str] = []
    await ArduinoCliTool().compile(str(sketch), MEGA, None, lambda s, t: lines.append(t))
    assert any("Sketch uses" in line for line in lines)

    ino.write_text("void setup() { this is not C++ }\n", encoding="utf-8")
    with pytest.raises(FlashFailed) as info:
        await ArduinoCliTool().compile(str(sketch), MEGA, None, quiet)
    assert info.value.phase == "compile"
    assert "Blink.ino:1" in info.value.message and "error:" in info.value.message


# --- the command echo -------------------------------------------------------


def test_the_echo_is_built_from_the_real_argv() -> None:
    """Every argument that will be passed appears, `--libraries` included."""
    args = [
        "compile",
        "--fqbn",
        "arduino:avr:mega",
        "--libraries",
        r"C:\Program Files\app\sketches\libraries",
        "--format",
        "json",
        r"C:\rig\BOX_Utility",
    ]
    line = _command_echo(r"C:\app\arduino\arduino-cli.exe", args)
    assert line.startswith("$ ")
    assert "--libraries" in line
    assert "--format json" in line
    # A path with a space stays one pasteable argument.
    assert '"' + r"C:\Program Files\app\sketches\libraries" + '"' in line
