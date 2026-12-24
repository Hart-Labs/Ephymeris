# Ephymeris

[![Check](https://github.com/Hart-Labs/Ephymeris/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/Hart-Labs/Ephymeris/actions/workflows/check.yml)
[![License](https://img.shields.io/github/license/Hart-Labs/Ephymeris)](LICENSE)
[![Release](https://img.shields.io/github/v/release/Hart-Labs/Ephymeris?include_prereleases)](https://github.com/Hart-Labs/Ephymeris/releases)

Ephymeris is the Hart Lab's desktop app for rodent behaviour sessions. It runs up to six behaviour boxes,
each driven by an Arduino Mega2560 board, and records what every animal does into that animal's own file
as it happens. It also keeps the lab's records, analyses the results, and can run an Intan RHX
electrophysiology recording alongside.

## Install

You need a Windows 10 or 11 PC (no administrator account, Python or internet connection) and one to six
Arduino Mega2560 R3 boards, each wired into a box and connected by USB. Genuine boards need no driver;
CH340 clones need the CH340 driver. Intan RHX on the same PC is optional.

1. Download `Ephymeris-<version>-setup.exe` from the newest
   [release](https://github.com/Hart-Labs/Ephymeris/releases) and run it. It installs for your Windows
   user only, into `%LOCALAPPDATA%\Programs\Ephymeris`.
2. The installer is not code-signed, so Windows shows **"Windows protected your PC"**: click **More
   info**, then **Run anyway**.

**On an Apple silicon Mac**, for reading data away from the rig, install `Ephymeris-<version>-arm64.dmg`
and allow its refused first launch under **System Settings → Privacy & Security → Open Anyway**. A Mac
copy does not update itself.

Installing, updating and uninstalling never touch your data. Ephymeris keeps its own records in
`%APPDATA%\edu.hartlab.ephymeris` and session files in the data directory you choose.
Updates install from **Settings**.

### Set up the rig (once)

1. **Rig → Boxes**: **Add box** for each box and pick its **Bound board**. Boxes go by number, never by
   USB port.
2. **Rig → Wiring**: check each channel's pin against the box, and confirm.
3. **Settings**: choose the **Data directory**, and a **Backup directory** on another drive.
4. **Task**: save a task. **Cohorts**: create a cohort and add its animals.

## Develop

You need Node.js 24.15+, Python 3.12+ and `arduino-cli` on `PATH`.

```bash
arduino-cli core update-index && arduino-cli core install arduino:avr
npm install
python3 -m venv sidecar/.venv && sidecar/.venv/bin/pip install -e "sidecar[dev]"
# Windows: python -m venv sidecar\.venv; sidecar\.venv\Scripts\pip.exe install -e "sidecar[dev]"
```

| Command | What it does |
|---|---|
| `npm start` | Runs the full app |
| `cd sidecar && .venv/bin/python -m tests.sim --data-dir ../.sim` | Runs the sidecar on six simulated boxes; with `npm run dev`, the app in a browser |
| `npm run check:all` | Runs everything CI runs on Linux |
| `npm run gen:protocol` | Regenerates the wire protocol from `protocol/schema/` |
| `npm run package:electron` | Builds the installer into `release/` |

| Folder | What is in it |
|---|---|
| `sidecar/ephymeris_sidecar/<feature>/` | Hardware, storage and analysis, with its tests |
| `src/features/<feature>/` | The screen for the same feature |
| `protocol/schema/<feature>.py` | The commands and events between the two |
| `firmware/` | The box library and the task sketches |
| `electron/` | The desktop shell and the updater |

**Publishing a release updates every lab PC.** A pushed `v*` tag only drafts one.

## License

Ephymeris is open source under the [MIT License](LICENSE): you may use, change and share it, keeping
the copyright notice. The Arduino CLI and Google interface definitions in `sidecar/proto/`, and the code
generated from them, stay under their own Apache 2.0 license.
