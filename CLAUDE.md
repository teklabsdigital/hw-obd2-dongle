# CLAUDE.md: instructions for AI assistants

Read this first. It is written for an AI assistant that resumes this project on another computer, with no memory of earlier sessions.

Also read:

- `README.md`: what the device is.
- `docs/PROCESS.md`: how the first board was made, stage by stage.
- `docs/AI_EVALUATION.md`: what went wrong on the first board. Its lesson IDs (L01, L02, ...) are used below.
- `firmware/README.md`: the firmware duties, the one live list of what firmware must and can do with this hardware. Firmware work and later firmware changes go there.
- The author keeps a private `design/` folder (working state, standing rules, decisions DC-nnn, reports BR-nn-nn) that is not published. If it is present on your computer, read its status, user-rules and decisions files; where a DC- entry and this file disagree, the DC- entry wins; say so to the user. If it is absent, the DC-, BR-, DS- and FD- numbers in this repository are references to those records only.

## What this project is, and its state

This is a Bluetooth LE OBD-II dongle for CAN and CAN FD. It is the second board: a redesign around the ESP32-C5. The first board (ESP32-MINI-1-H4 module, MCP2518FD CAN FD controller, 50 x 36 mm bench board) is in the git history under the tag `v1-esp32-mini`. `docs/PROCESS.md` and `docs/AI_EVALUATION.md` describe that first board.

The main parts:

- ESP32-C5HF4 bare chip (U2, QFN-48) for the processor, Bluetooth LE and the CAN FD controller inside the chip (through the GPIO matrix: CAN_TX on GPIO8, CAN_RX on GPIO0);
- a printed antenna (AE1, board copper, Espressif's ESP32-C5-MINI-1 shape) in the top-right corner, with a match network at each end of a 50 ohm line;
- a 48 MHz crystal (Y1, YXC X322548MSB4SI);
- TCAN3414 transceiver (U5), standby by default; PESD2CANFD36UT-Q ESD diode (D8);
- LM5163 regulator (U1) in a 3.3 V buck converter. In these documents "regulator" means the chip and "buck converter" means U1 with its inductor and capacitors;
- TLV803S supervisor (U3) on CHIP_PU;
- input protection: fuse F1 (Bel 0680L, 1 A), TVS D2 (SMDJ58CA), reverse-polarity diode D1, clamp diode D12, EMI filter L2 / C2 / R3;
- four LEDs (D6 power, D3 CAN, D4 link, D5 pairing) and the PAIR button SW1;
- J1, an 8-pin 2.54 mm right-angle header on a castellated edge, to a daughter board that holds the J1962 plug (a separate design); J3 UART and J4 USB Serial/JTAG, 1.27 mm through-hole headers.

There is no MCP2518FD, no 40 MHz oscillator, no 74LVC1G32 gate (U6) and no JTAG header J2 any more. Designators of removed parts are not used again; new parts got numbers above the old highest.

The board is 45.7 x 31.6 mm, the user's measured enclosure outline, with two locating notches and the corner below the antenna cut away. It has 4 layers on JLCPCB's JLC04101H-7628 stack-up (1.0 mm ordered, 1.02 mm ±10 % finished): L1 top, In1 ground plane, In2 +3V3 plane, L4 bottom. All parts are on the top. This is the enclosure board; there is no bench board first.

State:

- Schematic (4 pages), board and JLCPCB files are complete and pass KiCad's checks, with the accepted items listed under "What verified means".
- **The first board is built and works** (December 2026), on the bench and on a real vehicle. Only the input stage was simulated (`sim/input/`). The firmware is in `firmware/obd2_dongle/`: read its `README.md`, `DESIGN.md` and `EXIT_REPORT.md`. The duties it was built from are in `firmware/README.md`.
- The schematic's and the board's own texts still say "not built". The board file holds the user's move of the OSHW logo and its caption, which is **not yet read back** into `gen_pcb.py`: a board build now would undo it (golden rule 1).
- The last layout review (BR-02-74) found no point of severity 1 or 2. Its buck converter points were fixed by the re-layout BR-02-81 (DC-227); the rest of its severity 3 points are listed under "Open questions".
- The user's two rounds of KiCad edits (DC-231) are read back into `gen_pcb.py`; the board in `hardware/` is the generator's.
- The project is an experiment in AI-driven hardware design. A human engineer makes the decisions.

## Golden rules

1. **Generators only.** The scripts in `scripts/` write every design file, all of them into `hardware/`:
   - `scripts/gen_obd.py` writes the schematic;
   - `scripts/gen_pcb.py` writes the board;
   - `scripts/gen_fab.py` writes the JLCPCB files into `hardware/jlcpcb/`;
   - `build.py` (in the repository root) runs them, and the `kicad-cli` steps between them, in order.

   Never edit anything in `hardware/` by hand: the `.kicad_sch`, `.kicad_pcb`, `.kicad_pro`, `.kicad_dru` and `.net` files, `obd2_dongle.pretty/` or `obd2_dongle.3dshapes/`. Change the script and run it again.

   When the user edits the board in KiCad on purpose (placement, a few tracks, silkscreen), a worker reads every change back into `gen_pcb.py` (positions into the placement table, tracks as fixed copper in `U2_FIXED`, silkscreen into `SILK_TEXTS` and its neighbours), rebuilds, and shows that the rebuilt board matches. Until then the board file is hand-owned. Never overwrite a hand edit that has not been read back.

   The routine: commit the user's board as saved first. Then build into a scratch folder and compare the scratch board with the user's committed board by meaning, with `python3 scripts/board_compare.py <user's board> <scratch board>` (it ignores UUIDs, item order and zone fills; exit 1 lists every difference; `--self-test` plants faults). The read-back is done when it reports 0 differences, or only differences you name and explain (for example track ends that `check_pad_snap()` moves to pad centres). Only then rebuild into `hardware/`.

   The build owns the whole project file `hardware/obd2_dongle.kicad_pro`. `write_project()` in `project_settings.py` ignores the file on disk. It loads `scripts/kicad_pro_defaults.json` (KiCad's editor defaults and the other sections this project does not set), puts its own values on top, and writes the file in KiCad's own saved form (sorted keys, two-space indent). Its own values are the root sheet, the ERC severities and pin map, the board rules and severities, the pre-defined track widths and via sizes (every size the board uses, plus each net class's), and the Default, Power, "CAN bus", RF and Supply net classes. `gen_obd.py` calls it before ERC. `gen_pcb.py` calls it after saving the board and again after the DRC re-pour. `gen_fab.py` runs `gen_pcb.py --stage project` before its check. The result is the same bytes whether the build starts from the committed file, from a file KiCad saved, or from no file. A setting changed in the KiCad editors is overwritten by the next build. Any project setting the design depends on belongs in `project_settings.py` or `kicad_pro_defaults.json` (L21).

   The title-block text (title, revision "A (not built)", company and copyright line) is also kept in `project_settings.py` as constants. `gen_obd.py` uses them for the schematic and `gen_pcb.py` for the board.
2. **Never save from the KiCad editor.** If KiCad has the schematic or board open while you regenerate, tell the user to close it and reopen without saving. KiCad rewrites the project file and can change the rules (L08). Look for KiCad lock files (`~*.lck`) in `hardware/` before every build.
3. **Verify after every change** (see "What verified means" below) before you tell the user a change is done. Make checks assert in code where you can. Looking at a render is not a check (L01).
4. **Say plainly what is unverified.** What was measured on the first board is in `firmware/obd2_dongle/EXIT_REPORT.md`. Every other number is a hand calculation from datasheet values, apart from the input-stage simulation.
5. **Datasheet values from `datasheets/`, never from memory.** The same goes for web links. If a value cannot be traced to a file or a fetched page, mark it as unverified in the code or in the text of the overview page (page 2) or the quality-control (QC) report (page 3) (L04).
6. **Cost matters at all times.** Get the user's approval before choosing a more expensive part.
7. **Parts policy:**
   - prefer TI parts, and common low-cost passives made by many manufacturers, with standard E12/E24 values;
   - 0603 and larger; "0402 only if we cant get 0603 to fit" (the user's words). The RF match and RF supply filter parts the chip maker names may be 0402. No 0201;
   - choose name-brand parts that JLCPCB can assemble;
   - every part needs `Manufacturer`, `MPN`, `Supplier` and `Supplier PN` fields (Supplier "LCSC" with a C-number, or a distributor);
   - check stock and price when you choose the part (L06);
   - check any part change against the system requirements it touches, such as CAN FD speed or voltage rating (L10).
8. **Respect blocked websites.** If a site refuses a download, use another legitimate source (for example LCSC's datasheet link) or ask the user. Never disguise a request, for example with a fake browser User-Agent (L09). Send only generic part numbers and keywords to outside services.
9. **Do not change the schematic and board in the same step without asking.** The user has said: "Don't update the board until schematic is done." A full `python3 build.py` always regenerates the board too. For schematic-only work run `python3 build.py sch erc netlist bom`.
10. **Version pinning: the owner's standing policy for any tool or package added to this project.** Ask the user before you install anything. Choose a version released at least 30 days earlier. Pin the exact version (no `^` or `~` ranges, no "latest"). Turn off auto-update. Never run blanket upgrade commands. Today the project needs only KiCad 10.0.x, Python 3, a C compiler, and the fonts Arial and Arial Black (on macOS already).
11. **Keep the text of pages 2, 3 and 4 current** (the overview page, the QC report and the firmware duties). When parts are added or removed, designators shift. Re-check every designator and every status claim in `scripts/overview.py` and `scripts/qc_report.py` against the latest tool output (L15, L22). Page 4 is built by `scripts/firmware_page.py` from `firmware/README.md` at every schematic build: change that file, not the page. The public build reads nothing in `design/`. Update `REVIEW_DATE` in `scripts/qc_report.py` when you review. It is also the date stamped into the Gerber, drill and zip files, so changing it changes those files.
12. **Every diff must be explained.** Two full `build.py` runs give byte-identical files, on the same operating system (not checked across operating systems). `.gitattributes` keeps `hardware/` byte-exact on checkout. After a change, `git diff` must show only the differences you intended. An unexpected difference is a finding: report it to the user, do not commit over it (L24). The repeatability comes from name-based UUIDs in `gen_obd.py`, a seeded KiCad ID generator in `gen_pcb.py`, the netlist date blanked by `build.py`, and Gerber, drill and zip dates set from `REVIEW_DATE` in `gen_fab.py`. One caveat: on the first board, a single extra point in a zone fill was seen once between two runs. It did not recur. If it does, report it.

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
- `tools/render_images.py` writes `3d_angled.png`, `3d_top.png`, `3d_bottom.png`, `3d_rf.png`, `schematic.pdf` and one `schematic_pN.png` per sheet. It stops if the PDF's page count differs from the schematic's sheet count, and deletes page PNGs that have no page any more.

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
| Board DRC (run by `gen_pcb.py`, written to `hardware/DRC.json`, not committed) | 0 unconnected items. Violations: only the 9 accepted by name in `ACCEPTED` in `scripts/drc_check.py`: 3 `text_thickness` and 3 `silk_over_copper` on the user's bottom silkscreen (the Arial licence line, the "open hardware" caption, the repository link and copyright, and the OSHW logo clipped by the mask; DC-222, DC-228); 2 `silk_overlap` (R11/R37 0.105 mm, R20/R21 0.120 mm, the user's placement) and 1 `too_many_vias` (the user's two vias on CAN_RX) (DC-231). An accepted item that is no longer reported is also a failure. |
| Schematic parity | Only one note: "No pad found for pin 4 in schematic" on J1. Pin 4 is the key and has no pad on purpose. Anything else is a real mismatch. |
| `check_layout()` | "layout checks: all passed" (U1 input capacitor distance, U1 thermal vias, planes in one piece, the converter ground island, and on the poured board the RF corner) |
| `check_rf_thin()` | Part of "layout checks": every RF series piece at least `RF_TRACK` (0.3487 mm) except the two named necks at 0.3058 mm (U2 pin 42, inside AE1's feed pad) |
| `check_pad_snap()` | "pad snap: ... 0 problems": every track end on a pad sits on the pad centre, except the pads in `PAD_SNAP_ACCEPTED` in `gen_pcb.py` (AE1.1 and AE1.2, held off by the antenna keep-out). A listed pad that is snapped now is also a failure. |
| `check_stackup()` (in `scripts/drc_check.py`) | "stack-up check: matches JLC04101H-7628 (DC-229)": the stack-up in the saved board against the calculator record in `datasheets/`; the build stops on any difference |
| `check_silk()` | "silk checks: all passed". Its own accepted items are listed by name in `SILK_ACCEPTED` in `gen_pcb.py`. |
| Net classes and sizes | The project file holds the five net classes (Default, Power, "CAN bus", RF, Supply: GND, +3V3, +3V3_U1, VDDA_RF at 0.20 mm) and the pre-defined track widths and via sizes; the netlist carries the class of each net |
| Hand-edit read-back | `scripts/board_compare.py` between the user's committed board and the rebuilt one: 0 differences, or only the ones you name (golden rule 1) |
| `gen_fab.py` | Runs to the end: "read-back check: counts as EXPECTED": 13 Gerber and drill files, 87 parts in 53 BOM lines, not fitted by JLCPCB: AE1, C38, C44, C45, C46, C47, D9, D10, J1, J3, J4. It exits with code 4 if a count differs. It refuses if DRC reports anything outside `drc_check.py`, and if `hardware/jlcpcb/` holds a file it did not make. |
| Visual | Render the changed area and look for overlapping text. The user cares about label alignment. |
| `git diff` | Only the differences you intended (golden rule 12) |

### Typical change: a resistor value

For example, R5 (249k, part of the under-voltage lockout):

1. In `scripts/gen_obd.py`, find the part's `place(...)` call, for example `place("Device:R", "R", "249k", 68, 25.5, ...)`. The value is the third argument. Designators come from the order of the `place()` calls, so a new value does not renumber parts. Moving, adding or removing a call does.
2. The BOM fields come from `PARTS`, looked up by value, for example `"249k": yageo_r("249K", "C137763")`. An entry holds manufacturer, MPN, datasheet link, supplier and supplier part number. `yageo_r(code, lcsc)` makes a Yageo 0603 1 % entry. If the new value has no entry, add one with a real LCSC number, and check its stock and price (rule 7).
3. Resistors are 0603 unless their value is in `RES_FP`: 1206 or 0805 for parts on the battery side, 0402 for the listed 3.3 V side values (for example `"100k"`). A new footprint changes the board too.
4. Search `scripts/gen_obd.py` for the old value. It may also appear in `text(...)` notes on the sheet (for example "UVLO 1M / 249k ..."). Search `scripts/qc_report.py` and `scripts/overview.py` too, and redo any calculation that uses the value.
5. Run `python3 build.py sch erc netlist bom`. Check ERC and the changed nets. When the user agrees, run `python3 build.py` for the board and the JLCPCB files.
6. Expect `git diff` to show `hardware/obd2_dongle.kicad_sch`, `hardware/obd2_dongle.net`, `hardware/obd2_dongle_bom.csv` and `hardware/obd2_dongle_bom_lcsc.csv`, plus `hardware/qc_report.kicad_sch` or `hardware/overview.kicad_sch` if their text changed. After the full build, also `hardware/obd2_dongle.kicad_pcb` (value and part-number fields), `hardware/jlcpcb/bom_jlcpcb.csv` and the assembly drawing. With the same footprint, placement and routing should not change. If tracks, `cpl_jlcpcb.csv` or the Gerber zip change, find out why before you go on.

Last known figures (board as built by BR-02-86, 2026-11-29): 98 parts in the schematic (AE1 is copper), 97 in the BOM in 61 lines, 7 not fitted; 73 nets; 602 mm of track in 723 segments, 122 vias, no tracks on the inner layers; CANH, CANL and CAN_TX have no vias, CAN_RX has 2. A full `build.py` run has not been timed on this board. Large changes in these numbers deserve a look.

## Where things are

| File | Role |
|---|---|
| `build.py` | Runs every stage in order; strips the machine path and export time from the netlist; exports the full BOM `hardware/obd2_dongle_bom.csv` and, from it, the LCSC parts order `hardware/obd2_dongle_bom_lcsc.csv` (quantity per board, fitted parts with an LCSC number only; `write_lcsc_bom()`) |
| `scripts/gen_obd.py` | Schematic generator. Uses 2.54 mm grid units. It has a PARTS table (manufacturer, MPN, links, supplier), custom symbols (`make_symbol`) and the on-sheet notes. |
| `scripts/symlib.py` | Copies symbols and pin positions out of KiCad's symbol libraries |
| `scripts/project_settings.py` | Plain Python, no `pcbnew`. Holds `RULES` (JLCPCB limits), `CLEAR` / `CLEAR_PWR` (0.127 / 0.40 mm), `TRACK` / `TRACK_PWR` (0.127 / 0.5 mm), `TRACK_SUPPLY`, `TRACK_BUS` / `BUS_GAP` (0.1969 / 0.3988 mm), `RF_TRACK` / `RF_CLEAR` (0.3487 / 0.508 mm), `VIA_DIA` / `VIA_DRILL`, `POWER_NETS`, `BUS_NETS`, `RF_NETS`, `SUPPLY_NETS`, the ERC severities and pin map, the title-block constants (`TITLE`, `REVISION`, `COMPANY`, `COPYRIGHT`), and `write_project()`, which writes the whole `.kicad_pro`. |
| `scripts/kicad_pro_defaults.json` | Everything in the `.kicad_pro` that this project does not set (KiCad's editor defaults and similar). `write_project()` starts from it. |
| `scripts/overview.py`, `scripts/qc_report.py` | Text of schematic pages 2 and 3. No double quotes in the text. |
| `scripts/firmware_page.py` | Schematic page 4, built from `firmware/README.md` |
| `firmware/README.md` | The firmware duties (the one live list; page 4 is built from it) |
| `scripts/gen_pcb.py` | Board generator (see below) |
| `scripts/gen_fab.py` | JLCPCB Gerber zip, BOM, CPL, not-fitted list, assembly drawing (all references from F.Fab) and `ORDER_NOTES.md`, into `hardware/jlcpcb/`. Clears its own old outputs first. `EXPECTED` holds the counts. |
| `scripts/kicad_env.py` | The only place KiCad's locations are looked up (environment variables, then default install paths) |
| `scripts/drc_check.py` | What counts as a clean DRC report: the J1 pin-4 parity note and the `ACCEPTED` items. Also `check_stackup()`, the stack-up read-back against the calculator record. Has a self-test with planted faults. Used by `gen_pcb.py` and `gen_fab.py`. |
| `scripts/board_compare.py` | Compares two boards by meaning (UUIDs, item order and zone fills ignored), for reading the user's KiCad edits back (golden rule 1). Standard library only; `--self-test` plants faults. Not run by the build. |
| `hardware/` | The KiCad project, all generated. Open `hardware/obd2_dongle.kicad_pro` in KiCad to look, never to save. |
| `sim/` | The input-stage simulation: circuit, stand-in models, scenarios and plots |
| `datasheets/` | PDFs and `.txt` extracts, named by designator, plus saved JLCPCB pages and the user's impedance calculator runs. See `datasheets/README.md`. |
| `tools/` | `pdftext.swift` and `pdfpage.swift` (macOS only: PDF text and page images); `render_images.py` (the pictures in `docs/images/`) |
| `docs/` | `STACKUP.md` (the stack-up, the impedance figures and the board as routed against them), `AI_EVALUATION.md`, `PROCESS.md` (both about the first board), `images/` |

In `gen_pcb.py`, read the current file for exact names. These are worth knowing:

- **Rules:** `RULES`, the clearances, track widths, `POWER_NETS`, `BUS_NETS` and `RF_NETS` are imported from `project_settings.py`; change them there. `NO_VIA_NETS` (CANH, CANL, CAN_TX, CAN_RX, the RF nets and the crystal nets) and `DATA_NETS` are defined in `gen_pcb.py`. `write_dru()` writes the custom rules, among them the RF line's 0.508 mm clearance (with 0.127 mm allowed at U2's pins and at the match parts' ground pads), the "Supply nets: tracks at least 0.2 mm" rule, the J1-only edge rule and the scoped silk outline waiver (`SILK_WAIVER_PAIRS`).
- **Checks:** `check_layout()` (with `check_rf_thin()` and `check_pad_snap()`, whose exceptions are in `RF_NECK` and `PAD_SNAP_ACCEPTED`), `check_silk()`; the stack-up check is `check_stackup()` in `drc_check.py`.
- **Outline and stack-up:** `OUTLINE`, `CORNER_NOTCH` (the cut below the antenna), `ANT_AREA`, `STACKUP`, `BOARD_THICKNESS`, `patch_stackup()`.
- **Placement:** `PLACEMENT` and `P()` (part positions, read back from the user's hand placement), `FIXED_EDGES` (the LEDs at the user's measured positions), `MODULES` (functional blocks), `FIXED_AT` (AE1).
- **Fixed copper:** `U2_FIXED`: the U2 escape and the user's hand-routed tracks, laid before routing by `add_fixed()`.
- **Buck converter area:**
  - `BUCK_AREA` and `SW_AREA` (no copper under the switch node on some layers);
  - `ISLAND`, `ISLAND_PADS`, `ISLAND_BLOCKS` (the single-point ground island of the buck converter);
  - `OUT_FILL`, `CAP_FILL`, `OUT_LINK` (copper of the converter output before the R50 link);
  - `ZONE_PADS` (pads the router leaves to these zones).
- **Planes, vias and RF:** `PLANES`, `TOP_FILL_HOLE`, `SOLID_GND` (pads without thermal spokes), `EXTRA_VIAS`, `GP_VIAS` (antenna ground point), `rf_stitch()`, `check_rf_corner()`.
- **3D models:** `STOCK_MODEL` (substitute models), `write_models()` (block models of the inductors).
- **Silkscreen:** `FUNCTION_LABELS`, `LABEL_AT`, `SILK_REF_PREFIX` (only J designators on silk), `REF_AT`, `SILK_TEXTS` (the bottom licence and "TekLabs Digital" text, with their fonts), `OSHW_FP` / `OSHW_AT`, `SILK_ACCEPTED`, `add_silk_art()`, `check_silk()`.
- **Functions:**
  - `write_footprints()`: U2, AE1, J1, F1, L1, L2;
  - `setup_board()`, `write_dru()`: stack-up and custom rules (`write_project()` is in `project_settings.py`);
  - `place_all()`;
  - `add_planes()`;
  - `make_router()`, `route_all()`;
  - `prune()`, `check_layout()`, `run_drc()`, `report()`, `place_labels()`.
- **Debug switches** (environment variables): `GEN_PCB_TRACE`, `GEN_PCB_TRACE_FILE`, `GEN_PCB_STRICT`, `GEN_PCB_RIPS`, `GEN_PCB_WW`, `GEN_PCB_DIAG`, `GEN_PCB_VIA`, `GEN_PCB_BUDGET`, `GEN_PCB_POLISH`, `GEN_PCB_NOPRUNE`, and three that are on by default (set to `0` to turn off):
  - `GEN_PCB_BUSPX`: route CANH / CANL with the extra 0.4 mm clearance. Off routes them at normal clearance, for debugging only.
  - `GEN_PCB_CENTRE`: tracks start and end at the pad centre, so neighbouring pads join with a straight line, not a Z.
  - `GEN_PCB_REFINE`: after routing, lift each net in turn, route it again in several ways, and keep the new route only if it has fewer vias or less track.

## Decisions already made, and why

The user made these decisions. Do not reopen them without a reason. The DC- numbers are entries in the author's private decision log (see the top of this file).

- **Bluetooth LE only** (DC-008). Bluetooth Classic SPP is not provided. Wi-Fi does not fit the 0.5 A budget and is not used (FR-14, still proposed to the user).
- **CAN and CAN FD only.** No K-line. Classical CAN at 250 and 500 kbit/s, CAN FD at 500 kbit/s nominal with data up to 5 Mbit/s (DC-052, DC-067).
- **ESP32-C5HF4 bare chip with a printed antenna** (DC-001, DC-002), using the chip's own CAN FD controller. 48 MHz crystal. The antenna corner follows Espressif's hardware design guidelines 1.4.7: the board is cut away below the antenna (DC-215).
- **12 V and 24 V vehicles** with central load-dump suppression (the vehicle limits the voltage spike that happens when the battery is disconnected while the engine runs): LM5163 (100 V) and SMDJ58CA TVS.
- **F1 stays**, now a Bel 0680L 1 A slow-blow fuse on a project 2410 footprint (DC-171). The TVS stays the MDD part; Littelfuse 3.0SMCJ58CA is a drop-in alternate.
- **Input EMI filter fitted.** 700 kHz is in the AM band.
- **U1 PGOOD unconnected on purpose** (DC-218): U3 holds U2 in reset while +3V3 is low.
- **No transmit gate.** The 74LVC1G32 of the first board is gone (DC-151): a pull-up holds U5's STB high (standby) while U2 is in reset, and U5 ends a stuck dominant by itself.
- **4 layers** with an inner ground plane (In1) and a +3V3 plane (In2). Stack-up JLC04101H-7628 (standard), 1.0 mm ordered, 1.02 mm ±10 % finished; it replaced JLC04101H-3313A (DC-229). The layer table is in `docs/STACKUP.md`; `check_stackup()` in `scripts/drc_check.py` stops the build if the board's stack-up drifts from it. Layer cost is not a concern.
- **Controlled impedance:** RF line 50 ohm coplanar, 0.3487 mm with 0.508 mm to other copper (two short necks at the drawn 0.3058 mm, at U2 pin 42 and inside the antenna feed pad, BR-02-83); CANH / CANL specified 120 ohm differential, 0.1969 mm tracks 0.3988 mm apart, but routed as two single 0.1969 mm lines 1.06 to 2.32 mm apart, not a coupled pair (DC-206(a)). Figures from the user's JLCPCB calculator run (`datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.*`). `gen_fab.py` measures the routed lines and writes them into the order notes.
- **Debug headers are through-hole 1.27 mm** for plug-in jumpers: J3 UART, J4 USB Serial/JTAG on GPIO13 / GPIO14 with no eFuse burned (DC-086). No pogo pads, no Tag-Connect.
- **The enclosure board, no bench board first** (DC-056), on the user's measured outline (DC-003 to DC-007). Do not ask the user to measure again. The four LEDs sit in one row along the top edge at the user's positions; the PAIR button is pressed from the top face (DC-083, DC-093) and stays where the user placed it (DC-214).
- **J1** is an 8-pin 2.54 mm header to a daughter board that holds the OBD plug (DC-154). Pin order is the user's: 1 VBAT, 2 GND, 3 to 6 not connected, 7 CANH, 8 CANL (DC-165); pin 4 has no pad, as the key (DC-178). Its pads run to the edge as castellated half-holes; the header holes stay for a right-angle header for bench tests (DC-198). J1 is centred on the left edge (DC-211).
- **Placement by zones** (DC-210): power in the bottom third, digital and CAN in the top two thirds, antenna top right. Plan the CAN path and the power band before the parts; route cross-board and long nets first.
- **Routing guidelines.** They are preferences, not hard rules: "my rules are guidelines... they mostly work, but sometimes need to be bent". Say where you bend them (L14).
  - Power path first, without creating ground islands.
  - Keep the switching area isolated; keep loops small.
  - Data next (CAN), longest first.
  - Layer 1 horizontal, layer 4 vertical.
  - CAN signal paths without vias where possible.
  - Plane vias may sit under parts.
  - The inner planes may carry short link tracks, as long as they create no islands (DC-207 allowed them for U2's fan-out). None is used on the board now.
- **Single-point ground for the buck converter** (LM5163 datasheet 7.4.1). The pads in `ISLAND_PADS` (C3, C4, C9, C10, C11, C22, D12 pin 2, U1's GND pin and thermal pad) share one top-layer ground island. It meets the ground plane only at U1's thermal vias (at least 8). Other grounds go to the plane on their own vias. `check_layout()` checks this.
- **0.4 mm clearance** for battery-side copper and for CANH/CANL. The user said the CAN clearance "must be compliant". **The 0.4 mm figure was chosen for this design. It is not tied to a named standard** (IPC-2221 or a vehicle maker's rule). This is an open question.
- **CAN path without vias, with one exception.** CANH, CANL and CAN_TX have no vias. CAN_RX has two, at (114.46, 91.28) and (114.62, 86.73) in board coordinates: the user placed them when moving parts to improve the CAN route (DC-231), and they are accepted by name in `drc_check.py`. The bus wires' rule ("CAN bus wires without vias") is an error; the logic signals' rule is a warning. The waiver for two vias on CAN_TX (DC-209) is no longer used: CAN_TX has none.
- **Track widths and net classes** (DC-231, BR-02-84): the project file carries pre-defined track widths and via sizes for the editor, and a Supply net class (GND, +3V3, +3V3_U1, VDDA_RF) at 0.20 mm with the default clearance; the rule file enforces the 0.20 mm. CANL is 0.1969 mm; CANH, CAN_RX and most of CAN_TX are 0.19685 mm (7.75 mil exactly), the width the user set in KiCad.
- **No 120 ohm termination.** The dongle is a short branch on a bus that already has termination at both ends.
- **Silkscreen** (DC-219 to DC-223): only the J designators on the silkscreen (all 98 references on F.Fab for the assembly drawing); LED and button function labels; the J1 pin codes were removed by the user. The bottom side is the user's signed-off design: the licence line "CERN-OHL-P-2.0" (the hardware licence of `LICENSE-HARDWARE`, DC-225; it replaced "MIT License" at the same font, size and board-frame left edge, BR-02-78) and the copyright with the repository link in Arial, "TekLabs Digital" in Arial Black, the OSHW logo. The thin Arial strokes are kept; the user tests them at JLCPCB (DC-222).

## Known traps

- **KiCad's Python can crash.** `FOOTPRINT.Flip()` on a library footprint that is not on a board made KiCad's Python segfault (exit 139, and the user sees a macOS crash dialog). `gen_pcb.py` mirrors shapes with `SHAPE_POLY_SET.Mirror()` instead. Try any new `pcbnew` call once in a scratch script first, load the board once per process, and do not reuse objects across boards. For pictures, use `kicad-cli`, not `pcbnew`.
- **Fonts.** The bottom silkscreen uses Arial and Arial Black. If a font is missing, `add_silk_art()` stops ("font ... not found"). Other machines may lack them.
- **Two fill engines.** KiCad's Python zone filler ignores the custom rules in `.kicad_dru`. So `run_drc()` re-pours with `kicad-cli pcb drc --refill-zones --save-board`. Never trust a fill made only by the Python filler (L19). `check_rf_corner()` runs only on KiCad's own pour.
- **Failed plane drops.** If a plane connection fails to drop, GND gets routed as an ordinary net and the board fills with ground tracks (hundreds of mm). Fix the drop; do not accept the result.
- **The KiCad editor changes the board.** Saving the board from the editor changes it (labels, text sizes, rules). `gen_fab.py` then refuses. Regenerate instead, or, when the user edited on purpose, read the edit back first (golden rule 1).
- **KiCad rewrites the project file** (`.kicad_pro`) while it is open. During publication prep of the first board an open KiCad silently loosened rule severities and dropped a net class. Now every build writes the whole file again from `project_settings.py` and `kicad_pro_defaults.json`, so such changes do not survive a build. `gen_pcb.py --stage project` does only this step, and `gen_fab.py` runs it first. The flip side: a setting changed in the editor is lost at the next build. Close KiCad before a build, and check the project file in any diff.
- **Test runs into other folders.** `gen_pcb.py` writes everything else it makes (footprint library, 3D models, `fp-lib-table`, rule file, project file, `DRC.json`) into the folder of the output board. A test run into a scratch folder therefore leaves `hardware/` alone, but a run into `hardware/` overwrites `hardware/DRC.json`.
- **Designators.** New parts take numbers above the old highest, and numbers of removed parts are not used again, so there are gaps (no U4, U6, J2). Check the notes after any change.
- **Stand-in 3D models.** KiCad 10 has no model for U2's QFN-48, the U1 PowerPAD footprint names a file that does not exist, F1's footprint has no model and D9's package has none. `STOCK_MODEL` maps each to an existing stock model of similar size. Not-fitted parts are hidden in renders by default.
- **3D renders depend on the machine.** `tools/render_images.py` uses `--quality user`, so the pictures follow the KiCad 3D-viewer settings of whoever runs it. Expect small differences in the PNGs between machines, and between runs.
- **KiCad's Python** (3.9 on macOS) has no numpy. Use the standard library only.
- **Square thumbnails.** macOS `qlmanage` makes square thumbnails, so wide pages get cut off. For full pages, export a PDF and render it with `tools/pdfpage.swift`.
- **Long router runs.** If routing seems stuck, `GEN_PCB_TRACE=1` prints progress and `GEN_PCB_BUDGET` sets a time limit. macOS has no `timeout` command.

## Open questions and unverified items

Closed since the last layout review (BR-02-74): the buck converter's output capacitor is now 0.66 mm from L1's output pad and the bulk input capacitor C3 2.41 mm from U1's VIN pin; the voltage sense runs on the bottom layer with In1 between it and the switch node (BR-02-81, DC-227; the output loop, 50.4 mm2, is accepted there). D9's stub stays on purpose and is tuned out with the match parts on the bench (DC-226). The CAN lines are two single lines, not a coupled pair (DC-206(a), DC-230).

Still open from BR-02-74 (all severity 3; fix them or put them to the user):

- U5 decoupling C19 2.3 mm away with one via per end; D8's ground on one via.
- U2's VDDA pads with 0.2 to 0.3 mm gaps, not 20 mil; U2 decoupling at pins 39 and 44 to 46 2.3 to 3.6 mm away.
- Crystal Y1 2.47 mm and C39 1.31 mm from the antenna copper; the clock net 0.74 mm from the RF line; the clock traces' ground guarding. The user said he would patch these by hand (DC-226); no such patch has been read back.
- USB not routed as a 90 ohm pair (accept as bench debug or fix).
- In2 under the RF line and Y1 is +3V3, not GND (DC-085 open).
- U2's 0.20 mm wide pads against JLCPCB's 0.25 mm minimum SMD pad.

These figures are BR-02-74's, measured before the user's KiCad edits (DC-231); they were not measured again.

Stale label: the user kept the three DC-231 DRC items ("yes keep the changes"), but their text in `drc_check.py` still says "decision pending". Change the text at the next edit of that file.

Open for the order: the assembly panel (Standard PCBA needs at least 70 x 70 mm); the via option for U2's and AE1's 0.20 mm holes and U2's via-in-pad; whether impedance control is ordered. See `hardware/jlcpcb/ORDER_NOTES.md`.

Other open points:

- Which standard defines "compliant" for the 0.4 mm clearance.
- The 15 mm antenna clearance Espressif asks for inside a housing cannot be met in an OBD-II shell (DC-215); range is tested on the first boards.
- The sleep and wake strategy; the sleep current is not summed.
- Automotive-grade parts; K-line (not fitted).

Unverified:

- Only the input stage was simulated. On the first board only function was tested: no current in sleep, ripple, heat, EMC or RF measurement.
- Footprints of U2, AE1, J1, F1, L1, L2 and Y1 against real parts.
- The impedance of the routed RF and CAN lines (no field solver, no coupon).
- Antenna performance and the RF match values (maker's starting values, to be tuned).
- JLCPCB assembly stock and CPL rotations (15 polarized or multi-pin parts need the preview check).
- The Gerber export settings follow JLCPCB's KiCad guide from memory. The Gerbers were read back by a script, not opened in a viewer.
- How the thin Arial strokes print.
- Datasheet graphs that were never rendered and read.
- The full "not verified" list is section 5 of `scripts/qc_report.py`.

## How to read datasheets

- Each PDF in `datasheets/` has a `.txt` extract next to it, made with `swift tools/pdftext.swift in.pdf out.txt` (macOS PDFKit). Search the `.txt` files with grep.
- Your file reader may not open PDFs. On macOS, `swift tools/pdfpage.swift in.pdf <page> out.png [scale]` renders a page you can look at. Use it for drawings, land patterns and image-only PDFs.
- Text extracts lose graphs and drawings. If a decision depends on a graph, render the page and read it (L03).
- Name new files `<designator>_<part>.pdf` and `.txt`, and add them to `datasheets/README.md`.
