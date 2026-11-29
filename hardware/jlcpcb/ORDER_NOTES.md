# JLCPCB order notes: obd2_dongle

Bluetooth OBD-II dongle (CAN / CAN FD), revision A (not built). Made by `scripts/gen_fab.py` from the board in this repository; do not edit by hand. Dates in the files: 2026-11-29.
Prices are not given here: read them from the order form.

## Files

- `obd2_dongle_gerbers.zip`: upload as the Gerber file (4 copper layers, masks, silkscreens, pastes, outline, PTH and NPTH drill files).
- `bom_jlcpcb.csv` and `cpl_jlcpcb.csv`: upload for PCB assembly.
- `not_fitted_by_jlcpcb.csv`: parts JLCPCB does not fit (below).
- `obd2_dongle_assembly.pdf`: assembly drawing for the bench, all references; not uploaded.

## Board

- Size 45.7 x 31.6 mm (from the outline). The outline has routed notches, including the antenna notch in one corner; they are in the Edge_Cuts file.
- 4 layers, 1 oz outer and 0.5 oz inner copper. Thickness: select 1.0 mm (the board file says 1.0 mm nominal); finished thickness 1.02 mm ±10 %.
- Stack-up: in the order form's Layer Stackup dialog select `JLC04101H-7628` (datasheets/JLCPCB_order-form_stackup-dialog_1.0mm.txt). JLCPCB's impedance calculator names it `JLC04101H-7628(Standard/Finished thickness1.02mm±10%)`, a standard stack-up (datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.txt). Layer table: docs/STACKUP.md.
- L1 top (parts), L2 In1 ground plane, L3 In2 +3V3 plane, L4 bottom. No tracks on L2 or L3.
- Smallest plated hole: 0.20 mm drill with a 0.45 mm pad, 36 holes (AE1, U2). JLCPCB charges more for "0.2mm or 0.25mm hole size with via diameter less than 0.45mm" (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt, line 203): these pads are not less than 0.45 mm; check which via option the order form needs.

## Impedance control

Specified (docs/STACKUP.md; the user's JLCPCB impedance-calculator run in force, datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.txt):

- RF line (RF_2G, RF_50R, Net-(AE1-A)): 50 ohm, "Coplanar Single Ended", L1 over L2: track 13.73 mil (0.3487 mm), trace to copper 20.0 mil (0.508 mm).
- CAN bus (CANH, CANL): 120 ohm, "Differential Pair (Non coplanar)", L1 over L2: tracks 7.75 mil (0.1969 mm), spacing 15.7 mil (0.3988 mm).

As routed (measured on the board by `scripts/gen_fab.py`: track edge to the nearest copper of another net on L1, sampled every 0.05 mm, fills included):

- RF line: track 0.3487 mm, 7.6 mm long, on F.Cu, 0 vias; stubs to the shunt parts 0.15, 0.31 mm. Gap to other copper: typical (median) 0.509 mm, smallest 0.129 mm.
  Under 0.508 mm along about 1.3 mm: 0.129 mm to track (VDDA_RF); 0.486 mm to C44 pad 2 (GND); 0.491 mm to C42 pad 2 (GND). The board's rules allow 0.127 mm there: at U2's pins and at the match parts' ground pads (hardware/obd2_dongle.kicad_dru, "RF line at U2's pins" and "RF line at the match parts' ground pads").
  About 0.08 mm of it has no L2 ground under it (at its ends).
- CAN bus: tracks 0.197, 0.197 mm, CANH 7.3 mm, CANL 7.5 mm long, on F.Cu, 0 vias. Gap to other copper: smallest 0.400 mm.
  The two lines are 1.06 to 2.32 mm apart (edge to edge): they are routed as two single lines, not as a coupled pair at 0.3988 mm, so a differential impedance does not describe them.
  About 2.9 mm of the two lines in all has no L2 ground under it, next to the connector's header pads (the plane's clearance round them).

What to ask JLCPCB for:

- Impedance control on the RF line at 50 ohm, with the figures above; nothing else.
- Testing: JLCPCB's laminated-structures page offers standard impedance testing free at +/-20 % and precision testing at a charge (datasheets/JLCPCB_laminated-structures.txt, line 134); its capability page gives +/-10 % as standard, +/-5 % on request (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt, lines 406-407). The two pages differ.
- The impedance of the routed lines is not verified (no field solver, no coupon).

## Castellated holes

- 7 plated half-holes on the J1 edge (pin 1, pin 2, pin 3, pin 5, pin 6, pin 7, pin 8; pin 4 is the key and has none), drill 1.0 mm, centred on the outline, copper and mask open on both sides.
- Select "Castellated Holes: Yes". With No, JLCPCB makes them with the ordinary process and does not promise the quality; Yes costs extra (datasheets/JLCPCB_castellated-holes_help.txt, Notes 1 and 2).
- JLCPCB minimums met: hole 0.6 mm and hole to hole 0.6 mm (datasheets/JLCPCB_castellated-holes_help.txt, Note 3; here 1.0 mm and 1.54 mm edge to edge); board 10 x 10 mm and thickness 0.6 mm (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt, lines 223-230, which give 0.5 mm for hole and hole to hole).
- JLCPCB's blog recommends at least 3.0 mm (5.0 mm preferred) from a hole to a board corner; the nearest outline corner here is 6.91 mm from a castellated hole centre (datasheets/JLCPCB_castellated-PCBs_design-requirements.txt, Table 2).
- No V-cut on the castellated edge: JLCPCB mills it (same file, Panelising).

## Assembly

- JLCPCB fits 87 parts in 53 BOM lines, top side only.
- Economic PCBA cannot be used: it does not support castellated holes (the stack-up, a standard one, would be allowed). Standard PCBA supports both, but its smallest single board is 70 x 70 mm, so this board must be ordered as a panel of at least 70 x 70 mm (datasheets/JLCPCB_pcba-capabilities.txt lines 85-122). These files are a single board: the panel (JLCPCB's or the user's) is still to be decided.
- Rotations in the CPL are KiCad's; check every part in JLCPCB's placement preview before paying.
- Parts not assembled by JLCPCB:
  - AE1 PCB antenna: not a part: excluded from BOM and position files (board copper)
  - C38 2.7p: do not populate (DNP)
  - C44 tune: do not populate (DNP)
  - C45 tune: do not populate (DNP)
  - C46 C dnp: do not populate (DNP)
  - C47 C dnp: do not populate (DNP)
  - D9 TPD1E0B04: do not populate (DNP)
  - D10 TPD2E2U06: do not populate (DNP)
  - J1 OBD header 1x8: through-hole, fitted by hand
  - J3 UART 1x5 1.27: through-hole, fitted by hand
  - J4 USB 1x3 1.27: through-hole, fitted by hand

## Silkscreen

- KiCad's DRC reports 3 bottom texts with strokes under the minimum line width ('CERN-OHL-P-2.0 License', 'open hardware', 'https://github.com/teklabsdigital/hw-obd2-dongle' and the line under it) and 3 bottom items partly over exposed copper, where the mask clips them (the logo polygon, 'open hardware', 'https://github.com/teklabsdigital/hw-obd2-dongle' and the line under it). JLCPCB's minimum line width is 0.15 mm (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt, lines 357-359). Each is accepted by name in scripts/drc_check.py: the texts are in Arial, and the user judges them on the first boards.

## From memory, not verified

- The Gerber and drill settings in scripts/gen_fab.py (Protel extensions, no X2, no netlist, mask subtracted from silk, Excellon in mm, PTH and NPTH in separate files, alternate oval drill mode) are JLCPCB's KiCad guide as remembered; the guide is not on file.
