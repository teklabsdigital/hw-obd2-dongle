# Bluetooth LE OBD-II dongle (CAN / CAN FD)

This is an open hardware design, with firmware, for a small dongle that connects a vehicle's CAN bus to a phone app over Bluetooth LE. It is built around one Espressif ESP32-C5 chip, which holds the processor, the Bluetooth LE radio and the CAN FD controller, with a printed antenna on the board. A TI TCAN3414 transceiver drives the bus, and a buck converter built around the TI LM5163 regulator runs the board from 12 V or 24 V vehicle power. An AI assistant (Claude Code) generated the schematic, the 4-layer board and the manufacturing files with Python scripts. A human engineer directed it, made the decisions and adjusted the layout by hand where needed.

> **Status: built, and it works. It is still being tested.**
>
> - The first board of this design works. With the firmware in this repository, a phone app reads a real vehicle through it.
> - On the bench it answered 40,000 requests in a row over Bluetooth LE and CAN without a wrong answer. The first board held its Bluetooth link at 25 m.
> - **One board and one vehicle so far.** Not measured yet: current in sleep, waking on a real vehicle's traffic, 24 V, heat, EMC, transients, and CAN FD with another device. The firmware's test record is in [firmware/obd2_dongle/EXIT_REPORT.md](firmware/obd2_dongle/EXIT_REPORT.md).
> - An AI assistant drew the design and wrote the firmware. A human engineer directed it and made the key decisions. Most numbers in the design are still hand calculations from datasheet values; only the input stage was simulated.
> - The last layout review left points open (see [Known limits](#known-limits-and-what-to-check-on-the-first-boards)).
> - **Do not plug a board made from these files into a vehicle only because ours worked.** A fault on the CAN bus or the battery line can affect a vehicle's systems. Test your board on a bench supply and a test CAN bus first.

**To use it:** the firmware is on the [Releases page](https://github.com/teklabsdigital/hw-obd2-dongle/releases), and [firmware/obd2_dongle/README.md](firmware/obd2_dongle/README.md) says how to install it, pair a phone and read a car.

![3D render of the board, angled view](docs/images/3d_angled.png)

The first version of this board (an ESP32-MINI-1 module with an external CAN FD controller on a 50 x 36 mm bench board) is in the git history under the tag `v1-esp32-mini`.

## Why this project exists

The main goal was to find out how well an AI assistant can do schematic and PCB design. We wanted to see a real design taken from a written brief to files a factory could make, and then to a working device. It is open source so that others can study it, build it and change it. The dongle is a useful, realistic test case: it has a buck converter, automotive protection, a 2.4 GHz radio with a printed antenna and a fast data bus.

The write-up of the first version is in [docs/AI_EVALUATION.md](docs/AI_EVALUATION.md): what went well, what the AI did poorly, what the human had to supply. [docs/PROCESS.md](docs/PROCESS.md) describes the process followed for that version, stage by stage. Both are history: they describe the first board, not this one.

## What it does

- **Vehicle side:** CAN (ISO 15765-4) at 250 and 500 kbit/s, with 11-bit and 29-bit IDs; the firmware finds the right one by itself. The hardware is designed for CAN FD too, with data up to 5 Mbit/s; the firmware tolerates CAN FD traffic but does not send it yet. No K-line, no J1850.
- **Phone side:** Bluetooth LE only. The dongle speaks the ELM327 commands that many car apps use. A phone must be paired with the PAIR button, and the link is encrypted. There is no Bluetooth Classic serial port (SPP), so apps that speak only SPP will not connect. Wi-Fi does not fit the power budget and is not used.
- **Supply:** 12 V and 24 V vehicles that have central load-dump suppression (the vehicle limits the voltage spike that happens when the battery is disconnected while the engine runs).
- **Sleep:** it sleeps within about 3 minutes of the engine stopping, even if an app keeps asking.
- **User interface:** four LEDs along the top edge (power, CAN, link, pairing) and a PAIR button pressed from the top face.
- **Debug:** the chip's built-in USB serial and JTAG port on a 3-pin 1.27 mm header, and a 5-pin 1.27 mm UART header.

## Main parts

From the bill of materials (`hardware/obd2_dongle_bom.csv`) and the notes on schematic pages 1 and 2. The ratings are design figures, not measurements.

| Ref | Part | Role |
|---|---|---|
| U2 | Espressif ESP32-C5HF4 (QFN-48, bare chip) | Processor, Bluetooth LE radio and the CAN FD controller inside the chip, routed to the transceiver through the chip's GPIO matrix |
| AE1 | Printed antenna (copper on the board) | Espressif's ESP32-C5-MINI-1 antenna shape, in the top-right corner, with a match network at each end of a 50 ohm line |
| Y1 | YXC X322548MSB4SI, 48 MHz crystal | Clock for U2 |
| U5 | TI TCAN3414 | CAN FD transceiver. Standby (listen only) by default. |
| D8 | Nexperia PESD2CANFD36UT-Q | ESD protection on CAN-H and CAN-L |
| U1, L1 | TI LM5163 with a 22 uH inductor | Buck converter: 3.3 V, up to 0.5 A, 700 kHz, input rated to 100 V |
| F1, D2, D1, D12 | Bel 0680L 1 A fuse; SMDJ58CA TVS diode (clamps at 93.6 V); S1M reverse-polarity diode; PMEG10010ELR clamp diode | Input protection |
| L2, C2, R3 | Murata 4.7 uH, 1 uF 100 V, 1 ohm | Input filter for the 700 kHz switching noise (in the AM band) |
| U3 | TI TLV803S | Supply supervisor: holds U2 in reset until 3.3 V is good |
| D3 to D6, SW1 | Red, yellow, blue and green 0603 LEDs; C&K PTS810 button | CAN, link, pairing and power LEDs; PAIR button |
| J1 | 8-pin 2.54 mm right-angle header on a castellated edge | Vehicle connection (pin 1 battery, 2 ground, 7 CAN-H, 8 CAN-L; 3, 5 and 6 not connected; 4 is the key, no pad) |
| J3, J4 | Harwin 1.27 mm headers, 5-pin and 3-pin | UART, and USB serial / JTAG |

The board connects to the OBD-II plug through J1. The plug sits on a separate daughter board that is not part of this design. J1's pads run to the board edge as plated half-holes, so the board can be soldered edge-on to that daughter board. The right-angle header is for bench testing.

There are 98 parts in the schematic. One of them, the antenna, is board copper. 7 positions are not fitted, kept as options: two antenna tuning capacitors, two USB capacitors, a supply capacitor and two ESD parts.

## The board

| Item | Value |
|---|---|
| Size | 45.7 x 31.6 mm, with two locating notches in the long edges and a corner cut away below the antenna |
| Layers | 4. Top: parts and signals. Layer 2: ground plane. Layer 3: 3.3 V plane. Bottom: signals, licence text and logos. |
| Stack-up | JLCPCB JLC04101H-7628 (standard), 1.0 mm ordered, finished thickness 1.02 mm ±10 %, 1 oz outer and 0.5 oz inner copper |
| Controlled impedance | Specified from JLCPCB's impedance calculator: RF line 50 ohm coplanar, 0.3487 mm track with 0.508 mm gaps; CAN-H / CAN-L 120 ohm differential, 0.1969 mm tracks 0.3988 mm apart; both on the top layer over the ground plane. As routed, the RF line is 0.3487 mm with two short necks, and its gap is under 0.508 mm only at the ESP32-C5's pins and at two match parts' ground pads. The CAN lines are 0.1969 mm wide but run as two single lines 1.06 to 2.32 mm apart, not as a coupled pair. Details in [docs/STACKUP.md](docs/STACKUP.md). Not checked with a field solver. |
| Clearance | Battery-side copper and the CAN wires keep 0.4 mm from other copper |
| Parts | All on the top side. JLCPCB assembles 87 of them; J1, J3 and J4 are soldered by hand. |
| Routing | About 602 mm of track in 723 segments, 122 vias. CAN-H, CAN-L, the transmit line between U2 and U5, the RF line and the crystal lines have no vias. The receive line has two, which the engineer placed by hand. |
| Antenna | In the top-right corner. Following Espressif's hardware design guidelines, the board is cut away below the antenna, and ground vias stitch the copper beside it. |

## Pictures

| | |
|---|---|
| ![Top, 3D](docs/images/3d_top.png) | ![Bottom, 3D](docs/images/3d_bottom.png) |
| Top side (3D render). J1 on the left, the antenna top right. | Bottom side: licence text, open hardware logo and the castellated J1 edge |
| ![Radio close-up](docs/images/3d_rf.png) | ![Schematic page 1](docs/images/schematic_p1.png) |
| The radio corner: the ESP32-C5 (U2), its crystal, the RF match parts and the printed antenna | Schematic, page 1 |

The full schematic is in [docs/images/schematic.pdf](docs/images/schematic.pdf). It has four pages, also available as images:

1. [The circuit](docs/images/schematic_p1.png): power, processor, RF, CAN FD, debug and user interface.
2. [An overview in plain English](docs/images/schematic_p2.png): what each part does, start-up timing, sleep and wake.
3. [The QC report](docs/images/schematic_p3.png): what was checked, known limits, what is not verified.
4. [Firmware duties](docs/images/schematic_p4.png): what firmware must and can do with this hardware, built from [firmware/README.md](firmware/README.md).

The 3D models are not all the real parts. The two inductors are simple blocks drawn by the generator. The ESP32-C5 and the fuse use stock KiCad models of a similar size (a 6 x 6 mm QFN-48 and a 2512 chip body). Parts that are not fitted are not shown.

## How it was made: generated, not drawn

Python scripts in `scripts/` write every design file into `hardware/`, and the scripts are the real source:

| Script | Writes |
|---|---|
| `scripts/gen_obd.py` | The schematic (4 pages), using the text in `scripts/overview.py`, `scripts/qc_report.py` and `scripts/firmware_page.py` |
| `scripts/gen_pcb.py` | The board: stack-up, rules, outline, footprints, placement, planes, routing, silkscreen, then KiCad's design-rule check (DRC) and its own layout and silkscreen checks |
| `scripts/gen_fab.py` | The JLCPCB files in `hardware/jlcpcb/`: Gerber and drill zip, BOM, placement file, not-fitted list, assembly drawing and order notes. It refuses to run if DRC reports a problem it does not expect. |
| `scripts/project_settings.py` | The whole KiCad project file (`hardware/obd2_dongle.kicad_pro`): KiCad's defaults from `scripts/kicad_pro_defaults.json`, with the root sheet, ERC settings, board rules, the pre-defined track widths and via sizes, and the net classes (Default, Power, CAN bus, RF, Supply) on top. It also holds the title-block text. |
| `build.py` | Runs the whole chain in order: schematic, ERC, netlist, BOM, board, JLCPCB files |

The AI assistant worked as a coordinator. It handed each unit of work (a datasheet reading, a schematic change, a placement, a review) to a separate worker agent and checked the reports. The human engineer made the decisions.

Most of the layout is the scripts' work, but not all of it. The engineer adjusted the part placement by hand in KiCad, edited tracks round the ESP32-C5 and on about 20 other nets, and drew the bottom silkscreen. Each time a worker then read the changes back into `gen_pcb.py`: placement as positions, the hand-drawn tracks as fixed copper, the silkscreen as text and shapes. The generator then rebuilt the board, and `scripts/board_compare.py` compared it with the engineer's saved board item by item, ignoring only IDs, item order and zone fills. So the scripts are still the source, and the board can be rebuilt from them.

`gen_pcb.py` routes everything that is not fixed copper with a grid router written in C. The router is its own repository: [teklabsdigital/hw-gridrouter](https://github.com/teklabsdigital/hw-gridrouter).

To change the design, change a script and run it again. Do not edit the `.kicad_sch` or `.kicad_pcb` files in KiCad: the next run overwrites them. To look at the design in KiCad, open `hardware/obd2_dongle.kicad_pro`. The project file is generated too. KiCad rewrites it whenever the project is open, but every build writes the whole file again from the scripts. So a setting you change in KiCad is lost at the next build. To keep a setting, put it in `scripts/project_settings.py`.

The generated files (schematic, board, Gerbers, BOM) are committed. You can look at the design without building anything.

## Requirements

- **KiCad 10.0.x.** The design was made with 10.0.8. The scripts use KiCad's command-line tool (`kicad-cli`), its bundled Python with the `pcbnew` module, and its footprint, symbol and 3D-model libraries.
- **Python 3.** The design was made with Python 3.13 and KiCad's bundled Python 3.9. `build.py` and `scripts/gen_obd.py` need only the standard library; nothing is installed with pip. `gen_pcb.py` and `gen_fab.py` must run in a Python that can import KiCad's `pcbnew` module, normally KiCad's own Python. `build.py` finds it for you.
- **The fonts Arial and Arial Black.** The bottom silkscreen text uses them, and the board build stops if they are missing. macOS has both.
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
- **Linux (untested).** `scripts/kicad_env.py` looks for `kicad-cli` on `PATH` and for the libraries in `/usr/share/kicad` or `/usr/local/share/kicad`. The Python that can import `pcbnew` is usually the system `/usr/bin/python3` that your distribution's KiCad package installed it for. Arial and Arial Black may need installing.

A good run prints:

- "ERC: 0 violations".
- DRC: 0 unconnected items, and only the expected items, which `scripts/drc_check.py` lists by name:
  - one schematic-parity note for J1 pin 4. Pin 4 is the key and has no pad on purpose;
  - six silkscreen items on the bottom: three Arial texts (the licence line, the open hardware caption and the repository link with the copyright) have strokes thinner than JLCPCB's 0.15 mm line in places, and the logo, the caption and the link are partly clipped by the solder mask openings. The owner accepted these and will judge the print on the first boards;
  - three items from the engineer's hand edits, kept on purpose: two silkscreen outlines 0.105 and 0.120 mm apart (the rule is 0.15 mm), and the two vias on the CAN receive line.
- "stack-up check: matches JLC04101H-7628", "layout checks: all passed" and "silk checks: all passed".
- JLCPCB files: 13 Gerber and drill files in the zip; 87 parts in 53 BOM lines; 11 positions not fitted by JLCPCB (the antenna, 7 not-fitted parts, J1, J3, J4); "read-back check: counts as EXPECTED".
- "done: sch erc netlist bom board fab".

If there is any other DRC or parity item, `gen_fab.py` refuses to write files and the build stops.

The build is repeatable byte for byte: two full runs give identical files. So after a change, `git diff` should show only the differences you meant to make. This holds on one operating system; it has not been checked across operating systems. `.gitattributes` keeps the files in `hardware/` byte-exact on checkout (no line-ending changes).

On macOS KiCad also prints a "Fontconfig error: Cannot load default config file" message during the build. It is harmless.

The pictures in `docs/images/` are not part of the build. `python3 tools/render_images.py` makes them, using only `kicad-cli`. The PNG copies of the schematic pages are made only on macOS. The 3D renders use KiCad's `--quality user` setting, so they depend on the 3D-viewer settings of the computer that runs the script.

If KiCad has the schematic or board open while you rebuild, close it and reopen it without saving. If you save from KiCad, you overwrite generated files with KiCad's version of them.

## Folder layout

| Path | What it is |
|---|---|
| `build.py` | Runs the whole chain |
| `README.md`, `CLAUDE.md` | This file; instructions for AI assistants working on this project |
| `LICENSE`, `LICENSE-HARDWARE`, `LICENSE-DOCS` | The three licences (see below) |
| **`scripts/`** | **The generators** |
| `scripts/gen_obd.py`, `scripts/overview.py`, `scripts/qc_report.py`, `scripts/firmware_page.py`, `scripts/symlib.py` | Schematic generator and the text of its pages 2, 3 and 4; `symlib.py` copies symbols from KiCad's libraries |
| `scripts/gen_pcb.py` | Board generator and router driver |
| `scripts/gen_fab.py` | JLCPCB file generator |
| `scripts/project_settings.py` | Design rules, net classes, ERC settings and title-block text; writes the KiCad project file |
| `scripts/kicad_pro_defaults.json` | KiCad's defaults for the parts of the project file this project does not set |
| `scripts/kicad_env.py` | Finds KiCad on this computer |
| `scripts/drc_check.py` | Decides what counts as a clean DRC (the J1 pin-4 note and the nine accepted items), and checks the board's stack-up against the calculator record |
| `scripts/board_compare.py` | Compares two boards item by item; used to show that the rebuilt board matches the engineer's hand edits |
| **`hardware/`** | **The KiCad project. Everything here is generated.** |
| `hardware/obd2_dongle.kicad_pro` | KiCad project, the file to open in KiCad (written whole by `project_settings.py` on every build) |
| `hardware/obd2_dongle.kicad_sch`, `hardware/overview.kicad_sch`, `hardware/qc_report.kicad_sch`, `hardware/firmware.kicad_sch` | Schematic pages 1 to 4 |
| `hardware/obd2_dongle.kicad_pcb`, `hardware/obd2_dongle.kicad_dru` | Board and its custom design rules |
| `hardware/obd2_dongle.net` | Netlist exported from the schematic |
| `hardware/obd2_dongle.kicad_sym`, `hardware/obd2_dongle.pretty/`, `hardware/obd2_dongle.3dshapes/` | Project symbols, footprints (ESP32-C5, antenna, J1, fuse, inductors) and the inductors' block 3D models |
| `hardware/fp-lib-table`, `hardware/sym-lib-table` | KiCad library tables for the project symbols and footprints |
| `hardware/obd2_dongle_bom.csv` | Full bill of materials with manufacturer and supplier part numbers |
| `hardware/obd2_dongle_bom_lcsc.csv` | The parts order for LCSC, for one board |
| `hardware/bom/ibom.html` | Interactive parts list and placement map, for assembly by hand. Open it in a browser |
| `hardware/jlcpcb/` | Gerber zip, BOM, placement and not-fitted files, assembly drawing and order notes for JLCPCB |
| **`firmware/`** | **The firmware** |
| `firmware/obd2_dongle/` | The dongle's firmware, its tests, design and test record. Start with its [README](firmware/obd2_dongle/README.md) |
| `firmware/board_diagnostics/`, `firmware/bluetooth_diagnostics/`, `firmware/can_diagnostics/` | Small programs to test a new board |
| `firmware/fw.sh` | Builds and flashes any of them |
| `firmware/README.md` | [The firmware duties](firmware/README.md): what this hardware asks of any firmware, written before there was one. Schematic page 4 is built from it |
| **`sim/`** | The input-stage simulation: circuit, stand-in part models, scenarios and plots |
| **`tools/`** | `pdftext.swift` and `pdfpage.swift` (macOS only: PDF to text and PDF page to PNG); `render_images.py` (makes the pictures in `docs/images/`) |
| **`datasheets/`** | Manufacturer datasheets, JLCPCB pages and text extracts. See [datasheets/README.md](datasheets/README.md). |
| **`docs/`** | The stack-up and impedance figures ([STACKUP.md](docs/STACKUP.md)); the AI evaluation ([AI_EVALUATION.md](docs/AI_EVALUATION.md)) and process description ([PROCESS.md](docs/PROCESS.md)) of the first version, and `images/` |

A build also writes `hardware/DRC.json`, the last design-rule report. It is not committed.

## Known limits, and what to check on the first boards

The full list is in the QC report (page 3 of the schematic). The main points:

- **Load dump.** The design relies on the vehicle's central load-dump suppression. An unsuppressed load dump destroys D2.
- **Small TVS margin.** D2 clamps at 93.6 V and U1 is rated 100 V.
- **Power budget.** The regulator gives 0.5 A. The hand-calculated load is 0.404 A with Bluetooth LE at 20 dBm, so firmware must cap the transmit power. Wi-Fi does not fit. Our firmware caps it at 9 dBm.
- **No ride-through.** The dongle restarts when the engine is started and on any short power loss. This was seen on a real vehicle.
- **Antenna and RF match.** The printed antenna is copied from Espressif's module, and the match values are the maker's starting values. Nothing was simulated. The first board, with the match not tuned, held its link to a phone at 25 m. The match itself has not been measured. Espressif asks for 15 mm of clearance round the antenna inside a housing; an OBD-II dongle shell cannot give that.
- **Crystal.** Its stability over -40 to 85 C is wider than the chip asks for. The carrier frequency must be measured hot and cold.
- **Open points from the last layout review.** No finding was rated as stopping the board working or likely to fail in the field. The buck converter points it raised were fixed afterwards (the converter was laid out again to the LM5163 layout guide). These points were not yet fixed or accepted when the files were made:
  - the crystal and one of its capacitors sit close to the antenna copper (about 2.5 mm and 1.3 mm), and the clock tracks are not fully guarded by ground;
  - the transceiver's decoupling capacitor and the CAN ESD diode's ground each have one via per connection;
  - the ESP32-C5's analog supply tracks are narrower than its maker asks, and some of its decoupling capacitors are 2 to 3.6 mm from their pins;
  - the USB pair is not routed as a 90 ohm pair (it is for bench debug);
  - the 3.3 V plane, not ground, is under the RF line and the crystal on layer 3;
  - the ESP32-C5's 0.20 mm wide pads against JLCPCB's 0.25 mm minimum.
- **Kept on purpose:** the footprint of the not-fitted ESD part D9 leaves a stub of about 4 mm on the RF line; it is tuned out with the match parts on the bench.
- **Clearance.** Battery-side copper and the CAN wires keep 0.4 mm from other copper. We chose this figure. It is not taken from a named standard.
- **Grade.** Most parts are commercial grade, not AEC-Q qualified.
- **Things to measure on the first boards:** buck converter stability, ripple and start-up; lockout thresholds; heat; EMC and transient immunity; radio range and the antenna match; the crystal frequency; the wake from sleep on CAN traffic.

## Ordering from JLCPCB

`hardware/jlcpcb/` holds the Gerber zip, the BOM and placement files for assembly, the list of parts JLCPCB does not fit, an assembly drawing for the bench, and the order notes. Read [hardware/jlcpcb/ORDER_NOTES.md](hardware/jlcpcb/ORDER_NOTES.md) before you order. In short:

- **Stack-up.** 4 layers, 1.0 mm, stack-up JLC04101H-7628.
- **Impedance control is optional** and costs extra. If you want it, the order notes give the figures to ask for, on the RF line only (the CAN lines are not a coupled pair). The first boards can be made without it, with the antenna match tuned on the bench.
- **Castellated holes: Yes** for J1's seven half-holes.
- **Assembly.** Standard PCBA, not Economic: Economic takes no castellated holes. Standard PCBA's smallest single board is 70 x 70 mm, so the board must be ordered as a panel. The panel is not part of these files.
- **Small holes.** The ESP32-C5 and the antenna use 0.20 mm holes with 0.45 mm pads. Check which via option the order form needs.
- **Rotations.** The rotations are KiCad's own and have not been checked. Check every part in JLCPCB's placement preview.
- **Gerbers.** The export settings follow JLCPCB's KiCad guide from memory. Open the Gerbers in a viewer before you pay.

## Licences

The repository uses three licences. Each covers only the files listed here.

- **MIT** ([LICENSE](LICENSE)): `build.py`, everything in `scripts/` and `tools/`, the programs in `firmware/`, and the repository settings files (`.gitignore`, `.gitattributes`).
- **CERN-OHL-P-2.0** ([LICENSE-HARDWARE](LICENSE-HARDWARE)): everything in `hardware/`, the images in `docs/images/`, and everything in `sim/` (the simulation is part of the hardware design), unless a file says otherwise. The board's bottom silkscreen names this licence.
- **CC BY 4.0** ([LICENSE-DOCS](LICENSE-DOCS)): the written documents: `README.md`, `CLAUDE.md`, `docs/*.md`, the `.md` files in `firmware/` and `datasheets/README.md`.
- The compiled firmware on the Releases page also holds Espressif's ESP-IDF, Apache NimBLE, FreeRTOS and Espressif's closed radio libraries, each under its own licence. The texts come with each release.
- **No licence** for the datasheets in `datasheets/`. They belong to their manufacturers. See [datasheets/README.md](datasheets/README.md).

The schematic and the board files still say "not built": they were made before the first board was. Their title blocks read: "Circuit design copyright 2026 Trevor Attema, Teklabs Digital".

## AI assistants

If you use an AI coding assistant on this project, point it at [CLAUDE.md](CLAUDE.md) first. It holds the working rules, the build and check routine, the decisions already made and the known traps.
