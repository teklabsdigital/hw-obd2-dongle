# Bluetooth OBD-II dongle (CAN / CAN FD)

This is an open hardware design for a small dongle. It plugs into a vehicle's OBD-II port and connects the vehicle's CAN bus to a phone app over Bluetooth. It uses an ESP32 module for Bluetooth, an MCP2518FD CAN FD controller with a TCAN3414 transceiver, and a buck converter built around the LM5163 regulator that runs from 12 V or 24 V vehicle power. An AI assistant (Claude Code) generated the schematic, the 4-layer board and the manufacturing files with Python scripts. A human engineer directed it and reviewed the results.

> **Status: design only. Never built. Nothing simulated or tested.**
>
> - An AI assistant drew this design. A human engineer directed it and made the key decisions.
> - No board has been made. No circuit has been simulated. Nothing has been measured on a bench.
> - Every number in the design is a hand calculation from datasheet values.
> - There is no firmware in this repository.
> - **Do not plug a board made from these files into a vehicle only because this repository says the design is correct.** A fault on the CAN bus or the battery line can affect a vehicle's systems. Build it, test it on a bench supply and a test CAN bus, and check it yourself first.

![3D render of the board, angled view](docs/images/3d_angled.png)

## Why this project exists

The main goal was to find out how well an AI assistant can do schematic and PCB design. We wanted to see a real design taken from a written brief to files a factory could make. The dongle is a useful, realistic test case: it has a buck converter, automotive protection, a radio module and a fast data bus.

The full write-up is in [docs/AI_EVALUATION.md](docs/AI_EVALUATION.md). It covers what went well, what the AI did poorly, what the human had to supply, and what we would do differently. [docs/PROCESS.md](docs/PROCESS.md) describes the process that was actually followed, stage by stage, from brief to JLCPCB files.

## Key specifications

These come from the schematic's own quality-control (QC) report, page 3 of the schematic (text in `scripts/qc_report.py`), and the bill of materials. They are design targets, not measurements. In these documents, "regulator" means the LM5163 chip (U1), and "buck converter" means U1 with its inductor and capacitors.

| Item | Value |
|---|---|
| Vehicle side | CAN and CAN FD (ISO 15765-4). No K-line, no J1850. |
| Phone side | Bluetooth Classic serial port (SPP). BLE is also available in firmware. Wi-Fi must stay off. |
| Radio and processor | Espressif ESP32-MINI-1-H4 module (U2) |
| CAN | Microchip MCP2518FD controller on SPI (U4), TI TCAN3414 transceiver (U5), Abracon 40 MHz oscillator (Y1), switched off by default |
| Bus safety | A TX_INH line and a 74LVC1G32 gate (U6) block transmit while the processor is in reset. There is no 120 ohm termination, because the dongle is a short branch on a bus that already has termination at both ends. |
| Supply | 12 V and 24 V vehicles that have central load-dump suppression (the vehicle limits the voltage spike that happens when the battery is disconnected while the engine runs). Buck converter with the TI LM5163 regulator (U1), 100 V rated, 0.5 A, 3.3 V output, 700 kHz. |
| Protection | 2 A fuse (F1), 58 V TVS diode clamping at 93.6 V (D2), reverse-polarity diode (D1), input EMI filter (L2, C2, about 45 dB at 700 kHz), CAN ESD diode (D8) |
| Under-voltage lockout | On at 7.5 to 8.2 V, off at 6.2 to 7.0 V (worst case) |
| Sleep current | About 55 to 60 microamps typical, up to about 100 (estimate) |
| Temperature | Treat as -40 to 85 C |
| Board | 50 x 36 mm, 4 layers (JLCPCB JLC04161H-7628, 1.6 mm), all parts on the top side |
| Parts | 84 parts. 81 can be fitted by JLCPCB; the three pin headers are hand-soldered. |
| Connectors | Bench header J1: 5-pin 2.54 mm header (battery, ground, ground, CAN-L, CAN-H). This is a bench version of the board, so the J1962 plug for the vehicle is not fitted yet. J2: 10-pin 1.27 mm JTAG. J3: 5-pin 1.27 mm UART for programming. |
| User interface | Four LEDs (CAN, link, Bluetooth, power) and a PAIR button. On this bench board they are not yet at the outer end (see Known limits). |

## Pictures

| | |
|---|---|
| ![Top, 3D](docs/images/3d_top.png) | ![Buck converter close-up](docs/images/3d_converter.png) |
| Top side (3D render) | Buck converter close-up (3D render) |
| ![Schematic page 1](docs/images/schematic_p1.png) | |
| Schematic, page 1 | |

The full schematic is in [docs/images/schematic.pdf](docs/images/schematic.pdf). It has three pages, also available as images:

