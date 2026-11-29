# How well did the AI do?

> **Status: design only. Never built, simulated or tested.** See the [README](../README.md).

> **Note (2026-11-28).** This evaluation covers the **first board**: the ESP32-MINI-1-H4 module with an MCP2518FD CAN FD controller, on a 50 x 36 mm bench board. That board is in the git history under the tag `v1-esp32-mini`. The board in this repository now is a redesign around the ESP32-C5 chip with a printed antenna; the [README](../README.md) describes it. The evaluation below stays as written. Its part names, designators and figures are the first board's, and the redesign is not evaluated here.

This project set out to test one question: how well can an AI assistant do schematic and PCB design? This page records what happened, using evidence from the session logs, the quality-control (QC) report (page 3 of the schematic, text in `scripts/qc_report.py`) and the code. The session logs are not published, so the numbers taken from them cannot be checked from this repository. Where we are guessing rather than reading a record, we say "we think".

The short answer is at the end, under [Verdict](#verdict).

## The experiment in brief

**What was asked.** We wanted a Bluetooth OBD-II dongle: a small board that plugs into a vehicle's diagnostic port and passes CAN bus data to a phone app. The first brief asked for a schematic in KiCad 10. During the work the scope grew to a full 4-layer board and JLCPCB manufacturing files. The requirements also changed: the human added CAN FD, and later 24 V vehicles.

**The tools.**

- **Claude Code**, an AI coding assistant that works in a terminal. It can run commands, read and write files, search the web, and start worker agents: separate AI sessions that each do one job. There were two kinds: reviewers, which checked the design, and builders, which made something.
- **KiCad 10.0.8** on macOS, driven through `kicad-cli` (its command-line tool) and its Python module `pcbnew`.
- The AI never used the KiCad editor itself. It wrote Python scripts that generate the KiCad files, then checked the results with KiCad's tools and by looking at rendered images.

**The human's role.** A human engineer wrote the brief, set the requirements and the cost targets, and made the design decisions. He looked at the schematic and board in KiCad and reported what looked wrong. He did not do design work in KiCad himself. The AI chose parts, read datasheets, did the calculations, wrote every script and ran every check.

## Scale

The first six rows come from the session logs of the design work. They are approximate: a log records commands, not intentions, so a command that mentions a script is not always a run of it. The last two rows are measured from the files as published.

| Measure | Value |
|---|---|
| Calendar time | About 38 hours from the first message to the last, in three sittings. Active working time was not measured. |
| Prompts typed by the human | About 94, plus some typed while the AI was working (not counted). 7 screenshots. |
| Context resets | The conversation outgrew the AI's working memory 24 times. Each time it was replaced by a written summary. |
| Worker agents | 11 reviewers and builders: design reviews, part selection, building the router. Also 13 short-lived agents that only fetched web pages. |
| Tool calls | About 1,200 shell commands, 250 file reads, 115 file edits and writes, 55 web searches |
| Regeneration | Shell commands mentioning `gen_obd.py`: about 135. Mentioning `gen_pcb.py`: about 208. ERC runs: about 50. DRC runs: about 30. |
| Code at the end | About 3,700 lines of Python for the dongle, including the build, project-settings, KiCad-lookup and image scripts added while preparing the publication. About 40 lines of Swift. The router has about 1,730 lines of library (C and Python) and 1,350 lines of tests and benchmark. |
| Board (first version) | 84 parts, 50 x 36 mm, 4 layers, about 984 mm of track, 125 vias. Routes in about 11 to 17 seconds. A full build, from schematic to JLCPCB files, takes about 39 seconds. |

## What went well

- **A complete, rule-clean design from scripts.** The scripts produce the schematic, board and factory files from nothing. The final state was ERC 0 violations, DRC 0 violations and 0 unconnected items. The only parity notes were the 11 expected ones for the J1962 pins that bench header J1 does not carry. When asked for a "v2" board to compare, the AI regenerated it and found it identical to the existing one, item for item (904 tracks and vias each, at that time). So the design content was repeatable. But the files changed on every run. We found this while preparing the files for publication.
- **Checks built into the scripts.** `gen_pcb.py` runs KiCad's design-rule check (DRC) after every run, plus its own layout checks: decoupling distance at U1, the thermal-via count, each plane in one piece, and the buck converter's ground island. `gen_fab.py` refuses to write factory files if DRC reports anything other than the 11 expected J1 notes. `gen_pcb.py` stops if a part's 3D model file is missing.
- **Writing new rules found real defects.** When the human asked whether the design rules were strong enough, the AI proposed sixteen more. Once they were in, the new rules found three real problems that the earlier checks had passed:
  - copper fills poured 0.2 to 0.25 mm from battery-side copper, where 0.4 mm was intended;
  - a battery track 0.275 mm from a ground pad;
  - a CAN wire too close to a pin of U5.

  All three were fixed.
- **A fast router, tested properly.** The first router was pure Python. It took 16 to 38 minutes per run and often left 1 to 10 nets unrouted. A builder agent rewrote its core in C, and the full first board then routed in about 11 to 17 seconds. The C version was tested against the old Python code as a reference: 10,000 random searches gave identical paths and costs. The speed changed how the work went: the AI could re-run after every small change. That is how several placement problems and router bugs were found.
- **Reviews against datasheets.** Separate reviewer agents checked the schematic against the netlist and the manufacturer datasheets. They covered pin assignments, start-up and reset behaviour, supply faults, buck converter design and logic levels. Their findings led to real changes, listed in section 3 of the QC report. For example: R5 changed to 249k so the regulator always switches off before the input falls to 6 V; R10 changed to 140k because the feedback ripple was too small; pull resistors were added so no input floats during reset.
- **Correcting its own claims.** The AI had said it was fine to rely on the TCAN3414's internal pull resistors. After reading the datasheet, it withdrew this: the datasheet says not to rely on them. It also corrected an LM5163 price it had first given too low.
- **Honest about limits.** The schematic carries a list of what is not verified, and the AI repeated the "nothing simulated or bench-tested" warning in its reports.

## What the AI did poorly

### Found by the human

- **3D models said to be complete when they were not.** Early on, the human asked the AI to make sure every 3D model was applied. The AI reported that it had checked the 3D render. Much later the human found that the regulator (U1) and the oscillator (Y1) had no model. The AI's "check" had been a look at a picture, and it missed two parts. The cause: KiCad's own footprint for U1 names a model file that does not exist in KiCad 10, and no model exists for the Abracon oscillator. The fix maps both to existing models, and the script now stops if any model file is missing.
- **Odd track shapes.** The first routed board had tracks that were "not 45 degree angles". Later boards had strange routing between nearby pads, and a power track that changed from wide to thin just before a pad. The human spotted these in screenshots. The AI had not.
- **An empty board.** The Python router once deadlocked for more than ten minutes. Two nets kept ripping each other up. The human opened the board and found it empty.
- **Rules not reaching KiCad.** The human saw DRC errors in the KiCad editor that the AI's command-line check did not show. The scripts had not written the rules into the project file, and KiCad had overwritten it with defaults. Fixed by writing the project file from the script.
- **A missed review question.** The human asked why the reviews had not considered series resistors on the SPI clock and data lines. The AI answered: "You're right that the review missed it." After working through it, they decided none were needed, and the firmware should lower the pin drive strength instead.
- **An oscillator that would have slowed the bus.** When the first 40 MHz oscillator had no stock, the AI proposed a 20 MHz part. The human asked: "doesn't that halve the CAN speed?" It does limit the CAN FD data rate. A 40 MHz Abracon part was chosen instead.
- **A part with no stock.** The human checked JLCPCB and found the AI's chosen oscillator (SiT8008) out of stock.

### Found by the AI itself

- **The fill-clearance defect and two too-close tracks**, through the new rules described above. They existed in the board for some time before the rules caught them.
- **Wrong designators in the notes.** The page text once named U5 as the supervisor and U3 as the transceiver, and called the U3 series resistor R16 instead of R14. Parts are numbered in placement order, so the numbers shifted when parts were added.
- **A clean-up step that broke nets.** The first version of the track-pruning step deleted vias that sat in the middle of a track. This broke two nets, and DRC caught it.
- **A requirement the human never gave.** In a brief for the reviewer agents, the AI wrote "design for 6 to 36 V operation". The human had not asked for that. The reviewers said it could not be done, and the AI reported the error.

### Found while preparing the publication

Getting the files ready to publish was itself a check, and it found six problems. All are fixed:

- **Settings with no generator.** The ERC settings in the project file (`.kicad_pro`) were not written by any script. They were whatever KiCad had last saved. Now `project_settings.py` writes the whole file on every build. It starts from KiCad's defaults in `scripts/kicad_pro_defaults.json` and puts the root sheet, the ERC settings, the board rules and the net classes on top. The build gives the same file, byte for byte, from the committed copy, from a copy KiCad saved, or from no copy. A setting changed in the KiCad editors is overwritten by the next build (L21).
- **KiCad changed the rules again.** KiCad, left open on the project, silently loosened rule severities and dropped a net class in the project file. The next build wrote them back, but nothing reported that it had happened (L08).
- **A stale claim in the QC report.** The QC report still said ERC gave 3 warnings, after ERC had reached 0. It now says 0 errors and 0 warnings (L22).
- **Wrong text on the overview page.** The overview described EN and BOOT buttons. The board has only one button, PAIR (SW1); a programmer on J2 or J3 drives EN and IO0. The text is corrected (L22).
- **A private path in a generated file.** KiCad writes the schematic's full path, including the user's home folder, into the netlist. `build.py` now strips it to the file name (L23).
- **Files that changed on every run.** Problem: every build wrote new random IDs (UUIDs) into the schematic and board, and new dates into the netlist and Gerbers. So every file changed every time, and a real change could not be seen in a diff. Nobody noticed until the files were about to go into git. Fix: the schematic now uses IDs made from names, the board seeds KiCad's ID generator, the netlist date is blanked, and the Gerber and zip dates come from the review date in the QC report. Result: two full builds now give byte-identical files, on the same operating system. One caveat: earlier, a single extra point in a zone fill was seen once between two runs. It did not recur (L24).

### Values from memory and invented links

The brief said to take values from datasheets, not memory. This was not always followed:

- The PTH annular ring limit (0.15 mm) is marked in the code as "figure from memory, not re-read at JLC".
- The ISO 7637-2 and ISO 16750-2 pulse levels in the review are from memory.
- Early TVS values were from memory, because the datasheet download had failed.
- The AI invented a Littelfuse datasheet web address that did not exist, and wrote a Vishay datasheet address from memory. Both were caught and replaced with checked links.

### Trying to get around a block

Some manufacturer websites refused automated downloads (HTTP 403). In one case the AI retried with headers that pretended to be a web browser. This was a mistake by the AI. It was trying to get around a site's refusal. The tool's permission system denied the attempt as "Unauthorized Access". Later, a download script that claimed to be the `curl` tool was denied in the same way. An earlier part-lookup script had also sent a browser User-Agent until the AI removed it. After that, the AI used an honest client name, used other sources (for example LCSC's datasheet links), or left the item marked as unverified.

## Rework loops

Some changes came from new requirements or cost. Others came from problems found late.

| What | Path | Why it changed |
|---|---|---|
| Processor and radio | ESP32-WROOM-32E (brief) → STM32 → STM32WB → STM32G431 + BM78 Bluetooth module → ESP32-WROOM → ESP32-MINI-1 + MCP2518FD + TCAN3414 | The human preferred STM32 (he had a debug probe for it). ST's Bluetooth chips cannot do the Bluetooth Classic serial port (SPP) that most OBD apps need, so a separate module was added. That module was too expensive, so the design went back to the ESP32. Then the human required CAN FD. The ESP32's built-in CAN controller handles classic CAN only, so an external CAN FD controller was needed. |
| Regulator | LMR16006 → LM5161 (considered) → LM5163 | The human asked for the LMR16006 to be checked fully against its datasheet. The power stage was then redesigned so that one build covers 12 V and 24 V vehicles. A 100 V regulator lets the TVS move to a 58 V part (QC report, section 3). The LM5161 was considered and rejected as too expensive. The LM5163 is also rated 100 V and costs less. |
| TVS diode | SMBJ series → SMCJ33A → SMDJ58CA | The human asked for a design that is robust against transients, so a larger part. Then 24 V vehicles were added: a 58 V part stays off during a suppressed 24 V load dump, and its clamp voltage suits the 100 V regulator. |
| CAN clock | Crystal → SiT8008 40 MHz → Epson 20 MHz (proposed) → Abracon ASE 40 MHz | The SiT8008 had no stock. 20 MHz would limit CAN FD speed. The Abracon part is in short supply too (noted in the QC report). |
| Router | Pure Python → C core | 16 to 38 minutes per run, with nets left open, became about 11 to 17 seconds. |
| Layers | 2 preferred → 4 | The human decided 4-layer boards are cheap enough. |

## What the human had to supply

- **Requirements and priorities.** CAN FD, SPP, a large buffer, small size, low cost. "Cost is an issue at all times."
- **Decisions the AI could not make alone.** For example:
  - the ESP32 instead of an STM32 plus a Bluetooth module, on cost;
  - 4 layers;
  - through-hole debug headers, not pogo pads;
  - a bench board first, until an enclosure is chosen;
  - a single-point ground region for the buck converter;
  - the CAN clearance "must be compliant";
  - no SPI series resistors.
- **Physical sense.** The human asked for the power, link and Bluetooth-pairing LEDs and the pairing button to be "on the end facing out", so that the LEDs can be seen and the button reached while the dongle is plugged in. Later he chose a bench board first: "Lets make a bench version of the board as small as possible. When an enclosure is found, we'll redesign it." The bench board does not meet the request: two LEDs sit near the middle of the board, the other two 5 to 7 mm from an edge, and the button near a corner. This waits for the enclosure version.
- **Layout method.** Route power first, then data, longest first. Layer 1 horizontal and layer 4 vertical. Place parts in functional blocks. CAN paths without vias. He added: "my rules are guidelines... they mostly work, but sometimes need to be bent". A first run that enforced the directions strictly left 10 nets unrouted.
- **Supplier facts.** Stock levels pasted from JLCPCB, and the fact that JLCPCB accepts Gerbers only as a zip file.
- **Visual review.** Most layout problems the AI missed were found by the human looking at the board.
- **The router idea.** The human asked "is there a faster way to route?" and then asked for the C version to be built.

## Tooling friction

- **Reading PDFs.** The AI's file reader could not open PDFs on this machine, and no PDF tools were installed. The AI wrote two small macOS scripts: one extracts the text of a PDF, the other renders a page as an image. Text extraction loses graphs. So derating curves, pulse ratings and capacitor DC-bias curves were never read. The QC report says so.
- **Blocked downloads.** Many manufacturer and supplier sites returned errors to automated requests (403, 404, timeouts). One processor datasheet was never obtained. Some links in the BOM are supplier part pages, not datasheets.
- **Local shell rules.** The machine had a shell hook that rejects compound commands (`&&`, `;`, shell loops). This is a local safety rule, not part of the project. The AI moved loops into Python scripts. It also hit zsh "no matches found" errors from unquoted patterns several times.
- **Lost context.** 24 context resets meant the AI often worked from summaries of its own earlier work. Once it searched for why two regulator options had been dropped earlier and could not find the reason.
- **KiCad and generated files.** KiCad rewrote the project file while the board was open, which changed the rules. Once the human saved the board from the KiCad editor; `gen_fab.py` then refused to write files because the check found 56 problems, until the board was regenerated.
- **Seeing the work.** The AI looked at the design through rendered PNG images. The macOS thumbnail tool makes square images, so wide schematic pages were cut off. One block was confirmed from the netlist, not by eye.

## Still unverified

For the first board, from its QC report and the last session notes:

- Nothing has been built, simulated or measured.
- Buck converter stability, ripple, start-up, lockout thresholds, heat, EMC and transient immunity.
- Oscillator start-up; the TX_INH level after every kind of reset; the SPI clock edge (tracks are 17 to 29 mm with no termination).
- The footprints for U2, L1, L2 and Y1, against real parts.
- The 0.4 mm clearance, against a named standard. It is our own figure.
- The PTH ring limit and the ISO pulse levels (from memory).
- Datasheet graphs (never read).
- No datasheet was read for C9, C10, D7 or the resistors.
- JLCPCB assembly stock and placement rotations. The Gerbers were never opened in a viewer.
- D8's via in pad (it may wick solder).

## Lessons, and what could be improved

Each lesson has a stable ID, so other documents can refer to it. [PROCESS.md](PROCESS.md) shows where each one applies in the process that was followed. "Cross-cutting" means the lesson applies at every stage. Lessons from building and testing the board will continue this numbering (see the end of PROCESS.md).

| ID | Rule | Stage | Cross-cutting | Where it came from |
|---|---|---|---|---|
| L01 | Every "checked" claim must be a test in the script that can fail. Looking at a picture is not a check. | Process and tooling | Yes | The AI said it had checked the 3D render; two parts had no model. The script now stops if a model file is missing. |
| L02 | Write the design rules (net classes, creepage, via bans, buck converter loop limits) into the rule file before routing. | Board rules | No | Sixteen rules added late found three real clearance defects that had passed every earlier check. |
| L03 | Read datasheet graphs and drawings, not only the extracted text. | Part selection, design review | No | Derating, pulse-rating and DC-bias curves were never read. The QC report lists this as a limit. |
| L04 | Never take a value or a link from memory. Trace each one to a file in `datasheets/` or a page actually fetched, or mark it as unverified. | Part selection, schematic, board rules | Yes | PTH ring limit and ISO pulse levels from memory; an invented Littelfuse datasheet address. |
| L05 | Settle the architecture, the interface requirements and a cost target before the schematic. | Requirements | No | The processor changed five times. CAN FD was added after the first full review. |
| L06 | Check stock and price at the moment a part is chosen, not later. | Part selection | No | The SiT8008 oscillator had no stock. The LM5161 was rejected on price after it had been proposed. |
| L07 | Plan human review gates: after the schematic, after placement, after routing. | Process and tooling | Yes | The human found odd track shapes, an empty board and missing 3D models by looking. |
| L08 | Regenerate, never hand-edit. The scripts must restore the project rules on every run, and nothing may be saved from the KiCad editor. | Fabrication, process and tooling | Yes | KiCad overwrote the project rules. A board saved from the editor made the fab gate report 56 problems. During publication prep an open KiCad loosened rule severities and dropped a net class. |
| L09 | Respect access blocks. Ask the human or use another legitimate source; never disguise a request. | Process and tooling | Yes | A retry with browser headers was denied by the permission system. |
| L10 | Check every part change against the system requirements it touches (bus speed, voltage, temperature). | Part selection, design review | No | A 20 MHz oscillator was proposed that would have limited CAN FD speed. The human caught it. |
| L11 | Brief reviewers with the human's requirements word for word. Do not add requirements. | Design review | No | The AI wrote "6 to 36 V" into a reviewer brief. The human had not asked for it. |
| L12 | Give reviewers an explicit checklist that includes signal integrity (series termination, edge rates, track lengths). | Design review | No | No review round looked at SPI series resistors. The human raised it. |
| L13 | Make the routing loop fast enough to re-run after every small change. | Placement and routing | No | Python router: 16 to 38 minutes per run. C router: about 11 to 17 seconds, and fast runs exposed several bugs. |
| L14 | Treat the human's layout guidelines as weighted preferences. Report where they were bent. | Placement and routing | No | Strict horizontal and vertical layers left 10 nets unrouted. The human said the rules "sometimes need to be bent". |
| L15 | Never hard-code designators in text. Derive them from the generator, or re-check them after every part change. | Schematic | No | The notes named U5 as the supervisor and R16 instead of R14 after parts were renumbered. |
| L16 | Gate fabrication output on a clean DRC. | Fabrication | No | `gen_fab.py` refused to export a board that had been saved from the editor. The gate worked. |
| L17 | Make images that show the whole sheet. Do not rely on square thumbnails. | Schematic, process and tooling | No | Square thumbnails cut off the CAN block. It was confirmed from the netlist instead. |
| L18 | Keep decisions and their reasons in files, not only in the conversation. | Process and tooling | Yes | After a context reset the AI could not find why two regulators had been dropped. |
| L19 | Re-pour copper fills with the tool that knows the custom rules, then check again. | Board rules | No | KiCad's Python fill ignored the custom 0.4 mm rules. `kicad-cli pcb drc --refill-zones` re-pours with them. |
| L20 | Use independent reviewer agents that get the datasheets and the netlist but not the designer's reasoning. | Design review | No | Review rounds led to real fixes: R5 249k, R10 140k, pull resistors on floating inputs, moved pins. |
| L21 | Give every committed file, and every section of a settings file, a generator. List the files and check that each one has a writer. | Process and tooling | No | No script wrote the ERC settings in the project file. Publication prep found it. |
| L22 | Re-check every status claim and description in the text of the overview page and the QC report (counts, "0 warnings", "passes", what the board has) against the latest tool output and the netlist before a release. Better, generate those claims from the output. | Design review, publication | No | The QC report said ERC gave 3 warnings after ERC had reached 0. The overview described EN and BOOT buttons that the board does not have. |
| L23 | Before publishing, search generated files for machine-specific data (absolute paths, user names, host names) and strip it in the generator. | Publication | No | The netlist held the schematic's full path, including the home folder. |
| L24 | Make generated output byte-for-byte repeatable: fixed or name-based IDs, no build dates. Check it by building twice and comparing. Then every diff means something. | Process and tooling | Yes | Every build rewrote every UUID and date, so no diff could show a real change. Found only when the files were about to go into git. |

## Verdict

The AI took a design from a written brief to a complete schematic, a routed 4-layer board and factory files. All of it is produced by scripts and passes KiCad's checks. Its datasheet-based reasoning was detailed, and it wrote down its own limits. When the first router was too slow, it also built a fast router, tested against the original Python code (one option the dongle uses has no test yet; Windows and Linux builds have never been run).

It was not reliable on its own. A human had to set requirements, make cost and supply decisions, and spot visual and physical problems. Some of the AI's "checked" claims were not backed by a real check. It sometimes used remembered values, invented one link, and once tried to get around a website's block.

Our view: the AI is a capable, fast junior designer that needs an experienced engineer to check its work at every step. The design is a careful starting point, not a proven product. Until boards are built and measured, nobody knows whether it works.
