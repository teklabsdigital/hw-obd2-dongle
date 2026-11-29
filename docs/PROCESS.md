# The process that was followed

> **Status: design only. Never built, simulated or tested.** See the [README](../README.md).

> **Note (2026-11-28).** This page records how the **first board** was made: the ESP32-MINI-1-H4 module with an MCP2518FD CAN FD controller, on a 50 x 36 mm bench board. That board is in the git history under the tag `v1-esp32-mini`. The board in this repository now is a redesign around the ESP32-C5 chip with a printed antenna; the [README](../README.md) describes it. The history below stays as it happened. Its part names, designators, figures and expected check results are the first board's, not the current board's.

This page describes how the dongle went from a written brief to JLCPCB files. It records what actually happened, including the parts that were repeated or went wrong. It is not an ideal process. Lesson IDs (L01, L02, ...) refer to the table in [AI_EVALUATION.md](AI_EVALUATION.md#lessons-and-what-could-be-improved).

The sources are the session logs, the scripts and the quality-control (QC) report, page 3 of the schematic (text in `scripts/qc_report.py`). The session logs are not published, so the numbers taken from them cannot be checked from this repository. Where we infer something rather than read it, we say "we think".

## Roles

- **The human engineer** wrote the brief, set requirements and cost limits, made decisions, and reviewed the schematic and board by eye in KiCad.
- **The AI assistant** (Claude Code) did the design work: part choice, datasheet reading, calculations, all the scripts, and all the checks.
- **Worker agents** were separate AI sessions that the main assistant started for one job each. Each got a written brief and returned a report. There were two kinds: **reviewers**, which checked the design or the files, and **builders**, which made something (part research, the router, and later the publication files). Short-lived agents also fetched single web pages.

## Stage 0: the brief

**Input.** A written brief:

- proposed defaults: processor, CAN only, the J1962 pins, protection chain, a TI buck converter, a battery-sense divider, common low-cost parts made by many manufacturers;
- a working method: "Write a Python generator ... re-run it for every change; don't hand-edit the file";
- KiCad 10 file-format notes;
- a verification routine to run before saying any change is done.

The human added a preference for STM32.

**Went wrong or repeated.** Requirements kept arriving during the work: the pairing button, functional frames on the schematic, common low-cost parts, a cheaper Bluetooth option, CAN FD, 24 V vehicles, JLCPCB assembly, supplier fields. Each one meant schematic rework (L05).

## Stage 1: the generator approach

Nothing was drawn by hand. Each design file is written by a script. During the design, the scripts and the KiCad files all sat in one folder. While preparing the publication they were moved: the scripts to `scripts/` and the KiCad project to `hardware/`. This page gives file names, and commands with the current paths.

- `gen_obd.py` writes the schematic. It uses `symlib.py` to copy symbols out of KiCad's libraries, and builds its own symbols with `make_symbol`. Positions are given in 2.54 mm units, so everything stays on KiCad's grid. Pages 2 and 3 come from the text in `overview.py` and `qc_report.py`.
- `gen_pcb.py` reads the netlist and builds the board. It runs in stages: `rules`, `place`, `route` (the default), and `project` (rules only).
- `gen_fab.py` writes the factory files from the finished board.
- `project_settings.py` writes the whole KiCad project file on every build. It starts from KiCad's defaults in `kicad_pro_defaults.json` and puts the root sheet, ERC settings, board rules and net classes on top. It also holds the title-block text, which both generators use. `gen_obd.py` and `gen_pcb.py` call it. It was split out of `gen_pcb.py` while preparing the publication.
- `build.py` runs all three, and the `kicad-cli` steps between them, in order. It was added while preparing the publication. During the design the steps were run one by one.

**Why.** The output is repeatable and every change is visible in the code. A "v2" regeneration was identical to the existing board, item for item. The files themselves were not identical until publication prep: every run wrote new IDs and dates (L24).

**Went wrong.** KiCad rewrote the project file while the board was open, and the human once saved the board from the editor. Both broke the regenerate-only rule without any warning (L08).

## Stage 2: datasheets

**How they were obtained.**

- `curl` from the manufacturer where it worked.
- Where a manufacturer refused automated downloads, the PDF link on LCSC's part page.
- Short-lived web-fetch agents for some pages.
- Many sites returned 403, 404 or timeouts. One processor datasheet was never obtained.
- One retry used disguised browser headers and was denied by the permission system (L09).

**How they were read.** The assistant's file reader could not open PDFs, and no PDF tools were installed. Two small macOS scripts filled the gap:

- `pdftext.swift` writes the text of every page to a `.txt` file next to the PDF.
- `pdfpage.swift` renders one page as a PNG. It was used for image-only PDFs and mechanical drawings.

The files are named by designator, for example `U1_LM5163.pdf` and `U1_LM5163.txt`. Reviewers searched the `.txt` files with `grep`.

**Went wrong.** Graphs were never read (L03). Some values were taken from memory when a download failed (L04).

## Stage 3: part choice, stock and cost

**Input from the human.**

- Name-brand parts that JLCPCB can assemble.
- `Supplier` and `Supplier PN` fields on every part.
- "Cost is an issue at all times."
- Avoid 0402 parts.

**What the AI did.**

- Searched a public mirror of the JLCPCB parts list, JLCPCB's own search, LCSC's part-detail data by part number (C-number), and the web.
- Used small throwaway scripts to filter the results by value, package and stock.
- LCSC's search API returned 403. That was not worked around.
- Made a BOM cost estimate from the price tiers when asked.
- A builder agent researched the protection parts and passives.

**How it was checked.** Stock and price were read from those sources. The human pasted JLCPCB stock pages when in doubt. The QC report records that stock was checked at LCSC on the review date and that JLCPCB assembly stock was not confirmed.

**Went wrong or repeated.**

- The processor changed five times, the regulator twice, the TVS twice and the CAN clock three times (one of those only as a proposal). See the rework table in [AI_EVALUATION.md](AI_EVALUATION.md#rework-loops).
- A chosen oscillator had no stock (L06).
- A proposed 20 MHz replacement would have limited CAN FD speed (L10).

## Stage 4: schematic, ERC and netlist read-back

**What the AI did.** It edited `gen_obd.py`, ran it, then checked.

**How it was checked, after every change** (the routine from the brief):

1. `kicad-cli sch erc --severity-all -o <report> hardware/obd2_dongle.kicad_sch`. Expected: "Found 0 violations". Footprint warnings were allowed early on.
2. `kicad-cli sch export netlist --format kicadsexpr -o hardware/obd2_dongle.net hardware/obd2_dongle.kicad_sch`. Today `python3 build.py netlist` does this and also strips the absolute path and export time. A small parser then printed every net with its pins, to compare with the intended design.
3. `kicad-cli sch export svg`, crop the SVG, turn it into a PNG with macOS `qlmanage`, and look at it for overlapping text and labels. The human cared about label alignment.
4. Export the BOM with `kicad-cli sch export bom`.

**Went wrong or repeated.**

- Many rounds of text-overlap fixes.
- Designators in the notes went stale when parts were renumbered (L15).
- Square thumbnails cut off part of the sheet (L17).

## Stage 5: independent design reviews

The human asked for "a blind ... sub agent to review the schematic", and later for more rounds "until you're satisfied that its quality is right".

**How reviewers were briefed.**

- Each reviewer was a separate agent with read-only access.
- It got: the product description and the owner's goals; the paths to `gen_obd.py`, the netlist (described as the authority for connectivity), the BOM and `datasheets/*.txt`; and a focus area.
- The first brief said the reviewer had "NOT been given the designer's reasoning on purpose" and that notes in the files are "the designer's claims, not facts".

**Rounds.**

| Round | Reviewers and focus |
|---|---|
| 1 | One blind whole-schematic review |
| 2 | Four in parallel: start-up to shutdown and power dynamics; component electrical and integration; pin assignment and boot; CAN bus safety and BOM |
| 3 | Two: the redesigned 12 V / 24 V power stage; logic, debug and CAN changes |
| 4 | Two: the LM5163 power stage; logic and integration |

**What they found.** These are the changes listed in the QC report, section 3:

- regulator and TVS changes so one build covers 12 V and 24 V;
- lockout hysteresis and filter; R5 to 249k; R10 to 140k;
- C3 changed to a soft-termination part, C6 to C0G;
- pins moved; pull resistors added so no input floats;
- series resistors in the debug lines;
- bus termination removed; wrong notes corrected.

A reviewer also flagged a "6 to 36 V" requirement as unachievable. The AI had invented that requirement (L11).

**Gaps.**

- The input filter and the oscillator were added after the last round and had one check only.
- No round looked at SPI series termination (L12).

## Stage 6: board rules

**Input from the human.** A 4-layer board within JLCPCB's capabilities, the rules set before routing starts, routing guidelines, and later "#3 agreed must be compliant" (CAN clearance) and a single-point ground for the buck converter.

**What the AI did.**

- `RULES` holds the JLCPCB limits. A comment against each gives the JLCPCB figure. During the design it lived in `gen_pcb.py`. It is now in `project_settings.py`, with the clearances, track and via sizes and the power and bus net lists.
- `setup_board()` in `gen_pcb.py` writes the stack-up. `write_project()` in `project_settings.py` writes the net classes. The battery side gets 0.5 mm tracks and 0.4 mm clearance; the CAN bus gets 0.4 mm clearance.
- `write_dru()` writes the custom rules to the `.kicad_dru` file: battery-side clearance, width and creepage; no vias on CANH/CANL; length and via limits on buck converter nets; feedback kept away from the switch node; nothing under L1; SPI and clock lengths; via-to-pad spacing; PTH ring.
- `write_project()` raises several board checks to errors. It also writes the ERC settings.

**Went wrong.** Most of the custom rules came late, after the human asked whether the rules were strong enough. Once added, they found three real defects that had passed every earlier check (L02).

## Stage 7: placement and routing

**Placement.**

- Parts are placed by coordinates written in `gen_pcb.py` (the `PLACE` table), grouped in functional blocks (`MODULES`).
- The human gave the rules for this: parts close to the pins they serve, in functional blocks; power first. Earlier he had asked for the power, link and Bluetooth-pairing LEDs and the pairing button to be "on the end facing out". He then chose a bench board first, to be redesigned when an enclosure is found. The bench board does not put the LEDs and button at one end; that waits for the enclosure version.
- Courtyard overlaps were checked with a placement-stage design-rule check (DRC).

**Routing.**

- Grid maze routing on a 0.1 mm grid, on the outer two layers. Layer 1 prefers horizontal, layer 4 vertical.
- The inner layers are ground and 3.3 V planes, joined with plane vias.
- Order: CAN bus wires first (with no vias allowed), then battery-side nets at full width, then nets inside a block, then nets that cross the board.
- Blocked nets rip up other nets and are routed again. Then polish passes, pruning of unused vias and dead-end track, and silkscreen label placement.

**The router.** The first router was pure Python inside `gen_pcb.py`. It took 16 to 38 minutes per run and often left nets open. The human asked for something faster. A builder agent rebuilt the core in C as a separate library ([teklabsdigital/hw-gridrouter](https://github.com/teklabsdigital/hw-gridrouter)). Its brief named the Python router as the specification. The old code is kept as the test reference, and results must stay identical to it. A full route now takes about 11 to 17 seconds (L13).

**How it was checked.** The script prints a routing summary: segments, vias, rip-ups, time, track length and via count per important net. The human looked at screenshots.

**Went wrong or repeated.**

- Odd track shapes and a deadlock that left an empty board (L07).
- Strict layer directions left 10 nets open (L14).
- The pruning step once removed vias in the middle of tracks.
- Placement was nudged many times to free routing channels.

## Stage 8: re-pour, DRC and layout checks

At the end of every board run, `gen_pcb.py`:

1. Runs `kicad-cli pcb drc --format json --severity-all --schematic-parity --refill-zones --save-board -o hardware/DRC.json hardware/obd2_dongle.kicad_pcb`. The re-pour is needed because KiCad's Python fill does not know the custom rules (L19).
2. Reloads the board and runs `check_layout()`. This checks:
   - C4 within 1.5 mm of U1's pins;
   - at least 8 ground vias under U1;
   - each plane in one piece;
   - the buck converter's ground island: the right pads, no stray ground vias.
3. Prints the result.

**Expected** (first board; the current board's expected results are in [CLAUDE.md](../CLAUDE.md#what-verified-means)).

- DRC: 0 violations, 0 unconnected items.
- 11 schematic-parity notes for J1. They are expected: bench header J1 has no pads for the J1962 pins it does not carry.
- "layout checks: all passed".

**3D models.** `place_all()` stops if a part has no 3D model file. This check was added only after the human found two parts without models (L01).

## Stage 9: fabrication export

`scripts/gen_fab.py hardware/obd2_dongle.kicad_pcb` writes into `hardware/jlcpcb/`. It does five things in order:

1. Writes the project file and the custom rule file again (`gen_pcb.py --stage project`), in case KiCad changed them.
2. Runs DRC. It **refuses to write anything** if there are violations, unconnected items, or schematic-parity items other than the 11 expected J1 notes defined in `drc_check.py` (L16).
3. Exports Gerbers (`--subtract-soldermask --check-zones --no-x2 --no-netlist`) and Excellon drill files in mm, with plated and non-plated holes separate. It zips them, because JLCPCB takes a zip.
4. Writes `bom_jlcpcb.csv` and `cpl_jlcpcb.csv` from the board's own fields, for parts with an LCSC number.
5. Lists through-hole and unsourced parts in `not_fitted_by_jlcpcb.csv`.

**Went wrong.** The first export left loose Gerbers next to the zip. A board saved from the editor was refused (the gate worked). Rotations in the CPL file were never checked against JLCPCB's preview.

## Stage 10: preparing the publication

The human asked the assistant to act as a coordinator and hand all analysis and changes to worker agents, "to help manage token costs".

- A read-only reviewer made the inventory, found the publication blockers, tested image rendering and drew the evidence for these documents from the session logs.
- The human then made decisions: two repositories, licences, the rename to `obd2`, committing the generated files, and which datasheets and scripts to remove.
- Two builders ran in parallel with separate file ownership. One cleaned up, renamed, moved the files into `scripts/` and `hardware/`, added `build.py`, `kicad_env.py`, `drc_check.py` and `project_settings.py`, made the build repeatable, added Windows and Linux paths (untested), and made the images. The other wrote the documents.
- The coordinator passed decisions between them.
- At the end, an independent reviewer cloned both repositories, built them and read every document with no other context. Its findings were fixed.

We think this split meant each worker had less text to keep in memory. We did not measure the cost.

**What it found.** Preparing the files for other people was a useful check in itself:

- no script wrote the ERC settings in the project file. Now `project_settings.py` writes the whole file, so a build gives the same file whatever was on disk before (L21);
- an open KiCad had loosened rule severities and dropped a net class in the project file (L08);
- the QC report still said ERC gave 3 warnings, and the overview described EN and BOOT buttons the board does not have (L22);
- the netlist held a path from the designer's home folder (L23);
- every build rewrote every ID and date, so no diff could show a real change. Two builds now give byte-identical files (L24).

## What was never done

The process above is not complete. None of these happened:

- **Simulation** of any kind: buck converter control loop, transients, signal integrity.
- **Building** a board.
- **Bench testing** of any kind.
- **EMC** pre-scan or transient-immunity testing.
- **Gerber review** in a Gerber viewer.
- **Checking JLCPCB placement rotations** or assembly stock.
- **Checking footprints** against real parts.
- **Firmware.** None exists.
- **Windows or Linux.** The scripts have only been run on macOS.

## Hand-off to the build

> **Note (2026-11-28).** This list is for the first board. Most items (U4, Y1's OSC_EN, TX_INH, J2, the SPI lines) do not exist on the current ESP32-C5 board. For the current board, start from sections 5 and 6 of its QC report (page 3 of the schematic) and the known limits in the [README](../README.md#known-limits-and-what-to-check-on-the-first-boards).

The design stage ends here. The next stage is to build boards and test them. This list is where that stage should start. It is carried over from sections 5 and 6 of the QC report (`scripts/qc_report.py`). The QC report is the master copy, so check it for later changes.

**Check on the first boards** (QC report, section 5):

1. Buck converter: stability, ripple, start-up, lockout thresholds, heat, EMC and transient immunity (ISO 7637-2 pulses if the dongle is sold).
2. Y1 runs 5 ms after OSC_EN goes high, hot and cold. U4 powers up correctly with no clock present.
3. The OSC_EN idle level at Y1 pin 1 stays below 1 V against the pull-up inside Y1 (its value is not published).
4. TX_INH is high after every kind of reset: power-on, brown-out, watchdog, panic, software restart.
5. The capacitance of C3 under DC bias (estimated 2.4 to 2.8 uF at 28 V) and the pulse rating of R3.
6. The footprints of U2, L1 and L2 (drawn from the datasheets) and the Y1 pads, against real parts.
7. Stock: on the review date LCSC had no stock of the 100 nF 0603 (C14663) or the 10 uF 0805 (C95841). JLCPCB assembly stock was not confirmed.
8. J2 and J3 with the real tools. J3 needs an adapter cable to an ESP-Prog.
9. SPI_SCK at U4 on a scope: overshoot and ringing at the chosen drive strength. The tracks are 17 to 29 mm and unterminated.
10. The 0.4 mm clearance for battery-side copper and CANH / CANL, against a named standard (IPC-2221 or a vehicle maker's rule). The CAN path has no vias. D8 has its ground via in the pad.
11. The buck converter's single-point ground (LM5163 datasheet 7.4.1). It is checked by rule, not measured.

Not in the QC report, but still open: the LEDs and PAIR button are not at the outer end on this bench board (see Stage 7). That is for the enclosure version.

Before ordering, also open the Gerbers in a viewer and check the placement rotations in JLCPCB's preview (see the README).

**What firmware must do** (QC report, section 6):

12. Keep Wi-Fi off. Enable the brown-out detector at its highest level.
13. Start CAN with TX_INH still high: OSC_EN high, wait 5 ms, wake U4, wait for OSCRDY, abort (ABAT), request Configuration mode (with a time-out), SPI RESET, configure, STB low, wait 30 us, then TX_INH low and Normal mode.
14. Drive TX_INH high before any deliberate restart. Never apply GPIO hold to IO33 while it is low.
15. Burn the flash-voltage eFuse once (`espefuse.py set_flash_voltage 3.3V`) so that IO12 stops being a strapping pin.
16. Sleep on bus silence and on low battery. For the lowest drain: U4 in Low Power Mode, OSC_EN low, internal pulls on IO4 and IO10 off.
17. Battery sense: 6 dB ADC attenuation. Add the D1 drop.
18. SPI: slow until the U4 clock runs, then 10 to 16 MHz with a 20 ns input delay.
19. SPI edges: there are no series resistors, so set the drive strength of IO18 (SCK) and IO23 (MOSI) to the lowest setting that still works (the default is 20 mA).

**Lessons from the built board.** Add them to the lessons table in [AI_EVALUATION.md](AI_EVALUATION.md#lessons-and-what-could-be-improved) and continue the same numbering, from L25. If a built board shows that a design-stage lesson was wrong, correct that lesson where it stands and say what the board showed. Do not only add a new lesson beside it.