1. [The circuit](docs/images/schematic_p1.png): power, processor and Bluetooth, debug, CAN FD.
2. [An overview in plain English](docs/images/schematic_p2.png): what each part does, start-up timing, sleep and wake.
3. [The QC report](docs/images/schematic_p3.png): what was checked, known limits, what is not verified, and what firmware must do.

The 3D models of the ESP32 module and the two inductors are simple blocks. They are not manufacturer models.

## How it works: generated, not drawn

Nobody drew this design by hand in KiCad. Python scripts in `scripts/` write every design file into `hardware/`, and the scripts are the real source:

| Script | Writes |
|---|---|
| `scripts/gen_obd.py` | The schematic (3 pages), using the text in `scripts/overview.py` and `scripts/qc_report.py` |
| `scripts/gen_pcb.py` | The board: rules, placement, planes, routing, silkscreen labels, then KiCad's design-rule check (DRC) |
| `scripts/gen_fab.py` | The JLCPCB files in `hardware/jlcpcb/`: a Gerber and drill zip, BOM and placement files. It refuses to run if DRC reports a problem. |
| `scripts/project_settings.py` | The whole KiCad project file (`hardware/obd2_dongle.kicad_pro`): KiCad's defaults from `scripts/kicad_pro_defaults.json`, with the root sheet, ERC settings, board rules and net classes on top. It also holds the title-block text. `gen_obd.py` and `gen_pcb.py` call it. |
| `build.py` | Runs the whole chain in order: schematic, ERC, netlist, BOM, board, JLCPCB files |

To change the design, change a script and run it again. Do not edit the `.kicad_sch` or `.kicad_pcb` files in KiCad: the next run overwrites them. To look at the design in KiCad, open `hardware/obd2_dongle.kicad_pro`. The project file is generated too. KiCad rewrites it whenever the project is open, but every build writes the whole file again from the scripts. So a setting you change in KiCad is lost at the next build. To keep a setting, put it in `scripts/project_settings.py`.

