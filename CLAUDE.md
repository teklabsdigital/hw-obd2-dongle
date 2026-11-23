# CLAUDE.md: instructions for AI assistants

Read this first. It is written for an AI assistant that resumes this project on another computer, with no memory of earlier sessions.

Also read:

- `README.md`: what the device is.
- `docs/PROCESS.md`: how the design was made, stage by stage.
- `docs/AI_EVALUATION.md`: what went wrong before. Its lesson IDs (L01, L02, ...) are used below.

## What this project is, and its state

This is a Bluetooth OBD-II dongle for CAN and CAN FD. The main parts:

- ESP32-MINI-1-H4 module (U2) for Bluetooth;
- MCP2518FD CAN FD controller on SPI (U4);
- TCAN3414 transceiver (U5);
- LM5163 regulator (U1) in a 3.3 V buck converter. In these documents "regulator" means the chip and "buck converter" means U1 with its inductor and capacitors;
- a 74LVC1G32 gate (U6) that blocks transmit during reset;
- a 40 MHz Abracon oscillator (Y1).

The board is 50 x 36 mm, 4 layers, all parts on top. This is a **bench version**: bench header J1 is a 5-pin 2.54 mm header (battery, GND, GND, CAN-L, CAN-H). The J1962 plug for the vehicle comes with the enclosure version. The board gets redesigned when an enclosure is chosen.

State:

- Schematic, board and JLCPCB files are complete and pass KiCad's checks.
- **Nothing has been built, simulated or bench-tested.** There is no firmware.
- The project was an experiment in AI-driven hardware design. A human engineer makes the decisions.

## Golden rules

