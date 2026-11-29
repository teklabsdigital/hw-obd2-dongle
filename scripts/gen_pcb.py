"""gen_pcb.py - build obd2_dongle.kicad_pcb from the schematic netlist.

Run with KiCad's own Python (it needs the pcbnew module; `python3 scripts/kicad_env.py`
prints where it is), or through build.py.  From the repository root:

    KPY scripts/gen_pcb.py hardware/obd2_dongle.net hardware/obd2_dongle.kicad_pcb [--stage footprints|rules|setup|place|route|project]

Everything else it writes (footprint library, 3D models, fp-lib-table, rule file, project
file, DRC.json) goes into the folder of the board file.  "--stage footprints" writes only
the footprint library, its 3D models and fp-lib-table, and reads neither netlist nor board.

Stages are cumulative: "rules" writes an empty 4-layer board with the stack-up, the JLCPCB
constraints and the outline; "setup" adds the antenna keep-outs and every footprint of the
netlist: the parts with a fixed position (FIXED: the LED row, the PAIR button, the printed
antenna) at their places, every other part parked in rows below the board; "place" adds the
placement of every part, planes and fills (every part needs a PLACE entry: BR-02-60);
"route" (the default) also routes every net.

This is the ESP32-C5 board on the measured enclosure outline (45 x 31.6 mm, requirements
QC-07 to QC-13), grown to 45.7 mm along x for the antenna (DC-196), 1.0 mm JLC04101H-7628 stack-up (DC-229).  The converter constructs
(BUCK_AREA ... EXTRA_VIAS) are given relative to U1 and move with it (BR-02-60).  Re-run it for
every change; do not hand-edit the board, the next run overwrites it.
"""
import ctypes
import math
import os
import random
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))          # scripts/
REPO = os.path.dirname(HERE)
HW = os.path.join(REPO, "hardware")     # the KiCad project folder; main() sets it from the board path
sys.path.insert(0, HERE)
import kicad_env                                        # noqa: E402  KiCad install locations
from drc_check import split_parity, check_stackup       # noqa: E402

pcbnew = kicad_env.require_pcbnew("gen_pcb.py")
MM = pcbnew.FromMM
sys.path.insert(0, os.environ.get("GRIDROUTER_PATH", os.path.join(REPO, "..", "router")))
import gridrouter                                       # noqa: E402  fast C grid router (<repo>/../router)
from gridrouter.kicad import emit as emit_routes        # noqa: E402
FP_ROOT = kicad_env.footprint_dir()


def write_text(path, text):
    """UTF-8 with \\n line ends on every OS, so the files are the same wherever they are made."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


PROJECT_LIB = "obd2_dongle"
# Project footprints this board writes; the schematic names them for U2, AE1 and J1 (BR-02-56).
U2_NAME = "QFN-48-1EP_6x6mm_P0.4mm_EP4.7x4.7mm_ESP32-C5"        # Espressif land pattern
ANT_NAME = "PCB_Antenna_ESP32-C5-MINI-1_Mirrored"               # Espressif printed antenna
J1_NAME = "PinHeader_1x08_P2.54mm_Horizontal_NoPin4"            # keyed: pad 4 not loaded
J1_BASE = ("Connector_PinHeader_2.54mm.pretty", "PinHeader_1x08_P2.54mm_Horizontal")
# DC-198: J1 pins J1_X from the left board edge (the placement); a castellated half-hole on the edge
# on each pin axis, joined to its header pad by top and bottom strips.  datasheets/JLCPCB_castellated-
# PCBs_design-requirements.txt: hole 0.6 mm minimum, 0.8 to 1.0 recommended (lines 294, 313-315); ring
# 0.25 mm (300-306); pads reach in from the edge 0.5 mm minimum, 0.8 recommended (328-331, 352); the
# outline cuts through the hole centres (350).  (hole, ring, strip start in the footprint frame):
# 1.0 mm holes on the 2.54 mm pitch leave 1.54 mm between hole edges (0.6 minimum, 0.8 recommended,
# 297-305, 318-320); 1.5 mm strips leave 1.04 mm between neighbours, more than the 0.40 mm battery-side
# clearance at VBAT (pin 1).  The strip starts 0.6 mm from the pin, clear of the header hole (1.0 mm).
J1_X = 4.04
J1_CAST = (1.0, 0.25, 0.6)
NO_MODEL = (ANT_NAME,)                                           # board copper: no 3D model

# JLCPCB limits (RULES), net-class widths and clearances, and the nets in each class are
# defined in project_settings.py, which also writes them to the .kicad_pro.
from project_settings import (RULES, CLEAR, CLEAR_PWR, TRACK, TRACK_PWR,  # noqa: E402,F401
                              VIA_DIA, VIA_DRILL, VIA_DIA_PWR, VIA_DRILL_PWR, BUS_NETS, POWER_NETS,
                              RF_NETS, RF_TRACK, RF_CLEAR, SUPPLY_NETS, TRACK_SUPPLY, TRACK_BUS,
                              write_project)
import project_settings                                 # noqa: E402  title block
from qc_report import REVIEW_DATE                       # noqa: E402
PX = 3                          # extra router grid cells of clearance around those nets
# Functional blocks.  Each block is placed as a unit with its parts next to the pins they
# serve, and nets that stay inside one block are routed before any net that crosses the board.
# Every part of the netlist is in exactly one block (checked by check_modules()).
MODULES = (
    ("power", "J1 F1 D1 D2 C2 L2 R3 D12 C21 R49 C3 C4 U1 R4 R5 C5 R6 R7 C6 L1 C9 C10 C22 C11 "
              "R8 R9 R10 C7 C8 R50 R1 R2 C1"),
    ("can transceiver", "D8 U5 C19 R35 R36 R39 R42"),
    ("debug", "J3 R20 R21 R22 R23 J4 R43 R44 D10 C46 C47"),
    ("rf", "L3 C37 C38 C42 L5 C43 C44 L6 C45 D9 AE1"),
    ("mcu", "U2 Y1 L4 C39 C40 C24 C25 C26 C27 C28 C29 C30 C31 C32 C33 C34 C35 C36 R11 C14 U3 C16 "
            "R14 R12 R37 SW1 R13 C15 D3 D4 D5 D6 R15 R16 R17 R18"),
)
MODULE_OF = {ref: k for k, (_, refs) in enumerate(MODULES) for ref in refs.split()}
# Crystal nets (Espressif hardware design guidelines 1.4.3: "There should be no vias for the
# clock input and output traces"); the RF line (1.4.4: "routed on the outer layer without vias").
XTAL_NETS = ("Net-(U2-XTAL_P)", "Net-(U2-XTAL_N)", "Net-(C39-Pad1)")
# Routed straight after the power path, with one extra grid cell (0.1 mm) of spacing against crosstalk.
# CAN signal path: kept on the top layer, no vias (falls back to vias only if that fails).
NO_VIA_NETS = BUS_NETS + ("CAN_TX", "CAN_RX") + RF_NETS + XTAL_NETS \
    + ("FB", "Net-(U1-RON)", "UVLO", "Net-(C7-Pad2)")      # BR-02-69: the rule file's converter nets with no via
# BR-02-69 (DC-210, DC-214): routing order, long cross-board nets first.  EARLY_TOP: laid right after
# the CAN bus wires (the RF line comes between the CAN logic lines and the crystal lines), top layer
# only, fixed.  LONG_FIRST: the head of the main queue, after the battery-side power nets, in this
# order; then every other net that crosses blocks, longest first; then the nets inside one block.
# BR-02-69 item 7: the antenna ground-via fence.  Espressif gives no pitch; 1.0 mm is this
# project's choice (from memory, not verified: well under a tenth of the 2.4 GHz wavelength in FR-4).
# x: the via's edge 0.225 mm inside the antenna area's inner edge (x 39).
FENCE_X, FENCE_PITCH, FENCE_Y0, FENCE_Y1 = 38.55, 1.0, 0.8, 16.8
# BR-02-71 item 3: a second GND via beside AE1's ground point (pad 2 at (39.217, 0.725)), in the
# top fill: 0.70 mm from the pad centre, 0.56 mm from the fence's first via (FENCE_X, 0.725) and
# 0.585 mm from the fence via at y 1.8 (so that the fence keeps it); its edge 0.025 mm short of the
# antenna area (x 39).
GP_VIAS = ((38.75, 1.25),)
# BR-02-71 item 2: GND stitching vias beside the RF line (Espressif hardware design guidelines 1.4.4:
# "dense ground vias around for interference shielding"; 1.4.7: "dense ground vias ... near the
# antenna").  The guide gives no pitch: 1.0 mm is this project's choice, as the fence's (from
# memory, not verified).  Each via sits in the top ground fill just past the RF line's 0.31 mm gap.
RF_STITCH_PITCH = 1.0
EARLY_TOP = ("CAN_TX", "CAN_RX", "Net-(U2-XTAL_P)", "Net-(U2-XTAL_N)", "Net-(C39-Pad1)")
LONG_FIRST = ("VBAT_SENSE", "LED_PWR", "LED_CAN", "LED_LINK", "LED_PAIR", "PAIR_BTN", "CAN_SHDN", "CAN_STB",
              "DBG_TX", "DBG_RX", "DBG_TX_C", "DBG_RX_C", "USB_DP", "USB_DN", "USB_DP_C", "USB_DN_C")
DATA_NETS = BUS_NETS + ("CAN_TX", "CAN_RX", "USB_DP_C", "USB_DN_C", "USB_DP", "USB_DN") + XTAL_NETS

# ---------------------------------------------------------------------------
# Placement: one table, (reference, x, y, rotation degrees), board frame (mm, y down, origin at the
# top-left corner).  Every part but the fixed ones (FIXED_EDGES: the LEDs and SW1; FIXED_AT: AE1).
# BR-02-67 (DC-213): BR-02-66's floor plan (its placement table, report BR-02-66), copied exactly;
# zones by DC-210 and DC-212 (power below, CAN top left, U2 up and left with Y1 to its right, the
# antenna top right), J1 centred (DC-211).  The user then adjusts it by hand in KiCad; a later
# unit reads the positions back from that board into this table.  BR-02-68 (DC-213): every row is
# now the user's hand placement, read back from the board the user saved (commit 10d5944; 38 parts
# moved or turned).  The converter's copper shapes
# below are given relative to U1 and follow U1's entry here.
# BR-02-70: C42 as the user moved it on the routed board (commit 0704a9a): from (32.55, 13.575, 270)
# to (34.025, 11.125, 0), the RF shunt now beside L5 on the line's upper side.
# BR-02-80 (DC-226): the user's crystal and RF patch (commit 4346829) moved nine parts, read back
# here from that board: Y1, C30, C39, C40, C42, C44, C45, L6 and D9.  These are placed at the
# nearest nanometre (pt_nm()), as KiCad saved them; the other parts keep pt()'s truncation.
# BR-02-84: the user's hand edits of commit 7404c9a moved eight more parts, read back the same way:
# C5 (15.65, 28.85, 0 -> 19.1, 28.8, 270), C11 (y 29.05 -> 29.3), C14 (22.425, 7.725, 90 -> 7.57, 270),
# C25 (y 6.575 -> 6.105), R4 (x 17.3 -> 18.0), R5 (18.2, 28.85 -> 17.1, 28.7), R20 (22.95, 11.3 ->
# 22.94, 11.35) and R37 (22.94, 10.275 -> 22.91, 10.21).
# ---------------------------------------------------------------------------
PLACEMENT = (
    ("C1", 29.2, 19.3, 90), ("C2", 12.325, 26.8, 90), ("C3", 18.65, 22.85, 90), ("C4", 21.1, 22.43, 90),
    ("C5", 19.1, 28.8, 270), ("C6", 30.4, 22.43, 90), ("C7", 37.57, 25.5, 0), ("C8", 30.645, 26.8, 180),
    ("C9", 34.3, 27.8, 180), ("C10", 27.9, 28.95, 90), ("C11", 20.8, 29.3, 90), ("C14", 22.425, 7.57, 270),
    ("C15", 6.4, 1.675, 90), ("C16", 1.725, 1.05, 180), ("C19", 14.225, 5.375, 0), ("C21", 16.95, 18.85, 0),
    ("C22", 24.6, 28.95, 90), ("C24", 31.6, 18.3, 0), ("C25", 27.375, 6.105, 90), ("C26", 30.1, 7.3, 90),
    ("C27", 31.2, 7.3, 90), ("C28", 25.625, 6.85, 90), ("C29", 24.1, 6.85, 90), ("C30", 35.61, 10.11, 180),
    ("C31", 37.75, 15.675, 90), ("C32", 24.825, 4.575, 180), ("C33", 25.975, 16.5, 0), ("C34", 36.7, 15.65, 90),
    ("C35", 34.4, 18.6, 90), ("C36", 35.65, 15.65, 90), ("C37", 34.6, 15.65, 90), ("C38", 33.05, 16.3, 0),
    ("C39", 35.39, 5.5, 0), ("C40", 33.73, 10.12, 0), ("C42", 33.1, 11.1, 0), ("C43", 33.55, 13.575, 270),
    ("C44", 37.2, 10.2, 90), ("C45", 38.2, 7.97, 90), ("C46", 22.95, 14.425, 180), ("C47", 22.95, 16.425, 180),
    ("D1", 9.375, 23.195, 180), ("D2", 9.3, 16.4, 90), ("D8", 7.85, 8.18, 0), ("D9", 38.2, 5.86, 90),
    ("D10", 17.35, 15.3, 270), ("D12", 15.83, 22.95, 90), ("F1", 3.9, 29.6, 0), ("J1", 4.04, 24.69, 180),
    ("J3", 19.225, 7.37, 0), ("J4", 14.55, 13.05, 0), ("L1", 34.05, 23.25, 270), ("L2", 9.495, 26.795, 180),
    ("L3", 33.075, 15.225, 180), ("L4", 29, 6.9, 270), ("L5", 33.05, 12.1, 0), ("L6", 38.17, 10.48, 90),
    ("R1", 25.2, 19.5, 0), ("R2", 28.1, 19.3, 90), ("R3", 10.025, 29.825, 0), ("R4", 18.0, 26.7, 0),
    ("R5", 17.1, 28.7, 180), ("R6", 19.85, 30.7, 180), ("R7", 21.47, 26.2, 270), ("R8", 30.12, 25.3, 270),
    ("R9", 31.17, 25.3, 90), ("R10", 37.57, 22.65, 270), ("R11", 22.9, 9.225, 0), ("R12", 30.5, 16.225, 0),
    ("R13", 13.45, 3.59, 270), ("R14", 5.675, 3.55, 270), ("R15", 25.8, 2.9, 90), ("R16", 31.55, 2.9, 90),
    ("R17", 36.6, 2.9, 90), ("R18", 20.3, 2.9, 90), ("R20", 22.94, 11.35, 180), ("R21", 22.95, 12.35, 0),
    ("R22", 20.075, 5.3, 180), ("R23", 20.525, 15.7, 180), ("R35", 28.45, 16.225, 0), ("R36", 7.825, 5.775, 180),
    ("R37", 22.91, 10.21, 0), ("R39", 7.9, 10.5, 0), ("R42", 16.775, 12.825, 90), ("R43", 22.95, 13.4, 180),
    ("R44", 22.95, 15.425, 180), ("R49", 21.1, 18.3, 0), ("R50", 37.85, 28.7, 90), ("U1", 25.8, 23.7, 0),
    ("U2", 28.5, 11.9, 270), ("U3", 3.325, 2.545, 90), ("U5", 13.6, 8.65, 180), ("Y1", 34.23, 7.84, 180),
)
assert len({r for r, *_ in PLACEMENT}) == len(PLACEMENT), "a reference twice in PLACEMENT"
READBACK_PARTS = ("Y1", "C30", "C39", "C40", "C42", "C44", "C45", "L6", "D9",      # BR-02-80
                  "C5", "C11", "C14", "C25", "R4", "R5", "R20", "R37")             # BR-02-84
# BR-02-80: the text angles (degrees, as the board file stores them) of the fields the user's
# editor left unturned when it turned C30, C39, C44 and D9; the other fields follow the part.
# Set by readback_texts() after place_labels(); "${REFERENCE}" is the fab layer's user text.
_C30_FIELDS = ("Value", "Datasheet", "Description", "KiLib_Generator", "Manufacturer", "MPN", "Supplier", "Supplier PN",
               "${REFERENCE}")
READBACK_TEXT_ANGLES = {"C30": {f: 0 for f in _C30_FIELDS}, "C39": {"Reference": 90}, "C44": {"Reference": 90},
                        "D9": {"Reference": 90},
                        # BR-02-84: C5 and C14, turned by the user's editor (7404c9a), keep their texts at 90
                        "C5": {f: 90 for f in _C30_FIELDS + ("Reference",)}, "C14": {f: 90 for f in _C30_FIELDS}}


def readback_texts(fps):
    """BR-02-80: give the read-back parts' texts the angles the user's board has (READBACK_TEXT_ANGLES)."""
    for ref, angles in READBACK_TEXT_ANGLES.items():
        texts = [(f.GetName(), f) for f in fps[ref].GetFields()]
        texts += [(t.GetText(), t) for t in fps[ref].GraphicalItems() if t.Type() == pcbnew.PCB_TEXT_T]
        done = set()
        for name, t in texts:
            if name in angles:
                t.SetTextAngleDegrees(angles[name])
                done.add(name)
        assert done == set(angles), (ref, set(angles) - done)

# ---------------------------------------------------------------------------
# Converter (LM5163 datasheet 7.4.1), re-laid by BR-02-60 (DC-190: v1's rules, not v1's exact
# geometry).  v1's arrangement round U1 is kept (input capacitors left, inductor right, output
# capacitors below with their grounds up, feedback divider between them and the inductor, enable
# divider and on-time resistor at the left), with D12 at C4's VIN pad (DC-189), a third output
# capacitor C22 (DC-189: its ground on the island), C11 and the link R50 added.  Every construct is
# given relative to U1's centre (U1 at rotation 0) and moves with it.  Board frame.
# BR-02-67: the parts' positions are in PLACEMENT (BR-02-66 kept this arrangement round U1, with C5
# moved off the bottom notch and R50 above L1, BR-02-65 section 10 item 3); the copper shapes below
# follow U1's entry there.
# ---------------------------------------------------------------------------
UX, UY = next((x, y) for r, x, y, a in PLACEMENT if r == "U1")   # U1's centre
assert next(a for r, x, y, a in PLACEMENT if r == "U1") == 0, "the converter shapes assume U1 at rotation 0"


def U(x, y):
    """A point relative to U1 -> board frame."""
    return round(UX + x, 4), round(UY + y, 4)


def UR(x0, y0, x1, y1):
    return U(x0, y0) + U(x1, y1)


def UP(*pts):
    return tuple(U(x, y) for x, y in pts)


# Under the converter: no signal tracks on the bottom layer (the input end, left of D12, is left
# open for the VIN feed from the input stage), and under the switch node (SW, bootstrap, inductor
# pad) no +3V3 plane and no bottom-layer fill, only the ground plane.
# BR-02-81: two converter nets run on the bottom layer by design, in corridors cut out of the
# keep-out (BUCK_CORRIDORS): the output-voltage sense from C9 to R8 (LM5163 SNVSBB3A 7.4.1 item 8
# and 7.4.1.2: "route the voltage sense trace on a different layer from the inductor, SW node, and
# VIN so there is a ground plane that separates the feedback trace from the inductor and SW node")
# and the ripple-injection node from R10/C7 (beside L1, Fig. 7-19 "Type 3 ripple injection") to C8
# at the FB pin.  SW_AREA covers all switch-node copper: U1.8, C6, the SW fill, L1's SW pad and
# the R10 branch (BR-02-74 F24).
BUCK_AREA = UR(-8.2, -3.5, 13.0, 7.7)
BUCK_CORRIDORS = (UR(3.5, 0.75, 4.3, 5.6), UR(3.5, 5.6, 10.4, 6.4), UR(5.6, 2.65, 12.8, 3.45))   # not overlapping
SW_AREA = UR(1.7, -3.3, 12.8, 0.1)
# ground pads joined to the fill without thermal spokes: the converter's and the input stage's
# power parts, and U2 with the parts round it (Espressif hardware design guidelines 1.4.2: "The
# ground pads of the chip and surrounding circuit components should make full contact with the
# ground copper pour rather than being connected via traces")
SOLID_GND = ("U1", "C2", "C3", "C4", "C9", "C10", "C22", "D2", "D8", "J1", "J3", "J4", "U2",
             "Y1", "C14", "C24", "C25", "C26", "C27", "C28", "C29", "C30", "C31", "C32", "C33", "C34", "C35",
             "C36", "C37", "C38", "C39", "C40", "C42", "C43", "C44", "C45", "C46", "C47", "D9",
             "R5",              # BR-02-69: on the user's placement R5's ground pad got one spoke only
             "AE1")             # AE1's ground point: half its pad lies in the area's notch, no room for spokes (DC-197)
OUT_NET = "/+3V3_U1"            # the converter output, before the link R50 (DC-183)
# BR-02-81 (LM5163 7.4.1.1: "Place the output capacitor close to the VOUT side of the inductor, and
# connect the return terminal of the capacitor to the GND pin and exposed PAD of the LM5163"; "Use
# short, thick traces or copper pours (shapes)").  L1 stands upright right of C6 (SW pad up, VOUT
# pad down); C9 lies under L1's VOUT pad, + pad under it and ground pad toward U1.  OUT_FILL joins
# L1's VOUT pad, C9's + pad, C7's + pad and R50's pad 2 on the top layer.
OUT_FILL = UP((6.95, 0.55), (10.55, 0.55), (10.55, 1.25), (11.7, 1.25), (11.7, 3.4), (12.85, 3.4), (12.85, 4.75),
              (11.1, 4.75), (11.1, 5.9), (8.05, 5.9), (8.05, 2.5), (6.95, 2.5))
# +3V3_U1 along the bottom edge: C9's + pad to the + pads of C10, C22, C11 and R6 (left).
# BR-02-84: the user's edit (7404c9a): the top edge lowered from 5.0 to 5.7 (y 28.7 -> 29.4 on the board), the
# step at x -4.3 gone; the points as the user's editor left them (two on the top edge are in line).
CAP_FILL = UP((-5.4, 5.7), (-4.6, 5.7), (-4.3, 5.7), (11.1, 5.7), (11.1, 7.45), (-5.75, 7.45), (-5.75, 5.7))
# BR-02-81: the inductor now meets the output capacitors on the top layer, so the In2 piece of
# +3V3_U1 (BR-02-57 to BR-02-80) is gone and In2 is the +3V3 plane there again.
OUT_LINK = ()
# BR-02-81: switch node by a fill (7.4.1 item 3: "Locate the inductor close to the SW pin.  Minimize
# the area of the SW trace or plane"; 7.4.1.1: "Keep the trace connecting SW to the inductor as short
# as possible and just wide enough to carry the load current"): U1.8, C6's SW pad and L1's SW pad,
# 0.8 mm tall (U1.8's pad is 0.6 mm), 0.6 mm clear of the bootstrap pads.
SW_FILL = UP((3.1, -2.35), (7.2, -2.35), (7.2, -1.55), (3.1, -1.55))
# BR-02-81: VIN by a fill (7.4.1 items 1, 2 and 7): C3, C4, D12 and U1.2; it stays 0.4 mm from the
# island above it and from U1.3 (UVLO) below it.
# BR-02-84: the user's edit (7404c9a): the step under C4 lowered from -0.1 to 0.0 (y 103.6 -> 103.7 in the file).
VIN_FILL = UP((-10.7, -1.05), (-1.8, -1.05), (-1.8, 0.0), (-5.7, 0.0), (-5.7, 1.3), (-10.7, 1.3))
# Converter power ground (LM5163 datasheet 7.4.1 items 1, 4 and 6): input capacitors, output
# capacitors, GND pin and thermal pad share one top-layer island.  It meets the ground plane at one
# place only, the thermal vias under U1.  Signal grounds (feedback, on-time, enable) go straight to
# the plane with their own vias and never touch the island.  D12's ground pad sits on the island
# too (beside C3); C11 is an output capacitor, so its ground is on it as well.  BR-02-81: from the
# pad down to the strip under C22 and C10, right under the FB pin's divider to C9's ground pad;
# cut back round R7's ground pad and via, C8 and the injection via.  BR-02-84: the user's edit
# (7404c9a): the tongue to C11's ground pad 0.05 mm longer (5.45 -> 5.5), for C11 moved down.
ISLAND = UP((-11.0, -3.15), (1.65, -3.15), (1.65, 2.95), (3.55, 2.95), (3.55, 3.75), (6.35, 3.75), (6.35, 2.7),
            (7.75, 2.7), (7.75, 5.5), (6.35, 5.5), (6.35, 4.65), (-4.45, 4.65), (-4.45, 5.5), (-5.55, 5.5),
            (-5.55, 3.75), (-3.6, 3.75), (-3.6, 2.95), (-1.7, 2.95), (-1.7, -1.45), (-11.0, -1.45))
ISLAND_PADS = ("C3.2", "C4.2", "C9.2", "C10.2", "C22.2", "C11.2", "D12.2", "U1.1", "U1.9")
ZONE_PADS = ISLAND_PADS + ("C9.1", "C10.1", "C22.1", "C11.1", "L1.2", "R6.1", "R50.2", "C7.1")   # pads the router leaves to the zones
# router (not run since BR-02-80): nothing through the island or the converter fills
ISLAND_BLOCKS = (UR(-11.2, -3.35, -1.7, -1.25), UR(-1.9, -3.35, 1.85, 3.0), UR(-5.75, 2.75, 3.75, 4.85),
                 UR(3.35, 3.55, 7.95, 4.85), UR(6.15, 2.5, 7.95, 5.7), UR(-5.95, 4.8, 11.3, 7.65),
                 UR(6.75, 0.35, 13.05, 4.95), UR(2.9, -2.75, 7.4, -1.25), UR(-10.9, -1.25, -1.6, 1.5))
# Fills and planes: FILL_OUTLINE (after the outline below); the top-layer fill has a hole for the
# converter block (BR-02-81: the whole block, to the antenna area's edge and the bottom edge).
TOP_FILL_HOLE = UP((-11.25, -3.6), (13.05, -3.6), (13.05, 7.65), (-11.25, 7.65))
# Plane vias placed by hand for the router (not run since BR-02-80): none; the converter's vias are
# in CONVERTER_VIAS.
EXTRA_VIAS = ()
# U2's escape, fixed copper laid before the router runs (BR-02-63).  Board frame, mm.  The bare
# 0.4 mm QFN leaves room for one via column at most on each side, so the pins whose way out the
# router could not find (BR-02-62 FD-1) get it here: each entry joins the pads it names (the first
# is the one the router keeps; on a plane net all of them are done) with F.Cu tracks (width, points)
# and ends in vias (x, y), on inner-layer links (layer, width, points), or at a track end (x, y)
# from which the router carries on.  Every figure was checked against the pads' boxes for the
# class clearance (0.127 mm; 0.31 mm from the RF line outside U2's courtyard); the DRC checks them.
# BR-02-67: left out (U2_FIXED is empty).  The table below is BR-02-64's, for U2 at (29.6, 26.2);
# with U2 at its new place and new neighbours it no longer fits, so routing will redo it.  Kept as
# the record of what the fixed escape did.
S, T_ = TRACK_SUPPLY, TRACK
# BR-02-69 (DC-214, DC-207): U2's escape on the user's placement, by fixed copper.  Every point is
# written for U2 at (28.5, 11.9), rotation 270 (pins 1-12 along the top edge, 13-24 down the left,
# 25-36 along the bottom, 37-48 up the right), and U2P() shifts it with U2's PLACEMENT entry, so
# the copper moves with U2.  Figures were checked by hand against the pad edges of the neighbours
# for the class clearance (0.127 mm; via centre to a 0.127 mm track 0.416 mm); the DRC checks them.
# V_: the JLC track floor (0.09 mm), used only where two lines must pass between C28's pad and
# U2's pins 11 and 12 (0.625 mm between C25's pad and the pin tips; two 0.127 mm tracks do not fit).
V_ = RULES["track"]
_U2X, _U2Y, _U2A = next((x, y, a) for r, x, y, a in PLACEMENT if r == "U2")
assert _U2A == 270, "U2_FIXED is drawn for U2 at rotation 270"


def U2P(*pts):
    """Points drawn for U2 at (28.5, 11.9) -> U2's place in PLACEMENT."""
    return tuple((round(_U2X - 28.5 + x, 4), round(_U2Y - 11.9 + y, 4)) for x, y in pts)


U2_FIXED = (
    # top edge, right part: +3V3 pins 1 and 3 up into C27 / C26, one via right of C27
    dict(net="+3V3", pads=("U2.1", "U2.3", "C26.1", "C27.1"),
         tracks=((S, U2P((29.9, 8.95), (29.9, 7.9))), (S, U2P((30.7, 8.95), (30.7, 8.35), (31.0, 8.05), (31.0, 7.8))),
                 (S, U2P((30.1, 7.8), (31.95, 7.8)))),
         vias=U2P((31.95, 7.8))),
    # C26 / C27 ground pads joined, one via to their right (the crystal line runs above them)
    dict(net="GND", pads=("C26.2", "C27.2"), tracks=((S, U2P((30.1, 6.82), (32.0, 6.82))),), vias=U2P((32.0, 6.82))),
    # GND pins 2, 43, 47 into the exposed pad (its own vias go to the plane)
    dict(net="GND", pads=("U2.2", "U2.43", "U2.47"),
         tracks=((S, U2P((30.3, 8.95), (30.3, 9.7))), (S, U2P((31.45, 11.7), (30.7, 11.7))),
                 (S, U2P((31.45, 10.1), (30.7, 10.1))))),
    # crystal (no vias, DC-189): XTAL_P straight up into L4; XTAL_N up between L4 and C26, over C26 /
    # C27 and down into Y1 pin 3; L4 to Y1 pin 1 and C39 over the top.  About 9.5 mm each side.
    dict(net="Net-(U2-XTAL_P)", pads=("U2.5", "L4.2"), tracks=((T_, U2P((29.1, 8.95), (29.17, 8.6), (29.17, 7.45))),)),
    dict(net="Net-(U2-XTAL_N)", pads=("U2.4", "Y1.3"),
         tracks=((T_, U2P((29.5, 8.95), (29.55, 8.6), (29.55, 6.3), (32.45, 6.3), (32.45, 8.7), (33.65, 8.7))),)),
    dict(net="Net-(C39-Pad1)", pads=("L4.1", "Y1.1", "C39.1"),
         tracks=((T_, U2P((29.0, 6.42), (29.0, 5.6), (35.85, 5.6), (35.85, 7.0))), (T_, U2P((35.85, 7.3), (37.4, 7.3))))),
    # pin 6 (+3V3) to a via above L4; pin 7 (CHIP_PU) straight up between C25 and L4 to a via
    dict(net="+3V3", pads=("U2.6",), tracks=((S, U2P((28.7, 8.95), (28.73, 8.2))),), vias=U2P((28.73, 8.2))),
    dict(net="CHIP_PU", pads=("U2.7",), tracks=((T_, U2P((28.3, 8.95), (28.3, 4.7))),), vias=U2P((28.3, 4.7))),
    # pin 8 (+3V3) up into C25; C25, C28 and C29 joined along their +3V3 pads, a via left of C29
    dict(net="+3V3", pads=("U2.8", "C25.1", "C28.1", "C29.1"),
         tracks=((S, U2P((27.9, 8.95), (27.9, 7.9))), (S, U2P((27.375, 7.6), (23.175, 7.6)))),
         vias=U2P((23.175, 7.6))),
    # CAN_RX (no via, DC-189): under C25, C28 and C29 at V_, then between C14 and R11; the router
    # carries on from (21.8, 8.7)
    dict(net="CAN_RX", pads=("U2.9",),
         tracks=((V_, U2P((27.5, 8.95), (27.5, 8.25), (23.3, 8.25), (22.9, 8.7), (21.8, 8.7))),), ends=U2P((21.8, 8.7))),
    # VBAT_SENSE at V_ over pins 11 and 12 to a via at U2's top-left corner
    dict(net="VBAT_SENSE", pads=("U2.10",),
         tracks=((V_, U2P((27.1, 8.95), (27.1, 8.475), (26.0, 8.475), (25.5, 8.9))),), vias=U2P((25.5, 8.9))),
    # left edge: pins 14, 15 to vias above R37's row; pin 16 to R37; CAN_TX (no via) between R37 and
    # R20, the router carries on from (21.9, 10.8); pins 18, 19 to vias; pins 20 to 23 to their
    # series resistors
    dict(net="CAN_SHDN", pads=("U2.14",), tracks=((T_, U2P((25.55, 10.1), (25.0, 10.1), (24.55, 9.65), (24.55, 9.45))),),
         vias=U2P((24.55, 9.45))),
    dict(net="PAIR_BTN", pads=("U2.15",), tracks=((T_, U2P((25.55, 10.5), (25.0, 10.5), (24.35, 10.12))),),
         vias=U2P((24.35, 10.12))),
    dict(net="GPIO7_PU", pads=("U2.16", "R37.2"),
         tracks=((T_, U2P((25.55, 10.9), (24.6, 10.9), (24.0, 10.45), (23.45, 10.45))),)),
    dict(net="CAN_TX", pads=("U2.17",),
         tracks=((T_, U2P((25.55, 11.3), (24.7, 11.3), (23.95, 10.7875), (22.1, 10.7875), (21.9, 10.8))),),
         ends=U2P((21.9, 10.8))),
    dict(net="LED_PWR", pads=("U2.18",), tracks=((T_, U2P((25.55, 11.7), (24.85, 11.75))),), vias=U2P((24.85, 11.75))),
    dict(net="LED_CAN", pads=("U2.19",),
         tracks=((T_, U2P((25.55, 12.1), (25.15, 12.1), (24.98, 12.27), (24.5, 12.27), (24.37, 12.1))),),
         vias=U2P((24.37, 12.1))),
    dict(net="DBG_TX_C", pads=("U2.20", "R20.1"),
         tracks=((T_, U2P((25.55, 12.55), (23.95, 12.55), (23.95, 11.6), (23.6, 11.3))),)),
    dict(net="DBG_RX_C", pads=("U2.21", "R21.2"),
         tracks=((T_, U2P((25.55, 12.9), (25.2, 12.875), (23.75, 12.875), (23.46, 12.6))),)),
    dict(net="USB_DN_C", pads=("U2.22", "R43.1", "C46.1"),
         tracks=((T_, U2P((25.55, 13.3), (24.2, 13.3), (24.0, 13.4), (23.46, 13.4), (23.45, 14.42))),)),
    dict(net="USB_DP_C", pads=("U2.23", "R44.1", "C47.1"),
         tracks=((T_, U2P((25.55, 13.7), (24.2, 13.7), (24.0, 13.9), (24.0, 15.2), (23.6, 15.42), (23.46, 15.42),
                          (23.45, 16.42))),)),
    # bottom edge: LED_LINK and LED_PAIR to vias between the pins and R35 / R12
    # (a via keeps 0.2 mm from another net's SMD pad, the rule file's solder-mask strip: LED_PAIR's
    # sits right under pin 34, 0.205 mm above R12's pad; LED_LINK's goes left under the pins to the
    # gap between R35 and C33)
    dict(net="LED_LINK", pads=("U2.33",),
         tracks=((T_, U2P((29.5, 14.85), (29.5, 15.2), (29.2, 15.5), (27.5, 15.5), (27.2, 15.8))),),
         vias=U2P((27.2, 15.8))),
    dict(net="LED_PAIR", pads=("U2.34",), tracks=((T_, U2P((29.9, 14.85), (29.9, 15.47))),), vias=U2P((29.9, 15.47))),
    # right edge: +3V3 pins 44 to 46 joined to one via; CAN_STB down past the corner to a via;
    # VDDA_RF from pins 40 / 41 down the 0.49 mm gap beside C42 into L3
    # BR-02-70: pins 44 to 46 as the user redrew them (C42 moved up beside L5): the via up to
    # (32.475, 10.2) off pin 46's stub, pin 45 joined at a short bend
    dict(net="+3V3", pads=("U2.44", "U2.45", "U2.46"),
         tracks=((S, U2P((31.45, 10.5), (32.175, 10.5), (32.475, 10.2))), (S, U2P((32.0, 10.5), (32.0, 11.3), (31.45, 11.3))),
                 (S, U2P((32.0, 10.875), (31.875, 10.875), (31.85, 10.9), (31.45, 10.9)))),
         vias=U2P((32.475, 10.2))),
    # BR-02-70: CAN_STB whole, as on the user's board (they moved its jog at x 23.5 right by 0.63 mm
    # to clear R49's moved ground via): pin 37 down to a via, B.Cu to a via by R35, R35 on F.Cu, then
    # F.Cu along y 17.7 / 17.0 to a via at (13.0, 16.9), B.Cu up x 13.0, F.Cu into U5 pin 8.
    # Board frame, except the part at U2.
    dict(net="CAN_STB", pads=("U2.37", "R35.2", "U5.8"),
         tracks=((T_, U2P((31.45, 14.1), (31.45, 15.35))),
                 (T_, ((28.96, 16.225), (29.0, 16.225), (29.0, 16.2), (29.1, 16.3), (29.1, 17.0))),
                 (T_, ((29.1, 17.0), (28.6, 17.5), (27.6, 17.5), (27.4, 17.7), (24.23, 17.7), (23.53, 17.0),
                       (16.6, 17.0), (16.5, 16.9), (13.0, 16.9))),
                 (T_, ((13.0, 9.6), (13.0, 9.8), (12.3, 10.5), (11.1, 10.5), (11.1, 10.555), (11.125, 10.555)))),
         btracks=((T_, U2P((31.45, 15.35), (31.3, 15.35), (31.3, 15.2), (30.9, 15.2)) + ((29.1, 17.0),)),
                  (T_, ((13.0, 16.9), (13.0, 9.6)))),
         vias=U2P((31.45, 15.35)) + ((29.1, 17.0), (13.0, 16.9), (13.0, 9.6))),
    # not U2's: the RF branch from C45 up to the ESD diode D9 (no via, DC-195).  C45's ground pad
    # above C45.1 and C39 to its left leave one way, right of C45's ground pad (0.142 mm, the
    # match-part exception of DC-206) and 0.017 mm short of the antenna area at x 39.  Board frame.
    dict(net="Net-(AE1-A)", pads=("C45.1", "D9.2"),
         tracks=((RF_TRACK, ((38.4, 9.0), (38.83, 8.75), (38.83, 5.75), (38.55, 5.4))),)),
    # not U2's: the CAN pair (DC-204, DC-206 (a)), no vias, mirror-symmetric about D8's axis (y 8.18)
    # from J1 to D8.  CANL then passes between D8's ground pad and U5 pin 5 (corners 1.036 mm apart:
    # 0.432 mm each side of the 0.172 mm wire, against 0.40) into U5 pin 6; CANH runs straight on to
    # U5 pin 7.  D8's ground pad gets its via under D8's body, between the two wires.  Board frame.
    dict(net="CANL", pads=("J1.8", "D8.1", "U5.6"),
         tracks=((TRACK_BUS, ((4.04, 6.91), (4.9, 6.91), (5.22, 7.23), (9.525, 7.23), (10.24, 7.764), (10.6, 8.02))),)),
    dict(net="CANH", pads=("J1.7", "D8.2", "U5.7"),
         tracks=((TRACK_BUS, ((4.04, 9.45), (4.9, 9.45), (5.22, 9.13), (9.4, 9.13), (9.55, 9.28), (10.6, 9.28))),)),
    dict(net="GND", pads=("D8.3",), tracks=((S, ((8.79, 8.18), (7.8, 8.18))),), vias=((7.8, 8.18),)),
    # not U2's: UVLO, no via (rule file: enable divider network, 12 mm at most).  BR-02-70: the whole
    # net, pad edge to pad edge (BR-02-69's route, centre to centre, was 14.48 mm): C5 over the top
    # of C5 / R5 (their ground pads are joined below; y 28.1 keeps 0.46 mm from R4's VIN pad, 0.21
    # from R5's ground pad) into R5; R5 straight up into R4 and down into R6; R4 at 45 degrees past
    # D12's VIN pad (0.43 mm) and over R7's RON pad (0.26 mm) into U1 pin 3.  About 9.6 mm.
    # Board frame.
    dict(net="UVLO", pads=("R5.1", "C5.1", "R4.2", "R6.2", "U1.3"),
         tracks=((T_, ((15.4, 28.6), (15.9, 28.1), (18.35, 28.1), (18.7, 28.45))),
                 (T_, ((19.0, 28.45), (19.0, 27.5))),
                 (T_, ((19.3, 29.25), (19.3, 30.45))),
                 (T_, ((19.3, 26.1), (20.9, 24.5), (22.4, 24.5))))),
    # not U2's: the feedback divider's top (R8, C7) on +3V3_U1 drops to OUT_LINK on In2 beside C7
    # (the router does not see zones, so nothing else joined it to the converter output).  Board frame.
    dict(net="+3V3_U1", pads=("C7.1",), tracks=((S, ((37.8, 27.62), (38.3, 27.12))),), vias=((38.3, 27.12),)),
    # BR-02-70: the user's edits on the routed board (commit 0704a9a), carried as fixed copper.
    # VDDA_RF: pins 40 / 41 joined at x 31.85, then right at 0.25 mm and down x 32.825 at 0.3 mm
    # (where C42 was) into L3, and L3 to C38 at 0.3 mm.  The user's 0.0055 mm stub at
    # (31.995, 12.9) is left out (DRC: dangling track).  The 0.25 mm piece ends 0.07 mm short of the
    # 0.3 mm one (joined by overlap only); one 0.07 mm piece at 0.25 mm joins their ends, else
    # prune() takes the pair for a dead end.
    dict(net="VDDA_RF", pads=("U2.41", "U2.40", "L3.2", "C38.1"),
         tracks=((S, U2P((31.45, 12.9), (31.85, 12.9), (31.85, 12.5), (31.45, 12.5))),
                 (S, U2P((31.85, 12.9), (31.995, 12.9))),
                 (0.25, U2P((31.995, 12.9), (32.775, 12.9), (32.825, 12.95))),
                 (0.3, U2P((32.825, 12.95), (32.825, 14.385), (32.59, 14.62), (32.59, 15.22))),
                 (0.3, ((32.6, 15.2), (32.6, 16.3))))),
    # RF_2G: pin 42 out between pins 41 and 43, through L5.1 and up into C42 (moved).  BR-02-71
    # (FD-572): the user's 0.25 mm first piece widened to the RF class's RF_TRACK; it then passes
    # pin 41's and pin 43's pads and the VDDA_RF track at x 31.85 at 0.147 mm (U2's courtyard rule,
    # CLEAR 0.127), the same as the 0.05 mm RF_TRACK stub at the pin already did.
    dict(net="RF_2G", pads=("U2.42", "L5.1", "C42.1"),
         tracks=((RF_TRACK, U2P((31.45, 12.1), (31.5, 12.1))), (RF_TRACK, U2P((31.5, 12.1), (32.5, 12.1))),
                 (RF_TRACK, ((32.5, 12.1), (32.565, 12.1), (32.565, 11.36), (32.8, 11.125), (33.545, 11.125))))),
    # RF_50R: L5.2 down into C43, and along y 12.075 (the user moved it up 0.225 mm) to L6 and C44
    dict(net="RF_50R", pads=("L5.2", "C43.1", "L6.1", "C44.1"),
         tracks=((RF_TRACK, ((33.535, 12.1), (33.5, 12.1), (33.5, 13.095), (33.55, 13.095))),
                 (RF_TRACK, ((33.5, 12.3), (33.725, 12.075), (37.775, 12.075), (38.2, 12.5), (38.2, 13.195), (38.205, 13.2))),
                 (RF_TRACK, ((37.775, 12.075), (37.8, 12.075), (38.2, 11.675), (38.2, 11.335))))),
    # BOOT: pin 38 down x 31.95 into R12 (the router carries on from R12 to R23)
    dict(net="BOOT", pads=("U2.38", "R12.2"),
         tracks=((T_, U2P((31.45, 13.7), (31.875, 13.7), (31.95, 13.775), (31.95, 15.8), (31.525, 16.225), (31.01, 16.225))),)),
    # +3V3 pin 39 to its own via (the user's via is 0.5 mm)
    dict(net="+3V3", pads=("U2.39",), tracks=((S, U2P((31.45, 13.3), (32.0592, 13.3), (32.1546, 13.3954))),),
         vias=U2P((32.1546, 13.3954)), via_dia=0.5),
    # GND: C40 and C42 to one via beside C42's ground pad
    dict(net="GND", pads=("C40.2", "C42.2"),
         tracks=((TRACK_PWR, ((34.555, 10.175), (34.5, 10.175), (34.5, 10.6), (34.9, 11.0))),), vias=((34.9, 11.0),)),
    # GND: C43 to its via
    dict(net="GND", pads=("C43.2",), tracks=((TRACK_PWR, ((33.55, 14.055), (33.605, 14.0), (34.3, 14.0))),),
         vias=((34.3, 14.0),)),
    # GND: the C37 / C36 / C34 / C31 ground row to one via above C31 (the user removed the row's via
    # at (35.3, 14.4) and the fence via at (38.5, 14.8): FENCE_SKIP)
    dict(net="GND", pads=("C37.2", "C36.2", "C34.2", "C31.2"),
         tracks=((TRACK_PWR, ((34.6, 15.17), (34.6, 15.1), (37.6, 15.1), (37.7, 15.2), (37.7, 15.195), (37.75, 15.195),
                              (37.75, 14.2))),
                 (TRACK_PWR, ((35.65, 15.17), (35.6, 15.17), (35.6, 15.1))), (TRACK_PWR, ((36.7, 15.17), (36.7, 15.1)))),
         vias=((37.75, 14.2),)),
    # +3V3: L3.1 joined to C37 (the user removed L3's via at (35.5, 13.5)), and the C37 / C36 / C34 /
    # C31 supply row to its via at (38.5, 16.1).  The user's 0.047 mm piece inside C37.1 is left out.
    dict(net="+3V3", pads=("L3.1", "C37.1", "C36.1", "C34.1", "C31.1"),
         tracks=((TRACK_PWR, ((33.56, 15.225), (34.465, 16.13), (34.6, 16.13), (34.6, 16.1), (38.5, 16.1))),),
         vias=((38.5, 16.1),)),
    # Not the user's edit: Net-(D1-K) (battery side) as BR-02-69's router laid it and the user kept
    # it.  With the fixed copper above the router no longer finds R1.1 (the grid along this path,
    # 1.3 mm either side, is the same as in BR-02-69's run when the net is routed; the cause was not
    # found), so the route the user signed off is carried as it is.  0.6 mm vias, as the router's.
    dict(net="Net-(D1-K)", pads=("D1.1", "L2.1", "C2.1", "R1.1"),
         tracks=((TRACK_PWR, ((11.375, 23.195), (11.4, 23.195), (11.4, 23.2), (12.9, 21.7))),
                 (TRACK_PWR, ((11.375, 23.195), (11.3, 23.195), (11.3, 23.2), (10.6, 23.9), (10.6, 26.8), (11.5, 27.7),
                              (12.3, 27.7), (12.3, 27.75), (12.325, 27.75))),
                 (TRACK_PWR, ((10.6, 26.8), (10.6, 26.795), (10.595, 26.795))),
                 (TRACK_PWR, ((23.7375, 19.5), (23.8, 19.5), (24.8, 19.5)))),
         btracks=((TRACK_PWR, ((12.9, 21.7), (12.9, 21.4), (14.8, 19.5), (24.8, 19.5))),),
         vias=((12.9, 21.7), (24.8, 19.5)), via_dia=0.6),
    # GND: R49's ground via, which the user moved from (23.0, 17.8) to (23.23, 17.6)
    dict(net="GND", pads=("R49.2",),
         tracks=((TRACK_PWR, ((22.0125, 18.3), (22.0, 18.3), (22.0, 18.2), (22.4, 17.8), (23.03, 17.8), (23.23, 17.6))),),
         vias=((23.23, 17.6),)),
)
FENCE_SKIP = (14.8,)        # BR-02-70: fence vias the user deleted (y)
U2_FIXED_BR_02_64 = (
    # +3V3, pins 44 to 46 and 1, 3 with C26 / C27: one via right of C27 (C42 leaves no room on the right)
    dict(net="+3V3", pads=("U2.44", "U2.45", "U2.46", "U2.1", "U2.3", "C26.1", "C27.1"),
         tracks=((S, ((32.75, 25.6), (32.75, 24.8), (33.15, 24.8), (33.15, 22.35))),
                 (S, ((31.8, 23.25), (31.8, 22.7), (32.2, 22.2))), (S, ((31.0, 23.25), (31.0, 22.1))),
                 (S, ((31.2, 22.08), (32.3, 22.08))), (S, ((32.4, 22.1), (33.15, 22.35)))),
         vias=((33.15, 22.35),)),
    dict(net="+3V3", pads=("U2.39",), tracks=((S, ((32.55, 27.6), (33.3, 27.55))),), vias=((33.3, 27.55),)),
    dict(net="+3V3", pads=("U2.8",), tracks=((S, ((28.95, 23.1), (28.95, 21.6), (28.75, 21.3))),), vias=((28.75, 21.3),)),
    dict(net="+3V3", pads=("U2.24",), tracks=((S, ((26.65, 28.4), (26.2, 28.85), (26.2, 29.1))),), vias=((26.2, 29.1),)),
    # GND pins into the exposed pad (its own vias go to the plane)
    dict(net="GND", pads=("U2.2", "U2.43", "U2.47"),
         tracks=((S, ((31.4, 23.25), (31.4, 24.0))), (S, ((32.55, 26.0), (31.8, 26.0))), (S, ((32.55, 24.4), (31.8, 24.4))))),
    # VDDA_RF: pins 40 and 41 to L3 round the via of pin 39
    dict(net="VDDA_RF", pads=("U2.40", "U2.41", "L3.2"),
         tracks=((S, ((32.75, 26.8), (32.75, 27.2))), (S, ((32.75, 27.0), (33.9, 27.0), (33.9, 29.0), (33.7, 29.2))))),
    dict(net="BOOT", pads=("U2.38",), tracks=((T_, ((32.55, 28.0), (33.1, 28.0), (33.1, 30.0), (33.0, 30.1))),),
         vias=((33.0, 30.1),)),
    dict(net="CAN_STB", pads=("U2.37",), tracks=((T_, ((32.45, 28.4), (32.45, 29.3))),), vias=((32.45, 29.3),)),
    # the crystal pins: straight up to L4 and Y1, between the decoupling capacitors
    dict(net="Net-(U2-XTAL_P)", pads=("U2.5", "L4.2"), tracks=((T_, ((30.2, 23.25), (30.2, 21.68))),)),
    dict(net="Net-(U2-XTAL_N)", pads=("U2.4", "Y1.3"), tracks=((T_, ((30.65, 23.2), (30.65, 20.0), (30.8, 19.7))),)),
    # BR-02-64: pin 6 (+3V3) between XTAL_P and CHIP_PU, its via under L4 (moved up for it)
    dict(net="+3V3", pads=("U2.6",), tracks=((S, ((29.8, 23.1), (29.75, 22.5))),), vias=((29.75, 22.5),)),
    dict(net="CHIP_PU", pads=("U2.7",), tracks=((T_, ((29.4, 23.1), (29.4, 22.75), (29.26, 22.61), (29.26, 21.45),
                                                       (29.35, 21.3))),), vias=((29.35, 21.3),)),
    # CAN_RX and CAN_TX (no vias, DC-189): out past the decoupling capacitors, the router carries on
    dict(net="CAN_RX", pads=("U2.9",), tracks=((T_, ((28.6, 23.25), (28.6, 22.4), (28.0, 21.8), (28.0, 21.0))),),
         ends=((28.0, 21.0),)),
    # BR-02-64: VBAT_SENSE's via straight above pin 10, so that the corner above pin 13 takes the
    # vias of pins 14 to 16
    dict(net="VBAT_SENSE", pads=("U2.10",), tracks=((T_, ((28.2, 23.1), (28.15, 22.55))),), vias=((28.15, 22.55),)),
    # BR-02-64 (DC-207): the left side, pins 14 to 23, all fixed.  Pins 14, 15 and 16 go up beside
    # the pins to three vias in the corner above pin 13; CAN_TX (17) turns up into the gap between
    # R11 and R20 and leaves on the top layer; pins 18 and 19 drop to two vias in the pocket between
    # CAN_TX and pin 20; pins 20 to 23 join the U2-side pads of R20, R21, R43 and R44 (R20, R43 and
    # R44 turned), and USB_DN_C / USB_DP_C go on between the pads of R44 and C46 to C46 and C47.
    dict(net="CAN_SHDN", pads=("U2.14",), tracks=((T_, ((26.65, 24.4), (26.155, 24.4), (26.155, 23.6), (26.4, 23.35))),),
         vias=((26.4, 23.35),)),
    dict(net="PAIR_BTN", pads=("U2.15",), tracks=((T_, ((26.65, 24.8), (25.89, 24.8), (25.89, 22.85))),),
         vias=((25.89, 22.85),)),
    dict(net="GPIO7_PU", pads=("U2.16",), tracks=((T_, ((26.65, 25.2), (25.63, 25.2), (25.63, 23.88), (25.3, 23.55))),),
         vias=((25.3, 23.55),)),
    # CAN_TX: left of the R column there is no top-layer way out (R3 and C21 on the battery side), so
    # it drops to a via there (DC-189: vias only if needed; reported)
    dict(net="CAN_TX", pads=("U2.17",), tracks=((T_, ((26.65, 25.58), (25.3, 25.58), (25.3, 24.9), (22.9, 24.9),
                                                       (22.5, 24.45))),), vias=((22.5, 24.45),)),
    dict(net="LED_PWR", pads=("U2.18",), tracks=((T_, ((26.65, 26.0), (26.2, 26.0), (26.05, 25.85), (25.6, 25.85),
                                                       (25.47, 26.0))),), vias=((25.47, 26.0),)),
    dict(net="LED_CAN", pads=("U2.19",), tracks=((T_, ((26.65, 26.4), (25.92, 26.38))),), vias=((25.92, 26.38),)),
    dict(net="DBG_TX_C", pads=("U2.20", "R20.1"),
         tracks=((T_, ((26.65, 26.8), (25.05, 26.8), (25.05, 26.1), (24.65, 26.1), (24.65, 25.8))),)),
    dict(net="DBG_RX_C", pads=("U2.21", "R21.2"), tracks=((T_, ((26.65, 27.17), (24.6, 27.17), (24.6, 26.9))),)),
    dict(net="USB_DN_C", pads=("U2.22", "R43.1", "C46.1"),
         tracks=((T_, ((26.65, 27.6), (24.65, 27.6))),
                 (T_, ((24.5, 27.9), (24.05, 28.35), (24.05, 29.3), (23.85, 29.5), (23.85, 29.65))))),
    dict(net="USB_DP_C", pads=("U2.23", "R44.1", "C47.1"),
         tracks=((T_, ((26.65, 28.0), (25.3, 28.0), (24.8, 28.5))),
                 (T_, ((24.45, 29.0), (24.45, 29.3), (24.3, 29.45), (24.3, 30.4), (23.95, 30.75))))),
    # +3V3 pads boxed in by the escape: R37.1, C28.1 and C29.1 share one via; R11.1 has its own
    dict(net="+3V3", pads=("R37.1", "C28.1", "C29.1"),
         tracks=((S, ((23.7, 22.11), (24.75, 21.4))), (S, ((25.72, 21.85), (24.75, 21.4))), (S, ((25.72, 20.25), (24.75, 21.4)))),
         vias=((24.75, 21.4),)),
    dict(net="+3V3", pads=("R11.1",), tracks=((S, ((23.49, 24.2), (22.9, 23.85))),), vias=((22.9, 23.85),)),
    # +3V3 at the VDDA_RF filter: L3.1, C37.1, C36.1 and C34.1 joined along their row, one via below
    # it, by the board edge (the router found no plane drop for them, BR-02-63 FD-1 (c))
    dict(net="+3V3", pads=("C37.1", "L3.1", "C36.1", "C34.1"),
         tracks=((S, ((34.63, 29.45), (34.8, 29.6), (35.5, 30.3), (35.7, 30.43))), (S, ((35.7, 30.43), (37.8, 30.43))),
                 (S, ((36.22, 30.43), (36.22, 31.0)))), vias=((36.22, 31.0),)),
    # CHIP_PU: C14.1 to R11.2 between their other pads, and a via left of C14
    dict(net="CHIP_PU", pads=("C14.1", "R11.2"), tracks=((T_, ((23.62, 23.15), (23.85, 23.4), (24.3, 23.95))),
                                                        (T_, ((23.45, 23.2), (22.7, 23.25)))), vias=((22.7, 23.25),)),
    # the outer pads of the series resistors, between the column and C21: one way down the gap
    # beside C21 and vias above and below it
    dict(net="DBG_TX", pads=("R20.2",), tracks=((T_, ((23.35, 25.35), (22.45, 25.05))),), vias=((22.45, 25.05),)),
    dict(net="DBG_RX", pads=("R21.1",), tracks=((T_, ((23.4, 26.65), (23.01, 26.65), (23.01, 26.0), (22.6, 25.7))),),
         vias=((22.6, 25.7),)),
    dict(net="USB_DN", pads=("R43.2",), tracks=((T_, ((23.35, 27.95), (23.01, 28.29), (23.01, 29.1), (22.75, 29.36))),),
         vias=((22.75, 29.36),)),
    dict(net="USB_DP", pads=("R44.2",), tracks=((T_, ((23.5, 29.0), (23.32, 29.2), (23.32, 30.3), (23.05, 30.65))),),
         vias=((23.05, 30.65),)),
)
# v1 positions (x, y, rotation degrees; v1's 50 x 36 mm frame) of the power path: the record that
# the loop-area comparison of BR-02-60 measures against.  Relative to U1: subtract V1_POWER["U1"].
V1_POWER = {
    "F1": (4.2, 1.6, 0), "D1": (10.9, 2.1, 180), "D2": (9.0, 7.6, 0), "C2": (15.45, 2.2, 270),
    "L2": (18.2, 2.1, 0), "R3": (21.2, 3.0, 270), "R1": (15.6, 6.6, 270), "R2": (15.6, 10.4, 270),
    "C1": (17.2, 10.4, 270), "C3": (24.1, 2.75, 90), "C4": (26.6, 2.33, 90), "U1": (31.3, 3.6, 0),
    "R4": (24.9, 6.3, 0), "R5": (24.9, 8.4, 180), "C5": (24.9, 10.0, 180), "R6": (27.95, 10.3, 180),
    "R7": (28.6, 7.95, 270), "C6": (35.9, 2.33, 90), "L1": (40.4, 2.6, 0), "C10": (31.15, 8.75, 90),
    "C9": (34.45, 8.75, 90), "R9": (37.65, 5.75, 0), "R8": (37.65, 7.35, 180), "C8": (37.65, 8.95, 180),
    "R10": (41.1, 7.3, 270), "C7": (43.1, 8.0, 270),
}
PLANES = {"GND": pcbnew.In1_Cu, "+3V3": pcbnew.In2_Cu}

# JLC04101H-7628 (DC-229), 1.0 mm ordered (finished 1.02 mm +/- 10 %), 4 layers, 1 oz outer, 0.5 oz
# inner.  Thickness mm: datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.txt, stack-up
# table (the layers sum to 1.0212 mm); Er: datasheets/JLCPCB_controlled-impedance-stackup.txt lines
# 13 (prepreg 7628, 4.4) and 22 (core, 4.6).  A dielectric is a list of sub-layers (one each here).
# check_stackup() (drc_check.py) reads the written board back against those two files.
STACKUP = [("F.Cu", 0.035), ("prepreg", [("7628 RC49%", 0.2104, 4.4)]),
           ("In1.Cu", 0.0152), ("core", [("Core 0.5mm H/HOZ", 0.5, 4.6)]), ("In2.Cu", 0.0152),
           ("prepreg", [("7628 RC49%", 0.2104, 4.4)]), ("B.Cu", 0.035)]
BOARD_THICKNESS = 1.0           # ordered thickness (DC-004, DC-229); the layers above sum to 1.0212
# Solder mask: datasheets/JLCPCB_controlled-impedance-stackup.txt lines 17-19 (coating above
# trace C2 0.6 mil = 0.0152 mm, CEr 3.8).
MASK = (0.0152, 3.8)

# ---------------------------------------------------------------------------
# Board outline and fixed positions.  The board frame is KiCad's: mm, origin = top-left corner
# of the board, y down.  The requirements measure from the bottom-left corner, y up, left edge
# = OBD connector edge (design/requirements.md "Physical definition", reading TC-012); req()
# converts.
# ---------------------------------------------------------------------------
OX, OY = 100.0, 80.0            # where the board sits on the KiCad page
MEASURED_W = 45.0               # QC-07, "31.6 y axis x 45mm x axis"
# DC-196: the board grows along x (the right edge moves right) by the least amount, rounded up to
# 0.1 mm, that puts the whole antenna AE1 inside the antenna area.  AE1's deepest copper is its
# ground pad (0.40 mm round, centred 6.403 mm in from the antenna's end edge) at ANT_INSET from
# the board edge: 0.08 + 6.403 + 0.20 = 6.683 mm against the 6.0 mm area, so 0.683 mm, rounded up
# to 0.7 mm.  check_setup() fails if AE1 leaves the area or if 0.1 mm less would have done.
ANT_GROW = 0.7
BW, BH = MEASURED_W + ANT_GROW, 31.6


def req(x, y):
    """A point in the requirements' frame -> the board frame."""
    return x, BH - y


# QC-08: a 1.55 x 1.55 mm notch at 16.7 mm along both 45 mm edges (reading TC-011).  No corner
# radii are given: square corners.
NOTCH_X, NOTCH = 16.7, 1.55
# DC-215 (BR-02-71): the bare board below the antenna's open end is cut away (Espressif hardware
# design guidelines 1.4.7: "cut off the base board on both sides of the antenna and below it").
# Board frame: from the antenna area's inner edge (x CORNER_X) to the right edge, from CORNER_Y
# down to the bottom edge.  CORNER_Y: AE1's lowest copper (15.275, its open end) + 0.425 mm, the
# 0.2 mm copper-to-routed-edge rule plus the 0.2 mm routed-edge tolerance (regular precision),
# rounded up to 0.05 mm (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt lines 379, 381);
# check_setup() fails if AE1's copper comes nearer.  Square inside corner drawn: the routing
# cutter leaves its own radius of bare board in it (radius not in the capabilities file).
CORNER_X, CORNER_Y = MEASURED_W - 6.0, 15.7
OUTLINE = tuple(req(x, y) for x, y in (
    (0, 0), (NOTCH_X, 0), (NOTCH_X, NOTCH), (NOTCH_X + NOTCH, NOTCH), (NOTCH_X + NOTCH, 0),
    (CORNER_X, 0), (CORNER_X, BH - CORNER_Y), (BW, BH - CORNER_Y),
    (BW, BH), (NOTCH_X + NOTCH, BH), (NOTCH_X + NOTCH, BH - NOTCH), (NOTCH_X, BH - NOTCH), (NOTCH_X, BH), (0, BH)))
CORNER_NOTCH = (CORNER_X, CORNER_Y, BW, BH)     # the cut-away corner, board frame (x0, y0, x1, y1)
IN2_POCKET = (14.1, 29.2, NOTCH_X - 0.4, BH)     # BR-02-71: In2 fill keep-out (add_planes()), board frame
# QC-13 antenna area, 6 x 26 mm up the right edge from the bottom-right corner (reading TC-010),
# carried on up to the top-right corner (DC-188, the user accepted moving SW1; TC-045), the whole
# height, so that the free space past the antenna's open end is the 15 mm or more of the maker's
# guidelines 1.4.7.  Its left boundary stays at x 39 (every other part's courtyard clear of it);
# its right side moves with the edge (DC-196): x 39 to BW, 6.7 mm wide.  No copper on any layer
# but the antenna's own.  (x0, y0, x1, y1), board frame.
# BR-02-71 (DC-215): the area ends at the corner notch (CORNER_Y); below it there is no board.
ANT_AREA = (MEASURED_W - 6.0, 0.0, BW, CORNER_Y)
# Fills and planes: the outline pulled back 0.5 mm, round the notches too.  BR-02-71: at the corner
# notch too, from 2.0 mm above it (not 0.5): with the step at 0.5 mm the strip between the antenna
# area (x 39) and the GND via at (37.75, 14.2) left In2 a neck under 1 mm at the step (run 1).
FILL_OUTLINE = ((0.5, 0.5), (16.2, 0.5), (16.2, 2.05), (18.75, 2.05), (18.75, 0.5), (BW - 0.5, 0.5),
                (BW - 0.5, CORNER_Y - 2.0), (CORNER_X - 0.5, CORNER_Y - 2.0), (CORNER_X - 0.5, BH - 0.5),
                (18.75, 31.1), (18.75, 29.55), (16.2, 29.55), (16.2, 31.1), (0.5, 31.1))
# The printed antenna: decal origin (its corner at the board edge, ground end) this far in from
# the bottom-right corner, so that its copper keeps the 0.3 mm edge rule (RULES["edge"]); the
# maker allows up to 1 mm (hardware design guidelines Fig. 23, "Max 1").
ANT_INSET = 0.08
PLACE = {}                      # ref: (x, y, rotation degrees), board frame; filled below P()
DIR = {"L": 0, "D": 90, "R": 180, "U": 270}     # where pad 1 of a two-pad part points
# Fixed positions.  QC-09: LEDs at 17, 22, 28 and 33.5 mm from the left edge, 2.5 mm down from
# the top edge, "to edge, not centres" (DC-009; the 2.5 mm to the edge is reading TC-009).  Order
# left to right power, CAN, link, pairing (DC-152): the nets LED_PWR, LED_CAN, LED_LINK, LED_PAIR
# give the parts.  The PAIR button (top face, DC-093) left the 39 mm position when the antenna
# keep-out took the top-right corner (DC-188): it sits left of D6, the only place on the row where
# its body (4.2 x 3.2 mm) fits with its courtyard clear of the LEDs' (the gaps between LED bodies
# are 3.4 to 4.4 mm, the courtyards 2.0 to 3.0 mm apart).  Its centre is on the LEDs' centre line
# (BR-02-55 Addition 2, the user's words "move sw1 vertically so that it's middle is on the same
# axis as the led middles").
# ref: (left edge x, top edge y, rotation), requirements' frame, edges of the part's body (F.Fab).
LED_TOP = BH - 2.5
LED_BODY_H, SW1_BODY_H = 0.8, 3.2      # F.Fab body heights: LED_0603_1608Metric, SW_SPST_PTS810
# BR-02-68 (DC-213): the user moved SW1 by hand, 3.45 mm left (body left edge 11.2 -> 7.75) and
# 0.225 mm up, so that its centre is 0.225 mm above the LEDs' centre line (SW1_RAISE).  check_row()
# still tests the centre line and so reports this; it is the user's placement, kept as placed.
SW1_LEFT = 7.75                         # body left edge (BR-02-67: 11.2)
SW1_RAISE = 0.225                       # SW1 centre above the LEDs' centre line (BR-02-67: 0)
FIXED_EDGES = {"D6": (17.0, LED_TOP, 0), "D3": (22.0, LED_TOP, 0), "D4": (28.0, LED_TOP, 0),
               "D5": (33.5, LED_TOP, 0),
               "SW1": (SW1_LEFT, LED_TOP - LED_BODY_H / 2 + SW1_BODY_H / 2 + SW1_RAISE, 0)}
# Function labels on the silkscreen under the LEDs and the button (Addition 2; DC-152 order), one
# line, centred on each part.  The LEDs' colour values stay in the part data, off the silkscreen.
# D5 and SW1 both read PAIR: they are 21 mm apart, not side by side, so the LED keeps PAIR.
FUNCTION_LABELS = {"D6": "PWR", "D3": "CAN", "D4": "LINK", "D5": "PAIR", "SW1": "PAIR"}
LABEL_ROW_Y = 5.4                       # board frame: label centres; under SW1's silk outline (y 4.6)
# BR-02-68 (DC-213): the user moved the labels by hand; their centres, board frame.  A part listed
# here takes its label at this point, not centred under it on LABEL_ROW_Y.  check_row() still
# tests "centred under the part, all on one line" and so reports these; they are kept as placed.
# BR-02-71 (the DC-214 sweep): the labels at the fab's 1.0 mm text height; CAN, LINK and PAIR (D5)
# centred over their LEDs on one line, y 1.4 (the user's three were at 1.375 to 1.425, 0.125 to
# 0.175 mm left of the LED centres); PAIR (SW1) on the same line at the user's x; PWR centred under
# D6 (the top notch is above D6), 0.05 mm below the user's y 4.45 to clear D6's outline at 1.0 mm.
# BR-02-72 (DC-219): one row for all five labels, at y LABEL_ROW_TOP, above the LEDs.  Neither
# rule-clean row exists with every label centred: above D6 the top notch (x 16.7 to 18.25, to y
# 1.55) leaves 0.5 mm between the notch and D6's pads, and above SW1 its own body reaches y 1.08;
# below the parts every y meets a pad (R22, C32, C25, R36) or a via under PWR, CAN, LINK and PAIR
# (SW1).  So the row is above, CAN, LINK and PAIR (D5) centred on their LEDs, and the two that
# cannot be centred take the nearest clear x on the same line: PWR just right of the notch, PAIR
# (SW1) right of the button (the user's own x, BR-02-68).  check_silk() tests the line and the
# centring.  Searched on the routed board in 0.025 mm steps (report BR-02-72).
# BR-02-73: PWR below D6, centred on it in x (DC-220 point 1, option c).  The user had put it at
# (17.81, 4.45) in their silkscreen edit; there it is 0.136 mm from D6's outline (DRC fault).  At
# y 4.47 it keeps 0.156 mm from the outline; the tented via at (18.40, 5.30) is then 0.097 mm from
# the ink.  No y keeps 0.15 mm from both (report BR-02-73; SILK_ACCEPTED).  PAIR (SW1)
# at the user's own point from that edit.  The row check covers the three LED labels on the row.
LABEL_ROW_TOP = 1.2
LABEL_AT = {"D6": (17.8, 4.47), "D3": (22.8, LABEL_ROW_TOP), "D4": (28.8, LABEL_ROW_TOP),
            "D5": (34.3, LABEL_ROW_TOP), "SW1": (14.31, 1.24)}
LABEL_CENTRED = ("D6", "D3", "D4", "D5")  # labels centred on their part in x (check_silk())
LABEL_ROW = ("D3", "D4", "D5")          # labels on one line (check_silk())
# BR-02-69 (DC-214): until the label and reference sweep after routing, check_row() does not fail
# on SW1's centre line or on the labels' "centred under the part, all on one line" rule; it keeps the
# edge, pad and silkscreen checks, and still fails if a label is neither centred nor at LABEL_AT.
ROW_LINE_CHECKS = False
FIXED_NETS = {"D6": "/LED_PWR", "D3": "/LED_CAN", "D4": "/LED_LINK", "D5": "/LED_PAIR", "SW1": "/PAIR_BTN"}
# ref: (origin x, y, rotation), board frame.  AE1's origin is its decal origin (ANT_INSET).  FIXED_AT is
# set with the antenna constants (after ANT_MIRROR), as the orientation decides the corner.


def P(ref, x, y, rot=0):
    PLACE[ref] = (x, y, DIR.get(rot, rot))


for _r, _x, _y, _a in PLACEMENT:       # the placement table (BR-02-67), above the converter section
    P(_r, _x, _y, _a)


# ---------------------------------------------------------------------------
# Netlist
# ---------------------------------------------------------------------------
def sexpr(text):
    tok = re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()]+', text)
    pos = 0

    def parse():
        nonlocal pos
        out = []
        while pos < len(tok):
            t = tok[pos]
            pos += 1
            if t == "(":
                out.append(parse())
            elif t == ")":
                return out
            else:
                out.append(t[1:-1] if t.startswith('"') else t)
        return out
    return parse()[0]


def find(node, key):
    return [n for n in node if isinstance(n, list) and n and n[0] == key]


FIELDS = ("Manufacturer", "MPN", "Supplier", "Supplier PN")     # carried from the schematic


def read_netlist(path):
    with open(path, encoding="utf-8") as f:
        root = sexpr(f.read())
    comps = {}
    for c in find(find(root, "components")[0], "comp"):
        get = lambda k: (find(c, k) or [[k, ""]])[0][1]
        comps[get("ref")] = {"value": get("value"), "footprint": get("footprint"),
                             "uuid": get("tstamps"),
                             "datasheet": get("datasheet"), "description": get("description")}
        props = [find(p, "name")[0][1] for p in find(c, "property")]
        comps[get("ref")]["dnp"] = "dnp" in props                       # not fitted
        comps[get("ref")]["no_bom"] = "exclude_from_bom" in props       # AE1, the printed antenna
        for f in find((find(c, "fields") or [["fields"]])[0], "field"):   # Manufacturer, MPN
            name = find(f, "name")[0][1]
            text = [v for v in f[1:] if isinstance(v, str)]
            if name in FIELDS:
                comps[get("ref")][name] = text[0] if text else ""
    nets = {}
    for n in find(find(root, "nets")[0], "net"):
        name = find(n, "name")[0][1]
        nets[name] = [(find(nd, "ref")[0][1], find(nd, "pin")[0][1]) for nd in find(n, "node")]
    return comps, nets


# ---------------------------------------------------------------------------
# 3D models for the two parts KiCad ships none for (VRML, 1 unit = 2.54 mm).
# Shapes are in footprint coordinates (mm, y down), z = 0 on the board's top face.
# ---------------------------------------------------------------------------
MODEL_DIR = f"{PROJECT_LIB}.3dshapes"
BLACK, METAL, GOLD, GREEN = (0.2, 0.2, 0.22), (0.75, 0.75, 0.78), (0.85, 0.65, 0.2), (0.1, 0.25, 0.12)


def _shape(color, pts, faces):
    u = 1 / 2.54
    return ("Shape {\n appearance Appearance { material Material { diffuseColor %g %g %g "
            "specularColor 0.3 0.3 0.3 shininess 0.4 } }\n geometry IndexedFaceSet { solid FALSE\n"
            "  coord Coordinate { point [ %s ] }\n  coordIndex [ %s ] } }\n"
            % (*color, ", ".join("%.4f %.4f %.4f" % (x * u, -y * u, z * u) for x, y, z in pts),
               ", ".join(" ".join(map(str, f)) + " -1" for f in faces)))


def _prism(color, x0, x1, section):
    """Extrude a (y, z) polygon from x0 to x1."""
    n = len(section)
    pts = [(x0, y, z) for y, z in section] + [(x1, y, z) for y, z in section]
    faces = [list(range(n)), list(range(n, 2 * n))]
    faces += [[k, (k + 1) % n, (k + 1) % n + n, k + n] for k in range(n)]
    return _shape(color, pts, faces)


def _box(color, x0, x1, y0, y1, z0, z1):
    return _prism(color, x0, x1, [(y0, z0), (y1, z0), (y1, z1), (y0, z1)])


def write_models():
    """Simple block models for the two inductors KiCad ships none for.  The v1 module model
    (ESP32-MINI-1.wrl) is removed: the module is gone (DC-001)."""
    d = os.path.join(HW, MODEL_DIR)
    os.makedirs(d, exist_ok=True)
    if os.path.exists(os.path.join(d, "ESP32-MINI-1.wrl")):
        os.remove(os.path.join(d, "ESP32-MINI-1.wrl"))
    head = "#VRML V2.0 utf8\n# block model written by gen_pcb.py, not a manufacturer model\n"
    for name, hx, hy, hz in (("L_TaiTech_TMPC0402HP", 2.225, 2.03, 1.8), ("L_Murata_LQH3NPN", 1.5, 1.5, 1.4)):
        write_text(os.path.join(d, name + ".wrl"), head + _box(BLACK, -hx, hx, -hy, hy, 0.0, hz))


LOCAL_MODEL = {}                # footprint name -> project model (none needed now)
# Footprints whose own model file is not in KiCad 10's library: footprint name -> stock model.
MODEL_ROOT = kicad_env.model_dir()
STOCK_MODEL = {
    # the library footprint still names the old file (..._Pitch1.27mm)
    "TI_SO-PowerPAD-8_ThermalVias": "Package_SO.3dshapes/HTSOP-8-1EP_3.9x4.9mm_P1.27mm.step",
    # no Abracon ASE model exists: a generic 3.2 x 2.5 mm four-pad can stands in (the real part is 1.2 mm high)
    "Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm": "Crystal.3dshapes/Crystal_SMD_3225-4Pin_3.2x2.5mm.step",
    # F1 keeps its base's model line (Fuse.3dshapes/Fuse_2512_6332Metric.step), which KiCad 10 does not
    # ship: the 2512 chip resistor body of the same size stands in.  Not the Bel part (6.10 x 2.54 mm).
    "Fuse_Bel_0680L_2410": "Resistor_SMD.3dshapes/R_2512_6332Metric.step",
    # FD-523.  U2: KiCad 10 ships no model for its 6 x 6 mm QFN-48 footprints; the nearest stock
    # body, a 6 x 6 mm 48-pin 0.4 mm pitch UQFN, stands in (thinner than the chip; height not checked).
    U2_NAME: "Package_DFN_QFN.3dshapes/UQFN-48-1EP_6x6mm_P0.4mm_EP4.45x4.45mm.step",
    "QFN-48-1EP_6x6mm_P0.4mm_EP4.66x4.66mm": "Package_DFN_QFN.3dshapes/UQFN-48-1EP_6x6mm_P0.4mm_EP4.45x4.45mm.step",
    # D9 (not fitted), TI DPY 1.0 x 0.6 mm: a 0402 chip body (1.0 x 0.5 mm) stands in.
    "Texas_DPY0002A_0.6x1mm_P0.65mm": "Resistor_SMD.3dshapes/R_0402_1005Metric.step",
}
L1_NAME, L2_NAME = "L_TaiTech_TMPC0402HP", "L_Murata_LQH3NPN"


# ---------------------------------------------------------------------------
# Project footprints
# ---------------------------------------------------------------------------
def _smd(num, x, y, w, h, layers='"F.Cu" "F.Mask" "F.Paste"', rratio=0.1):
    return (f'\t(pad "{num}" smd roundrect\n\t\t(at {x:g} {y:g})\n\t\t(size {w:g} {h:g})\n'
            f'\t\t(layers {layers})\n\t\t(roundrect_rratio {rratio:g})\n\t)\n')


def _via_pad(num, x, y):
    return (f'\t(pad "{num}" thru_hole circle\n\t\t(at {x:g} {y:g})\n\t\t(size 0.6 0.6)\n\t\t(drill 0.3)\n'
            '\t\t(layers "*.Cu")\n\t\t(remove_unused_layers no)\n\t)\n')


def _rect(layer, x0, y0, x1, y1, w=0.05):
    return (f'\t(fp_rect\n\t\t(start {x0:g} {y0:g})\n\t\t(end {x1:g} {y1:g})\n\t\t(stroke\n\t\t\t(width {w:g})\n'
            f'\t\t\t(type solid)\n\t\t)\n\t\t(fill no)\n\t\t(layer "{layer}")\n\t)\n')


def _footprint(lib, name, descr, value, body, court, pads, silk="", attr="smd", model="project", head=""):
    """body / court: (x0, y0, x1, y1).  Reference above the part, value on the fab layer.
    model: "project" (the block model in MODEL_DIR), a path, or None (no model).  head: items
    written before the attributes (net-tie groups)."""
    text = ('\t(property "{k}" "{v}"\n\t\t(at 0 {y:g} 0)\n\t\t(layer "{layer}")\n'
            '\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)\n')
    path = "${KIPRJMOD}/%s/%s.wrl" % (MODEL_DIR, name) if model == "project" else model
    s = (f'(footprint "{name}"\n\t(version 20260206)\n\t(generator "gen_pcb")\n\t(layer "F.Cu")\n'
         f'\t(descr "{descr}")\n'
         + text.format(k="Reference", v="REF**", y=court[1] - 1, layer="F.SilkS")
         + text.format(k="Value", v=value, y=court[3] + 1, layer="F.Fab")
         + head + f'\t(attr {attr})\n' + _rect("F.CrtYd", *court) + _rect("F.Fab", *body, w=0.1) + silk + "".join(pads)
         + ('\t(model "%s"\n\t\t(offset\n\t\t\t(xyz 0 0 0)\n\t\t)\n'
            '\t\t(scale\n\t\t\t(xyz 1 1 1)\n\t\t)\n\t\t(rotate\n\t\t\t(xyz 0 0 0)\n\t\t)\n\t)\n' % path if path else "")
         + ")\n")
    write_text(os.path.join(lib, name + ".kicad_mod"), s)


F1_NAME, F1_BASE = "Fuse_Bel_0680L_2410", ("Fuse.pretty", "Fuse_2512_6332Metric")
# Bel 0680L, datasheet F1alt_0680L_Bel.pdf p4 ("Recommended pad layout", "Mechanical Dimensions"):
# pad 1.96 mm along the part, 3.15 mm across; 2.95 mm between the inner pad edges; body 6.10 x 2.54 mm.
F1_PAD, F1_GAP, F1_BODY = (1.96, 3.15), 2.95, (6.10, 2.54)


def _num(v):
    """A length the way KiCad's footprint generator writes it: at most 6 decimals, no trailing zeros."""
    s = f"{round(v, 6):.6f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def _chip_geometry(pad_w, pad_h, half_pitch, body_l, body_w):
    """The derived items of a KiCad 2-terminal chip footprint (kicad-footprint-generator,
    SMD_2terminal_chip_molded), worked out the way the generator does it.  Checked against the
    2512 base below, so a new part gets them by the same rule:
      corner radius   25 % of the short pad side, at most 0.25 mm
      courtyard       0.25 mm round pads and body, rounded up to 0.01 mm
      silk lines      0.11 mm outside the body edge (half the fab and silk line widths),
                      ending 0.26 mm from the rounded pad (0.2 mm clearance + half the 0.12 mm line)
      ref / value     0.70 mm beyond the courtyard"""
    r = min(0.25 * min(pad_w, pad_h), 0.25)
    ext_x, ext_y = max(half_pitch + pad_w / 2, body_l / 2), max(pad_h / 2, body_w / 2)
    cx, cy = (math.ceil(round((e + 0.25) * 100, 6)) / 100 for e in (ext_x, ext_y))
    silk_y = body_w / 2 + 0.11
    inner, top, c = half_pitch - pad_w / 2, pad_h / 2, 0.26
    dy = silk_y - (top - r)
    silk_x = inner - c if dy <= 0 else inner + r - math.sqrt((r + c) ** 2 - dy * dy)
    return {"rratio": round(r / min(pad_w, pad_h), 6), "court": (cx, cy), "silk": (round(silk_x, 6), round(silk_y, 6)),
            "text_y": round(cy + 0.7, 6), "fab": (body_l / 2, body_w / 2)}


def write_fuse_footprint(lib):
    """F1, Bel 0680L (2410 case): KiCad ships no 2410 land.  A copy of the library's
    Fuse_2512_6332Metric with only the pads, the fab outline and the derived items (courtyard,
    silk, text) changed to the Bel figures; everything else (pad type, layers, text style,
    attributes, the 2512 3D model) stays as in the base.  Written as text, so it uses no KiCad
    IDs and leaves the seeded UUIDs of the board and of J1 as they were."""
    with open(os.path.join(FP_ROOT, *F1_BASE) + ".kicad_mod", encoding="utf-8") as f:
        text = f.read()
    base = _chip_geometry(1.35, 3.35, 2.9, 6.3, 3.2)        # the base's own figures
    assert base == {"rratio": 0.185185, "court": (3.83, 1.93), "silk": (2.052064, 1.71), "text_y": 2.63,
                    "fab": (3.15, 1.6)}, f"the 2512 base is no longer derived the expected way: {base}"
    half = F1_GAP / 2 + F1_PAD[0] / 2                       # pad centres +/-2.455 mm
    new = _chip_geometry(F1_PAD[0], F1_PAD[1], half, *F1_BODY)
    n = _num
    swaps = [                                               # (text in the base, new text, times it occurs)
        ('(footprint "Fuse_2512_6332Metric"', f'(footprint "{F1_NAME}"', 1),
        ('(generator "kicad-footprint-generator")', '(generator "gen_pcb")', 1),
        (re.search(r'\(descr "[^"]*"\)', text).group(0),
         f'(descr "Fuse SMD Bel 0680L (2410), land from the Bel 0680L datasheet p4 (pads 1.96 x 3.15 mm, '
         f'2.95 mm between inner edges, body 6.10 x 2.54 mm); adapted from {F1_BASE[1]}")', 1),
        ('(property "Value" "Fuse_2512_6332Metric"', f'(property "Value" "{F1_NAME}"', 1),
        ('(at 0 -2.63 0)', f'(at 0 -{n(new["text_y"])} 0)', 1),
        ('(at 0 2.63 0)', f'(at 0 {n(new["text_y"])} 0)', 1),
        ('(start -2.052064 -1.71)', f'(start -{n(new["silk"][0])} -{n(new["silk"][1])})', 1),
        ('(end 2.052064 -1.71)', f'(end {n(new["silk"][0])} -{n(new["silk"][1])})', 1),
        ('(start -2.052064 1.71)', f'(start -{n(new["silk"][0])} {n(new["silk"][1])})', 1),
        ('(end 2.052064 1.71)', f'(end {n(new["silk"][0])} {n(new["silk"][1])})', 1),
        ('(start -3.83 -1.93)', f'(start -{n(new["court"][0])} -{n(new["court"][1])})', 1),
        ('(end 3.83 1.93)', f'(end {n(new["court"][0])} {n(new["court"][1])})', 1),
        ('(start -3.15 -1.6)', f'(start -{n(new["fab"][0])} -{n(new["fab"][1])})', 1),
        ('(end 3.15 1.6)', f'(end {n(new["fab"][0])} {n(new["fab"][1])})', 1),
        ('(at -2.9 0)', f'(at -{n(half)} 0)', 1),
        ('(at 2.9 0)', f'(at {n(half)} 0)', 1),
        ('(size 1.35 3.35)', f'(size {n(F1_PAD[0])} {n(F1_PAD[1])})', 2),
        ('(roundrect_rratio 0.185185)', f'(roundrect_rratio {n(new["rratio"])})', 2),
    ]
    for old, rep, times in swaps:
        assert text.count(old) == times, f"{F1_BASE[1]}: expected {old!r} {times} time(s), found {text.count(old)}"
        text = text.replace(old, rep)
    write_text(os.path.join(lib, F1_NAME + ".kicad_mod"), text)


def _thru(num, x, y, dia, drill):
    """A plated hole with copper on every layer and no mask opening (a tented via inside a footprint)."""
    return (f'\t(pad "{num}" thru_hole circle\n\t\t(at {_num(x)} {_num(y)})\n\t\t(size {dia:g} {dia:g})\n'
            f'\t\t(drill {drill:g})\n\t\t(layers "*.Cu")\n\t\t(remove_unused_layers no)\n\t)\n')


def _line(layer, pts, w):
    return "".join(f'\t(fp_line\n\t\t(start {_num(a[0])} {_num(a[1])})\n\t\t(end {_num(b[0])} {_num(b[1])})\n'
                   f'\t\t(stroke\n\t\t\t(width {w:g})\n\t\t\t(type solid)\n\t\t)\n\t\t(layer "{layer}")\n\t)\n'
                   for a, b in zip(pts, pts[1:]))


# ---- U2, ESP32-C5 QFN-48 6 x 6 mm, 0.4 mm pitch.  Espressif's land pattern
# datasheets/U2_ESP32-C5_land-pattern.txt (from ESP32-C5.asc, decal QFN48_0P4_6_E4P7; PADS frame, y up,
# turned into KiCad's y down here): signal pads 0.20 x 0.60 mm with 0.10 mm end radius ("finger"),
# centres on a 5.90 mm square, pin 1 top left, anticlockwise; exposed pad 49 a 3 x 3 grid of 1.30 mm
# squares with 0.40 mm gaps (4.70 mm overall); 28 ground vias in the gaps (level 127 circles).
U2_PITCH, U2_ROW, U2_PAD = 0.4, 2.95, (0.6, 0.2)
U2_EP, U2_EP_GAP = 1.3, 0.4
U2_VIAS = ([(x, y) for y in (-0.85, 0.85) for x in (-2.10, -1.475, -0.85, -0.29, 0.29, 0.85, 1.475, 2.10)]
           + [(x, y) for x in (-0.85, 0.85) for y in (-2.10, -1.475, -0.29, 0.29, 1.475, 2.10)])
# The maker's vias are 0.40 mm across (the antenna's on a 0.25 mm drill); here 0.45 mm on a 0.20 mm
# drill: JLCPCB charges extra for a 0.20 or 0.25 mm hole under 0.45 mm across, and asks 0.20 mm
# between via holes, which the antenna's pair at 0.40 mm pitch only keeps with 0.20 mm holes
# (datasheets/JLCPCB_pcb-capabilities.txt lines 199-201, 217-218).
VIA_IN_FP = (0.45, 0.2)


def u2_pads():
    """(number, x, y, w, h) of the 48 signal pads, KiCad frame."""
    out = []
    for k in range(12):
        c = -2.2 + U2_PITCH * k
        out += [(1 + k, -U2_ROW, c, *U2_PAD), (13 + k, c, U2_ROW, *U2_PAD[::-1]),
                (25 + k, U2_ROW, -c, *U2_PAD), (37 + k, -c, -U2_ROW, *U2_PAD[::-1])]
    return sorted(out)


def write_u2_footprint(lib):
    pads = [_smd(n, x, y, w, h, rratio=0.5) for n, x, y, w, h in u2_pads()]
    step = U2_EP + U2_EP_GAP
    for j in (-1, 0, 1):
        for i in (-1, 0, 1):
            pads.append(f'\t(pad "49" smd rect\n\t\t(at {_num(i * step)} {_num(j * step)})\n\t\t(size {U2_EP:g} {U2_EP:g})\n'
                        '\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n\t)\n')
    pads += [_thru(49, x, y, *VIA_IN_FP) for x, y in U2_VIAS]
    # silk: the maker's corner marks (6.00 mm body, piece 10-12 and 29), legs shortened from 0.5 to
    # 0.4 mm and drawn 0.15 mm wide (JLCPCB line width), so they keep 0.15 mm from the pads; and
    # the maker's pin-1 circle (piece 9).
    silk = ""
    for sx, sy in ((1, -1), (1, 1), (-1, 1)):
        silk += _line("F.SilkS", [(sx * 3.0, sy * 2.6), (sx * 3.0, sy * 3.0), (sx * 2.6, sy * 3.0)], 0.15)
    silk += _line("F.SilkS", [(-2.6, -3.0), (-2.7, -3.0), (-3.0, -2.7), (-3.0, -2.6)], 0.15)
    silk += ('\t(fp_circle\n\t\t(center -3.2053 -3.044)\n\t\t(end -3.0053 -3.044)\n\t\t(stroke\n\t\t\t(width 0.15)\n'
             '\t\t\t(type solid)\n\t\t)\n\t\t(fill no)\n\t\t(layer "F.SilkS")\n\t)\n')
    _footprint(lib, U2_NAME, "ESP32-C5 QFN-48 6 x 6 mm, 0.4 mm pitch; Espressif land pattern ESP32-C5.asc "
               "(decal QFN48_0P4_6_E4P7): pads 0.2 x 0.6 mm, exposed pad 3 x 3 squares of 1.3 mm, 28 vias "
               "0.45 / 0.2 mm in the gaps", "ESP32-C5", (-3.0, -3.0, 3.0, 3.0), (-3.5, -3.5, 3.5, 3.5), pads, silk,
               model="${KICAD10_3DMODEL_DIR}/" + STOCK_MODEL[U2_NAME])


# ---- AE1, the printed 2.4 GHz antenna of the ESP32-C5-MINI-1 module, copied from the maker's
# reference design (datasheets/U2_ESP32-C5-MINI-1_antenna.txt: decal DB-MINI-ANT-TYPEA2 of
# PCB_ESP32-C5-MINI-1_V1.3_20251201.asc; DC-083).  Decal frame: x along the module's antenna end
# (0 to 15.40 mm), y negative into the module, mm; vertices are the copper edge.
ANT_TOP = (   # piece 23, top copper, 56 corners (the closing repeat dropped)
    (3.746, -0.658), (4.356, -0.658), (4.356, -4.268), (5.766, -4.268), (5.766, -0.658), (6.376, -0.658),
    (6.376, -4.268), (7.786, -4.268), (7.786, -0.658), (8.686, -0.658), (8.686, -5.098), (0.386, -5.098),
    (0.386, -6.403), (0.786, -6.403), (0.786, -5.598), (8.686, -5.598), (8.686, -5.848), (8.861, -5.848),
    (8.861, -6.398), (9.261, -6.398), (9.261, -5.848), (9.436, -5.848), (9.436, -1.608), (15.136, -1.608),
    (15.136, -0.308), (12.436, -0.308), (12.436, -1.208), (9.436, -1.208), (9.436, -1.058), (11.536, -1.058),
    (11.536, -0.258), (7.386, -0.258), (7.386, -3.868), (6.776, -3.868), (6.776, -0.258), (5.366, -0.258),
    (5.366, -3.868), (4.756, -3.868), (4.756, -0.258), (3.346, -0.258), (3.346, -3.868), (2.736, -3.868),
    (2.736, -0.258), (1.326, -0.258), (1.326, -3.868), (0.716, -3.868), (0.716, -0.258), (0.266, -0.258),
    (0.266, -0.658), (0.316, -0.658), (0.316, -4.268), (1.726, -4.268), (1.726, -0.658), (2.336, -0.658),
    (2.336, -4.268), (3.746, -4.268))
ANT_BOTTOM = (  # pieces 24 and 25, bottom copper
    ((11.086, -0.258), (15.086, -0.258), (15.086, -2.058), (13.786, -2.058), (13.786, -1.258),
     (14.286, -1.258), (14.286, -1.058), (11.086, -1.058)),
    ((8.686, -0.258), (8.686, -5.098), (9.436, -5.098), (9.436, -0.258)))
ANT_VIAS = ((9.0609, -4.873), (9.061, -3.995), (9.061, -3.117), (9.061, -2.239), (9.061, -1.361),
            (9.061, -0.483), (11.311, -0.458), (11.311, -0.858))     # terminals 3-10
ANT_FEED, ANT_GND = (9.061, -6.398), (0.586, -6.403)                   # terminals 1 and 2, 0.40 mm round
ANT_LEN = 15.4
ANT_KEEP_TOP, ANT_KEEP_INNER = 6.403, 5.8481     # maker's keep-outs: top layer; levels 2, 3, -1
# BR-02-67 (DC-210, DC-212; BR-02-65 section 10 item 2): the antenna at the top-right corner in the
# maker's own orientation, ground point at the corner (Espressif hardware design guidelines 1.4.7,
# Fig. 22 positions 3 and 4: "the GND point of the antenna close to the edge of the base board").
ANT_MIRROR = False
# AE1's origin: mirrored, the ground end at the bottom-right corner; not mirrored, the open end
# (decal x = ANT_LEN) at the origin, so the ground end is ANT_INSET below the top edge.
FIXED_AT = {"AE1": (BW - ANT_INSET, BH - ANT_INSET, 0) if ANT_MIRROR else (BW - ANT_INSET, ANT_LEN + ANT_INSET, 0)}
# BR-02-68 (DC-213): the user moved AE1 by hand, 0.187 mm left and 0.059 mm down: its end edge is
# now 0.267 mm in from the right edge (ANT_INSET 0.08) and its ground end 0.139 mm below the top
# edge.  Kept as placed.  The keep-outs below follow FIXED_AT, so they move with AE1.  check_setup()
# reports what this does to DC-196 (AE1 inside the antenna area, the board grown by the least step).
# BR-02-69 (DC-214): AE1 back right to x BW - ANT_INSET (45.62), so that all its copper is at x 39.0
# or more again (DC-196); the user's y 15.539 is kept.
FIXED_AT["AE1"] = (BW - ANT_INSET, 15.539, 0)


def ant_xy(p):
    """Decal point -> AE1 footprint frame (KiCad, y down).  The antenna's end edge lies along the
    board's right edge (footprint x = 0, the part at x < 0).  Mirrored (ANT_MIRROR): the ground end
    (decal x = 0) at the footprint origin, the open arm upwards, so that the ground point sits at
    the board's bottom-right corner.  Not mirrored (BR-02-67): the maker's own orientation, the
    ground end ANT_LEN above the origin (at the board's top-right corner), the open arm downwards.
    Both follow the maker's hardware design guidelines 1.4.7 ("the GND point of the antenna close
    to the edge of the base board"; Fig. 23).  A mirror image of a flat conductor over a symmetric
    stack-up has the same impedance (from memory, not verified)."""
    mx, my = p
    return (my, -mx) if ANT_MIRROR else (my, mx - ANT_LEN)


def _custom(num, layer, anchor, polys):
    ax, ay = anchor
    prims = "".join('\t\t\t(gr_poly\n\t\t\t\t(pts\n'
                    + "".join(f'\t\t\t\t\t(xy {_num(x - ax)} {_num(y - ay)})\n' for x, y in poly)
                    + '\t\t\t\t)\n\t\t\t\t(width 0)\n\t\t\t\t(fill yes)\n\t\t\t)\n' for poly in polys)
    return (f'\t(pad "{num}" smd custom\n\t\t(at {_num(ax)} {_num(ay)})\n\t\t(size 0.4 0.4)\n\t\t(layers "{layer}")\n'
            '\t\t(options\n\t\t\t(clearance outline)\n\t\t\t(anchor circle)\n\t\t)\n'
            f'\t\t(primitives\n{prims}\t\t)\n\t)\n')


def write_antenna_footprint(lib):
    """AE1: pad 1 is the whole antenna (top copper with the feed point as its anchor, the two bottom
    pieces, the eight stitching vias); pad 2 is the ground point.  The two are one piece of copper
    (an inverted-F antenna), so the footprint is a net tie of pads 1 and 2.  No solder mask opening
    and no paste (the maker's pad stacks: top copper only, paste size 0)."""
    t = [ant_xy(p) for p in ANT_TOP]
    pads = [_custom(1, "F.Cu", ant_xy(ANT_FEED), [t])]
    for poly, via in zip(ANT_BOTTOM, (ANT_VIAS[6], ANT_VIAS[5])):
        pads.append(_custom(1, "B.Cu", ant_xy(via), [[ant_xy(p) for p in poly]]))
    pads += [_thru(1, *ant_xy(v), *VIA_IN_FP) for v in ANT_VIAS]
    gx, gy = ant_xy(ANT_GND)
    pads.append(f'\t(pad "2" smd circle\n\t\t(at {_num(gx)} {_num(gy)})\n\t\t(size 0.4 0.4)\n\t\t(layers "F.Cu")\n\t)\n')
    xs, ys = zip(*(ant_xy(p) for p in ((0, 0), (ANT_LEN, -ANT_KEEP_TOP))))
    box = (min(xs), min(ys), max(xs), max(ys))
    _footprint(lib, ANT_NAME, "Printed 2.4 GHz antenna of the ESP32-C5-MINI-1, copied from Espressif's reference "
               "design PCB V1.3 (decal DB-MINI-ANT-TYPEA2), " + ("mirrored" if ANT_MIRROR else "maker's orientation") + "; pad 1 feed, pad 2 ground point; vias 0.45 / 0.2 mm "
               "(maker 0.40 / 0.25)", "PCB antenna", box, box, pads, model=None,
               attr="exclude_from_pos_files exclude_from_bom", head='\t(net_tie_pad_groups "1,2")\n')


def write_j1_footprint(lib):
    """J1: KiCad's 1x08 2.54 mm right-angle header with pad 4 removed (the key, DC-180 (6)) and a
    filled pin-1 dot on the silkscreen beside pad 1."""
    fp = pcbnew.FootprintLoad(os.path.join(FP_ROOT, J1_BASE[0]), J1_BASE[1])
    pads = {p.GetNumber(): p for p in fp.Pads()}
    assert sorted(pads, key=int) == [str(k) for k in range(1, 9)], sorted(pads)
    p1 = pads["1"].GetPosition()
    fp.Remove(pads["4"])
    dot = pcbnew.PCB_SHAPE(fp)
    dot.SetShape(pcbnew.SHAPE_T_CIRCLE)
    dot.SetLayer(pcbnew.F_SilkS)
    dot.SetCenter(pcbnew.VECTOR2I(p1.x - MM(1.6), p1.y))
    dot.SetEnd(pcbnew.VECTOR2I(p1.x - MM(1.6) + MM(0.25), p1.y))
    dot.SetFilled(True)
    dot.SetWidth(MM(0.1))
    fp.Add(dot)
    # DC-198: castellated edge pads.  The header's own silkscreen over the strips and past the board
    # edge goes; the body outline is drawn again on the board, broken at each strip.
    fp.SetFPID(pcbnew.LIB_ID(PROJECT_LIB, J1_NAME))
    fp.SetLibDescription(f"{J1_BASE[1]} with pad 4 not loaded (keyed, DC-180 (6)) and a pin-1 dot; "
                         "XFCN PZ254R-11-08P; castellated half-holes on the board edge "
                         f"{J1_X:g} mm from the pins, joined by top and bottom strips (DC-198)")
    ys = sorted(pcbnew.ToMM(p.GetPosition().y) for k, p in pads.items() if k != "4")
    assert all(abs(pcbnew.ToMM(p.GetPosition().x)) < 1e-9 for k, p in pads.items() if k != "4")
    pcbnew.FootprintSave(lib, fp)
    path = os.path.join(lib, J1_NAME + ".kicad_mod")
    with open(path, encoding="utf-8") as f:
        text = f.read().rstrip()
    assert text.endswith(")")
    # drop the base footprint's silkscreen lines and rectangles (the dot is a circle and stays)
    blocks, cur = [], None
    for line in text.split("\n"):
        if cur is None and (line.startswith("\t(fp_line") or line.startswith("\t(fp_rect")):
            cur = [line]
        elif cur is not None:
            cur.append(line)
            if line == "\t)":
                if '(layer "F.SilkS")' not in "\n".join(cur):
                    blocks += cur
                cur = None
        else:
            blocks.append(line)
    text = "\n".join(blocks)
    hole, ring, strip0 = J1_CAST
    dia, w = hole + 2 * ring, hole + 2 * ring
    add = ""
    for num, y in zip([n for n in ("1", "2", "3", "5", "6", "7", "8")], ys):
        add += (f'\t(pad "{num}" thru_hole circle\n\t\t(at {_num(J1_X)} {_num(y)})\n\t\t(size {dia:g} {dia:g})\n'
                f'\t\t(drill {hole:g})\n\t\t(property pad_prop_castellated)\n\t\t(layers "*.Cu" "*.Mask")\n'
                '\t\t(remove_unused_layers no)\n\t)\n')
        for side in ("F", "B"):         # the strip from the header pad to the half-hole, mask open
            # it ends inside the half-hole's pad (hole radius in from the edge), so only the
            # castellated pad itself meets the edge
            x1 = J1_X - hole / 2
            add += (f'\t(pad "{num}" smd rect\n\t\t(at {_num((strip0 + x1) / 2)} {_num(y)})\n'
                    f'\t\t(size {_num(x1 - strip0)} {_num(w)})\n\t\t(layers "{side}.Cu" "{side}.Mask")\n\t)\n')
    # body outline (fp x 1.39 to the edge less the silk-to-edge clearance), broken at the strips
    x0, x1, gap = 1.39, J1_X - RULES["silk_clearance"] - 0.06 - 0.05, w / 2 + 0.05 + RULES["silk_clearance"] + 0.075
    top, bottom = ys[0] - 1.38, ys[-1] + 1.38
    add += _line("F.SilkS", [(x0, top), (x1, top)], 0.12) + _line("F.SilkS", [(x0, bottom), (x1, bottom)], 0.12)
    cuts = [top] + [c for y in ys for c in (y - gap, y + gap)] + [bottom]
    for a, b in zip(cuts[::2], cuts[1::2]):
        add += _line("F.SilkS", [(x0, a), (x0, b)], 0.12)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text[:-1] + add + ")\n")


def write_footprints():
    """The footprints KiCad does not ship: U2's land, the printed antenna AE1, the keyed header J1,
    inductors L1 and L2, fuse F1."""
    lib = os.path.join(HW, f"{PROJECT_LIB}.pretty")
    os.makedirs(lib, exist_ok=True)
    # earlier generator output (v1's module and bench header); and J1 and F1, which are written
    # again below.  KiCad reads every file in the folder when J1 is saved, and each item without a
    # UUID takes one from the seeded generator, so J1's UUIDs depend on what the folder holds at
    # that moment: keep J1 and F1 out of it then, so that every run sees the same folder.
    for old in ("J1962_Plug_Straddle_PLACEHOLDER", "ESP32-WROOM-32E_KeepoutOneSide", "ESP32-MINI-1",
                "J1_Bench_PinHeader_1x05_P2.54mm", J1_NAME, F1_NAME):
        if os.path.exists(os.path.join(lib, old + ".kicad_mod")):
            os.remove(os.path.join(lib, old + ".kicad_mod"))
    write_models()
    write_u2_footprint(lib)
    write_antenna_footprint(lib)
    # --- L1: TAI-TECH TMPC0402HP, recommended pattern L 5.2, G 2.2, H 2.4
    _footprint(lib, L1_NAME, "TAI-TECH TMPC0402HP inductor, 4.45 x 4.06 x 1.8 mm, datasheet land pattern",
               "TMPC0402HP", (-2.225, -2.03, 2.225, 2.03), (-2.85, -2.3, 2.85, 2.3),
               [_smd(1, -1.85, 0, 1.5, 2.4), _smd(2, 1.85, 0, 1.5, 2.4)])
    # --- L2: Murata LQH3NPN / LQH3NPZ (the BOM's LQH3NPZ4R7MMEL, DC-170 (6)): land 3.0 overall,
    #     1.4 gap, 2.7 high (LQH3NPZ4R7MMEL datasheet 11.1, p7: the same land)
    _footprint(lib, L2_NAME, "Murata LQH3NPN / LQH3NPZ inductor, 3.0 x 3.0 x 1.4 mm, datasheet land pattern",
               "LQH3NPN", (-1.5, -1.5, 1.5, 1.5), (-1.75, -1.75, 1.75, 1.75),
               [_smd(1, -1.1, 0, 0.8, 2.7), _smd(2, 1.1, 0, 0.8, 2.7)])
    write_j1_footprint(lib)                            # --- J1 (the folder already holds footprints)
    write_fuse_footprint(lib)                          # --- F1, after J1 (see the top of this function)
    write_text(os.path.join(HW, "fp-lib-table"),
               '(fp_lib_table\n\t(version 7)\n\t(lib (name "%s")(type "KiCad")'
               '(uri "${KIPRJMOD}/%s.pretty")(options "")(descr "project footprints"))\n)\n'
               % (PROJECT_LIB, PROJECT_LIB))
    return lib


def pt(x, y):
    return pcbnew.VECTOR2I(MM(OX + x), MM(OY + y))


def pt_nm(x, y):
    """pt() rounded to the nearest nanometre (BR-02-80): pcbnew.FromMM truncates, so 133.73 mm becomes
    133729999 nm.  Used for what is read back from a board KiCad saved, so that it lands exactly."""
    return pcbnew.VECTOR2I(int(round((OX + x) * 1e6)), int(round((OY + y) * 1e6)))


NM = lambda v: int(round(v * 1e6))      # mm -> nm, rounded (BR-02-80)


def setup_board(path):
    if os.path.exists(path):
        os.remove(path)
    board = pcbnew.NewBoard(path)
    board.SetCopperLayerCount(4)
    tb = board.GetTitleBlock()          # same as the schematic's; the revision also goes into the Gerbers
    tb.SetTitle(project_settings.TITLE)
    tb.SetDate(REVIEW_DATE)
    tb.SetRevision(project_settings.REVISION)
    tb.SetCompany(project_settings.COMPANY)
    tb.SetComment(0, project_settings.COPYRIGHT)
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    board.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    board.SetLayerName(pcbnew.In1_Cu, "In1.Cu")
    board.SetLayerName(pcbnew.In2_Cu, "In2.Cu")
    for layer, name in REVIEW_LAYERS.items():   # review aids (add_review_layers()), not plotted
        board.SetLayerName(layer, name)
    bds = board.GetDesignSettings()
    bds.m_MinClearance = MM(RULES["clearance"])
    bds.m_TrackMinWidth = MM(RULES["track"])
    bds.m_ViasMinSize = MM(RULES["via_dia"])
    bds.m_ViasMinAnnularWidth = MM(RULES["annular"])
    bds.m_MinThroughDrill = MM(RULES["via_drill"])
    bds.m_HoleToHoleMin = MM(RULES["hole_to_hole"])
    bds.m_HoleClearance = MM(RULES["hole_clearance"])
    bds.m_CopperEdgeClearance = MM(RULES["edge"])
    bds.m_SolderMaskMinWidth = MM(RULES["mask_bridge"])
    bds.m_SolderMaskToCopperClearance = MM(RULES["mask_to_copper"])
    bds.m_SilkClearance = MM(RULES["silk_clearance"])
    bds.m_MinSilkTextHeight = MM(RULES["silk_height"])
    bds.m_MinSilkTextThickness = MM(RULES["silk_thickness"])
    bds.SetBoardThickness(MM(BOARD_THICKNESS))
    bds.m_TentViasFront = True
    bds.m_TentViasBack = True
    ns = bds.m_NetSettings
    d = ns.GetDefaultNetclass()
    d.SetClearance(MM(CLEAR))
    d.SetTrackWidth(MM(TRACK))
    d.SetViaDiameter(MM(VIA_DIA))
    d.SetViaDrill(MM(VIA_DRILL))
    pw = pcbnew.NETCLASS("Power")
    pw.SetClearance(MM(CLEAR_PWR))
    pw.SetTrackWidth(MM(TRACK_PWR))
    pw.SetViaDiameter(MM(VIA_DIA_PWR))
    pw.SetViaDrill(MM(VIA_DRILL_PWR))
    ns.SetNetclass("Power", pw)
    for n in POWER_NETS:
        ns.SetNetclassPatternAssignment(n, "Power")
    bus = pcbnew.NETCLASS("CAN bus")
    bus.SetClearance(MM(CLEAR_PWR))
    bus.SetTrackWidth(MM(TRACK_BUS))
    bus.SetViaDiameter(MM(VIA_DIA))
    bus.SetViaDrill(MM(VIA_DRILL))
    ns.SetNetclass("CAN bus", bus)
    for n in BUS_NETS:
        ns.SetNetclassPatternAssignment(n, "CAN bus")
    rf = pcbnew.NETCLASS("RF")
    rf.SetClearance(MM(CLEAR))
    rf.SetTrackWidth(MM(RF_TRACK))
    rf.SetViaDiameter(MM(VIA_DIA))
    rf.SetViaDrill(MM(VIA_DRILL))
    ns.SetNetclass("RF", rf)
    for n in RF_NETS:
        ns.SetNetclassPatternAssignment(n, "RF")
    return board


RF_MATCH_GND = ("C35", "C42", "C43", "C44", "C45", "D9")   # match and feed parts with a ground pad by the RF line
# BR-02-83 (DC-206 (b) kept only where a pad forces it): the ground pads that the RF line, at
# RF_TRACK and on the user's paths, cannot keep RF_CLEAR from; against these pads alone (no via, no
# track, no fill) the default clearance holds.  Each is listed with its gap in report BR-02-83.
RF_MATCH_PADS = ("C42.2", "C44.2")
RF_SHUNTS = ("C42", "C43", "C44", "C45", "D9")   # the parts at the ends of the user's side branches
# The same for the side branches at their drawn RF_BRANCH_CLEAR: the ground pads they pass nearer.
RF_BRANCH_PADS = ("C45.2", "D9.1")
RF_BRANCH_MAX = 0.2             # mm: RF tracks up to this wide are the user's side branches (0.15 mm)
RF_BRANCH_CLEAR = 0.31          # mm: the gap they were drawn to (DC-205's figure, kept for the branches only)
# DC-217 (FD-573): the parts' own silkscreen outlines of these six pairs, from the user's
# placement, are 0.110 to 0.145 mm apart (DRC on commit 7473fdb); waived as a silk clearance of
# SILK_WAIVER_MIN (the smallest gap, rounded down to 0.01 mm) between these pairs only.
SILK_WAIVER_PAIRS = (("C39", "Y1"), ("C40", "C42"), ("C46", "R44"), ("C47", "R44"), ("R20", "R37"), ("D1", "D2"))
SILK_WAIVER_MIN = 0.11


def silk_waiver():
    pairs = " || ".join("(A.memberOfFootprint('%s') && B.memberOfFootprint('%s')) || "
                        "(A.memberOfFootprint('%s') && B.memberOfFootprint('%s'))" % (a, b, b, a)
                        for a, b in SILK_WAIVER_PAIRS)
    return (f"# DC-217 waiver (FD-573): the six named pairs' own silkscreen outlines only, "
            f"{SILK_WAIVER_MIN} mm, not the fab's {RULES['silk_clearance']} mm\n"
            f"(rule \"DC-217 silk outline waiver, six named pairs\"\n"
            f"\t(layer \"F.SilkS\")\n"
            f"\t(condition \"{pairs}\")\n"
            f"\t(constraint silk_clearance (min {SILK_WAIVER_MIN}mm)))")


def write_dru(path):
    """Custom rules: the same JLCPCB limits again, independent of the project file."""
    r = RULES
    xtal = " || ".join("A.NetName == '%s'" % n for n in XTAL_NETS)
    supply = " || ".join("A.NetName == '%s'" % n for n in SUPPLY_NETS)
    # each match part has one ground pad, so the part and the net name the pad
    assert all(p.split(".")[0] in RF_MATCH_GND for p in RF_MATCH_PADS + RF_BRANCH_PADS), (RF_MATCH_PADS, RF_BRANCH_PADS)
    rf_match = " || ".join("B.memberOfFootprint('%s')" % p.split(".")[0] for p in RF_MATCH_PADS)
    shunt = " || ".join("A.intersectsCourtyard('%s')" % p for p in RF_SHUNTS)
    branch = (f"(A.Width <= {RF_BRANCH_MAX}mm || (A.Width < {round(RF_TRACK - 0.01, 4)}mm && ({shunt})))")
    rf_match_rule = "" if not RF_MATCH_PADS else f"""# DC-206 (b), BR-02-83: against the ground pads named in RF_MATCH_PADS ({', '.join(RF_MATCH_PADS)})
# the default clearance holds: the user's line passes them nearer than {RF_CLEAR} mm.  Pads only:
# vias, tracks and the fill keep {RF_CLEAR} mm.
(rule "RF line at the match parts' ground pads"
	(condition "A.Type == 'track' && A.hasNetclass('RF') && !{branch} && B.NetName == 'GND' && B.Type == 'pad' && ({rf_match})")
	(constraint clearance (min {CLEAR}mm)))
"""
    branch_match = " || ".join("B.memberOfFootprint('%s')" % p.split(".")[0] for p in RF_BRANCH_PADS)
    write_text(path, f"""(version 1)
# JLCPCB 4-layer, 1.0 mm JLC04101H-7628, 1 oz outer copper (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt,
# read 2026-11-28; DC-193).  Written by gen_pcb.py - edit RULES in project_settings.py, not here.
# KiCad applies the last matching rule of a kind, so the exceptions follow the general rules.
(rule "JLC track width"
	(condition "A.Type == 'track'")
	(constraint track_width (min {r['track']}mm)))
(rule "JLC copper clearance"
	(constraint clearance (min {r['clearance']}mm)))
(rule "JLC SMD pad to pad, different nets"
	(condition "A.Type == 'pad' && B.Type == 'pad' && A.Pad_Type == 'SMD' && B.Pad_Type == 'SMD' && A.Net != B.Net")
	(constraint clearance (min {r['smd_pad_to_pad']}mm)))
(rule "JLC via size"
	(condition "A.Type == 'via'")
	(constraint via_diameter (min {r['via_dia']}mm))
	(constraint hole_size (min {r['via_drill']}mm))
	(constraint annular_width (min {r['annular']}mm)))
(rule "JLC hole to hole"
	(constraint hole_to_hole (min {r['hole_to_hole']}mm)))
(rule "JLC pad hole to pad hole"
	(condition "A.Type == 'pad' && B.Type == 'pad' && A.Pad_Type == 'Through-hole' && B.Pad_Type == 'Through-hole'")
	(constraint hole_to_hole (min {r['pad_hole_to_hole']}mm)))
(rule "JLC via hole to copper"
	(condition "A.Type == 'via'")
	(constraint hole_clearance (min {r['hole_clearance']}mm)))
(rule "JLC plated component hole to copper"
	(condition "A.Type == 'pad' && A.Pad_Type == 'Through-hole'")
	(constraint hole_clearance (min {r['pth_hole_outer']}mm)))
(rule "JLC plated component hole to copper, inner layers"
	(layer inner)
	(condition "A.Type == 'pad' && A.Pad_Type == 'Through-hole'")
	(constraint hole_clearance (min {r['pth_hole_inner']}mm)))
(rule "JLC copper to board edge"
	(constraint edge_clearance (min {r['edge']}mm)))
# DC-198: J1's castellated half-holes and their strips run onto the board edge (only J1's pads)
(rule "J1 castellated pads on the board edge"
	(condition "A.Type == 'pad' && A.memberOfFootprint('J1')")
	(constraint edge_clearance (min 0mm)))
(rule "JLC silkscreen"
	(layer outer)
	(condition "A.Type == 'text'")
	(constraint text_height (min {r['silk_height']}mm))
	(constraint text_thickness (min {r['silk_thickness']}mm)))
{silk_waiver()}
(rule "JLC plated component hole annular ring"
	(condition "A.Type == 'pad' && A.Pad_Type == 'Through-hole'")
	(constraint annular_width (min {r['pth_annular']}mm)))
# Vias drawn inside a footprint (U2's exposed pad, the antenna's stitching vias) are plated
# holes of pads, not component holes: the JLCPCB via figures apply, not the component-hole ones
# (via diameter 0.1 mm more than the hole; a 0.2 mm hole at 0.45 mm costs nothing extra; via holes
# 0.2 mm apart; via hole to copper 0.2 mm, outer and inner: capabilities lines 195-203, 219-220,
# 301-302, 312-313).  These rules come after the component-hole rules, so they win for these pads.
(rule "Vias inside U2 and AE1"
	(condition "A.Type == 'pad' && A.Pad_Type == 'Through-hole' && (A.memberOfFootprint('U2') || A.memberOfFootprint('AE1'))")
	(constraint annular_width (min 0.1mm))
	(constraint hole_size (min 0.2mm))
	(constraint hole_clearance (min {r['hole_clearance']}mm)))
(rule "Vias inside U2 and AE1, inner layers"
	(layer inner)
	(condition "A.Type == 'pad' && A.Pad_Type == 'Through-hole' && (A.memberOfFootprint('U2') || A.memberOfFootprint('AE1'))")
	(constraint hole_clearance (min {r['hole_clearance']}mm)))
(rule "Vias inside U2: via hole spacing"
	(condition "A.memberOfFootprint('U2') && B.memberOfFootprint('U2')")
	(constraint hole_to_hole (min {r['hole_to_hole']}mm)))
(rule "Antenna stitching vias: the maker's 0.4 mm pitch"
	(condition "A.memberOfFootprint('AE1') && B.memberOfFootprint('AE1')")
	(constraint hole_to_hole (min {r['hole_to_hole']}mm)))

# ---- Design rules of this board (not factory limits) ----
(rule "Supply nets: tracks at least {TRACK_SUPPLY} mm"
	(condition "A.Type == 'track' && ({supply})")
	(constraint track_width (min {TRACK_SUPPLY}mm)))
(rule "Copper necks in fills and planes"
	(severity warning)
	(condition "A.Type == 'zone'")
	(constraint connection_width (min 0.15mm)))
(rule "Via to another net's SMD pad (solder mask strip)"
	(condition "A.Type == 'via' && B.Type == 'pad' && B.Pad_Type == 'SMD' && A.Net != B.Net")
	(constraint physical_clearance (min 0.2mm)))

# Battery side: up to 94 V at the TVS clamp.  The bootstrap net is on the switch node (so it has
# the clearance) but carries no load current (so it may be a thin track).  Clearance {CLEAR_PWR} mm comes from the net class.
# A custom rule, because a fill's own clearance setting otherwise overrides the net class.
(rule "Battery-side clearance"
	(condition "A.hasNetclass('Power')")
	(constraint clearance (min {CLEAR_PWR}mm)))
(rule "CAN bus wire clearance"
	(condition "A.hasNetclass('CAN bus')")
	(constraint clearance (min {CLEAR_PWR}mm)))
(rule "Battery-side track width"
	(condition "A.Type == 'track' && A.hasNetclass('Power') && A.NetName != 'Net-(U1-BST)'")
	(constraint track_width (min {TRACK_PWR}mm)))
(rule "Battery-side creepage"
	(condition "A.hasNetclass('Power') && !B.hasNetclass('Power')")
	(constraint creepage (min {CLEAR_PWR}mm)))

# CAN: the bus wires (and the legs of the not-fitted a.c. termination, which carry the bus)
# keep {CLEAR_PWR} mm from everything (net class "CAN bus") and never change layer; the logic-side
# CAN signals should not either (the router may only give way on CAN_RX).
(rule "CAN bus wires without vias"
	(condition "A.hasNetclass('CAN bus')")
	(constraint via_count (max 0)))
(rule "CAN logic signals without vias"
	(severity warning)
	(condition "A.NetName == '/CAN_TX' || A.NetName == '/CAN_RX'")
	(constraint via_count (max 0)))

# LM5163 converter (datasheet 7.4.1): short, single-layer switching and sense nets.
(rule "Converter: switch node short, one layer"
	(condition "A.NetName == '/SW'")
	(constraint length (max 12mm))
	(constraint via_count (max 0)))
(rule "Converter: bootstrap short, one layer"
	(condition "A.NetName == 'Net-(U1-BST)'")
	(constraint length (max 4mm))
	(constraint via_count (max 0)))
(rule "Converter: feedback short, one layer"
	(condition "A.NetName == '/FB'")
	(constraint length (max 8mm))
	(constraint via_count (max 0)))
(rule "Converter: on-time resistor at its pin"
	(condition "A.NetName == 'Net-(U1-RON)'")
	(constraint length (max 4mm))
	(constraint via_count (max 0)))
(rule "Converter: enable divider"
	(condition "A.NetName == '/UVLO'")
	(constraint length (max 12mm))
	(constraint via_count (max 0)))
# BR-02-81: the ripple-injection node runs from R10/C7 beside L1 to C8 at the FB pin under the
# output copper, on the bottom layer (two vias), as the user allowed for the feedback path.
(rule "Converter: ripple-injection node"
	(condition "A.NetName == 'Net-(C7-Pad2)'")
	(constraint length (max 12mm))
	(constraint via_count (max 2)))
(rule "Converter: feedback away from switch node and bootstrap"
	(condition "A.NetName == '/FB' && (B.NetName == '/SW' || B.NetName == 'Net-(U1-BST)')")
	(constraint clearance (min 1.5mm)))
(rule "Converter: only its own nets under the inductor"
	(condition "A.Type == 'track' && A.intersectsCourtyard('L1') && A.NetName != '/SW' && A.NetName != '{OUT_NET}'")
	(constraint disallow track))

# ESP32-C5 (Espressif hardware design guidelines 1.4.3 and 1.4.4)
(rule "Crystal: no vias on the clock traces"
	(condition "{xtal}")
	(constraint via_count (max 0)))
(rule "RF line: outer layer, no vias"
	(condition "A.hasNetclass('RF')")
	(constraint via_count (max 0)))

# Antenna (QC-13; maker's keep-outs, datasheets/U2_ESP32-C5-MINI-1_antenna.txt): the rule areas
# keep tracks, vias and fills out; no other part may put a pad in them either.
(rule "Antenna areas: no pads but the antenna's"
	(condition "A.Type == 'pad' && !A.memberOfFootprint('AE1') && (A.intersectsArea('antenna area') || A.intersectsArea('antenna area, inner and bottom layers') || A.intersectsArea('antenna keep-out, top layer'))")
	(constraint disallow pad))
# DC-197: AE1's ground point (pad 2) is one piece of copper with the antenna's ground leg (pad 1,
# net tie).  The top ground fill joins pad 2 solid at the area's notch; it may come within
# {ANT_GND_CLEAR} mm of the leg's end (the same copper), not the fill's own 0.25 mm.
(rule "Antenna ground point: fill to the ground leg"
	(condition "A.memberOfFootprint('AE1') && A.Type == 'pad' && B.Type == 'zone' && B.NetName == 'GND'")
	(constraint clearance (min {ANT_GND_CLEAR}mm)))

# RF line (DC-195, DC-229): {RF_CLEAR} mm from the line to any other copper (JLCPCB calculator, 50 ohm
# coplanar on JLC04101H-7628: 20.0 mil to copper beside the line).  The line is every RF track wider
# than {RF_BRANCH_MAX} mm (the series path, its necks and the pad entries at L5 and L6); between the RF nets
# themselves (across L5 and L6, the line's own series parts) the default clearance holds.  The user's side
# branches to the shunt parts (0.15 mm, BR-02-80, and their drawn 0.3058 mm pad entries in the shunt parts'
# courtyards) keep their drawn {RF_BRANCH_CLEAR} mm, with the match-part
# exception they were drawn to (DC-206 (b)), now only at the ground pads that force it
# ({', '.join(RF_BRANCH_PADS)}, RF_BRANCH_PADS; BR-02-83): the default clearance there.  At U2's pins the 0.4 mm pitch leaves less: inside U2's
# courtyard (its pins and the copper at them, not the fills) the default clearance holds (last rule).
(rule "RF line clearance"
	(condition "A.Type == 'track' && A.hasNetclass('RF') && A.Width > {RF_BRANCH_MAX}mm && A.Net != B.Net && !B.hasNetclass('RF')")
	(constraint clearance (min {RF_CLEAR}mm)))
(rule "RF side branches clearance"
	(condition "A.Type == 'track' && A.hasNetclass('RF') && {branch} && A.Net != B.Net && !B.hasNetclass('RF')")
	(constraint clearance (min {RF_BRANCH_CLEAR}mm)))
(rule "RF side branches at the match parts' ground"
	(condition "A.Type == 'track' && A.hasNetclass('RF') && {branch} && B.NetName == 'GND' && B.Type == 'pad' && ({branch_match})")
	(constraint clearance (min {CLEAR}mm)))
{rf_match_rule}(rule "RF line at U2's pins"
	(condition "A.Type == 'track' && A.hasNetclass('RF') && B.Type != 'zone' && B.intersectsCourtyard('U2')")
	(constraint clearance (min {CLEAR}mm)))
""")


def patch_stackup(path):
    """Write the JLC04101H-7628 stackup into the saved board file.  A dielectric made of two
    prepregs would be one KiCad dielectric layer with a sub-layer ("addsublayer"); 7628 has one.  The loss tangent
    (0.02) is not on file: from memory, not verified."""
    with open(path, encoding="utf-8") as f:
        s = f.read()
    mask = f'\t\t\t\t(thickness {MASK[0]})\n\t\t\t\t(epsilon_r {MASK[1]})\n\t\t\t)'
    lay = ['\t\t(stackup']
    lay.append('\t\t\t(layer "F.SilkS"\n\t\t\t\t(type "Top Silk Screen")\n\t\t\t)')
    lay.append('\t\t\t(layer "F.Paste"\n\t\t\t\t(type "Top Solder Paste")\n\t\t\t)')
    lay.append('\t\t\t(layer "F.Mask"\n\t\t\t\t(type "Top Solder Mask")\n' + mask)
    d = 0
    for name, spec in STACKUP:
        if not isinstance(spec, list):
            lay.append(f'\t\t\t(layer "{name}"\n\t\t\t\t(type "copper")\n\t\t\t\t(thickness {spec})\n\t\t\t)')
            continue
        d += 1
        subs = [f'\t\t\t\t(thickness {t})\n\t\t\t\t(material "{m}")\n\t\t\t\t(epsilon_r {er})\n\t\t\t\t(loss_tangent 0.02)\n'
                for m, t, er in spec]
        lay.append(f'\t\t\t(layer "dielectric {d}"\n\t\t\t\t(type "{name}")\n' + "\t\t\t\taddsublayer\n".join(subs) + '\t\t\t)')
    lay.append('\t\t\t(layer "B.Mask"\n\t\t\t\t(type "Bottom Solder Mask")\n' + mask)
    lay.append('\t\t\t(layer "B.Paste"\n\t\t\t\t(type "Bottom Solder Paste")\n\t\t\t)')
    lay.append('\t\t\t(layer "B.SilkS"\n\t\t\t\t(type "Bottom Silk Screen")\n\t\t\t)')
    lay.append('\t\t\t(copper_finish "HAL lead-free")\n\t\t\t(dielectric_constraints no)\n\t\t)')
    block = "\n".join(lay) + "\n"
    if "(stackup" in s:
        a = s.index("(stackup")
        depth, i = 0, a
        while True:
            depth += s[i] == "("
            depth -= s[i] == ")"
            i += 1
            if depth == 0:
                break
        a = s.rfind("\n", 0, a) + 1
        s = s[:a] + block + s[i:].lstrip("\n")
    else:
        m = re.search(r"\n\t\(setup\n", s)
        assert m, "no (setup in board file"
        s = s[:m.end()] + block + s[m.end():]
    write_text(path, s)


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------
def add_outline(board):
    """The measured outline (QC-07, QC-08) as one closed chain of Edge.Cuts lines."""
    for a, b in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(*a))
        s.SetEnd(pt(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        board.Add(s)


def _rule_area(board, name, layers, rect, fills=True, wires=True):
    """A keep-out: no tracks, no vias (wires=True), no fills (fills=True) on the given layers; pads
    and footprints are allowed here (the antenna's own); write_dru() keeps every other pad out."""
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    ls = pcbnew.LSET()
    for layer in layers:
        ls.AddLayer(layer)
    z.SetLayerSet(ls)
    z.SetZoneName(name)
    z.SetDoNotAllowZoneFills(fills)
    z.SetDoNotAllowTracks(wires)
    z.SetDoNotAllowVias(wires)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    o = z.Outline()
    o.NewOutline()
    # rect: (x0, y0, x1, y1), or a polygon as a list of (x, y) corners
    poly = rect if isinstance(rect, list) else [(rect[0], rect[1]), (rect[2], rect[1]), (rect[2], rect[3]),
                                                (rect[0], rect[3])]
    for x, y in poly:
        o.Append(MM(OX + x), MM(OY + y))
    board.Add(z)
    # the same outline on the user drawing layer, so that it shows in plots
    s = pcbnew.PCB_SHAPE(board)
    if isinstance(rect, list):
        s.SetShape(pcbnew.SHAPE_T_POLY)
        s.SetPolyPoints([pt(x, y) for x, y in poly])
    else:
        s.SetShape(pcbnew.SHAPE_T_RECT)
        s.SetStart(pt(rect[0], rect[1]))
        s.SetEnd(pt(rect[2], rect[3]))
    s.SetLayer(pcbnew.Dwgs_User)
    s.SetWidth(MM(0.1))
    board.Add(s)
    return z


def ant_keepout_top():
    """The maker's top-layer keep-out (decal piece 1, 15.40 x 6.403 mm) at AE1's fixed place,
    carried out to the board edges past ANT_INSET.  Board frame (x0, y0, x1, y1)."""
    ax, ay, _ = FIXED_AT["AE1"]
    xs, ys = zip(*(ant_xy(p) for p in ((0, 0), (ANT_LEN, -ANT_KEEP_TOP))))
    x0, y0, x1, y1 = ax + min(xs), ay + min(ys), ax + max(xs), ay + max(ys)
    if ANT_MIRROR:                      # ground end at the bottom-right corner
        return x0, y0, max(x1, BW), max(y1, BH)
    return x0, min(y0, 0.0), max(x1, BW), y1      # BR-02-67: ground end at the top-right corner


ANT_GND_CLEAR = RULES["clearance"]     # top ground fill to the antenna's ground leg (DC-197, write_dru())


def ant_legs():
    """AE1's feed leg and ground leg, where they reach the maker's top-layer keep-out line:
    (keep-out line x, [(y0, y1) of the feed leg, (y0, y1) of the ground leg]), board frame."""
    ax, ay, _ = FIXED_AT["AE1"]
    x = ant_keepout_top()[0]
    legs = []
    for mx0, mx1 in ((8.861, 9.261), (0.386, 0.786)):      # ANT_TOP: feed leg, ground leg (decal x)
        ys = sorted(ay + ant_xy((m, 0))[1] for m in (mx0, mx1))
        legs.append(tuple(ys))
    return x, legs


def ant_area_top():
    """DC-197: on F.Cu the antenna area starts at the maker's keep-out line (not at x 39) over the
    width of AE1's feed leg and ground leg, so that the RF line reaches the feed and the ground
    fill reaches the ground point.  Elsewhere it is ANT_AREA.  A polygon, board frame."""
    x0, y0, x1, y1 = ANT_AREA
    xk, legs = ant_legs()
    poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for ya, yb in sorted(legs, reverse=True):                # up the left side, bottom to top
        poly += [(x0, yb), (xk, yb), (xk, ya), (x0, ya)]
    return poly


def add_keepouts(board):
    """The antenna area of QC-13 on every copper layer, and the maker's deeper top-layer keep-out
    of the copied antenna (6.483 mm from the edge, inside the area's 6.7 mm, DC-196).  The maker's inner
    layer keep-out (5.848 mm deep) lies inside the area.  On F.Cu the area has two notches at the
    antenna's legs (DC-197, ant_area_top())."""
    inner = [l for l in pcbnew.LSET.AllCuMask().Seq() if l != pcbnew.F_Cu]
    return [_rule_area(board, "antenna area", [pcbnew.F_Cu], ant_area_top()),
            _rule_area(board, "antenna area, inner and bottom layers", inner, ANT_AREA),
            _rule_area(board, "antenna keep-out, top layer", [pcbnew.F_Cu], ant_keepout_top())]


def _fab_box(fp):
    """Bounding box (mm, board frame) of a footprint's F.Fab drawing, line centres: the part's body."""
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayer() != pcbnew.F_Fab or g.GetClass() == "PCB_TEXT":
            continue
        if g.GetShape() in (pcbnew.SHAPE_T_SEGMENT, pcbnew.SHAPE_T_RECT):
            pts = (g.GetStart(), g.GetEnd())
        elif g.GetShape() == pcbnew.SHAPE_T_POLY:
            pts = [g.GetPolyShape().CVertex(k) for k in range(g.GetPolyShape().TotalVertices())]
        else:
            continue
        xs += [pcbnew.ToMM(q.x) - OX for q in pts]
        ys += [pcbnew.ToMM(q.y) - OY for q in pts]
    assert xs, f"{fp.GetReference()}: no F.Fab drawing"
    return min(xs), min(ys), max(xs), max(ys)


def place_fixed(fp, ref):
    """FIXED_EDGES: move the part so that its body's left and top edges land on the figures."""
    x, y, rot = FIXED_EDGES[ref]
    bx, by = req(x, y)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pt(0, 0))
    x0, y0, _, _ = _fab_box(fp)
    fp.SetPosition(pt(bx - x0, by - y0))


def label_box(text, x, y):
    """Ink extent (mm, board frame) of a silkscreen text of SILK_W x SILK_H centred at x, y (KiCad's
    own text box adds a wide margin all round)."""
    w, h = len(text) * SILK_W * 0.95 + SILK_T, SILK_H + SILK_T + 0.05
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def add_function_labels(board, fps):
    """FUNCTION_LABELS on F.SilkS, each centred under its part's body, all on the line LABEL_ROW_Y."""
    for ref, text in FUNCTION_LABELS.items():
        x0, _, x1, _ = _fab_box(fps[ref])
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(MM(SILK_W), MM(SILK_H)))
        t.SetTextThickness(MM(SILK_T))
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        t.SetPosition(pt(*LABEL_AT.get(ref, ((x0 + x1) / 2, LABEL_ROW_Y))))
        board.Add(t)


def check_row(board, fps):
    """The LED and button row (Additions 1 and 2): SW1's centre on the LEDs' centre line, its
    courtyard clear of the LEDs' and outside the antenna area; one function label per part, centred
    under it, all on one line, inside the outline, clear of pads and of footprint silkscreen; no
    LED colour (value) on the silkscreen.  Returns the failures."""
    out = []
    mm = pcbnew.ToMM
    leds = [r for r in FUNCTION_LABELS if r != "SW1"]
    cy = lambda r: (lambda b: (b[1] + b[3]) / 2)(_fab_box(fps[r]))
    for r in leds:
        if ROW_LINE_CHECKS and abs(cy("SW1") - cy(r)) > 1e-4:
            out.append(f"SW1 centre y {cy('SW1'):.4f} off {r}'s centre line {cy(r):.4f}")

    def crt(r):
        b = fps[r].GetCourtyard(pcbnew.F_CrtYd).BBox()
        return mm(b.GetLeft()) - OX, mm(b.GetTop()) - OY, mm(b.GetRight()) - OX, mm(b.GetBottom()) - OY
    hit = lambda a, b: a[0] < b[2] - 1e-6 and b[0] < a[2] - 1e-6 and a[1] < b[3] - 1e-6 and b[1] < a[3] - 1e-6
    for r in leds:
        if hit(crt("SW1"), crt(r)):
            out.append(f"SW1 courtyard overlaps {r}'s")
    if crt("SW1")[2] > ANT_AREA[0] - 1e-6:
        out.append(f"SW1 courtyard reaches x {crt('SW1')[2]:.3f}, into the antenna area from x {ANT_AREA[0]}")
    for r in leds:
        v = fps[r].Value()
        if v.IsVisible() and v.GetLayer() == pcbnew.F_SilkS:
            out.append(f"{r}: colour value '{v.GetText()}' on the silkscreen")
    texts = [d for d in board.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetLayer() == pcbnew.F_SilkS]
    # the function each part serves, from the net on its pads (the user's list, Addition 2)
    by_net = {"/LED_PWR": "PWR", "/LED_CAN": "CAN", "/LED_LINK": "LINK", "/LED_PAIR": "PAIR", "/PAIR_BTN": "PAIR"}
    for ref, text in FUNCTION_LABELS.items():
        want = [by_net[p.GetNetname()] for p in fps[ref].Pads() if p.GetNetname() in by_net]
        if want[:1] != [text]:
            out.append(f"{ref}: label '{text}', its net calls for {want[:1]}")
    if sorted(d.GetText() for d in texts) != sorted(FUNCTION_LABELS.values()):
        out.append(f"silkscreen labels {sorted(d.GetText() for d in texts)}, expected {sorted(FUNCTION_LABELS.values())}")
    shapes = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(shapes, False)
    pads = [p for f in fps.values() for p in f.Pads() if p.IsOnLayer(pcbnew.F_Cu)]
    silk = [g for f in fps.values() for g in f.GraphicalItems() if g.GetLayer() == pcbnew.F_SilkS]
    ys = set()
    for ref, text in FUNCTION_LABELS.items():
        x0, _, x1, _ = _fab_box(fps[ref])
        d = next((t for t in texts if t.GetText() == text
                  and abs(mm(t.GetPosition().x) - OX - (x0 + x1) / 2) < 1e-3), None)
        if d is None:
            if ROW_LINE_CHECKS or ref not in LABEL_AT:
                out.append(f"{ref}: no label '{text}' centred under the part (x {(x0 + x1) / 2:.3f})")
            # BR-02-68: a label the user placed (LABEL_AT) still gets the edge, pad and silk checks
            lx, ly = LABEL_AT.get(ref, (None, None))
            d = next((t for t in texts if t.GetText() == text and lx is not None
                      and abs(mm(t.GetPosition().x) - OX - lx) < 1e-3 and abs(mm(t.GetPosition().y) - OY - ly) < 1e-3), None)
            if d is None:
                if not ROW_LINE_CHECKS:
                    out.append(f"{ref}: no label '{text}' at its LABEL_AT point {LABEL_AT.get(ref)}")
                continue
        x, y = mm(d.GetPosition().x) - OX, mm(d.GetPosition().y) - OY
        ys.add(round(y, 4))
        b = label_box(text, x, y)
        e = RULES["edge"]
        for cx, cyy in ((b[0] - e, b[1] - e), (b[2] + e, b[1] - e), (b[0] - e, b[3] + e), (b[2] + e, b[3] + e)):
            if not shapes.Contains(pcbnew.VECTOR2I(MM(OX + cx), MM(OY + cyy))):
                out.append(f"label '{text}' at ({x:.2f}, {y:.2f}) closer than {e} mm to the board edge")
                break
        c = RULES["silk_clearance"]
        for q in pads:
            qb = q.GetBoundingBox()
            qq = (mm(qb.GetLeft()) - OX - c, mm(qb.GetTop()) - OY - c, mm(qb.GetRight()) - OX + c, mm(qb.GetBottom()) - OY + c)
            if hit(b, qq):
                out.append(f"label '{text}' within {c} mm of pad {q.GetParentFootprint().GetReference()}.{q.GetNumber()}")
        for g in silk:
            gb = g.GetBoundingBox()
            gg = (mm(gb.GetLeft()) - OX, mm(gb.GetTop()) - OY, mm(gb.GetRight()) - OX, mm(gb.GetBottom()) - OY)
            if hit(b, gg):
                out.append(f"label '{text}' on {g.GetParentFootprint().GetReference()}'s silkscreen")
    if ROW_LINE_CHECKS and len(ys) > 1:
        out.append(f"labels not on one line: y {sorted(ys)}")
    return out


PARK_Y, PARK_W = BH + 4.0, 60.0     # parked parts: rows from 4 mm below the board, 60 mm wide


def resolve_footprint(ref, c):
    """lib, name of the footprint this board uses for a part: the one the netlist names."""
    lib_name = c["footprint"]
    assert lib_name, f"{ref}: the netlist names no footprint"
    return lib_name.split(":")


def place_all(board, comps, nets, project_lib, park=False):
    """Load every footprint of the netlist.  park=False: every part must have a PLACE entry.
    park=True (stage "setup"): the FIXED parts go to their places, every other part is parked in
    rows below the board, sorted by block and reference."""
    netinfo = {}
    for name in nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    padnet = {(ref, pin): name for name, nodes in nets.items() for ref, pin in nodes}
    fps = {}
    if not park:
        missing = [r for r in comps if r not in PLACE and r not in FIXED_EDGES and r not in FIXED_AT]
        assert not missing, f"no placement for {missing}"
    cursor = [0.0, PARK_Y, 0.0]          # x, y, row height
    order = sorted(comps, key=lambda r: (MODULE_OF.get(r, 99), r)) if park else sorted(comps)
    for ref in order:
        c = comps[ref]
        lib, name = resolve_footprint(ref, c)
        libdir = project_lib if lib == PROJECT_LIB else os.path.join(FP_ROOT, lib + ".pretty")
        fp = pcbnew.FootprintLoad(libdir, name)
        assert fp, f"{ref}: footprint {lib}:{name} not found"
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        if name in LOCAL_MODEL:
            fp.Models().clear()
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = "${KIPRJMOD}/%s/%s" % (MODEL_DIR, LOCAL_MODEL[name])
            fp.Add3DModel(m)
        if name in STOCK_MODEL:
            fp.Models().clear()
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = "${KICAD10_3DMODEL_DIR}/" + STOCK_MODEL[name]
            fp.Add3DModel(m)
        if name not in NO_MODEL:
            assert len(fp.Models()), f"{ref}: footprint {name} has no 3D model"
        for m in fp.Models():                   # the file must exist too, or the part is invisible in 3D
            f = os.path.normpath(m.m_Filename.replace("${KICAD10_3DMODEL_DIR}", MODEL_ROOT)
                                 .replace("${KIPRJMOD}", HW))
            assert any(os.path.exists(os.path.splitext(f)[0] + e) for e in (".step", ".stp", ".wrl")), \
                f"{ref}: 3D model file missing: {m.m_Filename}"
        fp.SetValue(c["value"])
        fp.SetField("Datasheet", c["datasheet"])
        fp.SetField("Description", c["description"])
        for k in FIELDS:
            fp.SetField(k, c.get(k, ""))
        for f in fp.GetFields():
            if f.GetName() in ("Datasheet", "Description") + FIELDS:
                f.SetVisible(False)
        fp.SetDNP(c["dnp"])                     # not fitted: the board carries KiCad's DNP flag
        if c["no_bom"]:
            fp.SetExcludedFromBOM(True)
        if ref in PLACE:
            x, y, rot = PLACE[ref]
            fp.SetPosition(pt_nm(x, y) if ref in READBACK_PARTS else pt(x, y))
            fp.SetOrientationDegrees(rot)
        elif ref in FIXED_EDGES:
            place_fixed(fp, ref)
        elif ref in FIXED_AT:
            x, y, rot = FIXED_AT[ref]
            fp.SetPosition(pt(x, y))
            fp.SetOrientationDegrees(rot)
        else:                                   # parked below the board
            fp.SetPosition(pt(0, 0))
            b = fp.GetBoundingBox(False)
            w, h = pcbnew.ToMM(b.GetWidth()), pcbnew.ToMM(b.GetHeight())
            if cursor[0] + w > PARK_W:
                cursor[:] = [0.0, cursor[1] + cursor[2] + 1.0, 0.0]
            fp.SetPosition(pt(cursor[0] - (pcbnew.ToMM(b.GetLeft()) - OX), cursor[1] - (pcbnew.ToMM(b.GetTop()) - OY)))
            cursor[0] += w + 1.0
            cursor[2] = max(cursor[2], h)
        fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        fp.Reference().SetVisible(False)
        for pad in fp.Pads():
            name_ = padnet.get((ref, pad.GetNumber()))
            if name_:
                pad.SetNet(netinfo[name_])
                if ref in SOLID_GND and name_ == "GND":
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        board.Add(fp)
        fps[ref] = fp
    return fps, netinfo


def check_modules(comps):
    """Every part of the netlist is in exactly one block of MODULES, and no block names a part
    the netlist does not have."""
    names = [r for _, refs in MODULES for r in refs.split()]
    dup = sorted({r for r in names if names.count(r) > 1})
    assert not dup, f"parts in two blocks: {dup}"
    assert set(names) == set(comps), f"MODULES and netlist differ: {sorted(set(names) ^ set(comps))}"


def check_setup(board, fps, comps, nets):
    """Checks of stage "setup" that can fail: every part loaded once, DNP flags as in the netlist,
    the fixed parts on their figures and on their nets, the outline closed and of the measured
    size, the antenna's copper inside its keep-outs and 0.3 mm from the edges."""
    out = []
    refs = sorted(f.GetReference() for f in board.GetFootprints())
    if refs != sorted(comps):
        out.append(f"footprints on the board differ from the netlist: {sorted(set(refs) ^ set(comps))}")
    dnp = sorted(r for r, f in fps.items() if f.IsDNP())
    if dnp != sorted(r for r, c in comps.items() if c["dnp"]):
        out.append(f"DNP flags differ from the netlist: {dnp}")
    for ref, (x, y, rot) in FIXED_EDGES.items():
        x0, y0, _, _ = _fab_box(fps[ref])
        ex, ey = req(x, y)
        if abs(x0 - ex) > 1e-4 or abs(y0 - ey) > 1e-4 or fps[ref].GetOrientationDegrees() != rot:
            out.append(f"{ref}: body edge at ({x0:.4f}, {y0:.4f}), figure ({ex}, {ey})")
        on = {p.GetNetname() for p in fps[ref].Pads()}
        if FIXED_NETS[ref] not in on:
            out.append(f"{ref}: not on {FIXED_NETS[ref]} ({sorted(on)})")
    shapes = pcbnew.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(shapes, False) or shapes.OutlineCount() != 1:
        out.append("board outline is not one closed polygon")
    else:
        b = shapes.BBox()
        size = (round(pcbnew.ToMM(b.GetWidth()), 4), round(pcbnew.ToMM(b.GetHeight()), 4))
        area = round(shapes.Area() / 1e12, 4)
        want = BW * BH - 2 * NOTCH * NOTCH - (BW - CORNER_X) * (BH - CORNER_Y)     # BR-02-71: the corner notch
        if size != (BW, BH) or abs(area - want) > 1e-3:
            out.append(f"outline {size} mm, area {area} mm2; expected ({BW}, {BH}), {want}")
    ae = fps["AE1"]
    xs, ys = [], []
    for p in ae.Pads():
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            if p.IsOnLayer(layer):
                poly = p.GetEffectivePolygon(layer)
                for k in range(poly.TotalVertices()):
                    v = poly.CVertex(k)
                    xs.append(pcbnew.ToMM(v.x) - OX)
                    ys.append(pcbnew.ToMM(v.y) - OY)
    l, t, r, bt = min(xs), min(ys), max(xs), max(ys)
    kx0, ky0, kx1, ky1 = ant_keepout_top()
    # the feed and ground pads (0.40 mm round) are centred on the keep-out's inner edge, as in the
    # maker's decal (terminals 1 and 2 at y -6.398 / -6.403, keep-out to -6.403): 0.2 mm past it
    if not (kx0 - 0.2 - 1e-3 <= l and r <= kx1 and ky0 <= t and bt <= ky1):
        out.append(f"AE1 copper ({l:.3f}, {t:.3f}, {r:.3f}, {bt:.3f}) outside the top keep-out {ant_keepout_top()}")
    pos = ae.GetPosition()
    # the ground end's corner: at the origin (mirrored, bottom-right) or ANT_LEN above it (top-right)
    dx = BW - (pcbnew.ToMM(pos.x) - OX)
    dy = BH - (pcbnew.ToMM(pos.y) - OY) if ANT_MIRROR else pcbnew.ToMM(pos.y) - OY - ANT_LEN
    edge = "bottom" if ANT_MIRROR else "top"
    if not (0 <= dx <= 1.0 and 0 <= dy <= 1.0):      # maker's Fig. 23: at most 1 mm in from the edges
        out.append(f"AE1 ground end {dx:.3f} / {dy:.3f} mm in from the right / {edge} edge; at most 1 mm")
    # DC-196: every part of AE1 (copper, feed and ground legs) inside the antenna area, and the
    # board grown by the least 0.1 mm step that does it (0.1 mm less would leave the legs outside).
    gap = l - ANT_AREA[0]
    if t < ANT_AREA[1] or l < ANT_AREA[0] or r > ANT_AREA[2] or bt > ANT_AREA[3]:
        out.append(f"AE1 copper ({l:.3f}, {t:.3f}, {r:.3f}, {bt:.3f}) reaches outside the antenna area {ANT_AREA}")
    if gap >= 0.1 - 1e-6:
        out.append(f"AE1 copper {gap:.3f} mm inside the antenna area's inner edge: the board grew more than needed")
    # free space past the open end (DC-188: the 15 mm or more of the maker's guidelines 1.4.7),
    # down to the board's bottom edge line; since DC-215 the board below CORNER_Y is cut away
    free = t - ANT_AREA[1] if ANT_MIRROR else BH - bt
    print(f"AE1: copper {gap:.3f} mm inside the antenna area's inner edge (feed and ground legs); "
          f"open end {free:.3f} mm from the {'top' if ANT_MIRROR else 'bottom'} edge line (free space past the open end)")
    if free < 15.0:
        out.append(f"AE1: {free:.3f} mm of free space past the open end; 15 mm wanted (DC-188)")
    # DC-215: the corner notch starts just below the open end: copper to edge at least the 0.2 mm
    # rule plus the 0.2 mm routed-edge tolerance, and no more than 0.5 mm of board left below it
    if not ANT_MIRROR and not (RULES["edge"] + 0.2 - 1e-6 <= CORNER_Y - bt <= 0.5):
        out.append(f"AE1 open end {CORNER_Y - bt:.3f} mm above the corner notch; 0.4 to 0.5 mm wanted (DC-215)")
    out += check_row(board, fps)
    x0, y0, x1, y1 = _fab_box(fps["SW1"])
    print(f"SW1 body x {x0:.2f} to {x1:.2f} mm from the left edge, {BH - y1:.2f} to {BH - y0:.2f} mm up from the "
          f"bottom edge ({y0:.2f} to {y1:.2f} down from the top); centre ({(x0 + x1) / 2:.2f}, {BH - (y0 + y1) / 2:.2f}) "
          f"requirements' frame")
    ve = BH - bt if ANT_MIRROR else t                 # to the edge at the ground end
    if BW - r < RULES["edge"] - 1e-6 or ve < RULES["edge"] - 1e-6:
        out.append(f"AE1 copper {BW - r:.3f} / {ve:.3f} mm from the right / {edge} edge, rule {RULES['edge']}")
    for line in out:
        print("SETUP CHECK FAILED:", line)
    print("setup checks:", "all passed" if not out else f"{len(out)} failed",
          f"({len(refs)} footprints, {len(dnp)} not fitted)")
    return out


# ---------------------------------------------------------------------------
# Review aids (BR-02-65 Addition 1 items 1 and 2; DC-211): the floor plan's zones with their names
# on User.1, and the planned channels as bands of their width with their names on User.2.  Neither
# layer is plotted (gen_fab.py names the layers it plots).  Board frame; copied from BR-02-66's
# floor plan (its zones and channels, report BR-02-66).  They are a picture of the plan for
# the user's hand placement, not rules: nothing checks parts against them.
# ---------------------------------------------------------------------------
REVIEW_LAYERS = {pcbnew.User_1: "Zones", pcbnew.User_2: "Channels"}
# name, outline, label position (left end of the text)
ZONE_PLAN = (
    ("POWER", ((0, 11.0), (12.7, 11.0), (12.7, 17.15), (22.85, 17.15), (22.85, 18.3), (29.8, 18.3), (29.8, 20.35),
               (38.9, 20.35), (38.9, 31.6), (0, 31.6)), (30.1, 20.95)),
    ("CAN", ((0, 0), (10.3, 0), (10.3, 6.0), (18.45, 6.0), (18.45, 11.42), (12.7, 11.42), (12.7, 11.0), (0, 11.0)),
     (10.6, 6.55)),
    ("DIGITAL / MCU", ((18.45, 6.0), (32.3, 6.0), (32.3, 18.3), (22.85, 18.3), (22.85, 17.15), (12.7, 17.15),
                       (12.7, 11.42), (18.45, 11.42)), (18.75, 6.55)),
    ("RF / ANTENNA", ((32.3, 6.0), (39, 6.0), (39, 0), (45.7, 0), (45.7, 31.6), (38.9, 31.6), (38.9, 20.35),
                      (29.8, 20.35), (29.8, 18.3), (32.3, 18.3)), (32.6, 6.55)),
    ("UI", ((10.3, 0), (39, 0), (39, 6.0), (10.3, 6.0)), (19.0, 0.9)),
)
# planned channels: name, band width, centre line, label position (left end of the text).  U2 at
# (28.5, 11.9), Y1 centre (34.75, 7.85).
_X2, _Y2, _YC = 28.5, 11.9, (34.75, 7.85)
CHANNEL_PLAN = (
    # BR-02-69 (DC-214): RF and CAN bands re-planned for the user's placement (the user deleted the
    # BR-02-67 ones after moving parts): RF from U2 pin 42 through L5 along the match row, up past L6
    # and C45 to AE1's feed, with the branch to D9; CAN from J1's two pins through D8 to U5 pins 6 / 7.
    # BR-02-70: the RF band's left end as the user moved it (x 31.45 to 31.325)
    ("RF (L1)", 0.6, ((_X2 + 2.825, _Y2 + 0.2), (37.9, _Y2 + 0.2), (38.2, _Y2 - 0.3), (38.2, 9.2), (39.05, 9.2)),
     (33.0, 11.45)),
    ("RF to D9", 0.6, ((38.4, 9.0), (38.83, 8.75), (38.83, 5.75), (38.55, 5.4)), (36.2, 4.9)),
    ("XTAL_P", 0.25, ((_X2 + 0.6, _Y2 - 2.95), (_X2 + 0.6, _Y2 - 4.2), (_X2 + 0.5, _Y2 - 4.4), (_X2 + 0.5, _Y2 - 5.9),
                      (_YC[0] + 1.1, _Y2 - 5.9), (_YC[0] + 1.1, _YC[1] - 0.85)), (31.3, 5.55)),
    ("XTAL_N", 0.25, ((_X2 + 1.0, _Y2 - 2.95), (_X2 + 1.0, _Y2 - 5.5), (_X2 + 4.1, _Y2 - 5.5), (_X2 + 4.1, _YC[1] + 0.85),
                      (_YC[0] - 1.1, _YC[1] + 0.85)), (29.7, 6.95)),
    ("CANH/CANL", 1.6, ((0.3, 8.18), (7.85, 8.18), (9.5, 8.18), (11.1, 8.65)), (1.0, 7.0)),
)


def _review_text(board, layer, text, x, y, h):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(MM(h), MM(h)))
    t.SetTextThickness(MM(h * 0.12))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    t.SetPosition(pt(x, y))
    board.Add(t)


def _review_line(board, layer, pts, w):
    for a, b in zip(pts, pts[1:]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(*a))
        s.SetEnd(pt(*b))
        s.SetLayer(layer)
        s.SetWidth(MM(w))
        board.Add(s)


def add_review_layers(board):
    """Zones (outline and name) on User.1, channels (band and name) on User.2."""
    for name, outline, (lx, ly) in ZONE_PLAN:
        _review_line(board, pcbnew.User_1, list(outline) + [outline[0]], 0.1)
        _review_text(board, pcbnew.User_1, name, lx, ly, 0.6)
    for name, w, line, (lx, ly) in CHANNEL_PLAN:
        _review_line(board, pcbnew.User_2, line, w)
        _review_text(board, pcbnew.User_2, f"{name} {w:g} mm", lx, ly, 0.4)


def add_planes(board, netinfo):
    zones = []
    for name, layer in PLANES.items():
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(netinfo[name])
        z.SetZoneName(name + " plane")
        o = z.Outline()
        o.NewOutline()
        for x, y in FILL_OUTLINE:           # the outline pulled back 0.5 mm, round the notches too
            o.Append(MM(OX + x), MM(OY + y))
        z.SetLocalClearance(MM(0.2))
        z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        board.Add(z)
        zones.append(z)
    # ground fill on both outer layers, stitched to the inner plane by the ground vias
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(netinfo["GND"])
        z.SetZoneName("GND fill " + board.GetLayerName(layer))
        o = z.Outline()
        if layer == pcbnew.F_Cu:            # the converter block keeps its own top-layer copper
            # BR-02-69: subtracted, not added as a hole.  Since BR-02-67 moved U1 the hole crosses the
            # outline at the bottom notch, and KiCad then poured only 2 to 3 mm2 of the top fill.
            shape, hole = pcbnew.SHAPE_POLY_SET(), pcbnew.SHAPE_POLY_SET()
            for poly, pts in ((shape, FILL_OUTLINE), (hole, TOP_FILL_HOLE)):
                poly.NewOutline()
                for x, y in pts:
                    poly.Append(MM(OX + x), MM(OY + y))
            shape.BooleanSubtract(hole)
            o.Append(shape)
        else:
            o.NewOutline()
            for x, y in FILL_OUTLINE:
                o.Append(MM(OX + x), MM(OY + y))
        z.SetLocalClearance(MM(0.25))
        z.SetMinThickness(MM(0.25))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        board.Add(z)
        zones.append(z)
    # converter copper on the top layer: the power-ground island, and +3V3 at the inductor and
    # at the output capacitors (each +3V3 piece has its own vias into the +3V3 plane)
    for net, title, outline in (("GND", "converter power ground (single point: U1 thermal vias)", ISLAND),
                                (OUT_NET, "+3V3_U1 at the inductor", OUT_FILL),
                                (OUT_NET, "+3V3_U1 at the output capacitors", CAP_FILL),
                                ("/SW", "switch node U1 to L1", SW_FILL),               # BR-02-81
                                ("/VIN", "VIN at the input capacitors", VIN_FILL)):     # BR-02-81
        z = pcbnew.ZONE(board)
        z.SetLayer(pcbnew.F_Cu)
        z.SetNet(netinfo[net])
        z.SetZoneName(title)
        # the island keeps its copper; the other pieces give way.  BR-02-81: OUT_FILL overlaps CAP_FILL
        # (same net) and touches no other zone, so it takes its own priority (KiCad: overlapping zones need distinct ones)
        z.SetAssignedPriority(2 if outline is ISLAND else 3 if outline is OUT_FILL else 1)
        o = z.Outline()
        o.NewOutline()
        for x, y in outline:
            o.Append(MM(OX + x), MM(OY + y))
        z.SetLocalClearance(MM(0.25))
        z.SetMinThickness(MM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        board.Add(z)
        zones.append(z)
    # BR-02-81: no In2 piece of +3V3_U1 any more (OUT_LINK is empty)
    # bottom layer under the whole converter: ground fill and vias only, no tracks
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetLayer(pcbnew.B_Cu)
    z.SetZoneName("no tracks under the converter")
    z.SetDoNotAllowZoneFills(False)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(False)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    x0, y0, x1, y1 = BUCK_AREA
    e = 0.3                                 # the router keeps track centres out of BUCK_AREA; the copper edge may reach it
    # BR-02-81: less the corridors of the two converter nets that run on the bottom layer by design
    shape, cut = pcbnew.SHAPE_POLY_SET(), pcbnew.SHAPE_POLY_SET()
    shape.NewOutline()
    for x, y in ((x0 + e, y0 + e), (x1 - e, y0 + e), (x1 - e, y1 - e), (x0 + e, y1 - e)):
        shape.Append(MM(OX + x), MM(OY + y))
    for cx0, cy0, cx1, cy1 in BUCK_CORRIDORS:
        cut.NewOutline()
        for x, y in ((cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)):
            cut.Append(MM(OX + x), MM(OY + y))
    shape.BooleanSubtract(cut)
    z.Outline().Append(shape)
    board.Add(z)
    # under the switch node only the ground plane: no +3V3 plane, no bottom fill, no tracks
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    ls = pcbnew.LSET()
    ls.AddLayer(pcbnew.In2_Cu)
    ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    z.SetZoneName("quiet area under the switch node")
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(False)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    o = z.Outline()
    o.NewOutline()
    x0, y0, x1, y1 = SW_AREA
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        o.Append(MM(OX + x), MM(OY + y))
    board.Add(z)
    # BR-02-71 (BR-02-69, BR-02-70): no +3V3 plane in the pocket between the VIN via (14.1, 29.8),
    # the GND via (16.0, 29.6), the bottom notch and the bottom edge.  It joined the plane only by
    # necks of 0.6 and 0.85 mm and fed nothing.  A fill keep-out on In2 only; vias and tracks allowed.
    _rule_area(board, "no +3V3 plane in the pocket by the bottom notch", [pcbnew.In2_Cu], IN2_POCKET, wires=False)
    # nothing in copper under or beside the antenna (add_keepouts)
    add_keepouts(board)
    return zones


# ---------------------------------------------------------------------------
# Grid router.  0.1 mm grid, two signal layers.  No diagonals: F.Cu runs
# horizontally, B.Cu vertically, and a change of direction is a via.  A step
# against the layer's direction is allowed (pads have to be reached) but costs
# WRONG_WAY times as much, so only short jogs are worth it.
# Each layer keeps two occupancy grids: T says where the centre of a 0.2 mm
# track may not go, W the same for a 0.5 mm track or a via.  A cell holds
# 0 (free), a net number (only that net may use it) or BLOCK.
# ---------------------------------------------------------------------------
G = 0.1
NX, NY = int(round(BW / G)) + 1, int(round(BH / G)) + 1
NC = NX * NY
BLOCK = gridrouter.BLOCK
STRICT = os.environ.get("GEN_PCB_STRICT") == "1"
MAX_RIPS = int(os.environ.get("GEN_PCB_RIPS", "600"))
# Layer directions (F.Cu horizontal, B.Cu vertical) are preferences: a step against the layer's
# direction costs WRONG_WAY times a step along it, a 45-degree step DIAGONAL times its length.
WRONG_WAY = float(os.environ.get("GEN_PCB_WW", "2.0"))
# DIAGONAL * 1.414 must stay above WRONG_WAY, or two neighbouring pads get joined by a dog-leg
# of 45-degree pieces instead of one short straight track.
DIAGONAL = float(os.environ.get("GEN_PCB_DIAG", "1.5"))
VIA_COST = int(os.environ.get("GEN_PCB_VIA", "400"))
CENTRE_START = os.environ.get("GEN_PCB_CENTRE", "1") == "1"
BUS_PX = os.environ.get("GEN_PCB_BUSPX", "1") == "1"     # debugging: CAN bus wires at normal clearance
FINE_PITCH = ("U2",)          # parts whose pins are closer than two track pitches
# GEN_PCB_TRACE_FILE=path records the routing run for the router's trace viewer (../router,
# gridrouter.recorder).  Unset, none of the trace code below runs.
TRACE_FILE = os.environ.get("GEN_PCB_TRACE_FILE")
REC = []                        # the trace Recorder, while tracing


def trace(what, *args, **kw):
    """A Recorder call (attach, phase, mark, routes) while tracing; nothing otherwise."""
    if REC:
        getattr(REC[0], what)(*args, **kw)


def trace_board(board, label):
    """The board as a BRD chunk of the trace (read-only on the board)."""
    from gridrouter.kicad_trace import dump_board
    # The recorder takes one (name, thickness, er) per layer; STACKUP holds the dielectrics as
    # lists of sub-layers (DC-229: one each on 7628), so flatten them for the trace only.
    flat = []
    for name, th in STACKUP:
        if isinstance(th, (list, tuple)):
            flat.extend((f"{name} {sub}", t, er) for sub, t, er in th)
        else:
            flat.append((name, th))
    st = dump_board(REC[0], board, pcbnew, label, origin=(OX, OY), stackup=flat)
    print(f"trace: board '{label}' {st['bytes']} bytes in {st['seconds']:.2f} s, skipped {st['skipped']}")


def claim(d):
    """Claim radius in grid cells for a centre-to-centre distance d (mm): the router blocks the
    cells within the radius, so the next free centre is one cell further out, at or beyond d.
    BR-02-60: written so that the radii follow the net-class figures; with v1's 0.20 / 0.15 mm
    tracks and 0.60 mm vias it gives v1's hand-set radii (3, 5), (5, 7), (5, 7)."""
    return int(math.floor(d / G + 1e-9))


def radius(d):
    """Claim radius in grid cells that keeps every other centre at d (mm) or more (BR-02-62).
    The router blocks the cells at less than radius + 0.5 cells (gridrouter.disc), so the radius
    must reach past every grid distance below d, diagonals included.  claim() gives the same for
    the default figures, but too little for the wider tracks (0.20 mm: a diagonal neighbour at
    0.283 mm against 0.29 mm needed)."""
    near = max(math.hypot(a, b) for a in range(0, 30) for b in range(0, 30) if math.hypot(a, b) < d / G - 1e-9)
    return max(claim(d), int(math.floor(near - 0.5)) + 1)


def make_router():
    """The router (../router, C core) with this board's grid, spacings and costs.  Radii and pad
    margins from the net-class figures (DC-193): thin tracks TRACK / CLEAR, wide tracks TRACK_PWR,
    vias the signal via VIA_DIA; the formulas give v1's hand-set figures for v1's 0.20 / 0.15 / 0.60
    mm.  The battery-side nets add PX cells on top (0.3 mm, more than their 0.40 mm clearance and
    0.60 mm vias need over the default figures).  emit_routes() writes one via size; route_all()
    then sets the Power-class vias to VIA_DIA_PWR."""
    cls = gridrouter.Router
    if REC:                                 # tracing: the same router, reporting to the Recorder
        from gridrouter.recorder import TracedRouter as cls
    big = max(TRACK_PWR, VIA_DIA) / 2       # the larger of a wide track and a via, half
    return cls(
        NX, NY, G, strict=STRICT,             # strict: 4 directions only
        wrong_way=WRONG_WAY, diagonal=DIAGONAL,
        via_cost=VIA_COST, rip_cost=150, max_rips=MAX_RIPS, bend_45=12, bend_90=40,
        track=TRACK, track_wide=TRACK_PWR,
        r_track=(claim(TRACK + CLEAR), claim(TRACK / 2 + CLEAR + big)),
        r_wide=(claim(TRACK_PWR / 2 + CLEAR + TRACK / 2), claim(TRACK_PWR / 2 + CLEAR + big)),
        r_via=(claim(VIA_DIA / 2 + CLEAR + TRACK / 2), claim(VIA_DIA / 2 + CLEAR + big)),
        r_via_space=8,
        pad_clear=(TRACK / 2 + CLEAR + 0.05, TRACK_PWR / 2 + CLEAR + 0.10), pad_novia=VIA_DIA / 2 + 0.1,
        edge_margin=(RULES["edge"] + 0.15, RULES["edge"] + 0.35))


INNER = {"In1": pcbnew.In1_Cu, "In2": pcbnew.In2_Cu}


def _seg_dist(px, py, a, b):
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    n2 = dx * dx + dy * dy
    u = 0.0 if n2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / n2))
    return math.hypot(ax + u * dx - px, ay + u * dy - py)


def add_fixed(board, r, codes, pads_of, extra=()):
    """Lay U2_FIXED on the board and claim its copper in the router grids (BR-02-63): a fixed track
    keeps other nets' thin tracks, wide tracks and vias at the class clearance, a fixed via the
    same; the pads it joins become one pad for the router, whose usable cells are the via (both
    layers) or the track end; on a plane net they need no routing at all.  Returns the plane vias
    as router cells (layer 0), for the plane stubs of other pads to join.  Inner-layer links
    (layer, width, points) are laid on the board only: the router has no inner layers."""
    big = max(TRACK_PWR, VIA_DIA) / 2

    def mark(code, layer, d_t, d_w, d_v, dist, box):
        x0, y0, x1, y1 = box
        for j in range(max(0, int((y0 - d_w) / G)), min(NY - 1, int((y1 + d_w) / G) + 1) + 1):
            for i in range(max(0, int((x0 - d_w) / G)), min(NX - 1, int((x1 + d_w) / G) + 1) + 1):
                d, idx = dist(i * G, j * G), j * NX + i
                for grid, lim in ((r.T[layer], d_t), (r.W[layer], d_w)):
                    if d < lim - 1e-9 and grid[idx] == 0:
                        grid[idx] = code
                if d_v and d < d_v - 1e-9:
                    r.novia[idx] = 1

    def cells_in(x, y, rad, layers):
        return [(layer, j * NX + i) for j in range(int((y - rad) / G), int((y + rad) / G) + 2)
                for i in range(int((x - rad) / G), int((x + rad) / G) + 2)
                if math.hypot(i * G - x, j * G - y) < rad - 1e-9 for layer in layers]

    plane_vias = {}
    cores = []                  # BR-02-69: (code, layer, half width, distance, box) of the copper itself

    def core_mark():
        """The cells under fixed copper belong to its net, whatever halo of another net (a pad's
        clearance ring, a neighbouring fixed via) claimed them first; else the router could lay
        that other net across the fixed copper (BR-02-69 run 2: CHIP_PU over CAN_RX at C14)."""
        for code, layer, half, dist, (x0, y0, x1, y1) in cores:
            for j in range(max(0, int((y0 - half) / G)), min(NY - 1, int((y1 + half) / G) + 1) + 1):
                for i in range(max(0, int((x0 - half) / G)), min(NX - 1, int((x1 + half) / G) + 1) + 1):
                    if dist(i * G, j * G) <= half + 1e-9:
                        idx = j * NX + i
                        for grid in (r.T[layer], r.W[layer]):
                            if grid[idx] != BLOCK:
                                grid[idx] = code
    for e in U2_FIXED + tuple(extra):
        name = next(n for n in codes if n.lstrip("/") == e["net"])
        code, ni = codes[name], board.FindNet(name)
        clr = CLEAR_PWR if name in BUS_NETS or name in POWER_NETS else CLEAR    # BR-02-69: the class clearance
        # tracks on F.Cu (router layer 0); BR-02-70: btracks on B.Cu (router layer 1)
        for layer, (w, pts) in [(0, t) for t in e.get("tracks", ())] + [(1, t) for t in e.get("btracks", ())]:
            for a, b in zip(pts, pts[1:]):
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(pt(*a))
                t.SetEnd(pt(*b))
                t.SetWidth(MM(w))
                t.SetLayer(pcbnew.B_Cu if layer else pcbnew.F_Cu)
                t.SetNet(ni)
                board.Add(t)
                mark(code, layer, w / 2 + clr + TRACK_SUPPLY / 2, w / 2 + clr + big, w / 2 + clr + VIA_DIA / 2,
                     lambda x, y, a=a, b=b: _seg_dist(x, y, a, b),
                     (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
                cores.append((code, layer, w / 2 + G / 2, lambda x, y, a=a, b=b: _seg_dist(x, y, a, b),
                              (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))))
        for layer, w, pts in e.get("links", ()):
            for a, b in zip(pts, pts[1:]):
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(pt(*a))
                t.SetEnd(pt(*b))
                t.SetWidth(MM(w))
                t.SetLayer(INNER[layer])
                t.SetNet(ni)
                board.Add(t)
        vd = e.get("via_dia", VIA_DIA)      # BR-02-70: a fixed via may keep the user's size
        for x, y in e.get("vias", ()):
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(pt(x, y))
            v.SetWidth(MM(vd))
            v.SetDrill(MM(VIA_DRILL))
            v.SetNet(ni)
            board.Add(v)
            for layer in (0, 1):
                mark(code, layer, vd / 2 + CLEAR + TRACK_SUPPLY / 2, vd / 2 + CLEAR + big,
                     vd / 2 + VIA_DIA / 2 + CLEAR, lambda px, py, x=x, y=y: math.hypot(px - x, py - y), (x, y, x, y))
                cores.append((code, layer, vd / 2, lambda px, py, x=x, y=y: math.hypot(px - x, py - y), (x, y, x, y)))
        entries = [p for p in pads_of.get(name, []) if p[4] in e["pads"]]
        assert len(entries) == len(e["pads"]), (e["net"], e["pads"], [p[4] for p in entries])
        if name in PLANES:
            pads_of[name] = [p for p in pads_of[name] if p not in entries]
            for x, y in e.get("vias", ()):
                plane_vias.setdefault(name, set()).update(c for c in cells_in(x, y, VIA_DIA / 2, (0,)))
                pc = r.padcell.setdefault(code, {})
                for c in cells_in(x, y, VIA_DIA / 2, (0, 1)):
                    pc[c] = (x, y)
            continue
        keep = next(p for p in entries if p[4] == e["pads"][0])
        if e.get("vias"):
            cells = []
            for x, y in e["vias"]:
                cs = cells_in(x, y, VIA_DIA / 2, (0, 1))
                cells += cs
                pc = r.padcell.setdefault(code, {})
                for c in cs:
                    pc[c] = (x, y)
        elif e.get("ends"):
            cells = [(0, int(round(y / G)) * NX + int(round(x / G))) for x, y in e["ends"]]
            pc = r.padcell.setdefault(code, {})
            for (layer, idx), (x, y) in zip(cells, e["ends"]):
                pc[(layer, idx)] = (x, y)           # an anchor, so that the router keeps the track it ends
            assert all(abs(x / G - round(x / G)) < 1e-6 and abs(y / G - round(y / G)) < 1e-6 for x, y in e["ends"])
        else:
            cells = [c for p in entries for c in p[3]]
        keep[3] = cells
        keep.append("fixed")
        pads_of[name] = [p for p in pads_of[name] if p is keep or p not in entries]
    core_mark()
    return plane_vias


def route_all(board, fps, nets, netinfo):
    t0 = time.time()
    r = make_router()
    r.skip_joined_stubs = True
    codes ={name: k + 1 for k, name in enumerate(sorted(nets))}
    names = {v: k for k, v in codes.items()}
    trace("attach", r, origin=(OX, OY), via_dia=VIA_DIA, via_drill=VIA_DRILL, nets=names)
    trace("phase", "pads and keep-outs")
    padnet = {(ref, pin): name for name, nodes in nets.items() for ref, pin in nodes}
    free = len(codes) + 1
    pads_of = {}
    # Track width per net class (BR-02-60 FD-2).  The router lays every thin track at TRACK; a net
    # listed here is committed at its own width instead, with claim radii for that width, so that
    # later nets keep their distance from the wider copper.
    width = {codes[n]: w for n, w in [(n, TRACK_SUPPLY) for n in SUPPLY_NETS] + [(n, TRACK_BUS) for n in BUS_NETS]
             + [(n, RF_TRACK) for n in RF_NETS] if n in codes}
    big = max(TRACK_PWR, VIA_DIA) / 2
    base = (r.TRACK, r.r_track)
    plain_commit = r.commit

    def commit(net, path, wide, power, end_via=False):
        w = width.get(net)
        if w and not wide:
            r.TRACK, r.r_track = w, (radius(w / 2 + CLEAR + TRACK / 2), radius(w / 2 + CLEAR + big))
        try:
            plain_commit(net, path, wide, power, end_via)
        finally:
            r.TRACK, r.r_track = base
    r.commit = commit
    # Antenna area: blocked, but for one row on F.Cu into the notch at the feed leg (DC-197), where
    # the RF line ends inside the feed pad's anchor circle and short of the maker's keep-out line.
    xk, (feed_leg, _) = ant_legs()
    fy = round(sum(feed_leg) / 2 / G) * G
    assert feed_leg[0] <= fy - RF_TRACK / 2 and fy + RF_TRACK / 2 <= feed_leg[1], (fy, feed_leg)
    fi, fj = int(math.floor((xk - RF_TRACK / 2) / G + 1e-9)), int(round(fy / G))
    fx = round(xk - RF_TRACK / 2 - 0.01, 2)             # the line's end: inside the anchor circle
    feed_c = ant_xy(ANT_FEED)
    feed_c = (FIXED_AT["AE1"][0] + feed_c[0], FIXED_AT["AE1"][1] + feed_c[1])
    assert math.hypot(fx - feed_c[0], fy - feed_c[1]) < 0.2 and fi * G <= fx, (fx, fy, feed_c)
    x0 = ANT_AREA[0] - 0.2
    # BR-02-69: the two edge notches (QC-08) are not in the router's outline; keep tracks and vias
    # the router's wide edge margin from them (run 1: UVLO laid along the bottom notch)
    m = RULES["edge"] + 0.35
    r.block_rect(NOTCH_X - m, 0, NOTCH_X + NOTCH + m, NOTCH + m)
    r.block_rect(NOTCH_X - m, BH - NOTCH - m, NOTCH_X + NOTCH + m, BH)
    r.block_rect(x0, ANT_AREA[1] - 0.2, BW, fy - G)
    r.block_rect(x0, fy + G, BW, BH)
    # BR-02-71 (DC-215): the corner notch, at the router's narrow edge margin (its inner edge is the
    # antenna area's, already blocked above; this adds the margin below CORNER_Y)
    m = RULES["edge"] + 0.15
    r.block_rect(CORNER_X - m, CORNER_Y - m, BW, BH)
    r.block_cells(1, int(round(x0 / G)), fj, NX - 1, fj)
    r.block_cells(0, fi + 1, fj, NX - 1, fj)
    rf_feed = next(n for n in RF_NETS if n.startswith("Net-(AE1"))
    for ref, fp in fps.items():
        if ref == "AE1":                    # the antenna: its feed below, its ground point by the top fill
            continue
        th_numbers = {q.GetNumber() for q in fp.Pads() if q.IsOnLayer(pcbnew.F_Cu) and q.IsOnLayer(pcbnew.B_Cu)}
        for pad in fp.Pads():
            name = padnet.get((ref, pad.GetNumber()))
            if name:
                net = codes[name]
            else:
                net, free = free, free + 1
            b = pad.GetBoundingBox()
            x0, y0 = pcbnew.ToMM(b.GetLeft()) - OX, pcbnew.ToMM(b.GetTop()) - OY
            x1, y1 = pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY
            c = pad.GetPosition()
            cx, cy = pcbnew.ToMM(c.x) - OX, pcbnew.ToMM(c.y) - OY
            layers = tuple(k for k, l in enumerate((pcbnew.F_Cu, pcbnew.B_Cu)) if pad.IsOnLayer(l))
            if not layers:
                continue
            r.add_pad(net, layers, cx, cy, x0, y0, x1, y1, PX if name in POWER_NETS or (name in BUS_NETS and BUS_PX) else 0)
            if ref == "J1" and (pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
                                or pad.GetProperty() == pcbnew.PAD_PROP_CASTELLATED):
                continue                    # J1's edge strips and half-holes: joined to the header pad already
            if name:
                if len(layers) == 1 and pad.GetNumber() in th_numbers and name in PLANES:
                    continue                # land that sits on its own plane vias (U1 pad, U2 centre)
                if f"{ref}.{pad.GetNumber()}" in ZONE_PADS:
                    continue                # joined by converter copper (zone), no stub and no via of its own
                pads_of.setdefault(name, []).append(
                    [cx, cy, layers, (x0, y0, x1, y1), f"{ref}.{pad.GetNumber()}"])
    # AE1's feed as the router sees it: one cell at the end of the free row, its centre where the
    # line ends (the stub from the cell to it stays on the row)
    box = (fi * G - G / 2, fy - G / 2, fi * G + G / 2, fy + G / 2)
    r.add_pad(codes[rf_feed], (0,), fx, fy, *box, 0)
    pads_of.setdefault(rf_feed, []).append([fx, fy, (0,), box, "AE1.1"])
    # usable cells of every pad (inside the pad and not in a neighbour's clearance)
    for name, pads in pads_of.items():
        net = codes[name]
        for p in pads:
            x0, y0, x1, y1 = p[3]
            cells = []
            for j in range(int(y0 / G) + 1, int(y1 / G) + 1):
                for i in range(int(x0 / G) + 1, int(x1 / G) + 1):
                    if x0 < i * G < x1 and y0 < j * G < y1:
                        for layer in p[2]:
                            if r.T[layer][j * NX + i] in (0, net):
                                cells.append((layer, j * NX + i))
            # A track starts and ends at the pad centre (when that is usable), so the length it
            # runs across the pad is paid for.  Otherwise it may start at any corner for free,
            # and neighbouring pads get joined by a Z instead of a straight line.
            mid = [c for c in cells if abs((c[1] % NX) * G - p[0]) < G * 0.75
                   and abs((c[1] // NX) * G - p[1]) < G * 0.75]
            p[3] = mid if mid and CENTRE_START else cells
            p.append((x0, y0, x1, y1))
    fps["U2"].BuildCourtyardCaches()
    u2 = fps["U2"].GetCourtyard(pcbnew.F_CrtYd).BBox()
    assert u2.GetWidth() > 0, "U2 has no courtyard"
    u2_cells = tuple(int(round((pcbnew.ToMM(v) - o) / G)) for v, o in
                     ((u2.GetLeft(), OX), (u2.GetTop(), OY), (u2.GetRight(), OX), (u2.GetBottom(), OY)))
    # BR-02-69: AE1's feed joined to C45 by fixed copper (the router left it open since BR-02-64):
    # from C45's RF pad straight to the line's end in the feed notch (DC-197)
    c45 = next(q for q in fps["C45"].Pads() if padnet.get(("C45", q.GetNumber())) == rf_feed)
    c45 = (round(pcbnew.ToMM(c45.GetPosition().x) - OX, 4), round(pcbnew.ToMM(c45.GetPosition().y) - OY, 4))
    # and AE1's ground point joined to the first via of the antenna fence by a short top-layer
    # track along the ground leg (the top fill does not reach into the leg's notch)
    gp = next(q for q in fps["AE1"].Pads() if q.GetNetname() == "GND")
    gx, gy = pcbnew.ToMM(gp.GetPosition().x) - OX, pcbnew.ToMM(gp.GetPosition().y) - OY
    gy = round(gy, 3)
    feed_fixed = (dict(net=rf_feed.lstrip("/"), pads=("C45.1", "AE1.1"), tracks=((RF_TRACK, (c45, (fx, fy))),)),
                  dict(net="GND", pads=(), tracks=((S, ((FENCE_X, gy), (round(gx - 0.12, 3), gy))),),
                       vias=((FENCE_X, gy),) + GP_VIAS))
    fixed_plane_vias = add_fixed(board, r, codes, pads_of, feed_fixed)

    def widen(name, px=PX, skip=None):
        """The router's extra clearance keeps later nets away from a battery-side or CAN bus track.
        This does the other half: copper of other nets that is already there is grown by px cells
        (free cells near it are blocked) while such a net is laid.  No cell inside skip (a box in
        cells) is blocked.  Returns the cells to free again."""
        net = codes[name]
        m = int(6 / G)
        i0 = max(0, int(min(q[0] for q in pads_of[name]) / G) - m)
        i1 = min(NX - 1, int(max(q[0] for q in pads_of[name]) / G) + m)
        j0 = max(0, int(min(q[1] for q in pads_of[name]) / G) - m)
        j1 = min(NY - 1, int(max(q[1] for q in pads_of[name]) / G) + m)
        w, h = i1 - i0 + 1, j1 - j0 + 1
        changed = []
        own = [tuple(int(round(v / G)) for v in q[5]) for q in pads_of[name]]      # pad boxes in cells
        on_pad = lambda i, j: any(a <= i <= c and b <= j <= d for a, b, c, d in own)
        skipped = (lambda i, j: skip[0] <= i <= skip[2] and skip[1] <= j <= skip[3]) if skip else (lambda i, j: False)
        for grid in (r.T[0], r.T[1], r.W[0], r.W[1]):
            rows = [grid[j * NX + i0:j * NX + i1 + 1] for j in range(j0, j1 + 1)]
            near = []
            for row in rows:                    # along the row
                f = [v != 0 and v != net for v in row]
                near.append([any(f[max(0, i - px):i + px + 1]) for i in range(w)] if any(f) else None)
            for j in range(h):                  # then down the columns
                band = [n for n in near[max(0, j - px):j + px + 1] if n is not None]
                if not band:
                    continue
                row, base_ = rows[j], (j0 + j) * NX + i0
                for i in range(w):
                    # free cells, and the clearance ring of the net's own pads (not the pads themselves)
                    if (row[i] == 0 or row[i] == net) and any(n[i] for n in band) \
                            and not (row[i] == net and on_pad(i0 + i, j0 + j)) and not skipped(i0 + i, j0 + j):
                        grid[base_ + i] = BLOCK
                        changed.append((grid, base_ + i, row[i]))
        return changed

    def unwiden(changed):
        for grid, idx, was in changed:
            if grid[idx] == BLOCK:
                grid[idx] = was

    # 0a. CAN bus wires first of all (BR-02-69: before the RF line, DC-210), on the top layer and with no via, so that the plane vias
    #     placed next keep their distance from them.  They are fixed from here on.
    trace("phase", "CAN bus")
    for name in BUS_NETS:
        grown = widen(name)
        saved = bytes(r.novia)
        ctypes.memset(r.novia, 2, NC)
        trace("mark", f"{name}: direct grid writes: widen() set {len(grown)} cells near other nets' copper to BLOCK "
                      "(T/W), novia set to 2 on every cell (no via); both undone after this net")
        r.route_net(codes[name], name, pads_of[name], False, PX if BUS_PX else 0)
        live = bytes(r.novia)
        ctypes.memmove(r.novia, bytes(o if v == 2 else v for v, o in zip(live, saved)), NC)
        unwiden(grown)
        if any(f[0] == name for f in r.failed):
            print("  CAN bus wire not routed:", name)
    # no via of another net within 0.4 mm of bus copper (the router's own via spacing is less)
    bus = {codes[n] for n in BUS_NETS} if BUS_PX else set()
    for idx in [k for k in range(NC) if r.T[0][k] in bus]:
        i, j = idx % NX, idx // NX
        for jj in range(max(0, j - 3), min(NY, j + 4)):
            for ii in range(max(0, i - 3), min(NX, i + 4)):
                r.novia[jj * NX + ii] = 1
    trace("mark", "direct grid write: novia = 1 within 3 cells of CAN bus copper on F.Cu")
    # 0c. BR-02-69 (DC-210, DC-214): the long CAN logic lines next, top layer only, before any short
    #     net or fan-out can wall them in; then (after the RF line) the crystal lines.  Laid before
    #     the snapshot, so they are fixed from here on.  A net that finds no top-layer way is
    #     routed again at the head of the main queue with vias allowed (CAN_TX: DC-209).
    early_failed = []

    def early_top(name):
        grown = widen(name, 1)
        saved = bytes(r.novia)
        ctypes.memset(r.novia, 2, NC)
        r.route_net(codes[name], name, pads_of[name], False, 1)
        live = bytes(r.novia)
        ctypes.memmove(r.novia, bytes(o if v == 2 else v for v, o in zip(live, saved)), NC)
        unwiden(grown)
        if any(f[0] == name for f in r.failed):
            r.failed = [f for f in r.failed if f[0] != name]
            early_failed.append(name)
            print("  early, top layer only, not routed:", name)
    trace("phase", "CAN logic lines")
    for d in EARLY_TOP[:2]:
        for name in [n for n in pads_of if n.lstrip("/") == d]:
            early_top(name)
    # 0b. RF line (DC-195; BR-02-69: after the CAN lines), top layer, no via, at RF_TRACK.  While it is laid, other
    #     copper is grown by PX cells (0.3 mm: the line keeps RF_CLEAR from it), except inside U2's
    #     courtyard, where the 0.4 mm pin pitch leaves less (the rule file says the same).  Then
    #     the free cells within RF_CLEAR of the line are blocked for good, again except inside U2's
    #     courtyard, so that nothing laid later comes nearer.
    trace("phase", "RF line")
    rf_t = radius(RF_TRACK / 2 + RF_CLEAR + max(TRACK, TRACK_SUPPLY, TRACK_BUS) / 2)     # the widest thin track
    rf_w = radius(RF_TRACK / 2 + RF_CLEAR + big)
    for name in RF_NETS:
        m = 6                               # the pins' clearance ring (0.24 mm) and PX past the courtyard
        grown = widen(name, PX, (u2_cells[0] - m, u2_cells[1] - m, u2_cells[2] + m, u2_cells[3] + m))
        saved = bytes(r.novia)
        ctypes.memset(r.novia, 2, NC)
        r.route_net(codes[name], name, pads_of[name], False, 0)
        live = bytes(r.novia)
        ctypes.memmove(r.novia, bytes(o if v == 2 else v for v, o in zip(live, saved)), NC)
        unwiden(grown)
        if any(f[0] == name for f in r.failed):
            print("  RF line not routed:", name)
        cells = {c for e in r.edges.get(codes[name], {0: set()})[0] for c in e}
        for grid, rad in ((r.T[0], rf_t), (r.W[0], rf_w)):
            for i, j in cells:
                for di, dj in gridrouter.disc(rad):
                    ii, jj = i + di, j + dj
                    if 0 <= ii < NX and 0 <= jj < NY and grid[jj * NX + ii] == 0 \
                            and not (u2_cells[0] <= ii <= u2_cells[2] and u2_cells[1] <= jj <= u2_cells[3]):
                        grid[jj * NX + ii] = BLOCK
    # BR-02-69: the same ring round the fixed RF copper (C45 to D9 and to the feed)
    rf_fixed = [(a, b) for e in U2_FIXED + feed_fixed if e["net"] in [n.lstrip("/") for n in RF_NETS]
                for _, pts in e.get("tracks", ()) for a, b in zip(pts, pts[1:])]
    cells = set()
    for (ax, ay), (bx, by) in rf_fixed:
        n = max(1, int(math.hypot(bx - ax, by - ay) / (G / 2)))
        cells |= {(int(round((ax + (bx - ax) * k / n) / G)), int(round((ay + (by - ay) * k / n) / G))) for k in range(n + 1)}
    for grid, rad in ((r.T[0], rf_t), (r.W[0], rf_w)):
        for i, j in cells:
            for di, dj in gridrouter.disc(rad):
                ii, jj = i + di, j + dj
                if 0 <= ii < NX and 0 <= jj < NY and grid[jj * NX + ii] == 0:
                    grid[jj * NX + ii] = BLOCK
    rv = int(math.ceil((RF_CLEAR + RF_TRACK / 2 + VIA_DIA / 2) / G))     # and no via that near the fixed line
    for i, j in cells:
        for di, dj in gridrouter.disc(rv):
            ii, jj = i + di, j + dj
            if 0 <= ii < NX and 0 <= jj < NY:
                r.novia[jj * NX + ii] = 1
    trace("mark", "direct grid writes: free cells within RF_CLEAR of the RF line set to BLOCK (T and W, F.Cu)")
    trace("phase", "crystal lines")
    for d in EARLY_TOP[2:]:
        for name in [n for n in pads_of if n.lstrip("/") == d]:
            early_top(name)
    # 0d. BR-02-69: a ground-via fence along the antenna area's inner edge (Espressif hardware design
    #     guidelines, antenna placement: "sufficient ground copper and dense ground vias should be
    #     placed on the base board near the antenna"; no pitch given there).  One GND via every
    #     FENCE_PITCH down x FENCE_X, wherever it clears: other nets' copper (router claims), other
    #     nets' pads by the 0.2 mm solder-mask strip, the RF line by RF_CLEAR, the antenna area.
    trace("phase", "antenna via fence")
    gnd = codes["GND"]
    rf_pts = [(i * G, j * G) for n in RF_NETS for e in r.edges.get(codes[n], {0: set()})[0] for i, j in e]
    rf_segs = rf_fixed
    other_pads = []
    for fp in fps.values():
        for q in fp.Pads():
            if q.IsOnLayer(pcbnew.F_Cu) and q.GetNetname() != "GND":
                b = q.GetBoundingBox()
                other_pads.append((pcbnew.ToMM(b.GetLeft()) - OX, pcbnew.ToMM(b.GetTop()) - OY,
                                   pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY))
    fence = []
    y = FENCE_Y0
    while y <= FENCE_Y1 + 1e-9:
        x = FENCE_X
        i, j = int(round(x / G)), int(round(y / G))
        rv = VIA_DIA / 2
        ok = x + rv <= ANT_AREA[0] - 0.01 and r.via_ok(j * NX + i, gnd)
        ok = ok and all(r.T[layer][(j + dj) * NX + i + di] in (0, gnd) for layer in (0, 1)
                        for di, dj in gridrouter.disc(int(rv / G)) if 0 <= i + di < NX and 0 <= j + dj < NY)
        ok = ok and all(math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)) >= rv + 0.2 + 0.01
                        for x0, y0, x1, y1 in other_pads)
        ok = ok and all(math.hypot(px - x, py - y) >= rv + RF_CLEAR + RF_TRACK / 2 + 0.02 for px, py in rf_pts)
        ok = ok and all(_seg_dist(x, y, a, b) >= rv + RF_CLEAR + RF_TRACK / 2 + 0.02 for a, b in rf_segs)
        ok = ok and not any(abs(y - s) < 1e-6 for s in FENCE_SKIP)
        if ok:
            r.add_via(gnd, i, j, 0)
            fence.append((round(x, 2), round(y, 2)))
        y = round(y + FENCE_PITCH, 4)
    print(f"antenna via fence: {len(fence)} GND vias at x {FENCE_X}, pitch {FENCE_PITCH} mm:",
          " ".join(f"{y:g}" for _, y in fence))
    # 0. fine-pitch ICs: every signal pin gets a short straight escape so that
    #    nothing routed later can wall it in
    trace("phase", "fan-out")
    for name, pads in pads_of.items():
        if name in PLANES or name in POWER_NETS:
            continue
        net = codes[name]
        for p in pads:
            ref = p[4].split(".")[0]
            if ref not in FINE_PITCH or not p[3] or len(pads) < 2 or name.lstrip("/") in NO_VIA_NETS \
                    or p[-1] == "fixed":
                continue
            x0, y0, x1, y1 = p[5]
            fc = fps[ref].GetPosition()
            fx, fy = pcbnew.ToMM(fc.x) - OX, pcbnew.ToMM(fc.y) - OY
            if x1 - x0 >= y1 - y0:
                sx, sy, n = (1 if p[0] > fx else -1), 0, int((x1 - x0) / 2 / G) + 6
            else:
                sx, sy, n = 0, (1 if p[1] > fy else -1), int((y1 - y0) / 2 / G) + 6
            # fan-out: a straight stub and a via, staggered short / long so that neighbouring
            # vias clear each other.  Outwards, except on the module's upper edge, where the
            # converter parts are in the way and the via goes under the module instead.
            # BR-02-62: U2 is now the bare QFN with an exposed pad, so every side fans out outwards
            # (under the part there is no room); when the staggered length is taken, the other
            # lengths up to 1.4 mm further out are tried in turn.
            odd = int(round((p[1] if sx else p[0]) / 0.8)) % 2
            i0, j0 = int(round(p[0] / G)), int(round(p[1] / G))
            for more in ((1, 10) if odd else (10, 1)) + tuple(range(2, 15)):
                path = [(0, (j0 + k * sy) * NX + i0 + k * sx) for k in range(n + more + 1)]
                end = path[-1][1]
                if path[0] in p[3] and all(r.T[0][idx] in (0, net) for _, idx in path) and r.via_ok(end, net):
                    r.commit(net, path, False, False, end_via=True)
                    p[3] = list(p[3]) + path + [(1, end)]
                    break
            else:
                # BR-02-63: no straight stub fits; the cheapest short path on F.Cu to a via site
                path, new_via = r.search(net, set(p[3]), set(), False, max_cost=1500, via_goal=True)
                if path is not None and new_via and all(c[0] == 0 for c in path):
                    r.commit(net, path, False, False, end_via=True)
                    p[3] = list(p[3]) + path + [(1, path[-1][1])]
                    print("fan-out by search for", p[4], f"{len(path)} cells")
                else:
                    print("no fan-out for", p[4])
    for name, x, y in EXTRA_VIAS:
        r.add_via(codes[name], int(round(x / G)), int(round(y / G)), 0)
    for x0, y0, x1, y1 in ISLAND_BLOCKS:    # converter copper: no track and no via through it
        r.block_rect(x0, y0, x1, y1)
    # 1. GND / +3V3: every SMD pad gets a short stub and a via into its plane
    trace("phase", "plane stubs")
    for name in PLANES:
        net = codes[name]
        # hand-placed vias that pads may link to (not the ones inside the converter's own copper)
        joined = {(0, int(round(y / G)) * NX + int(round(x / G))) for n, x, y in EXTRA_VIAS if n == name
                  and not any(a <= x <= c and b <= y <= d for a, b, c, d in ISLAND_BLOCKS)}
        joined |= fixed_plane_vias.get(name, set())     # U2's fixed plane vias (BR-02-63)
        for p in sorted(pads_of.get(name, []), key=lambda p: (p[0], p[1])):
            if len(p[2]) == 2:              # through-hole pad already touches the plane
                continue
            if not r.drop_to_plane(net, name, p, joined):       # boxed in: look further for a via site
                r.failed.pop()
                r.drop_to_plane(net, name, p, joined, max_cost=4000)
    x0, y0, x1, y1 = BUCK_AREA               # nothing else is routed under the converter
    for j in range(int(y0 / G), int(y1 / G) + 1):
        for i in range(int(x0 / G), int(x1 / G) + 1):
            r.T[1][j * NX + i] = r.W[1][j * NX + i] = BLOCK
    trace("mark", "direct grid write: T[1] and W[1] = BLOCK in BUCK_AREA (no B.Cu routing under the converter)")
    r.snapshot()

    # 2. 12 V side at 0.5 mm, then everything else, short nets first.  A net
    #    that gets ripped up by a later one goes back on the queue.
    def span(name):
        ps = pads_of[name]
        return (max(p[0] for p in ps) - min(p[0] for p in ps)
                + max(p[1] for p in ps) - min(p[1] for p in ps))
    assert set(fps) == set(MODULE_OF), set(fps) ^ set(MODULE_OF)
    data = [n for d in DATA_NETS for n in pads_of if n.lstrip("/") == d]

    def block(name):                        # index of the block a net stays inside, else None
        ms = {MODULE_OF[p[4].split(".")[0]] for p in pads_of[name]}
        return ms.pop() if len(ms) == 1 else None
    todo = [n for n in pads_of if n not in PLANES and n not in POWER_NETS and n not in BUS_NETS and n not in RF_NETS
            and len(pads_of[n]) > 1 and (n.lstrip("/") not in EARLY_TOP or n in early_failed)]
    order = lambda n: (n not in data, -span(n))       # data lines first, then longest first
    # BR-02-69 (DC-210): the early nets that found no top-layer way, then the battery-side power
    # nets, then LONG_FIRST in its order, then the other nets across the board, longest first,
    # and last the nets inside one block
    queue = [n for n in early_failed]
    queue += [n for n in POWER_NETS if n in pads_of]
    first = [n for d in LONG_FIRST for n in todo if n.lstrip("/") == d and n not in queue]
    queue += first
    queue += sorted((n for n in todo if block(n) is None and n not in first and n not in queue),
                    key=lambda n: -span(n))
    for k in range(len(MODULES)):
        queue += sorted((n for n in todo if block(n) == k and n not in first and n not in queue), key=order)
    print("routing order:", len(early_failed), "early again,", len(POWER_NETS), "battery-side,", len(first),
          "long first,", sum(block(n) is None for n in todo if n not in first), "across the board,",
          sum(block(n) is not None for n in todo if n not in first), "inside a block")
    print("  queue:", " ".join(n.lstrip("/") for n in queue))
    # Two nets can each want the other's track and rip each other up for ever.  Tie-breaker:
    # once a net has ripped the same victim twice, the victim's copper is treated as fixed
    # while that net is routed, so it has to find another way (or rip somebody else).
    feud = {}                               # (net, victim) -> times ripped
    via_allowed = set()

    def protect(victims):
        marked = []
        for v in victims:
            code = codes[v]
            for lev, hard in ((r.T, r.hardT), (r.W, r.hardW)):
                for layer in (0, 1):
                    cur, h = lev[layer], hard[layer]
                    for idx, val in enumerate(list(cur)):
                        if val == code and h[idx] == 0:
                            h[idx] = code
                            marked.append((h, idx))
        return marked

    def route(name, novia=None):
        power = name in POWER_NETS
        extra = PX if power or (name in BUS_NETS and BUS_PX) else 1 if name in data else 0
        # a net wider than TRACK (supply nets) also needs the copper already there grown by a cell
        grown = widen(name) if extra == PX else widen(name, 1) if codes[name] in width else []
        # a net that stays inside its block (feedback, crystal, ...) is never locked out by one
        # that crosses the board: the long net is the one that has to go round
        local = block(name) is not None
        marked = protect([v for (n, v), k in feud.items() if n == name and k >= 2
                          and not (local and block(v) is None)])
        top_only = (name.lstrip("/") in NO_VIA_NETS and name not in via_allowed) if novia is None else novia
        trace("mark", f"{name}: direct grid writes: widen() {len(grown)} cells to BLOCK, feud protection "
                      f"{len(marked)} cells into the snapshot grids, novia = 2 everywhere: {bool(top_only)}; "
                      "all undone after this net")
        if top_only:
            # No via anywhere while this net is laid: every cell of the router's no-via grid is
            # masked (2).  Cells the router rewrote meanwhile (0 / 1) keep their new value.
            saved = bytes(r.novia)
            ctypes.memset(r.novia, 2, NC)
            ripped = r.route_net(codes[name], name, pads_of[name], power, extra)
            live = bytes(r.novia)
            ctypes.memmove(r.novia, bytes(o if v == 2 else v for v, o in zip(live, saved)), NC)
            if novia is None and any(f[0] == name for f in r.failed):
                print("  top layer only failed for", name, "- vias allowed")
                via_allowed.add(name)
        else:
            ripped = r.route_net(codes[name], name, pads_of[name], power, extra)
        for h, idx in marked:
            h[idx] = 0
        unwiden(grown)
        for v in ripped:
            feud[(name, v)] = feud.get((name, v), 0) + 1
        return ripped

    trace("phase", "main queue")
    while queue:
        name = queue.pop(0)
        if time.time() - t0 > float(os.environ.get("GEN_PCB_BUDGET", "1e9")):
            r.failed.append(("time budget", name, list(queue)))
            break
        if os.environ.get("GEN_PCB_TRACE"):
            print(f"  {time.time() - t0:5.0f} s  rips {r.rips:3d}  queue {len(queue):3d}  {name}", file=sys.stderr, flush=True)
        for v in route(name):
            if v not in queue:
                queue.append(v)
    def settle():                           # nets that lost a tie get another go now the board has settled
        for _ in range(3):
            # never a plane net: a failed plane drop is not routed as a track (BR-02-63 FD-4, the
            # +3V3 track that shorted LED_CAN)
            again = sorted({f[0] for f in r.failed if f[0] in pads_of and f[0] not in PLANES})
            if not again:
                break
            queue = list(again)
            for key in [k for k in feud if k[0] in again]:
                del feud[key]               # it lost every tie: let it push again from scratch
            while queue:
                name = queue.pop(0)
                r.rip(codes[name])
                r.log.pop(name, None)
                for v in route(name):
                    if v not in queue:
                        queue.append(v)

    def measure(name):
        """(vias in use, track length mm) of a net as it lies in the router now."""
        code = codes[name]
        edges = r.edges.get(code, {0: set(), 1: set()})
        ends = [{c for e in edges[layer] for c in e} for layer in (0, 1)]
        cells = r.padcell.get(code, {})
        used = sum(all((i, j) in ends[layer] or (layer, j * NX + i) in cells for layer in (0, 1))
                   for i, j in r.vias.get(code, ()))
        length = sum(G * math.hypot(a[0] - b[0], a[1] - b[1]) for layer in (0, 1) for a, b in edges[layer])
        return used, length

    def refine():
        """Second look.  One net at a time is lifted and laid again in several different ways
        (top layer only, vias allowed, starting from a different pad) with every other net left
        where it is.  The new route is kept only if it is better - fewer vias, or the same vias
        and less track - otherwise the old one goes back exactly as it was."""
        def better(new, old):
            return (new[0] < old[0] and new[1] <= old[1] + 8.0 * (old[0] - new[0])) \
                or (new[0] == old[0] and new[1] < old[1] - 0.3)
        trace("phase", "refine")

        nets = [n for n in r.log if n in pads_of and n not in POWER_NETS]
        before = [sum(measure(n)[k] for n in nets) for k in (0, 1)]
        improved = {}
        for _ in range(3):
            changed = False
            for name in sorted(nets, key=measure, reverse=True):
                code, start = codes[name], measure(name)
                best = (start, list(r.log[name]), list(pads_of[name]))
                pads = list(pads_of[name])
                fixed = name.lstrip("/") in NO_VIA_NETS and name not in via_allowed
                saved, r.rips = r.rips, r.MAX_RIPS          # no ripping of other nets
                for k in range(min(len(pads), 4)):
                    for top_only in ((True,) if fixed else (True, False)):
                        r.rip(code)
                        r.log.pop(name, None)
                        pads_of[name] = pads[k:] + pads[:k]
                        route(name, novia=top_only)
                        if any(f[0] == name for f in r.failed):
                            r.failed = [f for f in r.failed if f[0] != name]
                            continue
                        got = measure(name)
                        if better(got, best[0]):
                            best = (got, list(r.log[name]), list(pads_of[name]))
                r.rip(code)                                  # put the best one down (old or new)
                for item in best[1]:
                    r.commit(*item)
                r.log[name] = best[1]
                pads_of[name] = best[2]
                r.rips = saved
                assert measure(name) == best[0], (name, measure(name), best[0])
                if best[0] != start:
                    improved[name] = (improved.get(name, (start,))[0], best[0])
                    changed = True
            if not changed:
                break
        # Group moves: a net that still has vias takes a top-layer path straight through up to
        # three other nets; those are lifted and laid again around it.  Kept only if the group as
        # a whole ends up better, otherwise every net of the group goes back as it was.
        groups = 0
        trace("phase", "group moves")
        for _ in range(2):
            changed = False
            for name in sorted((n for n in nets if measure(n)[0] > 0), key=measure, reverse=True):
                old_log = {n: list(items) for n, items in r.log.items()}
                old_pads = {n: list(ps) for n, ps in pads_of.items()}
                old_feud, old_rips, old_m = dict(feud), r.rips, {n: measure(n) for n in nets}
                feud.clear()
                r.rips = 0
                r.rip(codes[name])
                r.log.pop(name, None)
                victims = list(dict.fromkeys(route(name, novia=True)))
                group = [name] + victims
                ok = not any(f[0] == name for f in r.failed) and 0 < len(victims) <= 3 \
                    and all(v in nets and v.lstrip("/") not in NO_VIA_NETS for v in victims)   # CAN path stays put
                r.rips = r.MAX_RIPS                          # the victims may not rip anything
                for v in victims if ok else ():
                    route(v)
                    ok = ok and not any(f[0] == v for f in r.failed)
                r.failed = [f for f in r.failed if f[0] not in group]
                was = (sum(old_m[n][0] for n in group), sum(old_m[n][1] for n in group))
                now = (sum(measure(n)[0] for n in group), sum(measure(n)[1] for n in group)) if ok else None
                if ok and better(now, was):
                    groups += 1
                    changed = True
                    for n in group:
                        improved[n] = (improved.get(n, (old_m[n],))[0], measure(n))
                else:
                    for n in group:
                        r.rip(codes[n])
                    for n in group:
                        for item in old_log[n]:
                            r.commit(*item)
                        r.log[n] = old_log[n]
                        pads_of[n] = old_pads[n]
                        assert measure(n) == old_m[n], (n, measure(n), old_m[n])
                feud.clear()
                feud.update(old_feud)
                r.rips = old_rips
            if not changed:
                break
        after = [sum(measure(n)[k] for n in nets) for k in (0, 1)]
        print(f"second look: {len(improved)} nets improved ({groups} group moves), vias in use {before[0]} -> {after[0]}, "
              f"track {before[1]:.0f} -> {after[1]:.0f} mm")
        for name, (a, b) in sorted(improved.items(), key=lambda kv: kv[1][1][0] - kv[1][0][0]):
            print(f"    {name:14s} {a[0]} vias {a[1]:5.1f} mm -> {b[0]} vias {b[1]:5.1f} mm")

    trace("phase", "settle")
    settle()
    # Clean-up: with every net in place, lift each one and lay it again on the cheapest path
    # the finished board offers, without ripping anything else.  A net that cannot be put
    # back that way (rare) goes through settle() with ripping allowed.
    for _ in range(int(os.environ.get("GEN_PCB_POLISH", "3"))):
        if r.failed:
            break
        trace("phase", "polish")
        for name in sorted((n for n in r.log if n in pads_of), key=span, reverse=True):
            saved, r.rips = r.rips, r.MAX_RIPS
            r.rip(codes[name])
            r.log.pop(name, None)
            route(name)
            r.rips = saved
        settle()
    if not r.failed and os.environ.get("GEN_PCB_REFINE", "1") == "1":
        refine()
    n_seg, n_via = emit_routes(board, r, netinfo, names, pcbnew, origin=(OX, OY),
                               via_dia=VIA_DIA, via_drill=VIA_DRILL)
    for t in board.GetTracks():                 # per-class via size (DC-193): Power class 0.60 / 0.30
        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() in POWER_NETS:
            t.SetWidth(MM(VIA_DIA_PWR))
            t.SetDrill(MM(VIA_DRILL_PWR))
    print(f"routed: {n_seg} segments, {n_via} vias, {r.rips} rip-ups, {time.time() - t0:.0f} s")
    trace("routes")
    if r.failed:
        print("FAILED:", r.failed)
        print("  ties:", {k: v for k, v in feud.items() if k[0] in {f[0] for f in r.failed} and v >= 2})
    return r


STITCH_KEEP = 0.25      # stitching via edge to other nets' copper: the outer fills' own clearance


def rf_stitch(board, fps):
    """BR-02-71 item 2: GND vias to In1 along both sides of the RF line and round the match parts,
    after routing (so that no route changes).  Candidates: every 0.1 mm along each RF track, on both
    sides, at the line's half width + RF_CLEAR + the via's radius + 0.02 mm; then rings round the
    match and feed parts, 0.25 mm out from their pads.  A candidate is kept, in that order, when
    it keeps RF_CLEAR + 0.02 from the RF line, STITCH_KEEP from every other net's pad, track and via
    on the outer layers, 0.2 mm (solder-mask strip) from every SMD pad of any net (no via in or at
    a pad), 0.2 mm hole to hole from every via, out of every rule area that forbids vias, and is at
    least RF_STITCH_PITCH from every GND via already there.  Returns the new via positions."""
    gnd = board.FindNet("GND")
    rv = VIA_DIA / 2
    V = lambda x, y: pcbnew.VECTOR2I(MM(OX + x), MM(OY + y))
    rf = sorted(((t.GetNetname(), round(pcbnew.ToMM(t.GetStart().x) - OX, 4), round(pcbnew.ToMM(t.GetStart().y) - OY, 4),
                  round(pcbnew.ToMM(t.GetEnd().x) - OX, 4), round(pcbnew.ToMM(t.GetEnd().y) - OY, 4), t)
                 for t in board.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() in RF_NETS),
                key=lambda e: e[:5])
    keep = []                               # (shape, distance from a candidate centre it must keep)
    for fp in board.GetFootprints():
        for q in fp.Pads():
            smd = q.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
            for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
                if not q.IsOnLayer(layer):
                    continue
                need = 0.0 if q.GetNetname() == "GND" else rv + STITCH_KEEP
                if smd or q.GetNetname() == "GND":
                    need = max(need, rv + 0.2)
                keep.append((q.GetEffectiveShape(layer), need))
    gvias = []
    for t in board.GetTracks():
        name = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            p = t.GetPosition()
            if name == "GND":
                gvias.append((pcbnew.ToMM(p.x) - OX, pcbnew.ToMM(p.y) - OY))
            need = (VIA_DRILL + pcbnew.ToMM(t.GetDrillValue())) / 2 + RULES["hole_to_hole"] - pcbnew.ToMM(t.GetWidth()) / 2
            if name != "GND":
                need = max(need, rv + STITCH_KEEP)
            keep.append((t.GetEffectiveShape(pcbnew.F_Cu), need + 0.01))
        elif name in RF_NETS:
            keep.append((t.GetEffectiveShape(t.GetLayer()), rv + RF_CLEAR + 0.02))
        elif name != "GND" and t.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
            keep.append((t.GetEffectiveShape(t.GetLayer()), rv + STITCH_KEEP))
    areas = [z.Outline() for z in board.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
    cand = []
    off = RF_TRACK / 2 + RF_CLEAR + rv + 0.02
    for _, x0, y0, x1, y1, _t in rf:
        n = math.hypot(x1 - x0, y1 - y0)
        if n < 1e-6:
            continue
        ux, uy = (x1 - x0) / n, (y1 - y0) / n
        for k in range(int(n / 0.1) + 1):
            for side in (1, -1):
                cand.append((round(x0 + ux * k * 0.1 - uy * off * side, 3), round(y0 + uy * k * 0.1 + ux * off * side, 3)))
    # the match and feed parts: every part with a pad on the RF line but the chip and the antenna
    parts = sorted(ref for ref, fp in fps.items() if ref not in ("U2", "AE1")
                   and any(q.GetNetname() in RF_NETS for q in fp.Pads()))
    for ref in parts:
        bx = [q.GetBoundingBox() for q in fps[ref].Pads()]
        x0 = min(pcbnew.ToMM(b.GetLeft()) for b in bx) - OX - rv - 0.25
        y0 = min(pcbnew.ToMM(b.GetTop()) for b in bx) - OY - rv - 0.25
        x1 = max(pcbnew.ToMM(b.GetRight()) for b in bx) - OX + rv + 0.25
        y1 = max(pcbnew.ToMM(b.GetBottom()) for b in bx) - OY + rv + 0.25
        nx, ny = int((x1 - x0) / 0.1), int((y1 - y0) / 0.1)
        cand += [(round(x0 + i * 0.1, 3), y) for i in range(nx + 1) for y in (round(y0, 3), round(y1, 3))]
        cand += [(x, round(y0 + j * 0.1, 3)) for j in range(1, ny) for x in (round(x0, 3), round(x1, 3))]
    placed = []
    for x, y in cand:
        if x + rv > ANT_AREA[0] - 0.01 or x - rv < 0.5 or y - rv < 0.5 or y + rv > BH - 0.5:
            continue
        if any(math.hypot(x - a, y - b) < RF_STITCH_PITCH - 1e-6 for a, b in gvias):
            continue
        v = V(x, y)
        if any(s.Collide(v, MM(d)) for s, d in keep if d > 0):
            continue
        if any(o.Collide(v, MM(rv)) for o in areas):
            continue
        gvias.append((x, y))
        placed.append((x, y))
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(v)
        via.SetWidth(MM(VIA_DIA))
        via.SetDrill(MM(VIA_DRILL))
        via.SetNet(gnd)
        board.Add(via)
        keep.append((via.GetEffectiveShape(pcbnew.F_Cu), RULES["hole_to_hole"] + VIA_DRILL - rv + 0.01))
    print(f"RF stitching: {len(placed)} GND vias, pitch {RF_STITCH_PITCH} mm:",
          " ".join(f"({x:g}, {y:g})" for x, y in placed))
    return placed


def _inside(x, y, poly):
    """Point in polygon (even-odd), board frame."""
    out = False
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            out = not out
    return out


def prune(board, fps, frozen=frozenset()):
    """Remove what the router left unused: fan-out vias that carry copper on one side only,
    +3V3 vias under the switch node (no plane there), and the dead-end stubs that leaves.
    frozen: UUIDs of fixed copper (lay_copper(), BR-02-80) that is never removed or cut back."""
    def on_segment(t, q, slack=2000):                   # nm
        a, b = t.GetStart(), t.GetEnd()
        dx, dy = b.x - a.x, b.y - a.y
        n2 = dx * dx + dy * dy
        u = 0.0 if n2 == 0 else max(0.0, min(1.0, ((q.x - a.x) * dx + (q.y - a.y) * dy) / n2))
        ex, ey = a.x + u * dx - q.x, a.y + u * dy - q.y
        return ex * ex + ey * ey <= slack * slack

    if os.environ.get("GEN_PCB_NOPRUNE"):               # debugging: see what the router laid
        return
    pads = {}
    for fp in fps.values():
        for pad in fp.Pads():
            pads.setdefault(pad.GetNetname(), []).append(pad)
    n_via = n_trk = n_cut = 0
    while True:
        tracks, vias, changed = {}, {}, False
        for t in board.GetTracks():
            (vias if t.Type() == pcbnew.PCB_VIA_T else tracks).setdefault(t.GetNetname(), []).append(t)
        dead = []
        for name, vs in vias.items():
            for v in vs:
                if v.m_Uuid.AsString() in frozen:
                    continue
                q = v.GetPosition()
                x, y = pcbnew.ToMM(q.x) - OX, pcbnew.ToMM(q.y) - OY
                if name in PLANES:
                    if name == "+3V3" and SW_AREA[0] <= x <= SW_AREA[2] and SW_AREA[1] <= y <= SW_AREA[3]:
                        dead.append(v)
                    continue
                # BR-02-69: the hand-placed vias join zones to zones (OUT_FILL / CAP_FILL to OUT_LINK),
                # which the side count below does not see; pruning them isolated OUT_LINK since BR-02-63
                if any(n == name and abs(x - ex) <= G / 2 + 1e-6 and abs(y - ey) <= G / 2 + 1e-6 for n, ex, ey in EXTRA_VIAS):
                    continue
                if name == OUT_NET and _inside(x, y, OUT_LINK):     # a fixed drop into OUT_LINK (C7, BR-02-69)
                    continue
                sides = [any(t.GetLayer() == layer and on_segment(t, q) for t in tracks.get(name, []))
                         or any(pd.IsOnLayer(layer) and pd.HitTest(q) for pd in pads.get(name, []))
                         for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)]
                if sum(sides) < 2:              # BR-02-63: an inner-layer link counts as a side
                    dead.append(v)
        gone = {(v.GetNetname(), v.GetPosition().x, v.GetPosition().y) for v in dead}
        for name, ts in tracks.items():
            for t in ts:
                if t.m_Uuid.AsString() in frozen:
                    continue
                for q in (t.GetStart(), t.GetEnd()):
                    if name in PLANES and (name, q.x, q.y) not in gone:
                        continue                        # plane stubs end in a via or in the fill
                    held = any(pd.IsOnLayer(t.GetLayer()) and pd.HitTest(q) for pd in pads.get(name, [])) \
                        or any(v not in dead and on_segment(t, v.GetPosition()) and
                               (v.GetPosition().x - q.x) ** 2 + (v.GetPosition().y - q.y) ** 2 < 4e6
                               for v in vias.get(name, [])) \
                        or any(o is not t and o.GetLayer() == t.GetLayer() and on_segment(o, q)
                               for o in ts)
                    if not held:
                        # keep the part of the track that is in use: cut it back to the nearest
                        # place where something else joins it
                        joins = [o_q for o in ts if o is not t and o.GetLayer() == t.GetLayer()
                                 for o_q in (o.GetStart(), o.GetEnd())]
                        joins += [v.GetPosition() for v in vias.get(name, []) if v not in dead]
                        joins += [pd.GetPosition() for pd in pads.get(name, []) if pd.IsOnLayer(t.GetLayer())]
                        joins = [j for j in joins if on_segment(t, j)
                                 and (j.x - q.x) ** 2 + (j.y - q.y) ** 2 > 4e6]
                        far = t.GetEnd() if q == t.GetStart() else t.GetStart()
                        j = min(joins, key=lambda j: (j.x - q.x) ** 2 + (j.y - q.y) ** 2) if joins else far
                        if (j.x - far.x) ** 2 + (j.y - far.y) ** 2 > 4e6:
                            if q == t.GetStart():
                                t.SetStart(pcbnew.VECTOR2I(j.x, j.y))
                            else:
                                t.SetEnd(pcbnew.VECTOR2I(j.x, j.y))
                            n_cut += 1
                            changed = True
                        else:
                            dead.append(t)
                        break
        if not dead and not changed:
            break
        for item in dead:
            n_via += item.Type() == pcbnew.PCB_VIA_T
            n_trk += item.Type() != pcbnew.PCB_VIA_T
            board.Remove(item)
    print(f"pruned: {n_via} unused vias, {n_trk} dead-end track pieces, {n_cut} tracks cut back")


def check_layout(board, fps, zones, poured=False):
    """Things KiCad's rule check cannot express.  Returns a list of failures.  poured: the board as
    KiCad poured it after its DRC (the fill checks of check_rf_corner() run only then)."""
    bad = []
    mm = lambda v: pcbnew.ToMM(v)
    box = lambda ref, num: next(q.GetBoundingBox() for q in fps[ref].Pads() if q.GetNumber() == num)

    def gap(a, b):
        dx = max(a.GetLeft() - b.GetRight(), b.GetLeft() - a.GetRight(), 0)
        dy = max(a.GetTop() - b.GetBottom(), b.GetTop() - a.GetBottom(), 0)
        return mm(math.hypot(dx, dy))
    # input capacitor at the VIN and GND pins (datasheet 7.4.1 item 1)
    for cap, pin in (("C4", "1"), ("C4", "2")):
        net = next(q.GetNetname() for q in fps[cap].Pads() if q.GetNumber() == pin)
        upin = next(q.GetNumber() for q in fps["U1"].Pads() if q.GetNetname() == net and q.GetNumber() in ("1", "2"))
        d = gap(box(cap, pin), box("U1", upin))
        if d > 1.5:
            bad.append(f"{cap}.{pin} is {d:.2f} mm from U1.{upin} (limit 1.5)")
    # thermal vias under U1
    n = sum(1 for q in fps["U1"].Pads() if q.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and q.GetNetname() == "GND")
    if n < 8:
        bad.append(f"U1 has {n} thermal vias (8 wanted)")
    # every plane and every converter copper piece is one piece
    island = None
    for z in zones:
        if z.GetIsRuleArea():
            continue
        k = z.GetFilledPolysList(z.GetLayer()).OutlineCount()
        if z.GetZoneName().startswith("converter power ground"):
            island = z
        if k != 1 and z.GetZoneName().endswith("plane") and not any(
                t.GetNetname() == z.GetNetname() for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T) and not any(
                q.GetNetname() == z.GetNetname() and q.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for f in fps.values() for q in f.Pads()):
            # nothing joins this plane yet (place stage): KiCad keeps every piece until a via
            # connects one, then removes the pieces left unconnected; checked after routing
            print(f"    note: zone '{z.GetZoneName()}' has no via or through-hole pad yet: {k} pieces, not checked")
        elif k != 1 and (z.GetZoneName().endswith("plane") or z.GetAssignedPriority() >= 1):
            bad.append(f"zone '{z.GetZoneName()}' is in {k} pieces")
    # single-point ground: inside the island outline the only ground holes are U1's thermal vias,
    # and no ground track leaves it
    inside = lambda q: island.Outline().Contains(q)
    for t in board.GetTracks():
        if t.GetNetname() != "GND":
            continue
        pts = [t.GetPosition()] if t.Type() == pcbnew.PCB_VIA_T else [t.GetStart(), t.GetEnd()]
        if any(inside(q) for q in pts):
            bad.append("ground %s inside the converter ground island at %.1f, %.1f"
                       % ("via" if t.Type() == pcbnew.PCB_VIA_T else "track", mm(pts[0].x) - OX, mm(pts[0].y) - OY))
    for ref, fp in fps.items():
        for q in fp.Pads():
            if q.GetNetname() == "GND" and inside(q.GetPosition()) and f"{ref}.{q.GetNumber()}" not in ISLAND_PADS \
                    and not (ref == "U1" and q.GetAttribute() == pcbnew.PAD_ATTRIB_PTH):
                bad.append(f"ground pad {ref}.{q.GetNumber()} sits on the converter ground island")
    for label in ISLAND_PADS:
        ref, num = label.split(".")
        if not any(inside(q.GetPosition()) for q in fps[ref].Pads() if q.GetNumber() == num and q.GetNetname() == "GND"):
            bad.append(f"{label} is not on the converter ground island")
    bad += check_rf_thin(board, fps)
    bad += check_pad_snap(board, fps)       # BR-02-84 item 7
    if poured:                              # BR-02-71: on KiCad's own pour only (the Python filler ignores the rule file)
        bad += check_rf_corner(board, fps, zones)
    print("layout checks:", "all passed" if not bad else "FAILED")
    for b in bad:
        print("    ", b)
    return bad


def rf_pieces(tracks, pads, series):
    """BR-02-80 item 3.  tracks: (net, x0, y0, x1, y1, width) on the RF nets, F.Cu; pads: label ->
    (net, test(x, y)), the pad's hit test; series: (from, to) pad labels along the line.  The series
    path of each pair is the shortest copper path between the two pads.  Returns (series pieces,
    side branches), each branch a list of pieces joined end to end.  Plain Python, no pcbnew."""
    key = lambda x, y: (round(x, 3), round(y, 3))
    adj = {}
    for k, (net, x0, y0, x1, y1, w) in enumerate(tracks):
        for x, y in ((x0, y0), (x1, y1)):
            adj.setdefault(key(x, y), set()).add(k)
            for lab, (pnet, test) in pads.items():
                if pnet == net and test(x, y):
                    adj.setdefault(lab, set()).add(k)
    ends = lambda k: (key(*tracks[k][1:3]), key(*tracks[k][3:5]))
    length = lambda k: math.hypot(tracks[k][3] - tracks[k][1], tracks[k][4] - tracks[k][2])
    on_path = set()
    for a, b in series:
        best, prev, todo = {a: 0.0}, {}, [(0.0, a)]
        while todo:                         # shortest path, nodes are pads and track ends
            todo.sort(key=lambda e: e[0])
            d, n = todo.pop(0)
            if n == b:
                break
            for k in adj.get(n, ()):
                for m in ends(k) + tuple(lab for lab in pads if k in adj.get(lab, ())):
                    if m != n and d + length(k) < best.get(m, 1e9) - 1e-9:
                        best[m], prev[m] = d + length(k), (n, k)
                        todo.append((best[m], m))
        assert b in prev, f"no copper path from {a} to {b} on the RF line"
        n = b
        while n != a:
            n, k = prev[n]
            on_path.add(k)
    rest = [k for k in range(len(tracks)) if k not in on_path]
    branches, seen = [], set()
    for k in rest:
        if k in seen:
            continue
        group, todo = [], [k]
        seen.add(k)
        while todo:
            i = todo.pop()
            group.append(i)
            for j in rest:
                if j not in seen and set(ends(i)) & set(ends(j)):
                    seen.add(j)
                    todo.append(j)
        branches.append(sorted(group))
    return sorted(on_path), branches


def check_rf_thin(board, fps):
    """BR-02-80 item 3: every piece on the RF line's series path is at least RF_TRACK wide; the
    thinner side branches are listed with their length, and those over 1 mm are named."""
    rf = [n.lstrip("/") for n in RF_NETS]
    tracks = [(t.GetNetname(),) + tuple(pcbnew.ToMM(v) - o for q in (t.GetStart(), t.GetEnd()) for v, o in ((q.x, OX), (q.y, OY)))
              + (pcbnew.ToMM(t.GetWidth()),) for t in board.GetTracks()
              if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname().lstrip("/") in rf and t.GetLayer() == pcbnew.F_Cu]
    pads = {}
    for lab in RF_SERIES_PADS:
        ref, num = lab.split(".")
        qs = [q for q in fps[ref].Pads() if q.GetNumber() == num and q.IsOnLayer(pcbnew.F_Cu)]
        pads[lab] = (qs[0].GetNetname(), lambda x, y, qs=qs: any(q.HitTest(pt(x, y)) for q in qs))
    pairs = list(zip(RF_SERIES_PADS[::2], RF_SERIES_PADS[1::2]))     # the copper runs: U2-L5, L5-L6, L6-AE1
    assert all(pads[a][0] == pads[b][0] for a, b in pairs), pairs
    series, branches = rf_pieces(tracks, pads, pairs)
    # BR-02-83: the necks of RF_NECK (start of the piece to the cut) are the only series pieces
    # allowed under RF_TRACK, and only inside U2's courtyard or wholly inside AE1.1's pad
    near = lambda a, b: all(abs(u - v) < 1e-4 for u, v in zip(a, b))
    cy = fps["U2"].GetCourtyard(pcbnew.F_CrtYd)
    in_u2 = lambda x, y: cy.Contains(pt(x, y))
    in_feed = lambda x, y: pads["AE1.1"][1](x, y)
    neck = {k for k in range(len(tracks)) for (n, x0, y0, _x1, _y1), cut in RF_NECK.items()
            if tracks[k][0] == n and near(tracks[k][1:5], (x0, y0) + cut)
            and any(f(*tracks[k][1:3]) and f(*tracks[k][3:5]) for f in (in_u2, in_feed))}
    bad = [f"RF series piece {tracks[k][0]} ({tracks[k][1]:.3f}, {tracks[k][2]:.3f})-({tracks[k][3]:.3f}, {tracks[k][4]:.3f}) "
           f"is {tracks[k][5]:.4f} mm (RF_TRACK {RF_TRACK})" for k in series if tracks[k][5] < RF_TRACK - 1e-6 and k not in neck]
    if len(neck) != len(RF_NECK):
        bad.append(f"RF necks found {len(neck)}, RF_NECK names {len(RF_NECK)} (each must be in U2's courtyard or AE1.1's pad)")
    for k in neck:
        print(f"RF line: neck {tracks[k][0]} ({tracks[k][1]:.3f}, {tracks[k][2]:.3f})-"
              f"({tracks[k][3]:.3f}, {tracks[k][4]:.3f}) at {tracks[k][5]:.4f} mm (RF_NECK, inside U2's courtyard or AE1.1's pad)")
    seg = lambda k: math.hypot(tracks[k][3] - tracks[k][1], tracks[k][4] - tracks[k][2])
    thin = sorted((g for g in branches if any(tracks[k][5] < RF_TRACK - 1e-6 for k in g)),
                  key=lambda g: min(tracks[k][:3] for k in g))
    print(f"RF line: {len(series)} series pieces, all but the necks at least {RF_TRACK} mm" if not bad else "RF line: thin series pieces",
          f"; {len(thin)} side branches with thin pieces:")
    for g in thin:
        narrow = sorted((k for k in g if tracks[k][5] < RF_TRACK - 1e-6), key=lambda k: tracks[k][1:3])
        total = sum(seg(k) for k in narrow)
        print(f"    {tracks[g[0]][0]}: {len(narrow)} thin pieces, {total:.3f} mm thin, {sum(seg(k) for k in g):.3f} mm "
              f"of copper off the series path, from ({tracks[narrow[0]][1]:.3f}, {tracks[narrow[0]][2]:.3f})"
              + ("  (thin length over 1 mm)" if total > 1.0 else ""))
    return bad


PAD_SNAP_TOL = 0.0005           # mm: a track end this near a pad's anchor is at it
# BR-02-84: pads whose runs may end short of the anchor, by name, each with its reason.  UVLO: the
# user's own re-route, snapped by hand within the net's 12 mm length rule (all its runs reach the
# anchors; listed here only if the check finds one that does not).
PAD_SNAP_ACCEPTED = {
    "AE1.1": "antenna feed: the RF neck ends 0.172 mm short of the anchor (39.222, 9.2); a link to it lies in the "
             "antenna keep-out (DRC items_not_allowed, BR-02-84 build b3); BR-02-83's neck stops inside the pad",
    "AE1.2": "antenna ground point: the GND track ends 0.12 mm short of the anchor (39.217, 0.725); moving it "
             "there puts it in the antenna keep-out (DRC items_not_allowed, BR-02-84 build b3)",
}


def pad_snap_faults(pieces, pads, tol=PAD_SNAP_TOL):
    """BR-02-84 item 7.  pieces: (net, layer, x0, y0, x1, y1); pads: (label, net, layers, (cx, cy),
    hit(x, y)).  A run is the pieces of the pad's net on one of its layers with an end in the pad,
    joined end to end.  Returns (label, net, layer, (x, y)) for every run that has no end at the
    pad's anchor: copper that touches the pad but is not snapped to it.  Plain Python, no pcbnew."""
    key = lambda x, y: (round(x, 6), round(y, 6))
    bad = []
    for lab, net, layers, (cx, cy), hit in pads:
        for layer in layers:
            pcs = [k for k, (n, l, x0, y0, x1, y1) in enumerate(pieces) if n == net and l == layer
                   and (hit(x0, y0) or hit(x1, y1))]
            ends = {k: {key(*pieces[k][2:4]), key(*pieces[k][4:6])} for k in pcs}
            seen = set()
            for k in pcs:
                if k in seen:
                    continue
                grp, todo = [], [k]
                seen.add(k)
                while todo:
                    i = todo.pop()
                    grp.append(i)
                    for j in pcs:
                        if j not in seen and ends[i] & ends[j]:
                            seen.add(j)
                            todo.append(j)
                inside = [q for i in grp for q in (pieces[i][2:4], pieces[i][4:6]) if hit(*q)]
                if not any(math.hypot(x - cx, y - cy) <= tol for x, y in inside):
                    bad.append((lab, net, layer, min(inside, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))))
    return bad


def check_pad_snap(board, fps):
    """BR-02-84 item 7: every run of copper that ends on a pad of its net reaches the pad's anchor
    (so the tracks follow a moved part), except the pads named in PAD_SNAP_ACCEPTED."""
    xy = lambda q: (pcbnew.ToMM(q.x) - OX, pcbnew.ToMM(q.y) - OY)
    pieces = [(t.GetNetname(), board.GetLayerName(t.GetLayer())) + xy(t.GetStart()) + xy(t.GetEnd())
              for t in board.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T]
    pads = []
    for ref, f in sorted(fps.items()):
        for q in f.Pads():
            if q.GetNetCode() <= 0:
                continue
            layers = [n for n, l in (("F.Cu", pcbnew.F_Cu), ("B.Cu", pcbnew.B_Cu)) if q.IsOnLayer(l)]
            pads.append((f"{ref}.{q.GetNumber()}", q.GetNetname(), layers, xy(q.GetPosition()),
                         lambda x, y, q=q: q.HitTest(pt_nm(x, y))))
    found = pad_snap_faults(pieces, pads)
    bad = [f"pad snap: a {net} run on {layer} ends on {lab} at ({x:.4f}, {y:.4f}), not at the pad's anchor"
           for lab, net, layer, (x, y) in found if lab not in PAD_SNAP_ACCEPTED]
    acc = sorted({lab for lab, *_ in found if lab in PAD_SNAP_ACCEPTED})
    gone = sorted(set(PAD_SNAP_ACCEPTED) - {lab for lab, *_ in found})
    bad += [f"pad snap: {lab} is in PAD_SNAP_ACCEPTED but snapped now; take it off the list" for lab in gone]
    print(f"pad snap: {sum(len(p[2]) for p in pads)} pad layers checked, "
          f"{sum(lab in PAD_SNAP_ACCEPTED for lab, *_ in found)} unsnapped runs accepted {acc}, {len(bad)} problems")
    return bad


def check_rf_corner(board, fps, zones):
    """BR-02-71: (1) nothing in the corner notch (DC-215): no courtyard, and no pad, track, via or
    fill within the copper-to-edge rule of it; (2) every GND via within 0.8 mm of the RF line sits in
    the top ground fill; (3) AE1's ground point joins the top ground fill solid (no spokes) over at
    least a quarter of its edge, and has a GND via within 1 mm; (4) the inner planes keep no neck
    under 1 mm (each fill shrunk by 0.5 mm stays one piece).  Returns a list of failures."""
    bad = []
    mm = pcbnew.ToMM
    x0, y0, x1, y1 = CORNER_NOTCH
    e = RULES["edge"]
    notch = pcbnew.SHAPE_POLY_SET()
    notch.NewOutline()
    for x, y in ((x0 - e, y0 - e), (x1 + 1, y0 - e), (x1 + 1, y1 + 1), (x0 - e, y1 + 1)):
        notch.Append(MM(OX + x), MM(OY + y))
    inn = lambda b, d=0.0: (mm(b.GetRight()) - OX > x0 - d and mm(b.GetBottom()) - OY > y0 - d)
    for ref, fp in fps.items():
        c = fp.GetCourtyard(pcbnew.F_CrtYd)
        if c.OutlineCount() and inn(c.BBox()):
            bad.append(f"{ref}: courtyard in the corner notch")
        for q in fp.Pads():
            if inn(q.GetBoundingBox(), e):
                bad.append(f"{ref}.{q.GetNumber()}: within {e} mm of the corner notch")
    for t in board.GetTracks():
        if inn(t.GetBoundingBox(), e):
            p = t.GetPosition()
            bad.append(f"{t.GetNetname()} {'via' if t.Type() == pcbnew.PCB_VIA_T else 'track'} at "
                       f"{mm(p.x) - OX:.2f}, {mm(p.y) - OY:.2f}: within {e} mm of the corner notch")
    for z in zones:
        if z.GetIsRuleArea():
            continue
        for layer in z.GetLayerSet().Seq():
            f = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(layer))
            f.BooleanIntersection(notch)
            if f.Area() > 0:
                bad.append(f"zone '{z.GetZoneName()}' on {board.GetLayerName(layer)}: fill within {e} mm of the corner notch")
    top = next(z for z in zones if z.GetZoneName() == "GND fill F.Cu")
    fill = top.GetFilledPolysList(pcbnew.F_Cu)
    rf = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() in RF_NETS]
    for v in board.GetTracks():
        if v.Type() != pcbnew.PCB_VIA_T or v.GetNetname() != "GND":
            continue
        p = v.GetPosition()
        if any(t.GetEffectiveShape(pcbnew.F_Cu).Collide(p, MM(0.8)) for t in rf) and not fill.Contains(p):
            bad.append(f"GND via at {mm(p.x) - OX:.2f}, {mm(p.y) - OY:.2f} by the RF line is not in the top ground fill")
    gp = next(q for q in fps["AE1"].Pads() if q.GetNetname() == "GND")
    c, r = gp.GetPosition(), gp.GetSizeX() / 2 + MM(0.01)
    hits = sum(fill.Contains(pcbnew.VECTOR2I(int(c.x + r * math.cos(math.radians(k * 5))),
                                             int(c.y + r * math.sin(math.radians(k * 5))))) for k in range(72))
    near = [v for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T and v.GetNetname() == "GND"
            and math.hypot(mm(v.GetPosition().x - c.x), mm(v.GetPosition().y - c.y)) <= 1.0]
    print(f"AE1 ground point: top fill on {hits} of 72 directions round the pad edge; "
          f"zone connection {gp.GetLocalZoneConnection()}; {len(near)} GND via(s) within 1 mm")
    if hits < 18 or gp.GetLocalZoneConnection() != pcbnew.ZONE_CONNECTION_FULL or not near:
        bad.append(f"AE1 ground point: fill on {hits} of 72 directions (18 wanted), connection "
                   f"{gp.GetLocalZoneConnection()}, {len(near)} vias within 1 mm")
    for z in zones:
        if z.GetIsRuleArea() or not z.GetZoneName().endswith("plane") or not any(
                t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == z.GetNetname() for t in board.GetTracks()):
            continue                        # nothing joins the plane yet (place stage)
        s = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(z.GetLayer()))
        try:                                # KiCad's fills are fractured (holes joined to the outline by slits)
            s.Unfracture()
        except TypeError:
            s.Unfracture(pcbnew.SHAPE_POLY_SET.PM_FAST)
        s.Inflate(-MM(0.5), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
        if s.OutlineCount() > 1:
            bad.append(f"zone '{z.GetZoneName()}': a neck under 1 mm ({s.OutlineCount()} pieces when shrunk by 0.5 mm)")
    return bad


REPORT_NETS = ("CANH", "CANL", "CAN_TX", "CAN_RX", "USB_DP_C", "USB_DN_C", "RF_2G", "RF_50R",
               "SW", "VIN", "FB", "CHIP_PU")


def report(board):
    """Numbers to judge a routing by: length per layer and direction, vias, key net lengths."""
    import collections
    import math
    length, vias, use = collections.Counter(), collections.Counter(), collections.Counter()
    for t in board.GetTracks():
        name = t.GetNetname().lstrip("/")
        if t.Type() == pcbnew.PCB_VIA_T:
            vias[name] += 1
            continue
        dx = abs(t.GetEnd().x - t.GetStart().x) / 1e6
        dy = abs(t.GetEnd().y - t.GetStart().y) / 1e6
        length[name] += math.hypot(dx, dy)
        front = t.GetLayer() == pcbnew.F_Cu
        kind = "45" if dx > 0.05 and dy > 0.05 else "along" if front == (dx >= dy) else "across"
        use[("L1" if front else "L4") + " " + kind] += math.hypot(dx, dy)
    print("tracks: %.0f mm, %d vias; " % (sum(length.values()), sum(vias.values()))
          + ", ".join("%s %.0f" % (k, v) for k, v in sorted(use.items())))
    print("lengths (mm / vias): " + ", ".join("%s %.0f/%d" % (n, length[n], vias[n]) for n in REPORT_NETS))
    print("longest: " + ", ".join("%s %.0f" % kv for kv in length.most_common(6)))


def run_drc(out):
    """KiCad's own design rule check on the finished board: written to DRC.json and summarised."""
    import collections
    import json
    import subprocess
    report = os.path.join(HW, "DRC.json")
    cli = kicad_env.kicad_cli()
    if os.path.exists(report):
        os.remove(report)                   # never summarise an old report
    # The fills are poured again here, by KiCad with the rule file loaded: the fill made by the
    # script above does not know the custom rules (0.4 mm round battery-side and CAN bus copper).
    res = subprocess.run([cli, "pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity",
                          "--refill-zones", "--save-board", "-o", report, out], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if not os.path.exists(report):
        sys.exit("kicad-cli pcb drc wrote no report:\n" + res.stdout + res.stderr)
    with open(report, encoding="utf-8") as f:
        d = json.load(f)
    bench, other = split_parity(d)
    print(f"DRC: {len(d.get('unconnected_items', []))} unconnected, {len(d.get('violations', []))} violations "
          f"{dict(collections.Counter(v['type'] for v in d.get('violations', [])))}, "
          f"{len(other)} schematic mismatches (plus {len(bench)} expected: unused J1962 pins on the bench header)")
    for v in d.get("unconnected_items", []) + d.get("violations", []) + other:
        print("   ", v["type"], "|", v["description"][-75:], "|",
              " ; ".join("%s @%.1f,%.1f" % (i["description"][:45], i["pos"]["x"] - OX, i["pos"]["y"] - OY)
                         for i in v["items"]))


# ---------------------------------------------------------------------------
# Silkscreen: reference designators at JLCPCB's minimum legible size, each one
# moved to the nearest free spot next to (or, for big parts, inside) its part.
# ---------------------------------------------------------------------------
# BR-02-71: the fab's minimum text height (1.0 mm) and line width (0.15 mm), datasheets/
# JLCPCB_pcb-capabilities_2026-11-28.txt lines 357-362; was 0.7 x 0.8 mm (FD-014).
SILK_W, SILK_H, SILK_T = 0.9, RULES["silk_height"], RULES["silk_thickness"]
LABEL_GAPS = (0.2, 0.5, 0.8, 1.1)   # label to its own part: touching, or one to three steps out when that is taken
LABEL_FAR = 0.1                 # a label must be at least this much nearer its own part than any other


def place_labels(board, fps):
    """Reference designators on the silkscreen.  Every candidate position beside a part is scored
    and the best one taken: touching its own part, clearly nearer to it than to any neighbour,
    not on pads, other silk or other labels, preferably not on a via and not rotated.  A part with
    no acceptable position keeps its designator on the fab layer only.  Prints a quality scan."""
    def bb(item, d=0.0):
        b = item.GetBoundingBox()
        return (pcbnew.ToMM(b.GetLeft()) - OX - d, pcbnew.ToMM(b.GetTop()) - OY - d,
                pcbnew.ToMM(b.GetRight()) - OX + d, pcbnew.ToMM(b.GetBottom()) - OY + d)

    def hit(a, b):
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

    def gap(a, b):                          # distance between two boxes, 0 if they overlap
        dx = max(a[0] - b[2], b[0] - a[2], 0.0)
        dy = max(a[1] - b[3], b[1] - a[3], 0.0)
        return math.hypot(dx, dy)

    pads, silk, body, size = [], [], {}, {}
    for ref, fp in fps.items():
        own = []
        for pad in fp.Pads():
            if pad.IsOnLayer(pcbnew.F_Cu):
                pads.append(bb(pad, RULES["silk_clearance"] + 0.05))
                own.append(bb(pad))
        for g in fp.GraphicalItems():
            if g.GetLayer() == pcbnew.F_SilkS:
                silk.append(bb(g, 0.2))       # BR-02-71: 0.15 mm rule + 0.05 (was 0.25)
            elif g.GetLayer() == pcbnew.F_Fab and g.Type() == pcbnew.PCB_SHAPE_T:
                own.append(bb(g))
        body[ref] = (min(b[0] for b in own), min(b[1] for b in own),
                     max(b[2] for b in own), max(b[3] for b in own))
        fp.Value().SetVisible(False)        # values are in the schematic / BOM, not on the board
        t = fp.Reference()
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(MM(SILK_W), MM(SILK_H)))
        t.SetTextThickness(MM(SILK_T))
        t.SetKeepUpright(True)
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        t.SetTextAngleDegrees(0)
        t.SetVisible(True)
        # ink extent of the designator (KiCad's own text box adds a wide margin all round)
        size[ref] = (len(ref) * SILK_W * 0.95 + SILK_T, SILK_H + SILK_T + 0.05)
        t.SetVisible(False)
    for d in board.GetDrawings():           # the function labels under the LEDs and the button
        if d.GetClass() == "PCB_TEXT" and d.GetLayer() == pcbnew.F_SilkS:
            p = d.GetPosition()
            silk.append(label_box(d.GetText(), pcbnew.ToMM(p.x) - OX, pcbnew.ToMM(p.y) - OY))
    vias = [bb(t, 0.05) for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    antenna = [bb(z) for fp in fps.values() for z in fp.Zones() if z.GetIsRuleArea()]
    area = lambda r: (body[r][2] - body[r][0]) * (body[r][3] - body[r][1])
    # BR-02-71: the outline's three notches (QC-08 top and bottom, DC-215 corner) count as off the board
    cuts = ((NOTCH_X, 0.0, NOTCH_X + NOTCH, NOTCH), (NOTCH_X, BH - NOTCH, NOTCH_X + NOTCH, BH), CORNER_NOTCH)

    def off_board(box, m):
        return (box[0] < m or box[1] < m or box[2] > BW - m or box[3] > BH - m
                or any(hit(box, (c[0] - m, c[1] - m, c[2] + m, c[3] + m)) for c in cuts))
    # BR-02-71 (DC-214 sweep): parts in a row (same footprint and rotation, centres on one line, at
    # most 3.5 mm apart) take their labels at the same offset where they can, so the labels line up
    rows = {}
    small_parts = [r for r in fps if area(r) <= 30]
    for axis in (0, 1):                     # 0: a row along x (same y); 1: a column along y (same x)
        key = lambda r: (fps[r].GetFPIDAsString(), round(fps[r].GetOrientationDegrees() % 180),
                         round((body[r][1] + body[r][3]) / 2 if axis == 0 else (body[r][0] + body[r][2]) / 2, 1))
        lines = {}
        for r in sorted(small_parts):
            lines.setdefault(key(r), []).append(r)
        for k, members in sorted(lines.items()):
            members.sort(key=lambda r: (body[r][0] + body[r][2]) / 2 if axis == 0 else (body[r][1] + body[r][3]) / 2)
            run = [members[0]]
            for r in members[1:] + [None]:
                gap_ = None if r is None else (body[r][0] - body[run[-1]][2] if axis == 0 else body[r][1] - body[run[-1]][3])
                if r is not None and gap_ <= 3.5:
                    run.append(r)
                    continue
                if len(run) > 1:
                    for m in run:
                        rows.setdefault(m, []).append((axis, tuple(run)))
                run = [r]

    def attempt(order):
        placed, chosen, hidden = [], {}, []
        offsets = {}                        # (axis, row) -> (dx, dy, rot) of the first label placed in it
        for ref in order:
            x0, y0, x1, y1 = body[ref]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            w, h = size[ref]
            cand = []                           # (x, y, rotation, preference)
            slides = [k * 0.2 for k in range(-8, 9)]
            for g_ in LABEL_GAPS:               # touching the part first, then one and two steps out
                for rot, tw, th in ((0, w, h), (90, h, w)):
                    base = 0.3 * (rot != 0) + 2.5 * (g_ - LABEL_GAPS[0])
                    for s_ in slides:           # above / below: the label may slide along the part,
                        if abs(s_) <= max(0.0, (x1 - x0) / 2 + tw / 2 - 0.4):   # but must stay over it
                            cand += [(cx + s_, y0 - g_ - th / 2, rot, abs(s_) + base, g_),
                                     (cx + s_, y1 + g_ + th / 2, rot, abs(s_) + base + 0.05, g_)]
                        if abs(s_) <= max(0.0, (y1 - y0) / 2 + th / 2 - 0.4):
                            cand += [(x0 - g_ - tw / 2, cy + s_, rot, abs(s_) + base + 0.1, g_),
                                     (x1 + g_ + tw / 2, cy + s_, rot, abs(s_) + base + 0.15, g_)]
            if area(ref) > 30:                  # big parts (module, connectors): inside the outline
                for dx, dy in ((0, 0), (0, -1.5), (0, 1.5), (-3, 0), (3, 0), (-6, 0), (-6, -4), (-6, 4)):
                    cand += [(cx + dx, cy + dy, 0, 9.0 + abs(dx) / 10, 0), (cx + dx, cy + dy, 90, 9.3 + abs(dx) / 10, 0)]
            best = None
            for tx, ty, rot, pref, g_ in cand:
                tw, th = (w, h) if rot == 0 else (h, w)
                box = (tx - tw / 2, ty - th / 2, tx + tw / 2, ty + th / 2)
                inside = pref >= 9.0
                if off_board(box, 0.4):
                    continue
                if any(hit(box, v) for v in vias):      # BR-02-71: never over a via's hole
                    continue
                if inside and not (x0 < box[0] and box[2] < x1 and y0 < box[1] and box[3] < y1):
                    continue
                if any(hit(box, o) for o in pads + silk + placed + antenna):
                    continue
                others = [gap(box, b) for r2, b in body.items() if r2 != ref]
                if not inside and min(others) < g_ + LABEL_FAR:
                    continue                    # would read as the neighbour's label
                if inside and any(hit(box, b) for r2, b in body.items() if r2 != ref):
                    continue
                n_via = 0
                cost = pref - 0.1 * min(min(others), 1.5)
                for axis, row in rows.get(ref, ()):     # in line with the row's labels placed so far
                    o = offsets.get((axis, row))
                    if o and o[2] == rot and abs((ty - cy if axis == 0 else tx - cx) - (o[1] if axis == 0 else o[0])) < 1e-6:
                        cost -= 3.0 if abs((tx - cx if axis == 0 else ty - cy) - (o[0] if axis == 0 else o[1])) < 1e-6 else 2.0
                if best is None or cost < best[0]:
                    best = (cost, tx, ty, rot, box, n_via, min(others))
            if best is None:
                hidden.append(ref)
            else:
                for axis, row in rows.get(ref, ()):
                    offsets.setdefault((axis, row), (best[1] - cx, best[2] - cy, best[3]))
                box = best[4]
                placed.append((box[0] - 0.35, box[1] - 0.2, box[2] + 0.35, box[3] + 0.2) if best[3] == 0 else
                              (box[0] - 0.2, box[1] - 0.35, box[2] + 0.2, box[3] + 0.35))   # two labels end to end must not read as one
                chosen[ref] = best[1:]
        return chosen, hidden

    # The order decides who gets a contested spot, so several are tried and the best kept:
    # most labels placed, ICs and connectors counting double.
    # BR-02-72 (DC-219): only the connectors and headers (J) keep a designator on the silkscreen;
    # every other one is on F.Fab only (the assembly drawing), the parts still count as obstacles
    small = sorted((r for r in fps if r.startswith(SILK_REF_PREFIX)), key=area)
    key_parts = [r for r in small if r[0] in "UJ" or r.startswith("SW")]
    orders = [small, small[::-1], key_parts + [r for r in small if r not in key_parts]]
    for seed in (1, 2, 3):
        mixed = list(small)
        random.Random(seed).shuffle(mixed)
        orders.append(key_parts + [r for r in mixed if r not in key_parts])
    score = lambda res: len(res[0]) + sum(r in res[0] for r in key_parts)
    picked, hidden = max((attempt(o) for o in orders), key=score)
    for ref, (tx, ty) in REF_AT.items():      # BR-02-72: the J parts at their fixed spots
        if ref in fps:
            hidden = [r for r in hidden if r != ref]
            w, h = size[ref]
            picked[ref] = (tx, ty, 0, (tx - w / 2, ty - h / 2, tx + w / 2, ty + h / 2), 0, 0.0)
    chosen = {}
    for ref, fp in fps.items():
        t = fp.Reference()
        if ref not in picked:
            t.SetLayer(pcbnew.F_Fab)
            t.SetVisible(True)
            continue
        tx, ty, rot, box, n_via, near = picked[ref]
        t.SetTextAngleDegrees(rot)
        t.SetPosition(pt(tx, ty))
        t.SetVisible(True)
        chosen[ref] = (box, rot, n_via, near)
    # quality scan of what was placed, measured on the text as drawn
    real = {ref: c[0] for ref, c in chosen.items()}
    on_pad = [r for r, b in real.items() if any(hit(b, o) for o in pads)]
    clash = sorted({r for r, b in real.items() for r2, b2 in real.items() if r2 != r and hit(b, b2)})
    off = [r for r, b in real.items() if off_board(b, 0.3)]
    unclear = [r for r, b in real.items() if area(r) <= 30
               and min(gap(b, o) for r2, o in body.items() if r2 != r) < gap(b, body[r]) + 0.1]
    print(f"silk labels: {SILK_H} mm high, {len(chosen)} of {len(fps)} placed; "
          f"{sum(c[1] == 90 for c in chosen.values())} rotated, {sum(c[2] > 0 for c in chosen.values())} over a via, "
          f"nearest neighbouring part {min((c[3] for c in chosen.values()), default=0):.2f} mm")
    print(f"  scan: on a pad {on_pad}, overlapping {clash}, off the board {off}, ambiguous {unclear}")
    print(f"  fab layer only (no clear position): {sorted(hidden)}")


# ---------------------------------------------------------------------------
# Silkscreen art and codes (BR-02-72, DC-219), added after routing so that no copper item gets
# another ID.  Positions: board frame, mm, searched on the routed board (report BR-02-72: clear
# of pads, holes, edges, notches, the antenna area and each other, fewest vias).  check_silk() tests every item as built.  Bottom items are mirrored in x so that
# they read from below.
# ---------------------------------------------------------------------------
SILK_REF_PREFIX = "J"           # designators kept on the silkscreen: J1, J3, J4 (DC-219 "jumpers")
# The J designators at fixed centres (board frame), the nearest spots to each part's pads that are
# clear of pads, vias, silkscreen, texts and edges as check_silk() tests them (searched on a
# 0.05 mm grid, report BR-02-72): J3 0.88 mm right of its pads; J4 1.06 mm below its pads.
# place_labels()'s own rules (beside the part, clearly nearer it than any other) found no spot for
# any of the three at 1.0 mm.  BR-02-87: J1 moved from (0.92, 16.1), where its ink ran to 0.2 mm
# from the castellated edge (place_labels() scanned it as off the board), to the spot of its absent
# pin 4: on the pin row (x 4.04, footprint at 4.04, 24.69, rotated 180) and 3 x 2.54 mm up from
# pin 1 (y 17.07), between the header body outline (x 2.65) and the next silk line (x 6.04).
REF_AT = {"J1": (4.04, 17.07), "J3": (21.325, 11.31), "J4": (14.0, 17.82)}
# BR-02-73: the bottom side as the user edited and signed it off (commit 7473fdb), read back.
# The user deleted every J1 pin code (both sides, DC-219's "+ - CAN+ CAN-"), set the licence in
# Arial with the repository link as a second line of the copyright text, moved the OSHW logo, and
# replaced the Teklabs logo picture with the text "TekLabs Digital" in Arial Black.  Each text:
# (text, layer, centre or left-anchor point (board frame), font, width, height, thickness, bold,
# horizontal justification); bottom texts are mirrored, vertically centred.  The TrueType texts
# need those fonts on the building machine (macOS has both).  Known and accepted from the user's
# edit (coordinator, BR-02-73): KiCad's DRC reports text_thickness on the two Arial texts and
# silk_over_copper on two OSHW shapes over J1's CAN pads 7 and 8; SILK_ACCEPTED below.
# BR-02-78 (DC-225): the licence line names the hardware licence of LICENSE-HARDWARE, not MIT.
# Same font, size, thickness, bold and baseline as the user's "MIT License"; centre moved +1.4216 mm
# so that its ink keeps the old line's board-frame left edge (x 1.227 mm, 1.23 mm from the outline;
# read from below it is the line's right end).  Keeping the other end would put the longer line
# 1.66 mm off the board.
SILK_TEXTS = (
    # DC-228: the user's final bottom side (2026-11-29), read back from their KiCad edit.
    ("CERN-OHL-P-2.0 License", "B", (29.6, 29.7), "Arial", 0.9, 1.0, 0.18, True, "center"),
    ("open hardware", "B", (6.1, 8.3), "Arial", 1.1, 1.2, 0.18, True, "center"),
    ("https://github.com/teklabsdigital/hw-obd2-dongle\nCopyright (c) 2026 Teklabs Digital",
     "B", (37.2, 24.5), "Arial", 1.1, 1.2, 0.2, True, "left"),
    ("TekLabs Digital", "B", (26.1, 19.7), "Arial Black", 1.9, 2.2, 0.2, True, "center"),
)
# The open source hardware gear from KiCad's Symbol library (silkscreen version), without the
# library's own "open hardware" lettering (the user set it as the Arial text above, DC-228): the
# gear's ink box top-left corner (as seen from the top) at OSHW_AT.
OSHW_FP = ("Symbol.pretty", "OSHW-Logo2_9.8x8mm_SilkScreen")
OSHW_AT = (3.002763, 1.498731)
OSHW_GEAR_ONLY = True
# Items check_silk() reports but does not fail, each (silk item, pad or via), with its reason:
# - the OSHW gear and texts of the user's bottom side over pads (DRC silk_over_copper, the mask
#   clips them) and over U1's pad 9 (its thermal vias, tented on the bottom): the user's signed-off
#   bottom side (BR-02-73, DC-228), carried as it is;
# - PWR 0.10 mm from the tented via at (18.40, 5.30): no y below D6, centred on it, keeps 0.15 mm
#   from both D6's outline and this via (BR-02-73 report); PWR keeps the 0.15 mm to D6's outline.
SILK_ACCEPTED = {("OSHW logo", "J1.8"), ("open hardware", "J1.7"), ("open hardware", "J1.8"),
                 ("https://github.com/teklabsdigital/hw-obd2-dongle", "J1.1"), ("https://github.com/teklabsdigital/hw-obd2-dongle", "J1.2"), ("https://github.com/teklabsdigital/hw-obd2-dongle", "U1.9"),
                 ("PWR", "via 18.40/5.30")}


def _chain(pts):
    c = pcbnew.SHAPE_LINE_CHAIN()
    for x, y in pts:
        c.Append(int(x), int(y))
    c.SetClosed(True)
    return c


def _add_polys(board, ps, layer):
    """Filled silkscreen polygons, one board shape per outline (holes cut in by Fracture())."""
    f = pcbnew.SHAPE_POLY_SET(ps)
    f.Fracture()
    for k in range(f.OutlineCount()):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_POLY)
        s.SetLayer(layer)
        s.SetFilled(True)
        s.SetWidth(0)
        one = pcbnew.SHAPE_POLY_SET()
        one.AddOutline(f.Outline(k))
        s.SetPolyShape(one)
        board.Add(s)


def _silk_text(board, text, layer, x, y):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(MM(SILK_W), MM(SILK_H)))
    t.SetTextThickness(MM(SILK_T))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
    t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    t.SetMirrored(layer == pcbnew.B_SilkS)
    t.SetPosition(pt(x, y))
    board.Add(t)
    return t


def add_silk_art(board):
    """The board-level silkscreen texts (SILK_TEXTS) and, on the bottom, the OSHW logo."""
    for text, side, (x, y), font, w, h, th, bold, just in SILK_TEXTS:
        t = _silk_text(board, text, pcbnew.F_SilkS if side == "F" else pcbnew.B_SilkS, x, y)
        t.SetTextSize(pcbnew.VECTOR2I(MM(w), MM(h)))
        t.SetBold(bold)                     # before the thickness: SetBold() sets its own (width / 5)
        t.SetTextThickness(MM(th))
        if font:
            t.SetFontProp(font)
            assert t.GetFontName() == font, f"font {font} not found for '{text}'"
        t.SetHorizJustify({"center": pcbnew.GR_TEXT_H_ALIGN_CENTER, "left": pcbnew.GR_TEXT_H_ALIGN_LEFT}[just])
    fp = pcbnew.FootprintLoad(os.path.join(FP_ROOT, OSHW_FP[0]), OSHW_FP[1])
    osh = pcbnew.SHAPE_POLY_SET()
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.F_SilkS and g.GetClass() == "PCB_SHAPE":
            g.TransformShapeToPolygon(osh, pcbnew.F_SilkS, 0, MM(0.005), pcbnew.ERROR_INSIDE)
    osh.Simplify()
    if OSHW_GEAR_ONLY:                      # keep the gear: the outline with the largest area
        k = max(range(osh.OutlineCount()), key=lambda i: osh.Outline(i).Area())
        gear = pcbnew.SHAPE_POLY_SET()
        gear.AddOutline(osh.Outline(k))
        for h in range(osh.HoleCount(k)):
            gear.AddHole(osh.Hole(k, h))
        osh = gear
    osh.Mirror(pcbnew.VECTOR2I(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    ob = osh.BBox()
    osh.Move(pcbnew.VECTOR2I(MM(OX + OSHW_AT[0]) - ob.GetLeft(), MM(OY + OSHW_AT[1]) - ob.GetTop()))
    _add_polys(board, osh, pcbnew.B_SilkS)
    print(f"silk art: {len(SILK_TEXTS)} texts; OSHW {OSHW_FP[1]} {pcbnew.ToMM(ob.GetWidth()):.2f} x "
          f"{pcbnew.ToMM(ob.GetHeight()):.2f} mm at {OSHW_AT}")
    return []


def check_silk(board, fps):
    """The silkscreen of DC-219, as built.  Designators: only J parts on F.SilkS, every other on
    F.Fab; the label row on one line, D3 D4 D5 centred; every board-level silkscreen text and
    shape at least the fab's text size, inside the outline by RULES['edge'], off the antenna area,
    0.15 mm clear of exposed pads and holes, and of every other silkscreen item.  Vias: none near
    a top text; under the bottom items (tented) they are counted, not failed: the bottom has no
    place for the 34 mm licence line clear of vias (BR-02-72).  Returns the failures."""
    out = []
    mm = pcbnew.ToMM
    for ref, fp in fps.items():
        t = fp.Reference()
        want = pcbnew.F_SilkS if ref.startswith(SILK_REF_PREFIX) else pcbnew.F_Fab
        if t.GetLayer() != want or not t.IsVisible():
            out.append(f"{ref}: designator on {t.GetLayerName()} (visible {t.IsVisible()}), wanted "
                       f"{'F.SilkS' if want == pcbnew.F_SilkS else 'F.Fab'}")
    texts = [d for d in board.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS)]
    shapes = [d for d in board.GetDrawings() if d.GetClass() == "PCB_SHAPE" and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS)]
    row = {}
    for ref, text in FUNCTION_LABELS.items():
        x, y = LABEL_AT[ref]
        d = [t for t in texts if t.GetText() == text and t.GetLayer() == pcbnew.F_SilkS
             and abs(mm(t.GetPosition().x) - OX - x) < 1e-4 and abs(mm(t.GetPosition().y) - OY - y) < 1e-4]
        if len(d) != 1:
            out.append(f"{ref}: label '{text}' not at {LABEL_AT[ref]}")
        if ref in LABEL_ROW:
            row[ref] = y
        if ref in LABEL_CENTRED:
            x0, _, x1, _ = _fab_box(fps[ref])
            if abs((x0 + x1) / 2 - x) > 1e-3:
                out.append(f"{ref}: label '{text}' at x {x}, the part's centre is {(x0 + x1) / 2:.3f}")
    if len(set(row.values())) != 1:
        out.append(f"label row not on one line: {row}")
    edge = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(edge, False)
    inner = pcbnew.SHAPE_POLY_SET(edge)
    inner.Deflate(MM(RULES["edge"]), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.001))
    ant = pcbnew.SHAPE_POLY_SET()
    ant.AddOutline(_chain([(MM(OX + ANT_AREA[0]), MM(OY + ANT_AREA[1])), (MM(OX + ANT_AREA[2]), MM(OY + ANT_AREA[1])),
                           (MM(OX + ANT_AREA[2]), MM(OY + ANT_AREA[3])), (MM(OX + ANT_AREA[0]), MM(OY + ANT_AREA[3]))]))
    c = RULES["silk_clearance"]

    def poly(item, layer, d=0.0):
        ps = pcbnew.SHAPE_POLY_SET()
        item.TransformShapeToPolygon(ps, layer, MM(d), MM(0.005), pcbnew.ERROR_INSIDE)
        return ps

    def meets(a, b):
        if not a.BBox().Intersects(b.BBox()):
            return False
        q = pcbnew.SHAPE_POLY_SET(a)
        q.BooleanIntersection(b)
        return q.OutlineCount() > 0
    def art(d):                         # which picture a bottom shape belongs to
        b = d.GetBoundingBox()
        x0, y0, x1, y1 = mm(b.GetLeft()) - OX, mm(b.GetTop()) - OY, mm(b.GetRight()) - OX, mm(b.GetBottom()) - OY
        inside = OSHW_AT[0] - 0.01 <= x0 and x1 <= OSHW_AT[0] + 10.0 and OSHW_AT[1] - 0.01 <= y0 and y1 <= OSHW_AT[1] + 8.1
        return "OSHW logo" if inside else "other shape"
    items = [(d, d.GetLayer(), d.GetText() if d.GetClass() == "PCB_TEXT" else art(d)) for d in texts + shapes]
    items += [(fp.Reference(), pcbnew.F_SilkS, ref) for ref, fp in fps.items()
              if fp.Reference().IsVisible() and fp.Reference().GetLayer() == pcbnew.F_SilkS]
    ink = [poly(d, layer) for d, layer, _ in items]
    fp_silk = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
    for fp in fps.values():
        for g in fp.GraphicalItems():
            if g.GetLayer() in fp_silk and g.GetClass() != "PCB_TEXT":
                fp_silk[g.GetLayer()].append((fp.GetReference(), poly(g, g.GetLayer())))
    vias = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    pads = {}
    for cu, mask in ((pcbnew.F_Cu, pcbnew.F_Mask), (pcbnew.B_Cu, pcbnew.B_Mask)):
        pads[cu] = [(f"{fp.GetReference()}.{q.GetNumber()}", poly(q, cu, c)) for fp in fps.values() for q in fp.Pads()
                    if (q.IsOnLayer(cu) and q.IsOnLayer(mask)) or q.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
        pads[cu, "via"] = [(v, poly(v, cu, c)) for v in vias]
    for layer in fp_silk:
        for k_, (ref, g) in enumerate(fp_silk[layer]):
            g.Inflate(MM(c), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.001))
    under, accepted = set(), set()
    for k, ((d, layer, name), ps) in enumerate(zip(items, ink)):
        if d.GetClass() == "PCB_TEXT" or name in fps:
            if mm(d.GetTextHeight()) < RULES["silk_height"] - 1e-6 or mm(d.GetTextThickness()) < RULES["silk_thickness"] - 1e-6:
                out.append(f"silk text '{name}': {mm(d.GetTextHeight())} x {mm(d.GetTextThickness())} mm, under the fab's limits")
        off = pcbnew.SHAPE_POLY_SET(ps)
        off.BooleanSubtract(inner)
        if off.OutlineCount():
            out.append(f"silk '{name}' at {mm(ps.BBox().GetLeft()) - OX:.2f}, {mm(ps.BBox().GetTop()) - OY:.2f}: "
                       f"within {RULES['edge']} mm of the board edge or off the board")
        if meets(ps, ant):
            out.append(f"silk '{name}' in the antenna area")
        cu = pcbnew.F_Cu if layer == pcbnew.F_SilkS else pcbnew.B_Cu
        first = name.split("\n")[0]
        for pname, pp in pads[cu]:
            if meets(ps, pp):
                if (first, pname) in SILK_ACCEPTED:
                    accepted.add((first, pname))
                else:
                    out.append(f"silk '{name}' within {c} mm of pad {pname}")
        for v, vp in pads[cu, "via"]:
            if meets(ps, vp):
                vname = f"via {mm(v.GetPosition().x) - OX:.2f}/{mm(v.GetPosition().y) - OY:.2f}"
                if (first, vname) in SILK_ACCEPTED:
                    accepted.add((first, vname))
                elif layer == pcbnew.F_SilkS:
                    out.append(f"silk text '{name}' within {c} mm of a via at "
                               f"{mm(v.GetPosition().x) - OX:.2f}, {mm(v.GetPosition().y) - OY:.2f}")
                else:                   # bottom: tented vias are allowed, counted (brief BR-02-72 item 4)
                    under.add((v.GetPosition().x, v.GetPosition().y, name))
        for ref, g in fp_silk[layer]:
            if meets(ps, g):
                out.append(f"silk '{name}' within {c} mm of {ref}'s silkscreen")
        for j in range(k + 1, len(items)):
            if items[j][1] != layer or (name.endswith("logo") and items[j][2] == name):
                continue                # a logo's own shapes are one picture
            gg = pcbnew.SHAPE_POLY_SET(ink[j])
            gg.Inflate(MM(c), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.001))
            if meets(ps, gg):
                out.append(f"silk '{name}' within {c} mm of silk '{items[j][2]}'")
    print(f"silk check: {len(items)} items, {sum(1 for d, l, _ in items if l == pcbnew.B_SilkS)} on the bottom, "
          f"{len({u[:2] for u in under})} vias under the bottom silkscreen (tented): "
          + ", ".join(f"{pcbnew.ToMM(x) - OX:.2f}/{pcbnew.ToMM(y) - OY:.2f} ({n.splitlines()[0]})" for x, y, n in sorted(under)))
    print(f"silk check: accepted (SILK_ACCEPTED): {sorted(accepted)}")
    for a in sorted(set(SILK_ACCEPTED) - accepted):
        out.append(f"SILK_ACCEPTED item no longer found, remove it: {a}")
    return out


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# BR-02-80 (DC-226): the board as the user saved it at commit 4346829 (their crystal and RF patch),
# read back as fixed copper by a one-off extractor (written for BR-02-80, not kept in the project).
# FROZEN_*: every track and via whose net is not a converter net: the user's patch, the user's GND
# stitching rows and antenna fence, and all the copper the router laid before.  CONVERTER_*: the
# converter's copper as at that commit: the nets of U1 C3 C4 D12 C21 R49 R3 R4 R5 R6 C5 R7 C6 L1 C9
# C10 C22 C11 R8 R9 C8 R10 C7 R50 (CONVERTER_NETS), and on GND and +3V3 each connected group of
# tracks and vias that touches these parts' pads and no other part's pad.  L2 and C2 stay put and
# their copper (Net-(D1-K)) is frozen; Net-(L2-Pad2) joins L2 to R3 and is a converter net.  The
# converter re-layout (unit B of BR-02-79) replaces CONVERTER_*: done in BR-02-81, which kept the
# copper of the parts that did not move (VIN feed, R4/R5/C5/R6 enable divider, C21/R49, R3/L2,
# bootstrap) and drew the rest by hand (the moved parts' nets; the fills are in add_planes()).  Board frame, mm; widths in mm;
# vias are through vias.  Since BR-02-80 route_all() and rf_stitch() are not run: every net is
# joined by these tables, and the user's stitching is kept as it is (no generator stitching on top).
# prune() acts on the converter copper only.
# BR-02-84: both tables read back again, whole, from the user's hand-edited board (commit 7404c9a:
# parts moved, tracks and vias re-drawn, CAN widths 0.19685 mm on CANH, CAN_RX and CAN_TX), by the
# same split (the scratch extractor of report BR-02-84, from BR-02-80's).  They hold the copper
# exactly as the user's board has it, BR-02-83's RF widening, necks, stitching-via moves and CAN
# widths included, so lay_copper() lays them as they are and changes nothing.
# BR-02-85: the user's second round (commit 25a40f0, made on the 7404c9a board) read back into
# FROZEN_*: the GND via at (21.6, 7.5) with its two tracks to C14 pad 2 (the piece in the pad drawn
# 0.127 mm, widened to 0.2 mm on the same ends for the Supply-net width rule: coordinator decision on
# BR-02-85 decision 1, option a); CAN_RX from (18.03, 6.53)
# re-drawn in two pieces to (21.77, 8.58); LED_CAN's B.Cu run moved from x 21.1 to x 20.92; and the
# DBG_TX B.Cu run, pushed aside by KiCad's router at the same time (20.693 for y 8.6 to 9.3).
# ---------------------------------------------------------------------------
CONVERTER_NETS = ("/+3V3_U1", "/FB", "/SW", "/UVLO", "/VIN", "Net-(C21-Pad2)", "Net-(C7-Pad2)", "Net-(L2-Pad2)",
                  "Net-(U1-BST)", "Net-(U1-RON)")
FROZEN_TRACKS = (   # 611: (net, layer, x0, y0, x1, y1, width)
    ('+3V3', 'F.Cu', 2.2, 1.05, 2.2, 1.1, 0.5), ('+3V3', 'F.Cu', 2.2, 1.1, 2.2, 1.8, 0.5),
    ('+3V3', 'F.Cu', 2.205, 1.05, 2.2, 1.05, 0.5), ('+3V3', 'F.Cu', 3.325, 1.6075, 3.4, 1.6075, 0.5),
    ('+3V3', 'F.Cu', 3.4, 1.6, 4.1, 1.6, 0.5), ('+3V3', 'F.Cu', 3.4, 1.6075, 3.4, 1.6, 0.5),
    ('+3V3', 'F.Cu', 6.6, 10.5, 7.4, 10.5, 0.5), ('+3V3', 'F.Cu', 7.39, 10.5, 7.4, 10.5, 0.5),
    ('+3V3', 'F.Cu', 12.825, 5.375, 12.82, 5.37, 0.5), ('+3V3', 'F.Cu', 13.45, 3.08, 13.5, 3.08, 0.5),
    ('+3V3', 'F.Cu', 13.5, 3.08, 13.5, 3.1, 0.5), ('+3V3', 'F.Cu', 13.5, 3.1, 14.2, 3.1, 0.5),
    ('+3V3', 'F.Cu', 13.7, 5.375, 13.7, 5.3, 0.5), ('+3V3', 'F.Cu', 13.73, 7.8, 13.745, 7.785, 0.5),
    ('+3V3', 'F.Cu', 13.745, 5.375, 12.825, 5.375, 0.5), ('+3V3', 'F.Cu', 13.745, 5.375, 13.7, 5.375, 0.5),
    ('+3V3', 'F.Cu', 13.745, 7.785, 13.745, 5.375, 0.5), ('+3V3', 'F.Cu', 13.945, 8.015, 13.73, 7.8, 0.5),
    ('+3V3', 'F.Cu', 16.0, 13.3, 16.8, 13.3, 0.5), ('+3V3', 'F.Cu', 16.075, 8.015, 13.945, 8.015, 0.5),
    ('+3V3', 'F.Cu', 16.075, 8.015, 16.1, 8.015, 0.5), ('+3V3', 'F.Cu', 16.1, 8.015, 16.1, 8.0, 0.5),
    ('+3V3', 'F.Cu', 16.775, 13.335, 16.8, 13.335, 0.5), ('+3V3', 'F.Cu', 16.8, 13.335, 16.8, 13.3, 0.5),
    ('+3V3', 'F.Cu', 19.5, 3.9, 19.8, 3.9, 0.5), ('+3V3', 'F.Cu', 19.8, 3.9, 20.3, 3.4, 0.5),
    ('+3V3', 'F.Cu', 20.3, 3.41, 20.3, 3.4, 0.5), ('+3V3', 'F.Cu', 21.6, 9.2, 22.4, 9.2, 0.5),
    ('+3V3', 'F.Cu', 21.7, 10.3, 21.8, 10.2, 0.5), ('+3V3', 'F.Cu', 21.8, 10.2, 22.39, 10.2, 0.5),
    ('+3V3', 'F.Cu', 22.39, 9.225, 22.4, 9.225, 0.5), ('+3V3', 'F.Cu', 22.39, 10.2, 22.4, 10.21, 0.5),
    ('+3V3', 'F.Cu', 22.4, 9.225, 22.4, 9.2, 0.5), ('+3V3', 'F.Cu', 22.4, 10.21, 22.43, 10.24, 0.5),
    ('+3V3', 'F.Cu', 22.43, 10.24, 22.43, 10.275, 0.5), ('+3V3', 'F.Cu', 23.195, 7.62, 23.175, 7.6, 0.2),
    ('+3V3', 'F.Cu', 24.7, 14.2, 25.4, 14.2, 0.2), ('+3V3', 'F.Cu', 24.7, 16.5, 25.5, 16.5, 0.5),
    ('+3V3', 'F.Cu', 25.0, 3.4, 25.8, 3.4, 0.5), ('+3V3', 'F.Cu', 25.4, 14.2, 25.5, 14.1, 0.2),
    ('+3V3', 'F.Cu', 25.495, 16.5, 25.5, 16.5, 0.5), ('+3V3', 'F.Cu', 25.55, 14.1, 25.5, 14.1, 0.2),
    ('+3V3', 'F.Cu', 25.6, 4.575, 25.725, 4.575, 0.5), ('+3V3', 'F.Cu', 25.725, 4.575, 26.55, 3.75, 0.5),
    ('+3V3', 'F.Cu', 25.8, 3.41, 25.8, 3.4, 0.5), ('+3V3', 'F.Cu', 25.91, 7.62, 23.195, 7.62, 0.2),
    ('+3V3', 'F.Cu', 26.475, 7.055, 25.91, 7.62, 0.2), ('+3V3', 'F.Cu', 27.375, 7.055, 26.475, 7.055, 0.2),
    ('+3V3', 'F.Cu', 27.9, 7.58, 27.375, 7.055, 0.2), ('+3V3', 'F.Cu', 27.9, 8.95, 27.9, 7.58, 0.2),
    ('+3V3', 'F.Cu', 27.939999, 16.225, 28.0, 16.225, 0.5), ('+3V3', 'F.Cu', 28.0, 16.2, 28.1, 16.3, 0.5),
    ('+3V3', 'F.Cu', 28.0, 16.225, 28.0, 16.2, 0.5), ('+3V3', 'F.Cu', 28.1, 16.3, 28.1, 17.0, 0.5),
    ('+3V3', 'F.Cu', 28.7, 8.95, 28.7, 8.2, 0.2), ('+3V3', 'F.Cu', 29.699999, 18.0, 30.3, 18.0, 0.5),
    ('+3V3', 'F.Cu', 29.9, 8.5, 30.1, 8.3, 0.2), ('+3V3', 'F.Cu', 29.9, 8.95, 29.9, 8.5, 0.2),
    ('+3V3', 'F.Cu', 29.99, 16.225, 30.0, 16.225, 0.5), ('+3V3', 'F.Cu', 30.0, 16.2, 30.0, 17.0, 0.5),
    ('+3V3', 'F.Cu', 30.0, 16.225, 30.0, 16.2, 0.5), ('+3V3', 'F.Cu', 30.1, 7.8, 30.65, 7.8, 0.2),
    ('+3V3', 'F.Cu', 30.1, 8.3, 30.1, 7.78, 0.2), ('+3V3', 'F.Cu', 30.3, 18.0, 30.6, 18.3, 0.5),
    ('+3V3', 'F.Cu', 30.65, 7.8, 31.179999, 7.8, 0.2), ('+3V3', 'F.Cu', 30.65, 18.3, 30.6, 18.3, 0.5),
    ('+3V3', 'F.Cu', 30.699999, 8.550001, 31.199999, 8.050001, 0.2),
    ('+3V3', 'F.Cu', 30.699999, 8.95, 30.699999, 8.550001, 0.2), ('+3V3', 'F.Cu', 30.8, 3.4, 31.5, 3.4, 0.5),
    ('+3V3', 'F.Cu', 31.179999, 7.8, 31.199999, 7.78, 0.2),
    ('+3V3', 'F.Cu', 31.199999, 8.050001, 31.199999, 7.78, 0.2),
    ('+3V3', 'F.Cu', 31.449999, 13.3, 32.0592, 13.3, 0.2), ('+3V3', 'F.Cu', 31.5, 3.41, 31.5, 3.4, 0.5),
    ('+3V3', 'F.Cu', 31.55, 3.41, 31.5, 3.41, 0.5), ('+3V3', 'F.Cu', 31.85, 10.9, 31.449999, 10.9, 0.2),
    ('+3V3', 'F.Cu', 31.875, 10.875, 31.85, 10.9, 0.2), ('+3V3', 'F.Cu', 32.0, 10.2, 32.2, 10.0, 0.2),
    ('+3V3', 'F.Cu', 32.0, 10.5, 31.45, 10.5, 0.2), ('+3V3', 'F.Cu', 32.0, 10.5, 32.0, 10.2, 0.2),
    ('+3V3', 'F.Cu', 32.0, 10.5, 32.0, 11.3, 0.2), ('+3V3', 'F.Cu', 32.0, 10.875, 31.875, 10.875, 0.2),
    ('+3V3', 'F.Cu', 32.0, 11.3, 31.449999, 11.3, 0.2), ('+3V3', 'F.Cu', 32.0592, 13.3, 32.1546, 13.3954, 0.2),
    ('+3V3', 'F.Cu', 33.56, 15.225, 34.465, 16.13, 0.5), ('+3V3', 'F.Cu', 34.4, 19.5, 35.6, 19.5, 0.5),
    ('+3V3', 'F.Cu', 34.4, 19.55, 34.4, 19.5, 0.5), ('+3V3', 'F.Cu', 34.465, 16.13, 34.6, 16.13, 0.5),
    ('+3V3', 'F.Cu', 34.6, 16.1, 38.5, 16.1, 0.5), ('+3V3', 'F.Cu', 34.6, 16.13, 34.6, 16.1, 0.5),
    ('+3V3', 'F.Cu', 36.09, 9.670758, 36.09, 10.11, 0.2), ('+3V3', 'F.Cu', 36.332172, 9.428586, 36.09, 9.670758, 0.2),
    ('+3V3', 'F.Cu', 36.6, 3.4, 37.4, 3.4, 0.5), ('+3V3', 'F.Cu', 36.6, 3.41, 36.6, 3.4, 0.5),
    ('/BOOT', 'B.Cu', 20.8, 16.5, 23.0, 18.7, 0.127), ('/BOOT', 'B.Cu', 23.0, 18.7, 25.1, 18.7, 0.127),
    ('/BOOT', 'B.Cu', 25.1, 18.7, 25.4, 19.0, 0.127), ('/BOOT', 'B.Cu', 25.4, 19.0, 28.0, 19.0, 0.127),
    ('/BOOT', 'B.Cu', 28.0, 19.0, 29.5, 17.5, 0.127), ('/BOOT', 'B.Cu', 29.5, 17.5, 30.4, 17.5, 0.127),
    ('/BOOT', 'B.Cu', 30.4, 17.5, 30.9, 17.0, 0.127), ('/BOOT', 'F.Cu', 20.8, 15.9, 20.8, 16.5, 0.127),
    ('/BOOT', 'F.Cu', 20.8, 15.9, 21.0, 15.7, 0.127), ('/BOOT', 'F.Cu', 21.035, 15.7, 21.0, 15.7, 0.127),
    ('/BOOT', 'F.Cu', 30.9, 17.0, 31.0, 16.9, 0.127), ('/BOOT', 'F.Cu', 31.0, 16.2, 31.0, 16.9, 0.127),
    ('/BOOT', 'F.Cu', 31.0, 16.225, 31.0, 16.2, 0.127), ('/BOOT', 'F.Cu', 31.009999, 16.225, 31.0, 16.225, 0.127),
    ('/BOOT', 'F.Cu', 31.449999, 13.7, 31.875, 13.7, 0.127),
    ('/BOOT', 'F.Cu', 31.525, 16.225, 31.009999, 16.225, 0.127),
    ('/BOOT', 'F.Cu', 31.875, 13.7, 31.949999, 13.775, 0.127),
    ('/BOOT', 'F.Cu', 31.949999, 13.775, 31.949999, 15.8, 0.127),
    ('/BOOT', 'F.Cu', 31.949999, 15.8, 31.525, 16.225, 0.127), ('/BOOT_J', 'B.Cu', 19.2, 11.18, 19.2, 11.2, 0.127),
    ('/BOOT_J', 'B.Cu', 19.2, 11.2, 19.4, 11.2, 0.127), ('/BOOT_J', 'B.Cu', 19.225, 11.18, 19.2, 11.18, 0.127),
    ('/BOOT_J', 'B.Cu', 19.3, 15.7, 20.0, 15.0, 0.127), ('/BOOT_J', 'B.Cu', 19.4, 11.2, 20.0, 11.8, 0.127),
    ('/BOOT_J', 'B.Cu', 20.0, 11.8, 20.0, 15.0, 0.127), ('/BOOT_J', 'F.Cu', 19.3, 15.7, 20.0, 15.7, 0.127),
    ('/BOOT_J', 'F.Cu', 20.015, 15.7, 20.0, 15.7, 0.127), ('/CANH', 'F.Cu', 4.04, 9.45, 4.9, 9.45, 0.19685),
    ('/CANH', 'F.Cu', 4.9, 9.45, 5.22, 9.13, 0.19685), ('/CANH', 'F.Cu', 5.22, 9.13, 9.4, 9.13, 0.19685),
    ('/CANH', 'F.Cu', 9.4, 9.13, 9.55, 9.28, 0.19685), ('/CANH', 'F.Cu', 9.55, 9.28, 10.6, 9.28, 0.19685),
    ('/CANL', 'F.Cu', 4.04, 6.91, 4.9, 6.91, 0.1969), ('/CANL', 'F.Cu', 4.9, 6.91, 5.22, 7.23, 0.1969),
    ('/CANL', 'F.Cu', 5.22, 7.23, 9.525, 7.23, 0.1969), ('/CANL', 'F.Cu', 9.525, 7.23, 10.24, 7.764, 0.1969),
    ('/CANL', 'F.Cu', 10.24, 7.764, 10.6, 8.02, 0.1969), ('/CAN_RX', 'B.Cu', 14.62, 6.73, 14.62, 11.12, 0.19685),
    ('/CAN_RX', 'B.Cu', 14.62, 11.12, 14.46, 11.28, 0.19685), ('/CAN_RX', 'F.Cu', 8.41, 11.04, 8.41, 10.5, 0.19685),
    ('/CAN_RX', 'F.Cu', 8.65, 11.28, 8.41, 11.04, 0.19685), ('/CAN_RX', 'F.Cu', 14.46, 11.28, 8.65, 11.28, 0.19685),
    ('/CAN_RX', 'F.Cu', 14.635, 6.745, 14.62, 6.73, 0.19685), ('/CAN_RX', 'F.Cu', 15.3, 6.8, 15.5, 6.8, 0.19685),
    ('/CAN_RX', 'F.Cu', 15.5, 6.8, 16.1, 6.8, 0.19685), ('/CAN_RX', 'F.Cu', 16.075, 6.745, 14.635, 6.745, 0.19685),
    ('/CAN_RX', 'F.Cu', 16.075, 6.745, 16.1, 6.745, 0.19685),
    ('/CAN_RX', 'F.Cu', 16.075, 6.745, 16.1, 6.745, 0.19685), ('/CAN_RX', 'F.Cu', 16.1, 6.745, 16.1, 6.8, 0.19685),
    ('/CAN_RX', 'F.Cu', 16.1, 6.745, 16.135, 6.78, 0.19685), ('/CAN_RX', 'F.Cu', 16.135, 6.78, 17.78, 6.78, 0.19685),
    ('/CAN_RX', 'F.Cu', 17.78, 6.78, 18.03, 6.53, 0.19685), ('/CAN_RX', 'F.Cu', 18.03, 6.53, 19.72, 6.53, 0.19685),
    ('/CAN_RX', 'F.Cu', 19.72, 6.53, 21.77, 8.58, 0.19685), ('/CAN_RX', 'F.Cu', 21.77, 8.58, 23.02, 8.58, 0.19685),
    ('/CAN_RX', 'F.Cu', 23.02, 8.58, 23.248425, 8.351575, 0.19685),
    ('/CAN_RX', 'F.Cu', 23.248425, 8.351575, 25.978474, 8.351575, 0.19685),
    ('/CAN_RX', 'F.Cu', 25.978474, 8.351575, 26.130049, 8.2, 0.19685),
    ('/CAN_RX', 'F.Cu', 26.130049, 8.2, 27.5, 8.2, 0.19685), ('/CAN_RX', 'F.Cu', 27.5, 8.2, 27.5, 8.95, 0.19685),
    ('/CAN_SHDN', 'B.Cu', 21.7, 4.2, 22.0, 3.9, 0.127), ('/CAN_SHDN', 'B.Cu', 21.7, 6.2, 21.7, 4.2, 0.127),
    ('/CAN_SHDN', 'B.Cu', 22.0, 3.9, 23.1, 3.9, 0.127), ('/CAN_SHDN', 'B.Cu', 23.1, 3.9, 24.4, 5.2, 0.127),
    ('/CAN_SHDN', 'B.Cu', 24.4, 5.2, 24.4, 9.3, 0.127), ('/CAN_SHDN', 'B.Cu', 24.4, 9.3, 24.55, 9.45, 0.127),
    ('/CAN_SHDN', 'F.Cu', 8.335, 5.775, 8.4, 5.775, 0.127), ('/CAN_SHDN', 'F.Cu', 8.4, 5.775, 8.4, 5.8, 0.127),
    ('/CAN_SHDN', 'F.Cu', 8.4, 5.8, 8.99, 5.8, 0.127), ('/CAN_SHDN', 'F.Cu', 8.99, 5.8, 9.935, 6.745, 0.127),
    ('/CAN_SHDN', 'F.Cu', 9.935, 6.745, 11.125, 6.745, 0.127), ('/CAN_SHDN', 'F.Cu', 11.1, 6.745, 11.1, 6.7, 0.127),
    ('/CAN_SHDN', 'F.Cu', 11.125, 5.929778, 11.125, 6.745, 0.127),
    ('/CAN_SHDN', 'F.Cu', 11.125, 6.745, 11.1, 6.745, 0.127),
    ('/CAN_SHDN', 'F.Cu', 12.424778, 4.63, 11.125, 5.929778, 0.127),
    ('/CAN_SHDN', 'F.Cu', 15.63, 4.63, 12.424778, 4.63, 0.127), ('/CAN_SHDN', 'F.Cu', 17.2, 6.2, 15.63, 4.63, 0.127),
    ('/CAN_SHDN', 'F.Cu', 21.7, 6.2, 17.2, 6.2, 0.127), ('/CAN_SHDN', 'F.Cu', 25.2, 10.1, 24.55, 9.45, 0.127),
    ('/CAN_SHDN', 'F.Cu', 25.55, 10.1, 25.2, 10.1, 0.127), ('/CAN_STB', 'B.Cu', 13.0, 10.6, 13.0, 16.9, 0.127),
    ('/CAN_STB', 'B.Cu', 30.9, 15.2, 29.1, 17.0, 0.127), ('/CAN_STB', 'B.Cu', 31.3, 15.2, 30.9, 15.2, 0.127),
    ('/CAN_STB', 'B.Cu', 31.3, 15.35, 31.3, 15.2, 0.127), ('/CAN_STB', 'B.Cu', 31.449999, 15.35, 31.3, 15.35, 0.127),
    ('/CAN_STB', 'F.Cu', 11.125, 10.555, 12.955, 10.555, 0.127),
    ('/CAN_STB', 'F.Cu', 12.955, 10.555, 13.0, 10.6, 0.127), ('/CAN_STB', 'F.Cu', 16.5, 16.9, 13.0, 16.9, 0.127),
    ('/CAN_STB', 'F.Cu', 16.6, 17.0, 16.5, 16.9, 0.127), ('/CAN_STB', 'F.Cu', 23.53, 17.0, 16.6, 17.0, 0.127),
    ('/CAN_STB', 'F.Cu', 24.23, 17.7, 23.53, 17.0, 0.127), ('/CAN_STB', 'F.Cu', 27.4, 17.7, 24.23, 17.7, 0.127),
    ('/CAN_STB', 'F.Cu', 27.6, 17.5, 27.4, 17.7, 0.127), ('/CAN_STB', 'F.Cu', 28.6, 17.5, 27.6, 17.5, 0.127),
    ('/CAN_STB', 'F.Cu', 28.96, 16.225, 29.0, 16.225, 0.127), ('/CAN_STB', 'F.Cu', 29.0, 16.2, 29.1, 16.3, 0.127),
    ('/CAN_STB', 'F.Cu', 29.0, 16.225, 29.0, 16.2, 0.127), ('/CAN_STB', 'F.Cu', 29.1, 16.3, 29.1, 17.0, 0.127),
    ('/CAN_STB', 'F.Cu', 29.1, 17.0, 28.6, 17.5, 0.127),
    ('/CAN_STB', 'F.Cu', 31.449999, 14.1, 31.449999, 15.35, 0.127),
    ('/CAN_TX', 'F.Cu', 16.1, 10.555, 16.075, 10.555, 0.19685),
    ('/CAN_TX', 'F.Cu', 16.1, 11.6, 16.1, 10.555, 0.19685), ('/CAN_TX', 'F.Cu', 16.775, 12.315, 16.8, 12.315, 0.127),
    ('/CAN_TX', 'F.Cu', 16.8, 12.315, 16.8, 12.3, 0.127), ('/CAN_TX', 'F.Cu', 17.7, 13.2, 16.1, 11.6, 0.19685),
    ('/CAN_TX', 'F.Cu', 19.9, 13.2, 17.7, 13.2, 0.19685), ('/CAN_TX', 'F.Cu', 21.43, 11.12, 21.43, 11.67, 0.19685),
    ('/CAN_TX', 'F.Cu', 21.43, 11.67, 19.9, 13.2, 0.19685), ('/CAN_TX', 'F.Cu', 21.78, 10.77, 21.43, 11.12, 0.19685),
    ('/CAN_TX', 'F.Cu', 23.81, 10.77, 21.78, 10.77, 0.19685), ('/CAN_TX', 'F.Cu', 24.34, 11.3, 23.81, 10.77, 0.19685),
    ('/CAN_TX', 'F.Cu', 25.55, 11.3, 24.34, 11.3, 0.19685), ('/CHIP_PU', 'B.Cu', 11.87, 4.6, 16.52, 4.6, 0.127),
    ('/CHIP_PU', 'B.Cu', 16.52, 4.6, 17.66, 5.74, 0.127), ('/CHIP_PU', 'B.Cu', 17.66, 5.74, 17.66, 5.77, 0.127),
    ('/CHIP_PU', 'B.Cu', 24.9, 8.8, 25.5, 8.2, 0.127), ('/CHIP_PU', 'B.Cu', 25.1, 6.98, 24.92, 6.8, 0.127),
    ('/CHIP_PU', 'B.Cu', 25.5, 6.98, 25.1, 6.98, 0.127), ('/CHIP_PU', 'B.Cu', 25.5, 6.98, 25.5, 8.2, 0.127),
    ('/CHIP_PU', 'F.Cu', 5.675, 4.06, 6.215, 4.6, 0.127), ('/CHIP_PU', 'F.Cu', 6.215, 4.6, 11.87, 4.6, 0.127),
    ('/CHIP_PU', 'F.Cu', 17.79, 5.9, 17.66, 5.77, 0.127), ('/CHIP_PU', 'F.Cu', 20.0, 5.9, 17.79, 5.9, 0.127),
    ('/CHIP_PU', 'F.Cu', 20.585, 5.3, 20.6, 5.3, 0.127), ('/CHIP_PU', 'F.Cu', 20.6, 5.3, 20.0, 5.9, 0.127),
    ('/CHIP_PU', 'F.Cu', 21.5, 5.3, 20.6, 5.3, 0.127), ('/CHIP_PU', 'F.Cu', 22.425, 6.225, 21.5, 5.3, 0.127),
    ('/CHIP_PU', 'F.Cu', 22.425, 7.09, 22.425, 6.225, 0.127), ('/CHIP_PU', 'F.Cu', 22.58, 7.245, 22.425, 7.09, 0.127),
    ('/CHIP_PU', 'F.Cu', 22.905, 7.245, 22.58, 7.245, 0.127), ('/CHIP_PU', 'F.Cu', 23.35, 6.8, 22.905, 7.245, 0.127),
    ('/CHIP_PU', 'F.Cu', 23.41, 9.225, 24.155418, 9.225, 0.127),
    ('/CHIP_PU', 'F.Cu', 24.155418, 9.225, 24.580418, 8.8, 0.127),
    ('/CHIP_PU', 'F.Cu', 24.580418, 8.8, 24.9, 8.8, 0.127), ('/CHIP_PU', 'F.Cu', 24.92, 6.8, 23.35, 6.8, 0.127),
    ('/CHIP_PU', 'F.Cu', 26.03, 6.8, 24.92, 6.8, 0.127), ('/CHIP_PU', 'F.Cu', 26.6, 6.23, 26.03, 6.8, 0.127),
    ('/CHIP_PU', 'F.Cu', 27.93, 6.23, 26.6, 6.23, 0.127),
    ('/CHIP_PU', 'F.Cu', 28.2865, 8.028722, 28.3, 8.015222, 0.127),
    ('/CHIP_PU', 'F.Cu', 28.2865, 8.371278, 28.2865, 8.028722, 0.127),
    ('/CHIP_PU', 'F.Cu', 28.3, 6.6, 27.93, 6.23, 0.127), ('/CHIP_PU', 'F.Cu', 28.3, 8.015222, 28.3, 6.6, 0.127),
    ('/CHIP_PU', 'F.Cu', 28.3, 8.384778, 28.2865, 8.371278, 0.127),
    ('/CHIP_PU', 'F.Cu', 28.3, 8.95, 28.3, 8.384778, 0.127), ('/CHIP_PU_J', 'B.Cu', 18.4, 5.3, 18.4, 9.3, 0.127),
    ('/CHIP_PU_J', 'B.Cu', 18.4, 9.3, 19.0, 9.9, 0.127), ('/CHIP_PU_J', 'B.Cu', 19.0, 9.9, 19.2, 9.9, 0.127),
    ('/CHIP_PU_J', 'B.Cu', 19.2, 9.91, 19.2, 9.9, 0.127), ('/CHIP_PU_J', 'B.Cu', 19.225, 9.91, 19.2, 9.91, 0.127),
    ('/CHIP_PU_J', 'F.Cu', 18.4, 5.3, 19.5, 5.3, 0.127), ('/CHIP_PU_J', 'F.Cu', 19.565, 5.3, 19.5, 5.3, 0.127),
    ('/DBG_RX', 'B.Cu', 19.2, 8.64, 19.2, 8.7, 0.127), ('/DBG_RX', 'B.Cu', 19.2, 8.7, 19.5, 8.7, 0.127),
    ('/DBG_RX', 'B.Cu', 19.225, 8.64, 19.2, 8.64, 0.127), ('/DBG_RX', 'B.Cu', 19.5, 8.7, 20.5, 9.7, 0.127),
    ('/DBG_RX', 'B.Cu', 20.5, 9.7, 20.5, 12.6, 0.127), ('/DBG_RX', 'B.Cu', 20.5, 12.6, 20.9, 13.0, 0.127),
    ('/DBG_RX', 'F.Cu', 20.9, 13.0, 21.8, 13.0, 0.127), ('/DBG_RX', 'F.Cu', 21.8, 13.0, 22.4, 12.4, 0.127),
    ('/DBG_RX', 'F.Cu', 22.4, 12.35, 22.4, 12.4, 0.127), ('/DBG_RX', 'F.Cu', 22.44, 12.35, 22.4, 12.35, 0.127),
    ('/DBG_RX_C', 'F.Cu', 23.75, 12.875, 23.46, 12.6, 0.127),
    ('/DBG_RX_C', 'F.Cu', 25.2, 12.875, 23.75, 12.875, 0.127),
    ('/DBG_RX_C', 'F.Cu', 25.55, 12.9, 25.2, 12.875, 0.127), ('/DBG_TX', 'B.Cu', 19.2, 7.37, 19.2, 7.4, 0.127),
    ('/DBG_TX', 'B.Cu', 19.2, 7.4, 19.5, 7.4, 0.127), ('/DBG_TX', 'B.Cu', 19.225, 7.37, 19.2, 7.37, 0.127),
    ('/DBG_TX', 'B.Cu', 19.5, 7.4, 20.693, 8.593, 0.127), ('/DBG_TX', 'B.Cu', 20.693, 8.593, 20.693001, 9.314027, 0.127),
    ('/DBG_TX', 'B.Cu', 20.693001, 9.314027, 20.8, 9.421026, 0.127),
    ('/DBG_TX', 'B.Cu', 20.8, 9.421026, 20.8, 11.5, 0.127), ('/DBG_TX', 'B.Cu', 20.8, 11.5, 21.6, 12.3, 0.127), ('/DBG_TX', 'F.Cu', 21.6, 12.25, 22.44, 11.41, 0.127),
    ('/DBG_TX', 'F.Cu', 21.6, 12.3, 21.6, 12.25, 0.127), ('/DBG_TX', 'F.Cu', 22.44, 11.41, 22.44, 11.3, 0.127),
    ('/DBG_TX_C', 'F.Cu', 23.6, 11.3, 23.9565, 11.6565, 0.127),
    ('/DBG_TX_C', 'F.Cu', 23.9565, 11.6565, 23.9565, 12.271278, 0.127),
    ('/DBG_TX_C', 'F.Cu', 23.9565, 12.271278, 24.198722, 12.5135, 0.127),
    ('/DBG_TX_C', 'F.Cu', 24.198722, 12.5135, 25.1065, 12.5135, 0.127),
    ('/DBG_TX_C', 'F.Cu', 25.1065, 12.5135, 25.12, 12.5, 0.127),
    ('/DBG_TX_C', 'F.Cu', 25.12, 12.5, 25.55, 12.5, 0.127),
    ('/GPIO7_PU', 'F.Cu', 23.855222, 10.21, 23.42, 10.21, 0.127),
    ('/GPIO7_PU', 'F.Cu', 24.545222, 10.9, 23.855222, 10.21, 0.127),
    ('/GPIO7_PU', 'F.Cu', 25.55, 10.9, 24.545222, 10.9, 0.127), ('/LED_CAN', 'B.Cu', 20.92, 3.08, 20.92, 9.22, 0.127),
    ('/LED_CAN', 'B.Cu', 20.92, 9.22, 21.5, 9.8, 0.127), ('/LED_CAN', 'B.Cu', 21.1, 2.9, 20.92, 3.08, 0.127),
    ('/LED_CAN', 'B.Cu', 21.5, 9.8, 21.9, 9.8, 0.127), ('/LED_CAN', 'B.Cu', 21.9, 9.8, 24.2, 12.1, 0.127),
    ('/LED_CAN', 'B.Cu', 24.2, 12.1, 24.37, 12.1, 0.127),
    ('/LED_CAN', 'F.Cu', 21.1, 2.9, 22.0, 2.9, 0.127), ('/LED_CAN', 'F.Cu', 22.0125, 2.9, 22.0, 2.9, 0.127),
    ('/LED_CAN', 'F.Cu', 24.44, 12.17, 24.37, 12.1, 0.127), ('/LED_CAN', 'F.Cu', 25.08, 12.17, 24.44, 12.17, 0.127),
    ('/LED_CAN', 'F.Cu', 25.15, 12.1, 25.08, 12.17, 0.127), ('/LED_CAN', 'F.Cu', 25.55, 12.1, 25.15, 12.1, 0.127),
    ('/LED_LINK', 'B.Cu', 25.9, 10.6, 25.9, 14.4, 0.127), ('/LED_LINK', 'B.Cu', 25.9, 10.6, 26.0, 10.5, 0.127),
    ('/LED_LINK', 'B.Cu', 25.9, 14.4, 27.1, 15.6, 0.127), ('/LED_LINK', 'B.Cu', 26.0, 3.5, 26.0, 10.5, 0.127),
    ('/LED_LINK', 'B.Cu', 26.0, 3.5, 26.6, 2.9, 0.127), ('/LED_LINK', 'B.Cu', 27.1, 15.8, 27.1, 15.6, 0.127),
    ('/LED_LINK', 'B.Cu', 27.2, 15.8, 27.1, 15.8, 0.127), ('/LED_LINK', 'F.Cu', 26.6, 2.9, 28.0, 2.9, 0.127),
    ('/LED_LINK', 'F.Cu', 27.5, 15.5, 27.2, 15.8, 0.127), ('/LED_LINK', 'F.Cu', 28.012499, 2.9, 28.0, 2.9, 0.127),
    ('/LED_LINK', 'F.Cu', 29.199999, 15.5, 27.5, 15.5, 0.127), ('/LED_LINK', 'F.Cu', 29.5, 14.85, 29.5, 15.2, 0.127),
    ('/LED_LINK', 'F.Cu', 29.5, 15.2, 29.199999, 15.5, 0.127), ('/LED_PAIR', 'B.Cu', 29.9, 15.47, 30.0, 15.47, 0.127),
    ('/LED_PAIR', 'B.Cu', 30.0, 15.3, 31.3, 14.0, 0.127), ('/LED_PAIR', 'B.Cu', 30.0, 15.47, 30.0, 15.3, 0.127),
    ('/LED_PAIR', 'B.Cu', 31.3, 5.1, 31.3, 14.0, 0.127), ('/LED_PAIR', 'F.Cu', 29.9, 14.85, 29.9, 15.47, 0.127),
    ('/LED_PAIR', 'F.Cu', 31.3, 5.1, 33.5, 2.9, 0.127), ('/LED_PAIR', 'F.Cu', 33.512499, 2.9, 33.5, 2.9, 0.127),
    ('/LED_PWR', 'B.Cu', 22.2, 4.4, 22.2, 9.1, 0.127), ('/LED_PWR', 'B.Cu', 22.2, 9.1, 24.7, 11.6, 0.127),
    ('/LED_PWR', 'B.Cu', 24.7, 11.75, 24.7, 11.6, 0.127), ('/LED_PWR', 'B.Cu', 24.85, 11.75, 24.7, 11.75, 0.127),
    ('/LED_PWR', 'F.Cu', 17.0, 2.9, 18.5, 4.4, 0.127), ('/LED_PWR', 'F.Cu', 17.0125, 2.9, 17.0, 2.9, 0.127),
    ('/LED_PWR', 'F.Cu', 18.5, 4.4, 22.2, 4.4, 0.127), ('/LED_PWR', 'F.Cu', 25.55, 11.7, 24.85, 11.75, 0.127),
    ('/PAIR_BTN', 'B.Cu', 22.7, 5.4, 22.7, 8.36, 0.127), ('/PAIR_BTN', 'B.Cu', 22.7, 8.36, 24.54, 10.2, 0.127),
    ('/PAIR_BTN', 'F.Cu', 6.4, 2.155, 6.4, 3.2, 0.127), ('/PAIR_BTN', 'F.Cu', 6.4, 3.2, 6.9, 3.7, 0.127),
    ('/PAIR_BTN', 'F.Cu', 6.9, 3.7, 7.8, 3.7, 0.127), ('/PAIR_BTN', 'F.Cu', 7.775, 3.749999, 7.8, 3.749999, 0.127),
    ('/PAIR_BTN', 'F.Cu', 7.8, 3.7, 11.9, 3.7, 0.127), ('/PAIR_BTN', 'F.Cu', 7.8, 3.749999, 7.8, 3.7, 0.127),
    ('/PAIR_BTN', 'F.Cu', 11.9, 3.749999, 11.9, 3.7, 0.127), ('/PAIR_BTN', 'F.Cu', 11.9, 3.749999, 11.9, 3.8, 0.127),
    ('/PAIR_BTN', 'F.Cu', 11.9, 3.8, 11.950001, 3.749999, 0.127),
    ('/PAIR_BTN', 'F.Cu', 11.925, 3.749999, 11.9, 3.749999, 0.127),
    ('/PAIR_BTN', 'F.Cu', 11.925, 3.749999, 11.9, 3.749999, 0.127),
    ('/PAIR_BTN', 'F.Cu', 11.950001, 3.749999, 13.099999, 3.749999, 0.127),
    ('/PAIR_BTN', 'F.Cu', 13.099999, 3.749999, 13.45, 4.1, 0.127),
    ('/PAIR_BTN', 'F.Cu', 13.45, 4.1, 15.76, 4.1, 0.127), ('/PAIR_BTN', 'F.Cu', 15.76, 4.1, 16.36, 4.7, 0.127),
    ('/PAIR_BTN', 'F.Cu', 16.36, 4.7, 21.8, 4.7, 0.127), ('/PAIR_BTN', 'F.Cu', 21.8, 4.7, 22.5, 5.4, 0.127),
    ('/PAIR_BTN', 'F.Cu', 22.5, 5.4, 22.7, 5.4, 0.127), ('/PAIR_BTN', 'F.Cu', 24.84, 10.5, 24.54, 10.2, 0.127),
    ('/PAIR_BTN', 'F.Cu', 25.55, 10.5, 24.84, 10.5, 0.127), ('/RF_2G', 'F.Cu', 31.449999, 12.1, 31.5, 12.1, 0.3058),
    ('/RF_2G', 'F.Cu', 31.5, 12.1, 31.9, 12.1, 0.3058), ('/RF_2G', 'F.Cu', 31.9, 12.1, 32.5, 12.1, 0.3487),
    ('/RF_2G', 'F.Cu', 32.5, 12.1, 32.565, 12.1, 0.3058), ('/RF_2G', 'F.Cu', 32.62, 11.1, 32.62, 12.045, 0.15),
    ('/RF_2G', 'F.Cu', 32.62, 12.045, 32.565, 12.1, 0.3058), ('/RF_50R', 'F.Cu', 33.5, 12.1, 33.5, 13.095, 0.15),
    ('/RF_50R', 'F.Cu', 33.5, 12.3, 33.725, 12.075, 0.3058), ('/RF_50R', 'F.Cu', 33.5, 13.095, 33.55, 13.095, 0.3058),
    ('/RF_50R', 'F.Cu', 33.535, 12.1, 33.5, 12.1, 0.3058),
    ('/RF_50R', 'F.Cu', 33.725, 12.075, 38.005, 12.075, 0.3487),
    ('/RF_50R', 'F.Cu', 37.2, 10.68, 37.565001, 10.68, 0.15),
    ('/RF_50R', 'F.Cu', 37.565001, 10.68, 37.850001, 10.965, 0.15),
    ('/RF_50R', 'F.Cu', 37.850001, 10.965, 38.17, 10.965, 0.15),
    ('/RF_50R', 'F.Cu', 38.005, 12.075, 38.17, 11.91, 0.3487),
    ('/RF_50R', 'F.Cu', 38.17, 11.91, 38.17, 10.965, 0.3487), ('/USB_DN', 'F.Cu', 14.55, 13.05, 14.6, 13.05, 0.127),
    ('/USB_DN', 'F.Cu', 14.6, 13.05, 14.6, 13.1, 0.127), ('/USB_DN', 'F.Cu', 14.6, 13.1, 14.8, 13.1, 0.127),
    ('/USB_DN', 'F.Cu', 14.8, 13.1, 15.6, 13.9, 0.127), ('/USB_DN', 'F.Cu', 15.6, 13.9, 17.1, 13.9, 0.127),
    ('/USB_DN', 'F.Cu', 16.85, 14.5875, 16.9, 14.5875, 0.127), ('/USB_DN', 'F.Cu', 16.9, 14.1, 16.9, 14.6, 0.127),
    ('/USB_DN', 'F.Cu', 16.9, 14.1, 17.1, 13.9, 0.127), ('/USB_DN', 'F.Cu', 16.9, 14.5875, 16.9, 14.6, 0.127),
    ('/USB_DN', 'F.Cu', 17.1, 13.9, 21.9, 13.9, 0.127), ('/USB_DN', 'F.Cu', 21.9, 13.9, 22.4, 13.4, 0.127),
    ('/USB_DN', 'F.Cu', 22.44, 13.4, 22.4, 13.4, 0.127), ('/USB_DN_C', 'F.Cu', 23.46, 13.4, 23.45, 14.42, 0.127),
    ('/USB_DN_C', 'F.Cu', 24.0, 13.4, 23.46, 13.4, 0.127), ('/USB_DN_C', 'F.Cu', 24.2, 13.3, 24.0, 13.4, 0.127),
    ('/USB_DN_C', 'F.Cu', 25.55, 13.3, 24.2, 13.3, 0.127), ('/USB_DP', 'F.Cu', 14.55, 14.32, 14.6, 14.32, 0.127),
    ('/USB_DP', 'F.Cu', 14.6, 14.3, 14.7, 14.3, 0.127), ('/USB_DP', 'F.Cu', 14.6, 14.32, 14.6, 14.3, 0.127),
    ('/USB_DP', 'F.Cu', 14.7, 14.3, 15.6, 15.2, 0.127), ('/USB_DP', 'F.Cu', 15.6, 15.2, 17.0, 15.2, 0.127),
    ('/USB_DP', 'F.Cu', 17.0, 15.2, 17.8, 16.0, 0.127), ('/USB_DP', 'F.Cu', 17.8, 16.0125, 17.8, 16.0, 0.127),
    ('/USB_DP', 'F.Cu', 17.85, 16.0125, 17.8, 16.0125, 0.127),
    ('/USB_DP', 'F.Cu', 17.85, 16.0125, 17.9, 16.0125, 0.127), ('/USB_DP', 'F.Cu', 17.9, 16.0, 18.8, 15.1, 0.127),
    ('/USB_DP', 'F.Cu', 17.9, 16.0125, 17.9, 16.0, 0.127), ('/USB_DP', 'F.Cu', 18.8, 15.1, 22.1, 15.1, 0.127),
    ('/USB_DP', 'F.Cu', 22.1, 15.1, 22.4, 15.4, 0.127), ('/USB_DP', 'F.Cu', 22.4, 15.425, 22.4, 15.4, 0.127),
    ('/USB_DP', 'F.Cu', 22.44, 15.425, 22.4, 15.425, 0.127), ('/USB_DP_C', 'F.Cu', 23.46, 15.42, 23.45, 16.42, 0.127),
    ('/USB_DP_C', 'F.Cu', 23.6, 15.42, 23.46, 15.42, 0.127), ('/USB_DP_C', 'F.Cu', 24.0, 13.9, 24.0, 15.2, 0.127),
    ('/USB_DP_C', 'F.Cu', 24.0, 15.2, 23.6, 15.42, 0.127), ('/USB_DP_C', 'F.Cu', 24.2, 13.7, 24.0, 13.9, 0.127),
    ('/USB_DP_C', 'F.Cu', 25.55, 13.7, 24.2, 13.7, 0.127), ('/VBAT', 'F.Cu', 1.445, 29.6, 1.5, 29.6, 0.5),
    ('/VBAT', 'F.Cu', 1.5, 29.6, 4.0, 27.1, 0.5), ('/VBAT', 'F.Cu', 4.0, 24.69, 4.0, 24.7, 0.5),
    ('/VBAT', 'F.Cu', 4.0, 24.7, 4.0, 27.1, 0.5), ('/VBAT', 'F.Cu', 4.04, 24.69, 4.0, 24.69, 0.5),
    ('/VBAT_SENSE', 'B.Cu', 25.5, 8.9, 25.6, 8.9, 0.127), ('/VBAT_SENSE', 'B.Cu', 25.6, 8.9, 25.6, 9.1, 0.127),
    ('/VBAT_SENSE', 'B.Cu', 25.6, 9.1, 25.6, 18.5, 0.127), ('/VBAT_SENSE', 'F.Cu', 25.6, 18.5, 26.6, 19.5, 0.127),
    ('/VBAT_SENSE', 'F.Cu', 25.800746, 8.9, 25.5, 8.9, 0.09),
    ('/VBAT_SENSE', 'F.Cu', 26.195746, 8.505, 25.800746, 8.9, 0.09),
    ('/VBAT_SENSE', 'F.Cu', 26.6625, 19.5, 26.6, 19.5, 0.127),
    ('/VBAT_SENSE', 'F.Cu', 26.6625, 19.5, 26.7, 19.5, 0.127), ('/VBAT_SENSE', 'F.Cu', 26.7, 19.5, 27.8, 19.5, 0.127),
    ('/VBAT_SENSE', 'F.Cu', 26.954999, 8.505, 26.195746, 8.505, 0.09),
    ('/VBAT_SENSE', 'F.Cu', 27.1, 8.650001, 26.954999, 8.505, 0.09),
    ('/VBAT_SENSE', 'F.Cu', 27.1, 8.95, 27.1, 8.650001, 0.09), ('/VBAT_SENSE', 'F.Cu', 27.8, 19.5, 28.1, 19.8, 0.127),
    ('/VBAT_SENSE', 'F.Cu', 28.1, 19.8, 29.199999, 19.8, 0.127),
    ('/VBAT_SENSE', 'F.Cu', 28.1, 19.81, 28.1, 19.8, 0.127),
    ('/VBAT_SENSE', 'F.Cu', 29.199998, 19.78, 29.199999, 19.78, 0.127),
    ('/VBAT_SENSE', 'F.Cu', 29.199999, 19.78, 29.199999, 19.8, 0.127),
    ('/VDDA_RF', 'F.Cu', 31.449999, 12.9, 31.85, 12.9, 0.2), ('/VDDA_RF', 'F.Cu', 31.85, 12.5, 31.449999, 12.5, 0.2),
    ('/VDDA_RF', 'F.Cu', 31.85, 12.9, 31.85, 12.5, 0.2), ('/VDDA_RF', 'F.Cu', 31.85, 12.9, 31.995, 12.9, 0.2),
    ('/VDDA_RF', 'F.Cu', 31.995, 12.9, 32.775, 12.9, 0.25), ('/VDDA_RF', 'F.Cu', 32.59, 14.62, 32.589999, 15.225, 0.3),
    ('/VDDA_RF', 'F.Cu', 32.6, 15.2, 32.6, 16.3, 0.3), ('/VDDA_RF', 'F.Cu', 32.775, 12.9, 32.824999, 12.95, 0.25),
    ('/VDDA_RF', 'F.Cu', 32.824999, 12.95, 32.824999, 14.385, 0.3),
    ('/VDDA_RF', 'F.Cu', 32.824999, 14.385, 32.59, 14.62, 0.3), ('GND', 'F.Cu', 1.2, 1.05, 1.2, 1.1, 0.5),
    ('GND', 'F.Cu', 1.2, 1.1, 1.2, 1.8, 0.5), ('GND', 'F.Cu', 1.245, 1.05, 1.2, 1.05, 0.5),
    ('GND', 'F.Cu', 1.6, 3.5, 2.3, 3.5, 0.5), ('GND', 'F.Cu', 2.3, 3.4825, 2.3, 3.5, 0.5),
    ('GND', 'F.Cu', 2.375, 3.4825, 2.3, 3.4825, 0.5), ('GND', 'F.Cu', 5.6, 1.2, 6.4, 1.2, 0.5),
    ('GND', 'F.Cu', 6.4, 1.195, 6.4, 1.2, 0.5), ('GND', 'F.Cu', 6.6, 5.8, 7.3, 5.8, 0.5),
    ('GND', 'F.Cu', 7.2, 13.0, 9.3, 13.0, 0.5), ('GND', 'F.Cu', 7.3, 5.775, 7.3, 5.8, 0.5),
    ('GND', 'F.Cu', 7.315, 5.775, 7.3, 5.775, 0.5), ('GND', 'F.Cu', 7.775, 1.599999, 7.8, 1.599999, 0.5),
    ('GND', 'F.Cu', 7.8, 1.599999, 7.8, 1.6, 0.5), ('GND', 'F.Cu', 7.8, 1.6, 8.8, 1.6, 0.5),
    ('GND', 'F.Cu', 8.7875, 8.18, 7.8, 8.18, 0.2), ('GND', 'F.Cu', 10.9, 1.6, 11.9, 1.6, 0.5),
    ('GND', 'F.Cu', 11.9, 1.599999, 11.9, 1.6, 0.5), ('GND', 'F.Cu', 11.925, 1.599999, 11.9, 1.599999, 0.5),
    ('GND', 'F.Cu', 12.325, 25.85, 12.4, 25.85, 0.5), ('GND', 'F.Cu', 12.4, 25.8, 13.5, 25.8, 0.5),
    ('GND', 'F.Cu', 12.4, 25.85, 12.4, 25.8, 0.5), ('GND', 'F.Cu', 14.7, 5.3, 15.5, 5.3, 0.5),
    ('GND', 'F.Cu', 14.7, 5.375, 14.7, 5.3, 0.5), ('GND', 'F.Cu', 14.705, 5.375, 14.7, 5.375, 0.5),
    ('GND', 'F.Cu', 16.075, 9.285, 16.1, 9.285, 0.5), ('GND', 'F.Cu', 16.1, 9.285, 16.1, 9.3, 0.5),
    ('GND', 'F.Cu', 16.1, 9.3, 17.5, 9.3, 0.5), ('GND', 'F.Cu', 16.2, 16.0, 16.8, 16.0, 0.5),
    ('GND', 'F.Cu', 16.8, 16.0125, 16.8, 16.0, 0.5), ('GND', 'F.Cu', 16.85, 16.0125, 16.8, 16.0125, 0.5),
    ('GND', 'F.Cu', 21.7, 14.4, 22.4, 14.4, 0.5), ('GND', 'F.Cu', 22.15, 8.05, 21.6, 7.5, 0.2),
    ('GND', 'F.Cu', 22.425, 8.05, 22.15, 8.05, 0.2), ('GND', 'F.Cu', 21.7, 16.5, 22.3, 16.5, 0.5),
    ('GND', 'F.Cu', 22.3, 16.5, 22.4, 16.4, 0.5), ('GND', 'F.Cu', 22.4, 14.425, 22.4, 14.4, 0.5),
    ('GND', 'F.Cu', 22.4, 16.425, 22.4, 16.4, 0.5), ('GND', 'F.Cu', 22.47, 14.425, 22.4, 14.425, 0.5),
    ('GND', 'F.Cu', 22.47, 16.425, 22.4, 16.425, 0.5), ('GND', 'F.Cu', 23.1, 4.6, 24.0, 4.6, 0.5),
    ('GND', 'F.Cu', 23.2, 6.1, 25.6, 6.1, 0.5), ('GND', 'F.Cu', 24.0, 4.575, 24.0, 4.6, 0.5),
    ('GND', 'F.Cu', 24.05, 4.575, 24.0, 4.575, 0.5), ('GND', 'F.Cu', 24.1, 6.075, 24.1, 6.1, 0.5),
    ('GND', 'F.Cu', 25.6, 6.075, 25.6, 6.1, 0.5), ('GND', 'F.Cu', 25.625, 6.075, 25.6, 6.075, 0.5),
    ('GND', 'F.Cu', 26.455, 16.5, 26.5, 16.5, 0.5), ('GND', 'F.Cu', 26.5, 16.5, 27.2, 17.2, 0.5),
    ('GND', 'F.Cu', 27.375, 4.045, 27.37, 4.04, 0.5), ('GND', 'F.Cu', 27.375, 5.155, 27.375, 4.045, 0.5),
    ('GND', 'F.Cu', 28.1, 18.0, 28.1, 18.8, 0.5),
    ('GND', 'F.Cu', 28.1, 18.79, 28.1, 18.8, 0.5), ('GND', 'F.Cu', 28.1, 18.8, 29.199999, 18.8, 0.5),
    ('GND', 'F.Cu', 29.199998, 18.82, 29.199999, 18.82, 0.5), ('GND', 'F.Cu', 29.199999, 18.82, 29.199999, 18.8, 0.5),
    ('GND', 'F.Cu', 30.1, 6.82, 30.64, 6.82, 0.2), ('GND', 'F.Cu', 30.3, 8.95, 30.3, 9.7, 0.2),
    ('GND', 'F.Cu', 30.64, 6.82, 30.65, 6.83, 0.2), ('GND', 'F.Cu', 30.66, 6.82, 30.65, 6.83, 0.2),
    ('GND', 'F.Cu', 31.199999, 6.82, 30.66, 6.82, 0.2), ('GND', 'F.Cu', 31.449999, 10.1, 30.699999, 10.1, 0.2),
    ('GND', 'F.Cu', 31.449999, 11.7, 30.699999, 11.7, 0.2), ('GND', 'F.Cu', 32.5, 17.1, 32.5, 18.3, 0.5),
    ('GND', 'F.Cu', 32.5, 17.1, 33.3, 17.1, 0.5), ('GND', 'F.Cu', 32.55, 18.3, 32.5, 18.3, 0.5),
    ('GND', 'F.Cu', 33.3, 17.1, 33.5, 16.9, 0.5), ('GND', 'F.Cu', 33.5, 16.3, 33.5, 16.9, 0.5),
    ('GND', 'F.Cu', 33.53, 16.3, 33.5, 16.3, 0.5), ('GND', 'F.Cu', 33.55, 14.055, 33.604999, 14.0, 0.5),
    ('GND', 'F.Cu', 33.605, 14.0, 33.55, 14.055, 0.2), ('GND', 'F.Cu', 33.699999, 7.0, 33.65, 7.0, 0.2),
    ('GND', 'F.Cu', 34.1, 11.1, 33.58, 11.1, 0.2),
    ('GND', 'F.Cu', 34.21, 9.41, 34.2, 9.4, 0.2), ('GND', 'F.Cu', 34.21, 10.12, 34.21, 9.41, 0.2),
    ('GND', 'F.Cu', 34.21, 10.12, 35.12, 10.12, 0.2), ('GND', 'F.Cu', 34.3, 10.9, 34.1, 11.1, 0.2),
    ('GND', 'F.Cu', 34.3, 14.0, 33.605, 14.0, 0.2), ('GND', 'F.Cu', 34.4, 17.6, 35.6, 17.6, 0.5),
    ('GND', 'F.Cu', 34.4, 17.65, 34.4, 17.6, 0.5), ('GND', 'F.Cu', 34.6, 15.1, 37.6, 15.1, 0.5),
    ('GND', 'F.Cu', 34.6, 15.17, 34.6, 15.1, 0.5), ('GND', 'F.Cu', 35.12, 10.12, 35.13, 10.11, 0.2),
    ('GND', 'F.Cu', 35.6, 15.17, 35.6, 15.1, 0.5), ('GND', 'F.Cu', 35.65, 15.17, 35.6, 15.17, 0.5),
    ('GND', 'F.Cu', 35.87, 4.93, 35.97, 4.83, 0.2), ('GND', 'F.Cu', 35.87, 5.5, 35.87, 4.93, 0.2),
    ('GND', 'F.Cu', 36.7, 15.17, 36.7, 15.1, 0.5), ('GND', 'F.Cu', 37.02995, 9.000404, 37.2, 9.170454, 0.2),
    ('GND', 'F.Cu', 37.2, 9.170454, 37.2, 9.72, 0.2), ('GND', 'F.Cu', 37.6, 15.1, 37.7, 15.2, 0.5),
    ('GND', 'F.Cu', 37.7, 15.195, 37.75, 15.195, 0.5), ('GND', 'F.Cu', 37.7, 15.2, 37.7, 15.195, 0.5),
    ('GND', 'F.Cu', 37.75, 15.195, 37.75, 14.2, 0.5), ('GND', 'F.Cu', 38.1, 6.31, 38.2, 6.21, 0.2),
    ('GND', 'F.Cu', 38.1, 6.8, 38.1, 6.31, 0.2), ('GND', 'F.Cu', 38.1, 6.8, 38.1, 7.39, 0.2),
    ('GND', 'F.Cu', 38.1, 7.39, 38.2, 7.49, 0.2), ('GND', 'F.Cu', 38.55, 0.725, 39.097, 0.725, 0.2),
    ('Net-(AE1-A)', 'F.Cu', 38.17, 9.36, 38.17, 9.995, 0.3487),
    ('Net-(AE1-A)', 'F.Cu', 38.2, 8.45, 38.377162, 8.45, 0.15),
    ('Net-(AE1-A)', 'F.Cu', 38.2, 9.061272, 38.2, 8.45, 0.15),
    ('Net-(AE1-A)', 'F.Cu', 38.334364, 9.195636, 38.17, 9.36, 0.3487),
    ('Net-(AE1-A)', 'F.Cu', 38.334364, 9.195636, 38.2, 9.061272, 0.15),
    ('Net-(AE1-A)', 'F.Cu', 38.377162, 8.45, 38.712, 8.115162, 0.15),
    ('Net-(AE1-A)', 'F.Cu', 38.41, 5.51, 38.2, 5.51, 0.15), ('Net-(AE1-A)', 'F.Cu', 38.7, 5.8, 38.41, 5.51, 0.15),
    ('Net-(AE1-A)', 'F.Cu', 38.7, 6.537329, 38.7, 5.8, 0.15),
    ('Net-(AE1-A)', 'F.Cu', 38.712, 6.549329, 38.7, 6.537329, 0.15),
    ('Net-(AE1-A)', 'F.Cu', 38.712, 8.115162, 38.712, 6.549329, 0.15),
    ('Net-(AE1-A)', 'F.Cu', 38.87, 9.195636, 38.334364, 9.195636, 0.3487),
    ('Net-(AE1-A)', 'F.Cu', 39.04, 9.199758, 38.87, 9.195636, 0.3487),
    ('Net-(AE1-A)', 'F.Cu', 39.05, 9.2, 39.04, 9.199758, 0.3058),
    ('Net-(C39-Pad1)', 'F.Cu', 29.0, 5.89, 29.0, 6.415, 0.127),
    ('Net-(C39-Pad1)', 'F.Cu', 29.3, 5.59, 29.0, 5.89, 0.127),
    ('Net-(C39-Pad1)', 'F.Cu', 34.82, 5.59, 29.3, 5.59, 0.127),
    ('Net-(C39-Pad1)', 'F.Cu', 34.91, 5.5, 34.82, 5.59, 0.127),
    ('Net-(C39-Pad1)', 'F.Cu', 34.91, 5.91, 34.91, 5.5, 0.127),
    ('Net-(C39-Pad1)', 'F.Cu', 35.33, 6.33, 34.91, 5.91, 0.127),
    ('Net-(C39-Pad1)', 'F.Cu', 35.33, 6.99, 35.33, 6.33, 0.127), ('Net-(D1-A)', 'F.Cu', 6.355, 29.6, 6.4, 29.6, 0.5),
    ('Net-(D1-A)', 'F.Cu', 6.4, 24.1, 6.4, 29.6, 0.5), ('Net-(D1-A)', 'F.Cu', 6.4, 24.1, 7.3, 23.2, 0.5),
    ('Net-(D1-A)', 'F.Cu', 7.3, 23.195, 7.3, 23.2, 0.5), ('Net-(D1-A)', 'F.Cu', 7.375, 23.195, 7.3, 23.195, 0.5),
    ('Net-(D1-A)', 'F.Cu', 7.375, 23.195, 7.4, 23.195, 0.5), ('Net-(D1-A)', 'F.Cu', 7.4, 21.7, 7.4, 23.2, 0.5),
    ('Net-(D1-A)', 'F.Cu', 7.4, 21.7, 9.3, 19.8, 0.5), ('Net-(D1-A)', 'F.Cu', 7.4, 23.195, 7.4, 23.2, 0.5),
    ('Net-(D1-K)', 'B.Cu', 12.9, 21.4, 14.8, 19.5, 0.5), ('Net-(D1-K)', 'B.Cu', 12.9, 21.7, 12.9, 21.4, 0.5),
    ('Net-(D1-K)', 'B.Cu', 14.8, 19.5, 24.8, 19.5, 0.5), ('Net-(D1-K)', 'F.Cu', 10.6, 23.9, 10.6, 26.8, 0.5),
    ('Net-(D1-K)', 'F.Cu', 10.6, 26.795, 10.595, 26.795, 0.5), ('Net-(D1-K)', 'F.Cu', 10.6, 26.8, 10.6, 26.795, 0.5),
    ('Net-(D1-K)', 'F.Cu', 10.6, 26.8, 11.5, 27.7, 0.5), ('Net-(D1-K)', 'F.Cu', 11.3, 23.195, 11.3, 23.2, 0.5),
    ('Net-(D1-K)', 'F.Cu', 11.3, 23.2, 10.6, 23.9, 0.5), ('Net-(D1-K)', 'F.Cu', 11.375, 23.195, 11.3, 23.195, 0.5),
    ('Net-(D1-K)', 'F.Cu', 11.375, 23.195, 11.4, 23.195, 0.5), ('Net-(D1-K)', 'F.Cu', 11.4, 23.195, 11.4, 23.2, 0.5),
    ('Net-(D1-K)', 'F.Cu', 11.4, 23.2, 12.9, 21.7, 0.5), ('Net-(D1-K)', 'F.Cu', 11.5, 27.7, 12.3, 27.7, 0.5),
    ('Net-(D1-K)', 'F.Cu', 12.3, 27.7, 12.3, 27.75, 0.5), ('Net-(D1-K)', 'F.Cu', 12.3, 27.75, 12.325, 27.75, 0.5),
    ('Net-(D1-K)', 'F.Cu', 23.7375, 19.5, 23.8, 19.5, 0.5), ('Net-(D1-K)', 'F.Cu', 23.8, 19.5, 24.8, 19.5, 0.5),
    ('Net-(D3-A)', 'F.Cu', 23.5875, 2.9, 23.6, 2.9, 0.127), ('Net-(D3-A)', 'F.Cu', 23.6, 2.9, 24.1, 2.4, 0.127),
    ('Net-(D3-A)', 'F.Cu', 24.1, 2.4, 25.8, 2.4, 0.127), ('Net-(D3-A)', 'F.Cu', 25.8, 2.39, 25.8, 2.4, 0.127),
    ('Net-(D4-A)', 'F.Cu', 29.5875, 2.9, 29.6, 2.9, 0.127), ('Net-(D4-A)', 'F.Cu', 29.6, 2.9, 30.1, 2.4, 0.127),
    ('Net-(D4-A)', 'F.Cu', 30.1, 2.4, 31.5, 2.4, 0.127), ('Net-(D4-A)', 'F.Cu', 31.5, 2.39, 31.5, 2.4, 0.127),
    ('Net-(D4-A)', 'F.Cu', 31.55, 2.39, 31.5, 2.39, 0.127), ('Net-(D5-A)', 'F.Cu', 35.0875, 2.9, 35.1, 2.9, 0.127),
    ('Net-(D5-A)', 'F.Cu', 35.1, 2.9, 35.6, 2.4, 0.127), ('Net-(D5-A)', 'F.Cu', 35.6, 2.4, 36.6, 2.4, 0.127),
    ('Net-(D5-A)', 'F.Cu', 36.6, 2.39, 36.6, 2.4, 0.127), ('Net-(D6-A)', 'F.Cu', 18.5875, 2.9, 18.6, 2.9, 0.127),
    ('Net-(D6-A)', 'F.Cu', 18.6, 2.9, 19.1, 2.4, 0.127), ('Net-(D6-A)', 'F.Cu', 19.1, 2.4, 20.3, 2.4, 0.127),
    ('Net-(D6-A)', 'F.Cu', 20.3, 2.39, 20.3, 2.4, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 29.5, 8.421026, 29.55, 8.371026, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 29.5, 8.95, 29.5, 8.421026, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 29.55, 6.4, 29.85, 6.1, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 29.55, 8.371026, 29.55, 6.4, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 29.85, 6.1, 31.66, 6.1, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 31.66, 6.1, 31.99, 6.43, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 31.99, 6.43, 31.99, 8.25, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 31.99, 8.25, 32.43, 8.69, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 32.43, 8.69, 33.13, 8.69, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 33.25, 8.81, 33.13, 8.69, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 33.25, 10.12, 33.25, 8.81, 0.127),
    ('Net-(U2-XTAL_N)', 'F.Cu', 33.65, 8.7, 33.6, 8.7, 0.127),
    ('Net-(U2-XTAL_P)', 'F.Cu', 29.0, 7.8, 29.0, 7.385, 0.127),
    ('Net-(U2-XTAL_P)', 'F.Cu', 29.1, 8.414777, 29.143499, 8.371278, 0.127),
    ('Net-(U2-XTAL_P)', 'F.Cu', 29.1, 8.95, 29.1, 8.414777, 0.127),
    ('Net-(U2-XTAL_P)', 'F.Cu', 29.143499, 7.943499, 29.0, 7.8, 0.127),
    ('Net-(U2-XTAL_P)', 'F.Cu', 29.143499, 8.371278, 29.143499, 7.943499, 0.127),
    ('Net-(U3-~{RESET})', 'F.Cu', 4.275, 3.4825, 4.3, 3.4825, 0.127),
    ('Net-(U3-~{RESET})', 'F.Cu', 4.3, 3.4825, 4.3, 3.5, 0.127),
    ('Net-(U3-~{RESET})', 'F.Cu', 4.3, 3.5, 5.2, 3.5, 0.127),
    ('Net-(U3-~{RESET})', 'F.Cu', 5.2, 3.5, 5.6, 3.1, 0.127),
    ('Net-(U3-~{RESET})', 'F.Cu', 5.6, 3.04, 5.6, 3.1, 0.127),
    ('Net-(U3-~{RESET})', 'F.Cu', 5.675, 3.04, 5.6, 3.04, 0.127),
)
FROZEN_VIAS = (     # 110: (net, x, y, diameter, drill)
    ('+3V3', 2.2, 1.8, 0.45, 0.3), ('+3V3', 4.1, 1.6, 0.45, 0.3), ('+3V3', 6.6, 10.5, 0.45, 0.3),
    ('+3V3', 12.82, 5.37, 0.45, 0.3), ('+3V3', 14.2, 3.1, 0.45, 0.3), ('+3V3', 16.0, 13.3, 0.45, 0.3),
    ('+3V3', 19.5, 3.9, 0.45, 0.3), ('+3V3', 21.6, 9.2, 0.45, 0.3), ('+3V3', 21.7, 10.3, 0.45, 0.3),
    ('+3V3', 23.175, 7.6, 0.45, 0.3), ('+3V3', 24.7, 14.2, 0.45, 0.3), ('+3V3', 24.7, 16.5, 0.45, 0.3),
    ('+3V3', 25.0, 3.4, 0.45, 0.3), ('+3V3', 26.55, 3.75, 0.45, 0.3), ('+3V3', 28.1, 17.0, 0.45, 0.3),
    ('+3V3', 28.7, 8.2, 0.45, 0.3), ('+3V3', 29.699999, 18.0, 0.45, 0.3), ('+3V3', 30.0, 17.0, 0.45, 0.3),
    ('+3V3', 30.65, 7.8, 0.45, 0.3), ('+3V3', 30.8, 3.4, 0.45, 0.3), ('+3V3', 32.1546, 13.3954, 0.5, 0.3),
    ('+3V3', 32.2, 10.0, 0.45, 0.3), ('+3V3', 35.6, 19.5, 0.45, 0.3), ('+3V3', 36.332172, 9.428586, 0.45, 0.3),
    ('+3V3', 37.4, 3.4, 0.45, 0.3), ('+3V3', 38.5, 16.1, 0.45, 0.3), ('/BOOT', 20.8, 16.5, 0.45, 0.3),
    ('/BOOT', 30.9, 17.0, 0.45, 0.3), ('/BOOT_J', 19.3, 15.7, 0.45, 0.3), ('/CAN_RX', 14.46, 11.28, 0.45, 0.3),
    ('/CAN_RX', 14.62, 6.73, 0.45, 0.3), ('/CAN_SHDN', 21.7, 6.2, 0.45, 0.3), ('/CAN_SHDN', 24.55, 9.45, 0.45, 0.3),
    ('/CAN_STB', 13.0, 10.6, 0.45, 0.3), ('/CAN_STB', 13.0, 16.9, 0.45, 0.3), ('/CAN_STB', 29.1, 17.0, 0.45, 0.3),
    ('/CAN_STB', 31.449999, 15.35, 0.45, 0.3), ('/CHIP_PU', 11.87, 4.6, 0.45, 0.3),
    ('/CHIP_PU', 17.66, 5.77, 0.45, 0.3), ('/CHIP_PU', 24.9, 8.8, 0.45, 0.3), ('/CHIP_PU', 24.92, 6.8, 0.45, 0.3),
    ('/CHIP_PU_J', 18.4, 5.3, 0.45, 0.3), ('/DBG_RX', 20.9, 13.0, 0.45, 0.3), ('/DBG_TX', 21.6, 12.3, 0.45, 0.3),
    ('/LED_CAN', 21.1, 2.9, 0.45, 0.3), ('/LED_CAN', 24.37, 12.1, 0.45, 0.3), ('/LED_LINK', 26.6, 2.9, 0.45, 0.3),
    ('/LED_LINK', 27.2, 15.8, 0.45, 0.3), ('/LED_PAIR', 29.9, 15.47, 0.45, 0.3), ('/LED_PAIR', 31.3, 5.1, 0.45, 0.3),
    ('/LED_PWR', 22.2, 4.4, 0.45, 0.3), ('/LED_PWR', 24.85, 11.75, 0.45, 0.3), ('/PAIR_BTN', 22.7, 5.4, 0.45, 0.3),
    ('/PAIR_BTN', 24.54, 10.2, 0.45, 0.3), ('/VBAT_SENSE', 25.5, 8.9, 0.45, 0.3),
    ('/VBAT_SENSE', 25.6, 18.5, 0.45, 0.3), ('GND', 1.2, 1.8, 0.45, 0.3), ('GND', 1.6, 3.5, 0.45, 0.3),
    ('GND', 5.6, 1.2, 0.45, 0.3), ('GND', 6.6, 5.8, 0.45, 0.3), ('GND', 7.2, 13.0, 0.45, 0.3),
    ('GND', 7.8, 8.18, 0.45, 0.3), ('GND', 8.8, 1.6, 0.45, 0.3), ('GND', 10.9, 1.6, 0.45, 0.3),
    ('GND', 13.5, 25.8, 0.45, 0.3), ('GND', 15.5, 5.3, 0.45, 0.3), ('GND', 16.2, 16.0, 0.45, 0.3),
    ('GND', 17.5, 9.3, 0.45, 0.3), ('GND', 21.6, 7.5, 0.45, 0.3), ('GND', 21.7, 14.4, 0.45, 0.3),
    ('GND', 21.7, 16.5, 0.45, 0.3),
    ('GND', 23.1, 4.6, 0.45, 0.3), ('GND', 23.2, 6.1, 0.45, 0.3), ('GND', 27.2, 17.2, 0.45, 0.3),
    ('GND', 27.37, 4.04, 0.45, 0.3), ('GND', 28.1, 18.0, 0.45, 0.3), ('GND', 30.65, 6.83, 0.45, 0.3),
    ('GND', 32.5, 17.1, 0.45, 0.3), ('GND', 34.2, 7.84, 0.45, 0.3), ('GND', 34.2, 9.4, 0.45, 0.3),
    ('GND', 34.3, 10.9, 0.45, 0.3), ('GND', 34.3, 14.0, 0.45, 0.3), ('GND', 34.43, 12.985, 0.45, 0.3),
    ('GND', 34.8, 11.165, 0.45, 0.3), ('GND', 35.0, 12.985, 0.45, 0.3), ('GND', 35.4, 11.165, 0.45, 0.3),
    ('GND', 35.6, 12.985, 0.45, 0.3), ('GND', 35.6, 17.6, 0.45, 0.3), ('GND', 35.97, 4.83, 0.45, 0.3),
    ('GND', 36.0, 11.165, 0.45, 0.3), ('GND', 36.3, 12.985, 0.45, 0.3), ('GND', 36.52, 11.165, 0.45, 0.3),
    ('GND', 36.9, 12.985, 0.45, 0.3), ('GND', 37.02995, 9.000404, 0.45, 0.3), ('GND', 37.42, 8.686, 0.45, 0.3),
    ('GND', 37.5, 12.985, 0.45, 0.3), ('GND', 37.75, 14.2, 0.45, 0.3), ('GND', 38.1, 6.8, 0.45, 0.3),
    ('GND', 38.23, 12.955, 0.45, 0.3), ('GND', 38.55, 0.725, 0.45, 0.3), ('GND', 38.6, 1.3, 0.45, 0.3),
    ('GND', 38.6, 1.9, 0.45, 0.3), ('GND', 38.6, 2.5, 0.45, 0.3), ('GND', 38.6, 3.1, 0.45, 0.3),
    ('GND', 38.6, 3.7, 0.45, 0.3), ('GND', 38.6, 4.3, 0.45, 0.3), ('GND', 38.6, 4.9, 0.45, 0.3),
    ('GND', 38.77, 12.595, 0.45, 0.3), ('Net-(D1-K)', 12.9, 21.7, 0.6, 0.3), ('Net-(D1-K)', 24.8, 19.5, 0.6, 0.3),
)
CONVERTER_TRACKS = (   # 87: (net, layer, x0, y0, x1, y1, width)
    ('+3V3', 'F.Cu', 37.85, 29.6125, 37.6, 30.55, 0.5), ('+3V3', 'F.Cu', 37.85, 29.6125, 38.2, 30.55, 0.5),
    ('/+3V3_U1', 'B.Cu', 29.7, 29.7, 29.7, 24.85, 0.2), ('/+3V3_U1', 'B.Cu', 35.8, 29.7, 29.7, 29.7, 0.2),
    ('/+3V3_U1', 'F.Cu', 29.7, 24.85, 30.12, 24.79, 0.2), ('/+3V3_U1', 'F.Cu', 34.05, 25.1, 35.775, 27.8, 0.5),
    ('/+3V3_U1', 'F.Cu', 35.775, 27.8, 37.85, 27.7875, 0.5), ('/+3V3_U1', 'F.Cu', 35.775, 28.9, 35.8, 29.7, 0.2),
    ('/FB', 'F.Cu', 28.5, 25.605, 28.7, 25.81, 0.2), ('/FB', 'F.Cu', 28.7, 25.81, 31.17, 25.81, 0.2),
    ('/FB', 'F.Cu', 30.12, 25.81, 30.165, 26.8, 0.2), ('/SW', 'F.Cu', 28.5, 21.795, 34.05, 21.795, 0.5),
    ('/SW', 'F.Cu', 34.05, 21.2, 37.57, 21.2, 0.5), ('/UVLO', 'F.Cu', 18.6, 28.7, 17.925, 28.7, 0.127),
    ('/UVLO', 'F.Cu', 18.98, 28.32, 18.6, 28.7, 0.127), ('/UVLO', 'F.Cu', 19.0, 27.1625, 19.4625, 26.7, 0.127),
    ('/UVLO', 'F.Cu', 19.1, 27.9, 19.1, 28.32, 0.127), ('/UVLO', 'F.Cu', 19.1, 28.32, 18.98, 28.32, 0.127),
    ('/UVLO', 'F.Cu', 19.34, 30.16, 19.8, 29.7, 0.127), ('/UVLO', 'F.Cu', 19.34, 30.7, 19.34, 30.16, 0.127),
    ('/UVLO', 'F.Cu', 19.4625, 26.7, 19.4625, 27.5375, 0.127), ('/UVLO', 'F.Cu', 19.4625, 27.5375, 19.1, 27.9, 0.127),
    ('/UVLO', 'F.Cu', 19.52, 28.32, 19.1, 28.32, 0.127), ('/UVLO', 'F.Cu', 19.8, 28.6, 19.52, 28.32, 0.127),
    ('/UVLO', 'F.Cu', 19.8, 29.7, 19.8, 28.6, 0.127), ('/UVLO', 'F.Cu', 20.9, 24.8, 20.9, 25.2625, 0.127),
    ('/UVLO', 'F.Cu', 20.9, 25.2625, 19.4625, 26.7, 0.127), ('/UVLO', 'F.Cu', 21.365, 24.335, 20.9, 24.8, 0.127),
    ('/UVLO', 'F.Cu', 23.1, 24.335, 21.365, 24.335, 0.127), ('/VIN', 'B.Cu', 14.1, 26.8, 14.1, 29.8, 0.5),
    ('/VIN', 'B.Cu', 14.1, 26.8, 14.2, 26.7, 0.5), ('/VIN', 'F.Cu', 11.4875, 29.825, 11.5, 29.825, 0.5),
    ('/VIN', 'F.Cu', 11.5, 29.8, 14.1, 29.8, 0.5), ('/VIN', 'F.Cu', 11.5, 29.825, 11.5, 29.8, 0.5),
    ('/VIN', 'F.Cu', 14.2, 20.1, 14.2, 22.7, 0.5), ('/VIN', 'F.Cu', 14.2, 20.1, 15.4, 18.9, 0.5),
    ('/VIN', 'F.Cu', 14.2, 22.7, 15.8, 24.3, 0.5), ('/VIN', 'F.Cu', 15.4, 18.85, 15.4, 18.9, 0.5),
    ('/VIN', 'F.Cu', 15.4, 25.3, 15.4, 26.3, 0.5), ('/VIN', 'F.Cu', 15.4, 26.3, 15.8, 26.7, 0.5),
    ('/VIN', 'F.Cu', 15.475, 18.85, 15.4, 18.85, 0.5), ('/VIN', 'F.Cu', 15.8, 26.7, 16.5375, 26.7, 0.5),
    ('/VIN', 'F.Cu', 15.83, 24.35, 18.625, 24.35, 0.5), ('/VIN', 'F.Cu', 15.9, 24.8, 15.4, 25.3, 0.5),
    ('/VIN', 'F.Cu', 16.5375, 26.7, 14.2, 26.7, 0.5), ('/VIN', 'F.Cu', 18.625, 24.35, 18.65, 24.325, 0.5),
    ('/VIN', 'F.Cu', 19.77, 23.205, 18.65, 24.325, 0.5), ('/VIN', 'F.Cu', 21.1, 23.2, 21.2, 23.1, 0.5),
    ('/VIN', 'F.Cu', 21.1, 23.205, 19.77, 23.205, 0.5), ('/VIN', 'F.Cu', 21.1, 23.205, 21.1, 23.2, 0.5),
    ('/VIN', 'F.Cu', 21.2, 23.1, 23.1, 23.1, 0.5), ('/VIN', 'F.Cu', 23.1, 23.065, 23.1, 23.1, 0.5),
    ('GND', 'F.Cu', 16.275, 28.7, 15.300001, 28.700001, 0.2), ('GND', 'F.Cu', 16.275, 29.175, 16.275, 28.7, 0.2),
    ('GND', 'F.Cu', 16.6, 29.5, 16.275, 29.175, 0.2), ('GND', 'F.Cu', 18.3, 29.5, 16.6, 29.5, 0.2),
    ('GND', 'F.Cu', 18.52, 29.28, 18.3, 29.5, 0.2), ('GND', 'F.Cu', 19.1, 29.28, 18.52, 29.28, 0.2),
    ('GND', 'F.Cu', 20.71, 26.71, 20.7, 26.7, 0.3), ('GND', 'F.Cu', 21.47, 26.71, 20.71, 26.71, 0.3),
    ('GND', 'F.Cu', 22.0, 18.2, 22.4, 17.8, 0.5), ('GND', 'F.Cu', 22.0, 18.3, 22.0, 18.2, 0.5),
    ('GND', 'F.Cu', 22.0125, 18.3, 22.0, 18.3, 0.5), ('GND', 'F.Cu', 22.4, 17.8, 23.03, 17.8, 0.5),
    ('GND', 'F.Cu', 23.03, 17.8, 23.23, 17.6, 0.5), ('GND', 'F.Cu', 31.17, 24.79, 31.5, 24.0, 0.3),
    ('Net-(C21-Pad2)', 'F.Cu', 18.4, 18.8, 18.9, 18.3, 0.127),
    ('Net-(C21-Pad2)', 'F.Cu', 18.4, 18.85, 18.4, 18.8, 0.127),
    ('Net-(C21-Pad2)', 'F.Cu', 18.425, 18.85, 18.4, 18.85, 0.127),
    ('Net-(C21-Pad2)', 'F.Cu', 18.9, 18.3, 20.2, 18.3, 0.127),
    ('Net-(C21-Pad2)', 'F.Cu', 20.1875, 18.3, 20.2, 18.3, 0.127),
    ('Net-(C7-Pad2)', 'B.Cu', 31.8, 26.75, 38.2, 26.75, 0.2),
    ('Net-(C7-Pad2)', 'F.Cu', 31.125, 26.8, 31.8, 26.75, 0.2),
    ('Net-(C7-Pad2)', 'F.Cu', 38.05, 25.5, 38.05, 24.4, 0.2),
    ('Net-(C7-Pad2)', 'F.Cu', 38.2, 26.75, 38.05, 25.5, 0.2),
    ('Net-(L2-Pad2)', 'F.Cu', 8.395, 26.795, 8.4, 26.795, 0.5),
    ('Net-(L2-Pad2)', 'F.Cu', 8.4, 26.795, 8.4, 26.8, 0.5), ('Net-(L2-Pad2)', 'F.Cu', 8.4, 26.8, 8.5, 26.9, 0.5),
    ('Net-(L2-Pad2)', 'F.Cu', 8.5, 26.9, 8.5, 29.8, 0.5), ('Net-(L2-Pad2)', 'F.Cu', 8.5, 29.825, 8.5, 29.8, 0.5),
    ('Net-(L2-Pad2)', 'F.Cu', 8.5625, 29.825, 8.5, 29.825, 0.5),
    ('Net-(U1-BST)', 'F.Cu', 28.5, 23.065, 28.5, 23.1, 0.5), ('Net-(U1-BST)', 'F.Cu', 28.5, 23.1, 28.6, 23.2, 0.5),
    ('Net-(U1-BST)', 'F.Cu', 28.6, 23.2, 30.4, 23.2, 0.5), ('Net-(U1-BST)', 'F.Cu', 30.4, 23.205, 30.4, 23.2, 0.5),
    ('Net-(U1-RON)', 'F.Cu', 21.47, 25.69, 23.015, 25.69, 0.127),
    ('Net-(U1-RON)', 'F.Cu', 23.015, 25.69, 23.1, 25.605, 0.127),
)
CONVERTER_VIAS = (     # 12: (net, x, y, diameter, drill)
    ('+3V3', 37.6, 30.55, 0.45, 0.3), ('+3V3', 38.2, 30.55, 0.45, 0.3), ('/+3V3_U1', 29.7, 24.85, 0.45, 0.3),
    ('/+3V3_U1', 35.8, 29.7, 0.45, 0.3), ('/VIN', 14.1, 29.8, 0.6, 0.3), ('/VIN', 14.2, 26.7, 0.6, 0.3),
    ('GND', 15.300001, 28.700001, 0.45, 0.3), ('GND', 20.7, 26.7, 0.45, 0.3), ('GND', 23.23, 17.6, 0.45, 0.3),
    ('GND', 31.5, 24.0, 0.45, 0.3), ('Net-(C7-Pad2)', 31.8, 26.75, 0.45, 0.3),
    ('Net-(C7-Pad2)', 38.2, 26.75, 0.45, 0.3),
)
# BR-02-84 item 7 (the user: "take care to run tracks to the pad snap point so that when we move parts,
# the tracks move with them"): one short link per run of copper that ended on a pad of its net but
# short of the pad's anchor, from that end to the anchor, at the run's width, inside the pad.  The
# ends that were in line with their track were moved in FROZEN_TRACKS / CONVERTER_TRACKS instead
# (PAD_MOVES lists them, old end -> anchor), and the stubs wholly inside a pad from its anchor
# were removed (PAD_STUBS_REMOVED).  UVLO is left as the user routed it (its 12 mm length rule).
PAD_LINKS = (   # 25: (net, layer, x0, y0, x1, y1, width), laid with FROZEN_TRACKS
    ('/USB_DP_C', 'F.Cu', 23.46, 15.42, 23.46, 15.425, 0.127),   # R44.1, 0.005 mm
    ('/SW', 'F.Cu', 34.05, 21.795, 34.05, 21.4, 0.5),   # L1.1, 0.395 mm
    ('/SW', 'F.Cu', 34.05, 21.2, 34.05, 21.4, 0.5),   # L1.1, 0.2 mm
    ('/USB_DN_C', 'F.Cu', 23.45, 14.42, 23.43, 14.425, 0.127),   # C46.1, 0.0206 mm
    ('/DBG_TX_C', 'F.Cu', 23.6, 11.3, 23.45, 11.35, 0.127),   # R20.1, 0.1581 mm
    ('/DBG_TX', 'F.Cu', 22.44, 11.3, 22.43, 11.35, 0.127),   # R20.2, 0.051 mm
    ('/DBG_RX_C', 'F.Cu', 23.46, 12.6, 23.46, 12.35, 0.127),   # R21.2, 0.25 mm
    ('GND', 'F.Cu', 30.3, 9.7, 30.2, 10.2, 0.2),   # U2.49, 0.5099 mm
    ('GND', 'F.Cu', 30.699999, 10.1, 30.2, 10.2, 0.2),   # U2.49, 0.5099 mm
    ('GND', 'F.Cu', 30.699999, 11.7, 30.2, 11.9, 0.2),   # U2.49, 0.5385 mm
    ('/USB_DP_C', 'F.Cu', 23.45, 16.42, 23.43, 16.425, 0.127),   # C47.1, 0.0206 mm
    ('+3V3', 'F.Cu', 25.91, 7.62, 25.625, 7.625, 0.2),   # C28.1, 0.285 mm
    ('/RF_50R', 'F.Cu', 33.725, 12.075, 33.535, 12.1, 0.3058),   # L5.2, 0.1916 mm
    ('/CANL', 'F.Cu', 10.6, 8.02, 11.125, 8.015, 0.1969),   # U5.6, 0.525 mm
    ('/CANH', 'F.Cu', 10.6, 9.28, 11.125, 9.285, 0.19685),   # U5.7, 0.525 mm
    ('/VDDA_RF', 'F.Cu', 32.6, 15.2, 32.589999, 15.225, 0.3),   # L3.2, 0.0269 mm
    ('+3V3', 'F.Cu', 30.1, 7.8, 30.1, 7.78, 0.2),   # C26.1, 0.02 mm
    ('/+3V3_U1', 'F.Cu', 35.775, 28.9, 35.775, 27.8, 0.2),   # C9.1, 1.1 mm
    ('/VIN', 'F.Cu', 15.8, 24.3, 15.83, 24.35, 0.5),   # D12.1, 0.0583 mm
    ('/VIN', 'F.Cu', 15.9, 24.8, 15.83, 24.35, 0.5),   # D12.1, 0.4554 mm
    ('/SW', 'F.Cu', 37.57, 21.2, 37.57, 21.1875, 0.5),   # R10.1, 0.0125 mm
    ('Net-(C7-Pad2)', 'F.Cu', 38.05, 24.4, 37.57, 24.1125, 0.2),   # R10.2, 0.5595 mm
    ('GND', 'F.Cu', 33.65, 7.0, 33.13, 6.99, 0.2),   # Y1.2, 0.5201 mm
    ('Net-(U2-XTAL_N)', 'F.Cu', 33.6, 8.7, 33.13, 8.69, 0.127),   # Y1.3, 0.4701 mm
    ('/VDDA_RF', 'F.Cu', 32.6, 16.3, 32.57, 16.3, 0.3),   # C38.1, 0.03 mm
)
PAD_MOVES = (   # record only: (net, pad, old end, anchor)
    ('/VDDA_RF', 'L3.2', (32.59, 15.22), (32.589999, 15.225)),
    ('GND', 'D8.3', (8.789999, 8.18), (8.7875, 8.18)),
)
PAD_STUBS_REMOVED = (   # record only: the removed rows
    ('GND', 'F.Cu', 27.4, 5.18, 27.375, 5.155, 0.5),   # C25.2
    ('GND', 'F.Cu', 34.2, 10.13, 34.21, 10.12, 0.2),   # C40.2
)

# BR-02-80 item 3, as changed by the user (2026-11-29: "the main transmission is 0.31 however the
# side tuning tracks are 0.15"): only thin pieces on the RF line's series path (U2.42, L5, L6, AE1's
# feed) are widened to RF_TRACK; the 0.15 mm side branches to the shunt parts stay as drawn.  At
# 4346829 the series path is RF_TRACK all the way, and all 14 thin pieces are side branches (to C42,
# C43, C44, C45, and C45 to D9): so nothing is widened.  RF_WIDEN lists (net, x0, y0, x1, y1) of
# series pieces to widen; RF_SERIES_PADS are the series path's pads, checked in check_rf_thin().
# BR-02-83 (DC-229): on JLC04101H-7628 RF_TRACK is 0.3487 mm, so the series path's eight pieces (as
# check_rf_thin() finds it on the user's board: U2.42 to L5.1, L5.2 to L6.1, L6.2 to AE1.1) are
# widened in place, on the same centre lines.  The drawn pieces inside the series parts' pads and
# the side branches (0.15 mm, and their 0.3058 mm pad entries) stay as drawn.  RF_NECK: the piece
# out of U2's pin field is cut at the point given; from its start to that point it keeps its drawn
# width (0.3058 mm), because at RF_TRACK it would pass U2 pins 41 and 43 and the VDDA_RF track at
# x 31.85 at 0.126 mm, under the 0.127 mm default (0.4 mm pin pitch); from there on it is RF_TRACK.
# The feed piece is cut too: at RF_TRACK its round end, at AE1.1 (39.05, 9.2), would reach 0.007 mm
# into the antenna area past the feed-leg notch (x 39.217); its last 0.01 mm, inside AE1.1's pad,
# keeps the drawn 0.3058 mm.
RF_NECK = {("/RF_2G", 31.5, 12.1, 32.5, 12.1): (31.9, 12.1),
           ("Net-(AE1-A)", 39.05, 9.2, 38.87, 9.195636): (39.04, 9.199758)}
# BR-02-84: since the user's board of 7404c9a is read back whole, the widened series pieces, these
# two necks, BR-02-83's 13 moved stitching vias (its VIA_MOVES) and the CAN widths are in
# FROZEN_TRACKS / FROZEN_VIAS as drawn; RF_WIDEN, VIA_MOVES and BUS_DRAWN are gone and lay_copper()
# changes nothing.  RF_NECK stays as check_rf_thin()'s list of the two necks (piece start -> cut end).
# BR-02-81: the converter copper is drawn by hand too, so prune() leaves it alone (a dead end in it
# is a drawing fault for the DRC to report, not something to cut back silently).
CONVERTER_FIXED = True
RF_SERIES_PADS = ("U2.42", "L5.1", "L5.2", "L6.1", "L6.2", "AE1.1")


def lay_copper(board):
    """Lay FROZEN_* and CONVERTER_* on the board exactly as the tables give them (BR-02-80;
    BR-02-84: no widening, no necks, no via moves, no CAN width any more).  Returns the UUIDs of
    the laid items, which prune() leaves alone."""
    frozen = set()

    def net_of(name):
        ni = board.FindNet(name)
        assert ni is not None and ni.GetNetCode() > 0, f"net {name} of the copper tables is not on the board"
        return ni
    for table, is_frozen in ((FROZEN_TRACKS, True), (CONVERTER_TRACKS, False), (PAD_LINKS, True)):
        for net, layer, x0, y0, x1, y1, w in table:
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pt_nm(x0, y0))
            t.SetEnd(pt_nm(x1, y1))
            t.SetWidth(NM(w))
            t.SetLayer(board.GetLayerID(layer))
            t.SetNet(net_of(net))
            board.Add(t)
            if is_frozen or CONVERTER_FIXED:
                frozen.add(t.m_Uuid.AsString())
    for table, is_frozen in ((FROZEN_VIAS, True), (CONVERTER_VIAS, False)):
        for net, x, y, dia, drill in table:
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(pt_nm(x, y))
            v.SetWidth(NM(dia))
            v.SetDrill(NM(drill))
            v.SetNet(net_of(net))
            board.Add(v)
            if is_frozen or CONVERTER_FIXED:
                frozen.add(v.m_Uuid.AsString())
    print(f"fixed copper (BR-02-80, read back by BR-02-84): {len(FROZEN_TRACKS)} tracks and {len(FROZEN_VIAS)} vias "
          f"frozen, {len(CONVERTER_TRACKS)} tracks and {len(CONVERTER_VIAS)} vias of the converter, laid as drawn; "
          f"{len(PAD_LINKS)} pad links (BR-02-84 item 7)")
    return frozen


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    stage = "route"
    if "--stage" in sys.argv:
        stage = sys.argv[sys.argv.index("--stage") + 1]
        args.remove(stage)
    netlist, out = args
    global HW
    HW = os.path.dirname(os.path.abspath(out))
    # every new board item gets a UUID: seed KiCad's generator so that an unchanged netlist
    # gives a byte-identical board (and the same order of items in the file)
    pcbnew.KIID.SeedGenerator(20261122)
    if stage == "footprints":   # only the project footprint library, its 3D models and fp-lib-table
        write_footprints()
        print("wrote the project footprints; board, rules and project file untouched")
        return
    comps, nets = read_netlist(netlist)
    global POWER_NETS
    global BUS_NETS
    global RF_NETS
    POWER_NETS = tuple(n for n in nets if n.lstrip("/") in POWER_NETS)
    assert len(POWER_NETS) == 7, POWER_NETS
    BUS_NETS = tuple(n for n in nets if n.lstrip("/") in BUS_NETS)
    assert len(BUS_NETS) == 2, BUS_NETS
    RF_NETS = tuple(n for n in nets if n.lstrip("/") in RF_NETS)
    assert len(RF_NETS) == 3, RF_NETS
    missing = [n for n in DATA_NETS + XTAL_NETS + (OUT_NET,) if n not in nets and "/" + n not in nets]
    assert not missing, f"nets named in gen_pcb.py but not in the netlist: {missing}"
    check_modules(comps)
    if stage == "project":      # restore only the rules after KiCad has overwritten them
        write_project(os.path.splitext(out)[0] + ".kicad_pro")
        write_dru(os.path.splitext(out)[0] + ".kicad_dru")
        print("rewrote project rules; board untouched")
        return
    project_lib = write_footprints()
    board = setup_board(out)
    write_dru(os.path.splitext(out)[0] + ".kicad_dru")
    add_outline(board)
    if stage == "setup":        # stack-up, rules, outline, keep-outs, every footprint; FIXED parts placed
        add_keepouts(board)
        fps, netinfo = place_all(board, comps, nets, project_lib, park=True)
        add_function_labels(board, fps)
        failed = check_setup(board, fps, comps, nets)
    elif stage != "rules":
        fps, netinfo = place_all(board, comps, nets, project_lib)
        add_function_labels(board, fps)
        add_review_layers(board)
        zones = add_planes(board, netinfo)
        if TRACE_FILE and stage == "route":
            from gridrouter.recorder import Recorder
            REC.append(Recorder(TRACE_FILE))
            trace_board(board, "placed")
        if stage == "route":
            frozen = lay_copper(board)          # BR-02-80: no router, no generator RF stitching
            prune(board, fps, frozen)
            report(board)
        art_bad = add_silk_art(board)          # BR-02-72: after the copper, so no copper item gets another ID
        place_labels(board, fps)
        readback_texts(fps)                     # BR-02-80
        board.BuildConnectivity()
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        failed = check_layout(board, fps, zones)
    pcbnew.SaveBoard(out, board)
    write_project(os.path.splitext(out)[0] + ".kicad_pro")
    patch_stackup(out)
    if stage == "route":
        run_drc(out)                            # KiCad pours the zones again and saves the board
        write_project(os.path.splitext(out)[0] + ".kicad_pro")
    print("wrote", out, os.path.getsize(out), "bytes, stage", stage)
    with open(out, encoding="utf-8") as f:     # BR-02-83: the stack-up as written (and as KiCad saved it)
        stack_bad = check_stackup(f.read())
    print("stack-up check:", "matches JLC04101H-7628 (DC-229)" if not stack_bad else "FAILED")
    for b_ in stack_bad:
        print("    ", b_)
    if stack_bad:
        sys.exit("stack-up check failed")
    if stage == "route":
        board = pcbnew.LoadBoard(out)           # as KiCad poured it
        failed = check_layout(board, {f.GetReference(): f for f in board.GetFootprints()}, list(board.Zones()), poured=True)
    if stage in ("place", "route"):
        silk_bad = art_bad + check_silk(board, {f.GetReference(): f for f in board.GetFootprints()})
        print("silk checks:", "all passed" if not silk_bad else "FAILED")
        for b_ in silk_bad:
            print("    ", b_)
        failed = list(failed) + silk_bad
    if REC:                                     # the board as KiCad poured it, after its DRC
        trace_board(board, "final")
        REC[0].close()
        print("trace written:", TRACE_FILE, os.path.getsize(TRACE_FILE), "bytes")
    if stage != "rules" and failed:
        sys.exit("layout checks failed")


if __name__ == "__main__":
    main()