`gen_pcb.py` routes the board with a grid router written in C. Rewriting the router from Python to C cut a full route of this board from 16 to 38 minutes to about 11 to 17 seconds. On the same inputs the C router gives the same routes as the Python one. The router is its own repository: [teklabsdigital/hw-gridrouter](https://github.com/teklabsdigital/hw-gridrouter).

The generated files (schematic, board, Gerbers, BOM) are committed. You can look at the design without building anything.

## Requirements

- **KiCad 10.0.x.** The design was made with 10.0.8. The scripts use KiCad's command-line tool (`kicad-cli`), its bundled Python with the `pcbnew` module, and its footprint, symbol and 3D-model libraries.
- **Python 3.** `build.py` and `scripts/gen_obd.py` need only the standard library. `gen_pcb.py` and `gen_fab.py` must run in a Python that can import KiCad's `pcbnew` module, normally KiCad's own Python. `build.py` finds it for you.
- **A C compiler** for the router: `cc` on macOS and Linux; on Windows MSVC `cl`, MinGW-w64 `gcc` or LLVM `clang`. The router's README has the details.
- **The router repository**, cloned next to this one in a folder named `router`, or anywhere else with the environment variable `GRIDROUTER_PATH` pointing to it.

`scripts/kicad_env.py` finds KiCad. For each location it uses the first of: this project's environment variable, KiCad's own variable (`KICAD10_FOOTPRINT_DIR`, `KICAD10_SYMBOL_DIR`, `KICAD10_3DMODEL_DIR`) if set, and the normal KiCad 10 install location for your system. Run `python3 scripts/kicad_env.py` to see what it found.

| Variable | Meaning |
|---|---|
| `KICAD_CLI` | Path to `kicad-cli` |
| `KICAD_FOOTPRINT_DIR` | KiCad's footprint library folder |
| `KICAD_SYMBOL_DIR` | KiCad's symbol library folder |
| `KICAD_3DMODEL_DIR` | KiCad's 3D model folder |
| `KICAD_PYTHON` | A Python that can import `pcbnew` (read by `build.py` only) |

**Platforms.** Only macOS has actually been used. Windows and Linux are untested.

## How to rebuild

```sh
git clone https://github.com/teklabsdigital/hw-gridrouter router
git clone https://github.com/teklabsdigital/hw-obd2-dongle
cd hw-obd2-dongle
```

The router must sit beside the dongle in a folder named `router`, which is why the first command names the folder. To keep the router somewhere else, set `GRIDROUTER_PATH` to its folder instead.

Then check that KiCad is found, and build:

```sh
python3 scripts/kicad_env.py
python3 build.py
```

Run these from the repository root. `build.py` also works from any other folder. It writes everything into `hardware/`. It runs six stages in this order: `sch`, `erc`, `netlist`, `bom`, `board`, `fab`. To run only some of them, name them, for example `python3 build.py board fab`. They still run in that order. The `board` and `fab` stages need `pcbnew`. If the Python you started cannot import it, `build.py` runs those two stages with KiCad's own Python, or with `KICAD_PYTHON` if you set it.

These commands have only been run on macOS. On Windows and Linux they are untested:

- **Windows (untested).** If `python3` is not found, use `python` or `py`. The board stage compiles the router's DLL, so a C compiler (`cl`, `gcc` or `clang`) must be on `PATH` for that run: run the build from an x64 Native Tools Command Prompt, or build `gridrouter.dll` first and set `GRIDROUTER_LIB` to it. Commands in these documents written as `VAR=value command` are for macOS and Linux shells; the router's README shows the PowerShell form. `scripts/kicad_env.py` looks for KiCad in `%ProgramFiles%\KiCad\10.0`, and for KiCad's Python at `bin\python.exe` there.
- **Linux (untested).** `scripts/kicad_env.py` looks for `kicad-cli` on `PATH` and for the libraries in `/usr/share/kicad` or `/usr/local/share/kicad`. The Python that can import `pcbnew` is usually the system `/usr/bin/python3` that your distribution's KiCad package installed it for.

A good run prints:

- "ERC: 0 violations".
- DRC: 0 violations, 0 unconnected items.
- 11 schematic-parity notes for J1. These are expected: bench header J1 has no pads for the J1962 pins it does not carry. `scripts/drc_check.py` defines them. If there is any other parity item, `gen_fab.py` refuses to write files and the build stops.
- "layout checks: all passed".
- JLCPCB files: 13 Gerber and drill files in the zip; 81 parts in 44 BOM lines; J1, J2 and J3 not fitted. The fab step reports the board as 50.10 x 36.10 mm: the 50 x 36 mm outline is drawn with a 0.1 mm line, and KiCad measures to the outside of the line.
- "done: sch erc netlist bom board fab".

The build is repeatable byte for byte: two full runs give identical files. So after a change, `git diff` should show only the differences you meant to make. This holds on one operating system; it has not been checked across operating systems. `.gitattributes` keeps the files in `hardware/` byte-exact on checkout (no line-ending changes).

On the Apple Silicon Mac used for the design, a full build took about 39 seconds. On macOS KiCad also prints a "Fontconfig error: Cannot load default config file" and a wxApp assert message during the build. Both are harmless.

The pictures in `docs/images/` are not part of the build. `python3 tools/render_images.py` makes them, using only `kicad-cli`. The PNG copies of the schematic pages are made only on macOS. The 3D renders use KiCad's `--quality user` setting, so they depend on the 3D-viewer settings of the computer that runs the script.

If KiCad has the schematic or board open while you rebuild, close it and reopen it without saving. If you save from KiCad, you overwrite generated files with KiCad's version of them.

## Folder layout

| Path | What it is |
|---|---|
| `build.py` | Runs the whole chain |
| `README.md`, `CLAUDE.md` | This file; instructions for AI assistants working on this project |
| `LICENSE`, `LICENSE-HARDWARE`, `LICENSE-DOCS` | The three licences (see below) |
| **`scripts/`** | **The generators** |
| `scripts/gen_obd.py`, `scripts/overview.py`, `scripts/qc_report.py`, `scripts/symlib.py` | Schematic generator and the text of its pages 2 and 3; `symlib.py` copies symbols from KiCad's libraries |
| `scripts/gen_pcb.py` | Board generator and router driver |
| `scripts/gen_fab.py` | JLCPCB file generator |
| `scripts/project_settings.py` | Design rules, net classes, ERC settings and title-block text; writes the KiCad project file |
| `scripts/kicad_pro_defaults.json` | KiCad's defaults for the parts of the project file this project does not set |
| `scripts/kicad_env.py` | Finds KiCad on this computer |
| `scripts/drc_check.py` | Decides what counts as a clean DRC (the 11 expected J1 notes) |
| **`hardware/`** | **The KiCad project. Everything here is generated.** |
| `hardware/obd2_dongle.kicad_pro` | KiCad project, the file to open in KiCad (written whole by `project_settings.py` on every build) |
| `hardware/obd2_dongle.kicad_sch`, `hardware/overview.kicad_sch`, `hardware/qc_report.kicad_sch` | Schematic pages |
| `hardware/obd2_dongle.kicad_pcb`, `hardware/obd2_dongle.kicad_dru` | Board and its custom design rules |
| `hardware/obd2_dongle.net` | Netlist exported from the schematic |
| `hardware/obd2_dongle.kicad_sym`, `hardware/obd2_dongle.pretty/`, `hardware/obd2_dongle.3dshapes/` | Project symbols, footprints and block 3D models |
| `hardware/fp-lib-table`, `hardware/sym-lib-table` | KiCad library tables for the project symbols and footprints |
| `hardware/obd2_dongle_bom.csv` | Full bill of materials with manufacturer and supplier part numbers |
| `hardware/jlcpcb/` | Gerber zip, BOM and placement files for JLCPCB |
| **`tools/`** | `pdftext.swift` and `pdfpage.swift` (macOS only: PDF to text and PDF page to PNG); `render_images.py` (makes the pictures in `docs/images/`) |
| **`datasheets/`** | Manufacturer datasheets and text extracts. See [datasheets/README.md](datasheets/README.md). |
| **`docs/`** | The AI evaluation ([AI_EVALUATION.md](docs/AI_EVALUATION.md)), the process description ([PROCESS.md](docs/PROCESS.md)) and `images/` |

A build also writes `hardware/DRC.json`, the last design-rule report. It is not committed. The 22 committed files under `hardware/` are 11 at the top level, 4 in `jlcpcb/`, 4 footprints in `obd2_dongle.pretty/` and 3 models in `obd2_dongle.3dshapes/`.

The repository is 99 files and about 42 MB. The datasheets are about 35 MB of that, and the images about 4 MB.

## Known limits, and what to check on the first boards

The full list is in the QC report (page 3 of the schematic). [docs/PROCESS.md](docs/PROCESS.md#hand-off-to-the-build) ends with the same items as a numbered list for the first boards and the firmware. The main points:

- **Load dump.** The design relies on the vehicle's central load-dump suppression. An unsuppressed load dump destroys D2.
- **Small TVS margin.** D2 clamps at 93.6 V and U1 is rated 100 V.
- **Power budget.** The regulator gives 0.5 A. Bluetooth plus CAN peaks at about 0.25 to 0.33 A. Wi-Fi does not fit.
- **No ride-through.** The dongle does not keep running through a supply drop. It restarts when the engine is started in the cold and on any short power loss.
- **Footprints.** The land patterns for U2, L1, L2 and Y1 come from datasheets. They have not been checked against real parts.
- **Clearance.** Battery-side copper and the CAN wires keep 0.4 mm from other copper. We chose this figure. It is not taken from a named standard.
- **Grade.** Most parts are commercial grade, not AEC-Q qualified.
- **LEDs and PAIR button not at the outer end.** The owner asked for the power, link and Bluetooth-pairing LEDs and the PAIR button to be "on the end facing out", so that they can be seen and reached while the dongle is plugged in. This bench board does not do that: D4 and D5 sit near the middle of the board, D3 and D6 about 5 to 7 mm from an edge, and SW1 near a corner. It waits for the enclosure version.
- **Things to measure on the first boards:** buck converter stability, ripple and start-up; lockout thresholds; heat; EMC and transient immunity; the oscillator start-up; TX_INH after every kind of reset; the SPI clock edge on a scope.

## Ordering from JLCPCB

The `hardware/jlcpcb/` folder holds:

- `obd2_dongle_gerbers.zip`: copper, mask, paste, silkscreen, outline and drill files. JLCPCB takes the zip.
- `bom_jlcpcb.csv` and `cpl_jlcpcb.csv`: bill of materials and placement for assembly.
- `not_fitted_by_jlcpcb.csv`: the parts you fit yourself (J1, J2, J3).

Use a 4-layer, 1.6 mm board with the JLC04161H-7628 stack-up.

Before you order:

- **Rotations.** The rotations are KiCad's own and have not been checked. JLCPCB's reel orientation differs for some packages. Check every part in JLCPCB's placement preview.
- **Stock.** Stock was checked at LCSC on 2026-11-22. JLCPCB assembly stock was not confirmed. On that date LCSC had no stock of the 100 nF 0603 (C14663) or the 10 uF 0805 (C95841). The oscillator (Y1) was in short supply.
- **Gerbers.** The Gerbers have not been opened in a Gerber viewer. Look at them before you pay.

## Licences

The repository uses three licences. Each covers only the files listed here.

- **MIT** ([LICENSE](LICENSE)): `build.py`, everything in `scripts/` and `tools/`, and the repository settings files (`.gitignore`, `.gitattributes`).
- **CERN-OHL-P-2.0** ([LICENSE-HARDWARE](LICENSE-HARDWARE)): everything in `hardware/`, and the images in `docs/images/`.
- **CC BY 4.0** ([LICENSE-DOCS](LICENSE-DOCS)): the written documents: `README.md`, `CLAUDE.md`, `docs/*.md` and `datasheets/README.md`.
- **No licence** for the datasheets in `datasheets/`. They belong to their manufacturers. See [datasheets/README.md](datasheets/README.md).

The schematic and board title blocks give the revision as "A (not built)" and read: "Circuit design copyright 2026 Trevor Attema, Teklabs Digital".

## AI assistants

If you use an AI coding assistant on this project, point it at [CLAUDE.md](CLAUDE.md) first. It holds the working rules, the build and check routine, the decisions already made and the known traps.
