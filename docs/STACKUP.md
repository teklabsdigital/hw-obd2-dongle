# Stack-up and controlled impedance

The board: 4 layers, 45.7 x 31.6 mm, made by JLCPCB. This page holds the stack-up and the impedance figures the board is specified to, and says where the board as routed today departs from them. The JLCPCB order notes ([hardware/jlcpcb/ORDER_NOTES.md](../hardware/jlcpcb/ORDER_NOTES.md)) cite it. The same figures are kept in one block in `scripts/gen_fab.py`; a change of stack-up is one edit there and one here.

## Stack-up

JLCPCB **JLC04101H-7628** (Standard/Finished thickness 1.02mm±10%), 4 layers, 1 oz outer copper, 0.5 oz inner copper.

- On the order form: 4 layers, thickness 1.0 mm, outer copper 1 oz, inner copper 0.5 oz; in the Layer Stackup dialog, the button `JLC04101H-7628` ([datasheets/JLCPCB_order-form_stackup-dialog_1.0mm.txt](../datasheets/JLCPCB_order-form_stackup-dialog_1.0mm.txt)). JLCPCB's impedance calculator names it `JLC04101H-7628(Standard/Finished thickness1.02mm±10%)` and marks it as recommended.
- Source of every figure below: the user's run of JLCPCB's impedance calculator (https://jlcpcb.com/pcb-impedance-calculator) on 2026-11-29, [datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.png](../datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.png) and its `.txt`. This run is in force. It replaces the JLC04101H-3313A stack-up the board was first laid out for (those records are in git history).

| Layer | Material | mil | mm | Use on this board |
|---|---|---|---|---|
| L1 | Outer copper 1 oz | 1.38 | 0.0350 | Top: all parts, signals, RF line, CAN lines |
| Prepreg | 7628, RC 49%, 8.6 mil | 8.28 | 0.2104 | L1 to L2 dielectric |
| L2 (In1) | Inner copper | 0.60 | 0.0152 | GND plane (reference for RF and CAN) |
| Core | 0.5 mm H/HOZ without copper | 19.68 | 0.5000 | |
| L3 (In2) | Inner copper | 0.60 | 0.0152 | +3V3 plane |
| Prepreg | 7628, RC 49%, 8.6 mil | 8.28 | 0.2104 | |
| L4 | Outer copper 1 oz | 1.38 | 0.0350 | Bottom: signals |

Total 1.0212 mm, the sum of the mm column (not printed by the calculator). No tracks on L2 or L3 today.

## Controlled-impedance lines: specified

| Line | Nets | Calculator type | Target | Track | Spacing / gap |
|---|---|---|---|---|---|
| RF line | RF_2G, RF_50R, antenna feed (U2 to L5 to L6 to the printed antenna) | Coplanar Single Ended, L1 over L2 | 50 ohm | 13.73 mil (0.3487 mm) | 20.0 mil (0.508 mm) to copper each side |
| CAN bus | CANH, CANL (J1 to D8) | Differential Pair (Non coplanar), L1 over L2 | 120 ohm differential | 7.75 mil (0.1969 mm) | 15.7 mil (0.3988 mm) between the lines |

The mm values are converted from mil (1 mil = 0.0254 mm); the calculator prints mil only. Impedance tolerance entered in the calculator: ±0.5 %.

## As routed today: where the board departs from the specification

The board was re-sized to these figures on 2026-11-29 (the RF line widened in place, the ground copper pulled back to 0.508 mm, the CAN lines widened); the engineer's KiCad edits of the same day (parts, tracks and the CAN widths) are included. Measured on the board as built (track edge to the nearest copper of another net on L1, sampled every 0.05 mm, fills included; `scripts/gen_fab.py` repeats the measurement on every build and prints it in the order notes):

| Line | Specified | As routed | Difference |
|---|---|---|---|
| RF line, track | 0.3487 mm | 0.3487 mm, 7.6 mm long, L1 only, no vias; two short necks at the drawn 0.3058 mm (below) | none, except the necks |
| RF line, gap to copper | 0.508 mm | typical (median) 0.509 mm; smallest 0.129 mm, at U2's pins | under 0.508 mm along about 1.3 mm only (below) |
| CAN, tracks | 0.1969 mm | 0.1969 mm, CANH 7.3 mm and CANL 7.5 mm long, L1 only, no vias | none |
| CAN, spacing between the lines | 0.3988 mm, as a coupled pair | 1.06 to 2.32 mm edge to edge: two single lines, not a coupled pair | not a pair |

- RF line: the gap is under 0.508 mm only where a pad forces it: at U2's 0.4 mm pitch pins (U2 pins 41 and 43 and the VDDA_RF track at the pins, 0.13 to 0.15 mm; U2's ground pad 0.50 mm) and at two match parts' ground pads (C44 pad 2 0.486 mm, C42 pad 2 0.491 mm). The ground fill and every ground via keep 0.508 mm. Necks at the drawn 0.3058 mm: 0.40 mm out of U2 pin 42 (at 0.3487 mm it would pass pins 41 and 43 at 0.126 mm, under the 0.127 mm minimum) and the last 0.01 mm inside the antenna's feed pad (at 0.3487 mm its end would reach into the antenna keep-out). The stubs from the line to the shunt parts (C42, C43, C44, C45, D9) stay 0.15 mm, with their drawn 0.31 mm gap. About 0.08 mm at the line's ends has no L2 ground under it.
- CAN: the lines leave J1's header pads 2.54 mm apart (centre to centre) and end on D8's two pads 1.26 mm apart; between them they run as two single lines, never 0.40 mm apart. The gap to all other copper is 0.40 mm or more. About 2.9 mm of the two lines in all, next to J1's header pads, has no L2 ground under it (the plane's clearance round those pads).
- The board file's own KiCad stack-up is JLC04101H-7628 (7628 RC49% 0.2104 mm, core 0.5 mm, Er 4.4 and 4.6); the build reads it back and stops if it differs (`check_stackup()` in `scripts/drc_check.py`). The KiCad layers sum to 1.0212 mm and the board thickness is set to the ordered 1.0 mm. The user expects the finished board slightly under 1 mm; JLCPCB's finished figure is 1.02 mm ±10 % (0.918 to 1.122 mm), so under 1 mm is inside its tolerance, not a promise.
- What follows: the RF line matches the 7628 figures apart from the necks and the gaps at U2's pins and two match pads, so the order notes now ask for impedance control on the RF line only. The CAN lines are not a coupled pair, so no differential impedance is asked for. The impedance of the routed copper is not calculated.

## Not verified

- The impedance of the routed lines: no field solver, no test coupon.
- JLCPCB's tolerance on the finished board: its laminated-structures page offers free standard impedance testing at ±20 % ([datasheets/JLCPCB_laminated-structures.txt](../datasheets/JLCPCB_laminated-structures.txt), line 134); its capability page gives ±10 % as standard ([datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt](../datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt), lines 406-407). The two pages differ.
- The CAN stub on the board (J1 to D8, about 7 mm of track) is short; that its impedance matters little at CAN FD edge rates is from memory, not verified.

## For the order

- Stack-up JLC04101H-7628, ordered 1.0 mm (finished 1.02 mm ±10 %), 1 oz outer, 0.5 oz inner.
- Castellated half-holes on J1's edge (7, pin 4 is the key). The nearest board corner is 6.91 mm from a castellated hole centre (pins 1 and 8), against JLCPCB's 3.0 mm minimum and 5.0 mm preferred ([datasheets/JLCPCB_castellated-PCBs_design-requirements.txt](../datasheets/JLCPCB_castellated-PCBs_design-requirements.txt), Table 2).
- Everything else for the order: [hardware/jlcpcb/ORDER_NOTES.md](../hardware/jlcpcb/ORDER_NOTES.md).