1. **Generators only.** The scripts in `scripts/` write every design file, all of them into `hardware/`:
   - `scripts/gen_obd.py` writes the schematic;
   - `scripts/gen_pcb.py` writes the board;
   - `scripts/gen_fab.py` writes the JLCPCB files into `hardware/jlcpcb/`;
   - `build.py` (in the repository root) runs them, and the `kicad-cli` steps between them, in order.

   Never edit anything in `hardware/` by hand: the `.kicad_sch`, `.kicad_pcb`, `.kicad_pro`, `.kicad_dru` and `.net` files, `obd2_dongle.pretty/` or `obd2_dongle.3dshapes/`. Change the script and run it again.

   The build owns the whole project file `hardware/obd2_dongle.kicad_pro`. `write_project()` in `project_settings.py` ignores the file on disk. It loads `scripts/kicad_pro_defaults.json` (KiCad's editor defaults and the other sections this project does not set), puts its own values on top, and writes the file in KiCad's own saved form (sorted keys, two-space indent). Its own values are the root sheet, the ERC severities and pin map, the board rules and severities, and the Default, Power and "CAN bus" net classes. `gen_obd.py` calls it before ERC. `gen_pcb.py` calls it after saving the board and again after the DRC re-pour. `gen_fab.py` runs `gen_pcb.py --stage project` before its check. The result is the same bytes whether the build starts from the committed file, from a file KiCad saved, or from no file. A setting changed in the KiCad editors is overwritten by the next build. Any project setting the design depends on belongs in `project_settings.py` or `kicad_pro_defaults.json` (L21).

   The title-block text (title, revision "A (not built)", company and copyright line) is also kept in `project_settings.py` as constants. `gen_obd.py` uses them for the schematic and `gen_pcb.py` for the board.
2. **Never save from the KiCad editor.** If KiCad has the schematic or board open while you regenerate, tell the user to close it and reopen without saving. KiCad rewrites the project file and can change the rules (L08).
3. **Verify after every change** (see "What verified means" below) before you tell the user a change is done. Make checks assert in code where you can. Looking at a render is not a check (L01).
4. **Say plainly what is unverified.** Nothing gets simulated or bench-tested. Every number is a hand calculation from datasheet values.
5. **Datasheet values from `datasheets/`, never from memory.** The same goes for web links. If a value cannot be traced to a file or a fetched page, mark it as unverified in the code or in the text of the overview page (page 2) or the quality-control (QC) report (page 3) (L04).
6. **Cost matters at all times.** Get the user's approval before choosing a more expensive part.
7. **Parts policy:**
   - prefer TI parts, and common low-cost passives made by many manufacturers, with standard E12/E24 values;
   - avoid 0402;
   - choose name-brand parts that JLCPCB can assemble;
   - every part needs `Manufacturer`, `MPN`, `Supplier` and `Supplier PN` fields (Supplier "LCSC" with a C-number, or a distributor);
   - check stock and price when you choose the part (L06);
   - check any part change against the system requirements it touches, such as CAN FD speed or voltage rating (L10).
8. **Respect blocked websites.** If a site refuses a download, use another legitimate source (for example LCSC's datasheet link) or ask the user. Never disguise a request, for example with a fake browser User-Agent (L09). Send only generic part numbers and keywords to outside services.
9. **Do not change the schematic and board in the same step without asking.** The user has said: "Don't update the board until schematic is done." A full `python3 build.py` always regenerates the board too. For schematic-only work run `python3 build.py sch erc netlist bom`.
10. **Version pinning: the owner's standing policy for any tool or package added to this project.** Ask the user before you install anything. Choose a version released at least 30 days earlier. Pin the exact version (no `^` or `~` ranges, no "latest"). Turn off auto-update. Never run blanket upgrade commands. Today the project needs only KiCad 10.0.x, Python 3 and a C compiler.
11. **Keep the text of pages 2 and 3 current** (the overview page and the QC report). When parts are added or removed, designators shift. Re-check every designator and every status claim in `scripts/overview.py` and `scripts/qc_report.py` against the latest tool output (L15, L22). Update `REVIEW_DATE` in `scripts/qc_report.py` when you review. It is also the date stamped into the Gerber, drill and zip files, so changing it changes those files.
12. **Every diff must be explained.** Two full `build.py` runs give byte-identical files, on the same operating system (not checked across operating systems). `.gitattributes` keeps `hardware/` byte-exact on checkout. After a change, `git diff` must show only the differences you intended. An unexpected difference is a finding: report it to the user, do not commit over it (L24). The repeatability comes from name-based UUIDs in `gen_obd.py`, a seeded KiCad ID generator in `gen_pcb.py`, the netlist date blanked by `build.py`, and Gerber, drill and zip dates set from `REVIEW_DATE` in `gen_fab.py`. One caveat: earlier, a single extra point in a zone fill was seen once between two runs. It did not recur. If it does, report it.

## Build routine

Run from the repository root (`build.py` also works from any folder):

```sh
python3 scripts/kicad_env.py      # where KiCad was found
python3 build.py                  # all stages: sch erc netlist bom board fab
python3 build.py board fab        # only these stages (always in the order above)
python3 tools/render_images.py    # the README pictures in docs/images/ (not part of the build)
```

- `build.py` runs the `board` and `fab` stages with a Python that can import `pcbnew`: the one you started if it can, else `$KICAD_PYTHON`, else KiCad's own Python.
- `scripts/kicad_env.py` is the only place KiCad's locations are looked up. For each it takes the first of: `KICAD_CLI`, `KICAD_FOOTPRINT_DIR`, `KICAD_SYMBOL_DIR`, `KICAD_3DMODEL_DIR`; KiCad's own `KICAD10_*_DIR` variables; the default KiCad 10 install location for the OS.
- The `netlist` stage strips the absolute path and the export time that KiCad writes into the netlist, so no machine path is committed and the file is repeatable.
- The router must be cloned as `router` beside this repository (`../router` from the root), or `GRIDROUTER_PATH` must point to it.
- `gen_pcb.py` treats the folder of the output board as the project folder (see "Known traps").

The individual steps, if you need them (`$KC` is kicad-cli, `$KPY` is a Python with `pcbnew`):

```sh
python3 scripts/gen_obd.py hardware/obd2_dongle.kicad_sch
$KC sch erc --severity-all -o erc.rpt hardware/obd2_dongle.kicad_sch     # expect "Found 0 violations"
python3 build.py netlist
$KPY scripts/gen_pcb.py hardware/obd2_dongle.net hardware/obd2_dongle.kicad_pcb   # [--stage rules|place|route|project]
$KPY scripts/gen_fab.py hardware/obd2_dongle.kicad_pcb                            # output: hardware/jlcpcb/
python3 scripts/symlib.py Device:R                                                # print a KiCad symbol's pins
```

Export the netlist with `python3 build.py netlist`, not with a raw `kicad-cli sch export netlist`: only `build.py` strips the absolute path and the export time.

Only macOS has been used. Windows and Linux are untested.

### What "verified" means

| Check | Expected |
|---|---|
| ERC | `build.py`: "ERC: 0 violations" (it stops on any violation, warnings included) |
| Netlist read-back | Print each changed net with its pins and compare with the intent |
| Board DRC (run by `gen_pcb.py`, written to `hardware/DRC.json`, not committed) | 0 violations, 0 unconnected items |
| Schematic parity | Only the **11 expected notes** "No pad found for pin N" on J1 (bench header J1 has no pads for the J1962 pins it does not carry). `scripts/drc_check.py` defines these. Anything else is a real mismatch. |
| `check_layout()` | "layout checks: all passed" |
| `gen_fab.py` | Runs to the end: 13 Gerber and drill files, 81 parts in 44 BOM lines, J1 to J3 not fitted. It refuses if DRC reports a violation, an unconnected item or any parity item other than the 11 expected J1 notes. |
| Visual | Render the changed area and look for overlapping text. The user cares about label alignment. |
| `git diff` | Only the differences you intended (golden rule 12) |

### Typical change: a resistor value

For example, R5 (249k, part of the under-voltage lockout):

1. In `scripts/gen_obd.py`, find the part's `place(...)` call, for example `place("Device:R", "R", "249k", 68, 25.5, ...)`. The value is the third argument. Designators come from the order of the `place()` calls, so a new value does not renumber parts. Moving, adding or removing a call does.
2. The BOM fields come from `PARTS`, looked up by value, for example `"249k": yageo_r("249K", "C137763")`. An entry holds manufacturer, MPN, datasheet link, supplier and supplier part number. `yageo_r(code, lcsc)` makes a Yageo 0603 1 % entry. If the new value has no entry, add one with a real LCSC number, and check its stock and price (rule 7).
3. Resistors are 0603 unless their value is in `RES_FP` (for example `"140k"` is 1206). A new footprint changes the board too.
4. Search `scripts/gen_obd.py` for the old value. It may also appear in `text(...)` notes on the sheet (for example "UVLO 1M / 249k ..."). Search `scripts/qc_report.py` and `scripts/overview.py` too, and redo any calculation that uses the value.
5. Run `python3 build.py sch erc netlist bom`. Check ERC and the changed nets. When the user agrees, run `python3 build.py` for the board and the JLCPCB files.
6. Expect `git diff` to show `hardware/obd2_dongle.kicad_sch`, `hardware/obd2_dongle.net` and `hardware/obd2_dongle_bom.csv`, plus `hardware/qc_report.kicad_sch` or `hardware/overview.kicad_sch` if their text changed. After the full build, also `hardware/obd2_dongle.kicad_pcb` (value and part-number fields) and `hardware/jlcpcb/bom_jlcpcb.csv`. With the same footprint, placement and routing should not change. If tracks, `cpl_jlcpcb.csv` or the Gerber zip change, find out why before you go on.

Last known figures: 84 parts, about 984 mm of track, 774 track segments, 125 vias, routed in about 11 to 17 seconds; 53 of 84 silkscreen designators placed; a full `build.py` run about 39 seconds on an Apple Silicon Mac. Large changes in these numbers deserve a look.

## Where things are

| File | Role |
|---|---|
| `build.py` | Runs every stage in order; strips the machine path and export time from the netlist; exports the full BOM `hardware/obd2_dongle_bom.csv` |
| `scripts/gen_obd.py` | Schematic generator. Uses 2.54 mm grid units. It has a PARTS table (manufacturer, MPN, links, supplier), custom symbols (`make_symbol`) and the on-sheet notes. |
| `scripts/symlib.py` | Copies symbols and pin positions out of KiCad's symbol libraries |
| `scripts/project_settings.py` | Plain Python, no `pcbnew`. Holds `RULES` (JLCPCB limits), `CLEAR` / `CLEAR_PWR`, `TRACK` / `TRACK_PWR`, `VIA_DIA` / `VIA_DRILL`, `POWER_NETS`, `BUS_NETS`, the ERC severities and pin map, the title-block constants (`TITLE`, `REVISION`, `COMPANY`, `COPYRIGHT`), and `write_project()`, which writes the whole `.kicad_pro`. |
| `scripts/kicad_pro_defaults.json` | Everything in the `.kicad_pro` that this project does not set (KiCad's editor defaults and similar). `write_project()` starts from it. |
| `scripts/overview.py`, `scripts/qc_report.py` | Text of schematic pages 2 and 3. No double quotes in the text. |
| `scripts/gen_pcb.py` | Board generator (see below) |
| `scripts/gen_fab.py` | JLCPCB Gerber zip, BOM, CPL, not-fitted list, into `hardware/jlcpcb/` |
| `scripts/kicad_env.py` | The only place KiCad's locations are looked up (environment variables, then default install paths) |
| `scripts/drc_check.py` | What counts as a clean DRC report: the 11 expected J1 parity notes. Used by `gen_pcb.py` and `gen_fab.py`. |
| `hardware/` | The KiCad project, all generated. Open `hardware/obd2_dongle.kicad_pro` in KiCad to look, never to save. |
| `datasheets/` | PDFs and `.txt` extracts, named by designator. See `datasheets/README.md`. |
| `tools/` | `pdftext.swift` and `pdfpage.swift` (macOS only: PDF text and page images); `render_images.py` (the pictures in `docs/images/`) |
| `docs/` | `AI_EVALUATION.md`, `PROCESS.md`, `images/` |

In `gen_pcb.py`, read the current file for exact names. These are worth knowing:

- **Rules:** `RULES`, `CLEAR` / `CLEAR_PWR` (0.15 / 0.40 mm), `TRACK` / `TRACK_PWR` (0.2 / 0.5 mm), `POWER_NETS` and `BUS_NETS` are imported from `project_settings.py`; change them there. `NO_VIA_NETS` and `DATA_NETS` are defined in `gen_pcb.py`.
- **Placement:** `PLACE` and `P()` (part positions), `MODULES` (functional blocks).
- **Buck converter area:**
  - `BUCK_AREA` and `SW_AREA` (no copper under the switch node on some layers);
  - `ISLAND`, `ISLAND_PADS`, `ISLAND_BLOCKS` (the single-point ground island of the buck converter);
  - `OUT_FILL`, `CAP_FILL` (+3V3 copper at the inductor and the output capacitors);
  - `ZONE_PADS` (pads the router leaves to these zones).
- **Planes and vias:** `TOP_FILL` (outer ground fill outline), `SOLID_GND` (ground pads without thermal spokes), `EXTRA_VIAS` (hand-placed vias), `ANT_X` (antenna keep-out).
- **3D models:** `STOCK_MODEL` (substitute models), `write_models()` (block models).
- **Functions:**
  - `write_footprints()`: U2, L1, L2 and bench header J1;
  - `setup_board()`, `write_dru()`: stack-up and custom rules (`write_project()` is in `project_settings.py`);
  - `place_all()`;
  - `add_planes()`;
  - `make_router()`, `route_all()`: inside it, `widen()` / `unwiden()` keep 0.4 mm around battery and bus nets;
  - `prune()`, `check_layout()`, `run_drc()`, `report()`, `place_labels()`.
- **Debug switches** (environment variables): `GEN_PCB_TRACE`, `GEN_PCB_STRICT`, `GEN_PCB_RIPS`, `GEN_PCB_WW`, `GEN_PCB_DIAG`, `GEN_PCB_VIA`, `GEN_PCB_BUDGET`, `GEN_PCB_POLISH`, `GEN_PCB_NOPRUNE`, and three that are on by default (set to `0` to turn off):
  - `GEN_PCB_BUSPX`: route CANH / CANL with the extra 0.4 mm battery-side clearance. Off routes them at normal clearance, for debugging only.
  - `GEN_PCB_CENTRE`: tracks start and end at the pad centre, so neighbouring pads join with a straight line, not a Z.
  - `GEN_PCB_REFINE`: after routing, lift each net in turn, route it again in several ways, and keep the new route only if it has fewer vias or less track.

## Decisions already made, and why

The user made these decisions. Do not reopen them without a reason.

- **Bluetooth Classic serial port (SPP).** Most OBD apps use SPP. BLE is also available.
- **CAN and CAN FD only.** No K-line.
- **12 V and 24 V vehicles** with central load-dump suppression (the vehicle limits the voltage spike that happens when the battery is disconnected while the engine runs): LM5163 (100 V) and SMDJ58CA TVS.
- **F1 stays.** The TVS stays the MDD part; Littelfuse 3.0SMCJ58CA is a drop-in alternate.
- **Input EMI filter fitted.** 700 kHz is in the AM band.
- **40 MHz oscillator, not a crystal.** 40 MHz is needed for full CAN FD speed. A 20 MHz part was rejected for this reason.
- **4 layers** with an inner ground plane (In1) and a +3V3 plane (In2). Layer cost is not a concern.
- **Debug headers are through-hole 1.27 mm** (J2 JTAG, J3 UART) for plug-in jumpers. No pogo pads, no Tag-Connect.
- **Bench board first** (bench header J1). Redesign when an enclosure is chosen. The user asked for the power, link and Bluetooth-pairing LEDs and the PAIR button to be "on the end facing out", visible and reachable when plugged in. The bench board does not do this yet; the enclosure version must.
- **Routing guidelines.** They are preferences, not hard rules: "my rules are guidelines... they mostly work, but sometimes need to be bent". Say where you bend them (L14).
  - Power path first, without creating ground islands.
  - Keep the switching area isolated; keep loops small.
  - Data next (SPI, CAN), longest first.
  - Layer 1 horizontal, layer 4 vertical.
  - CAN signal paths without vias where possible.
  - Plane vias may sit under parts.
  - The inner power plane may carry short link tracks, as long as they create no islands. This is allowed but not yet used: the router only uses the two outer layers.
- **Single-point ground for the buck converter** (LM5163 datasheet 7.4.1). C3, C4, C9, C10, U1's GND pin and thermal pad share one top-layer ground island. It meets the ground plane only at the eight vias under U1. Feedback, on-time and enable grounds go to the plane on their own vias.
- **0.4 mm clearance** for battery-side copper and for CANH/CANL. The user said the CAN clearance "must be compliant". **The 0.4 mm figure was chosen for this design. It is not tied to a named standard** (IPC-2221 or a vehicle maker's rule). This is an open question.
- **CAN path has no vias** (CANH, CANL, CAN_TX, CAN_TXD, CAN_RX).
- **No series resistors on SPI.** The clock is about 17 MHz and the tracks are under 30 mm. Firmware sets the drive strength of IO18 (SCK) and IO23 (MOSI) low. The SPI pull resistors stay.
- **No 120 ohm termination.** The dongle is a short branch on a bus that already has termination at both ends.

## Known traps

- **Two fill engines.** KiCad's Python zone filler ignores the custom rules in `.kicad_dru`. So `run_drc()` re-pours with `kicad-cli pcb drc --refill-zones --save-board`. Never trust a fill made only by the Python filler (L19).
- **Failed plane drops.** If a plane connection fails to drop, GND gets routed as an ordinary net and the board fills with ground tracks (hundreds of mm). Fix the drop; do not accept the result.
- **The KiCad editor changes the board.** Saving the board from the editor changes it (labels, text sizes, rules). `gen_fab.py` then refuses. Regenerate instead.
- **KiCad rewrites the project file** (`.kicad_pro`) while it is open. During publication prep an open KiCad silently loosened rule severities and dropped a net class. Now every build writes the whole file again from `project_settings.py` and `kicad_pro_defaults.json`, so such changes do not survive a build. `gen_pcb.py --stage project` does only this step, and `gen_fab.py` runs it first. The flip side: a setting changed in the editor is lost at the next build. Close KiCad before a build, and check the project file in any diff.
- **Test runs into other folders.** `gen_pcb.py` writes everything else it makes (footprint library, 3D models, `fp-lib-table`, rule file, project file, `DRC.json`) into the folder of the output board. A test run into a scratch folder therefore leaves `hardware/` alone, but a run into `hardware/` overwrites `hardware/DRC.json`.
- **Designators renumber** when parts are added. Check the notes.
- **The U1 footprint** in KiCad 10's library names a 3D model file that does not exist. `STOCK_MODEL` maps it, and the Abracon oscillator, to existing models.
- **3D renders depend on the machine.** `tools/render_images.py` uses `--quality user`, so the pictures follow the KiCad 3D-viewer settings of whoever runs it. Expect small differences in the PNGs between machines.
- **KiCad's Python** (3.9 on macOS) has no numpy. Use the standard library only.
- **Square thumbnails.** macOS `qlmanage` makes square thumbnails, so wide pages get cut off. For full pages, export a PDF and render it with `tools/pdfpage.swift`.
- **Long router runs.** If routing seems stuck, `GEN_PCB_TRACE=1` prints progress and `GEN_PCB_BUDGET` sets a time limit. macOS has no `timeout` command.

## Open questions and unverified items

Open:

- Which standard defines "compliant" for the 0.4 mm clearance.
- Whether D8's via in pad is acceptable (it may wick solder).
- Inner-plane link tracks (for example for the long EN net, about 82 mm with 8 vias) are not done.
- LEDs and PAIR button at the outer end (waits for the enclosure version).
- Still open from the QC report: the J1962 plug and enclosure; the sleep and wake strategy; automotive-grade parts; K-line (not fitted).

Unverified:

- Footprints for U2, L1, L2 and Y1, against real parts.
- PTH ring limit 0.15 mm and the ISO 7637-2 / 16750-2 pulse levels (from memory).
- JLCPCB assembly stock and CPL rotations.
- The Gerbers were never opened in a viewer.
- ESP32 deep-sleep pull behaviour on IO5, IO18, IO19 and IO23.
- Datasheet graphs (never read).
- No datasheets in the folder for C9, C10, D7, the resistors and most capacitors.
- The full "not verified" list is section 5 of `scripts/qc_report.py`.

## How to read datasheets

- Each PDF in `datasheets/` has a `.txt` extract next to it, made with `swift tools/pdftext.swift in.pdf out.txt` (macOS PDFKit). Search the `.txt` files with grep.
- Your file reader may not open PDFs. On macOS, `swift tools/pdfpage.swift in.pdf <page> out.png [scale]` renders a page you can look at. Use it for drawings, land patterns and image-only PDFs.
- Text extracts lose graphs and drawings. Derating, pulse and DC-bias curves have never been read (L03). If a decision depends on a graph, render the page and read it.
- Name new files `<designator>_<part>.pdf` and `.txt`, and add them to `datasheets/README.md`.
