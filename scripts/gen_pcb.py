"""gen_pcb.py - build obd2_dongle.kicad_pcb from the schematic netlist.

Run with KiCad's own Python (it needs the pcbnew module; `python3 scripts/kicad_env.py`
prints where it is), or through build.py.  From the repository root:

    KPY scripts/gen_pcb.py hardware/obd2_dongle.net hardware/obd2_dongle.kicad_pcb [--stage rules|place|route|project]

Everything else it writes (footprint library, 3D models, fp-lib-table, rule file, project
file, DRC.json) goes into the folder of the board file.

Stages are cumulative: "rules" writes an empty 4-layer board with the JLCPCB
constraints, "place" adds the footprints, planes and outline, "route" (the
default) also routes every net.

This is the BENCH board: no enclosure, J1 is a 5-pin 2.54 mm header (battery,
ground, ground, CAN-L, CAN-H) in place of the J1962 plug, parts on the top side
only.  It is redone when the enclosure is chosen.  Re-run it for every change; do not hand-edit
the board, the next run overwrites it.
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
from drc_check import split_parity                      # noqa: E402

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
J1_FP = "J1_Bench_PinHeader_1x05_P2.54mm"
J1_PINS = ("16", "4", "5", "14", "6")       # battery, ground, ground, CAN-L, CAN-H

# JLCPCB limits (RULES), net-class widths and clearances, and the nets in each class are
# defined in project_settings.py, which also writes them to the .kicad_pro.
from project_settings import (RULES, CLEAR, CLEAR_PWR, TRACK, TRACK_PWR,  # noqa: E402,F401
                              VIA_DIA, VIA_DRILL, BUS_NETS, POWER_NETS, write_project)
import project_settings                                 # noqa: E402  title block
from qc_report import REVIEW_DATE                       # noqa: E402
PX = 3                          # extra router grid cells of clearance around those nets
# Functional blocks.  Each block is placed as a unit with its parts next to the pins they
# serve, and nets that stay inside one block are routed before any net that crosses the board.
MODULES = (
    ("power", "J1 F1 D1 D2 C2 L2 R3 C3 C4 U1 R4 R5 C5 R6 R7 C6 L1 C9 C10 C11 R8 R9 R10 C7 C8 R1 R2 C1"),
    ("can controller", "U4 C17 Y1 C18 R29 R30 R31 R28 R32 R33 R34 R38 R40 R41 R39 R42 U6 C20 R37"),
    ("can transceiver", "D8 U5 C19 R35 R36"),
    ("debug", "J2 R19 D7 R24 R25 R26 R27 R22 J3 R20 R21 R23"),
    ("mcu", "U2 C12 C13 R11 C14 U3 C16 R14 R12 SW1 R13 C15 D3 D4 D5 D6 R15 R16 R17 R18"),
)
MODULE_OF = {ref: k for k, (_, refs) in enumerate(MODULES) for ref in refs.split()}
# Routed straight after the power path, with one extra grid cell (0.1 mm) of spacing against crosstalk.
# CAN signal path: kept on the top layer, no vias (falls back to vias only if that fails).
NO_VIA_NETS = ("CANH", "CANL", "CAN_TXD", "CAN_TX", "CAN_RX")
DATA_NETS = ("SPI_SCK", "SPI_MOSI", "SPI_MISO", "SPI_CS", "Net-(U4-OSC1)", "Net-(Y1-OUT)",
             "CANH", "CANL", "CAN_TXD", "CAN_TX", "CAN_RX")
# Under the converter: no signal tracks on the bottom layer at all, and under the switch node
# (SW, bootstrap, inductor pad) no +3V3 plane and no bottom-layer fill, only the ground plane.
BUCK_AREA = (22.3, 0.0, 44.3, 11.4)
SW_AREA = (33.0, 0.5, 39.6, 5.1)
BW_, BH_ = 50.0, 36.0            # board size
SOLID_GND = ("U1", "C2", "C3", "C4", "C9", "C10", "D2", "D8", "J1", "J2", "J3", "U2")     # ground pads joined to the fill without thermal spokes
OUT_FILL = ((41.25, 1.15), (44.0, 1.15), (44.0, 5.0), (41.25, 5.0))    # +3V3 copper at the inductor, into the plane
# +3V3 copper joining both output capacitors, with a tab to R6 (keeps its via out of the routing channel below)
CAP_FILL = ((29.75, 8.35), (35.85, 8.35), (35.85, 10.85), (29.75, 10.85), (29.75, 10.75), (28.3, 10.75), (28.3, 9.85), (29.75, 9.85))
# Converter power ground (LM5163 datasheet 7.4.1 items 1, 4 and 6): input capacitors, output
# capacitors, GND pin and thermal pad share one top-layer island.  It meets the ground plane at one
# place only, the thermal vias under U1.  Signal grounds (feedback, on-time, enable) go straight to
# the plane with their own vias and never touch the island.
ISLAND = ((22.55, 0.5), (32.95, 0.5), (32.95, 6.5), (35.9, 6.5), (35.9, 8.0), (29.6, 8.0), (29.6, 2.15), (22.55, 2.15))
ISLAND_PADS = ("C3.2", "C4.2", "C9.2", "C10.2", "U1.1", "U1.9")
ZONE_PADS = ISLAND_PADS + ("C9.1", "C10.1", "L1.2", "R6.1")       # pads the router leaves to the zones
# router: nothing through the island or the +3V3 pieces
ISLAND_BLOCKS = ((22.3, 0.3, 29.6, 2.3), (29.6, 0.3, 33.0, 6.2), (29.4, 6.3, 36.1, 8.2),
                 (29.6, 8.2, 36.0, 11.0), (28.2, 9.7, 29.6, 10.9), (41.1, 1.0, 44.2, 5.15),
                 (37.5, 3.95, 39.7, 5.0))     # and no via in the strip under the inductor, below its switch-node pad
# the general top-layer ground fill stops short of the converter block
TOP_FILL = ((0.5, 0.5), (22.1, 0.5), (22.1, 5.2), (23.3, 5.2), (23.3, 11.45), (BW_ - 0.5, 11.45), (BW_ - 0.5, BH_ - 0.5), (0.5, BH_ - 0.5))
# Plane vias placed by hand: a second path from the output fill into the +3V3 plane, and the
# oscillator supply via between C18 and Y1 (the automatic one ended up 1.4 mm away on a thin track).
EXTRA_VIAS = (("+3V3", 43.6, 4.6), ("+3V3", 43.6, 3.3), ("+3V3", 43.6, 2.0), ("+3V3", 42.3, 4.55),      # at the inductor
              ("+3V3", 30.65, 8.75), ("+3V3", 31.65, 8.75), ("+3V3", 33.95, 8.75), ("+3V3", 34.95, 8.75),  # under C10 / C9
              ("GND", 39.3, 5.75),              # R9: feedback ground, the one place clear of R10 and of the inductor
              # D8: boxed in by J1, U5 and both bus wires, so its ground via is in the outer end of the
              # pad.  That is also the shortest path to the plane for an ESD clamp.
              ("GND", 7.1, 14.7),
              ("+3V3", 11.6, 25.1))                                                                       # C18 / Y1
PLANES = {"GND": pcbnew.In1_Cu, "+3V3": pcbnew.In2_Cu}

# JLC04161H-7628 (jlcpcb.com/impedance): thickness mm, Er
STACKUP = [("F.Cu", 0.035), ("prepreg 7628", 0.2104, 4.4), ("In1.Cu", 0.0152),
           ("core", 1.065, 4.6), ("In2.Cu", 0.0152), ("prepreg 7628", 0.2104, 4.4),
           ("B.Cu", 0.035)]

# ---------------------------------------------------------------------------
# Board outline and placement (mm, origin = top-left corner of the board).
# x runs along the plug axis: J1 edge pads at x = 0, antenna at the far end.
# ---------------------------------------------------------------------------
OX, OY = 100.0, 80.0            # where the board sits on the KiCad page
BW, BH = BW_, BH_
ANT_X = 44.3                    # from here to the right edge: under and beside the antenna, no copper
PLACE = {}                      # ref: (x, y, rotation degrees)
DIR = {"L": 0, "D": 90, "R": 180, "U": 270}     # where pad 1 of a two-pad part points


def P(ref, x, y, rot=0):
    PLACE[ref] = (x, y, DIR.get(rot, rot))


P("J1", 2.0, 5.0)               # bench header: pin 16 at the top, then 4, 5, 14, 6
P("U2", 40.5, 19.1, 270)        # ESP32 module, antenna at the right-hand edge.  Its upper pin row is
                                # 2.2 mm below the converter parts: room for three tracks on the top layer
# --- battery input along the top edge: fuse, TVS, reverse diode, EMI filter
P("F1", 4.2, 1.6, "L")
P("D1", 10.9, 2.1, "R")
P("D2", 9.0, 7.6, "L")
P("C2", 15.45, 2.2, "U")
P("L2", 18.2, 2.1, "L")
P("R3", 21.2, 3.0, "U")
# --- battery sense divider
P("R1", 15.6, 6.6, "U")
P("R2", 15.6, 10.4, "U")
P("C1", 17.2, 10.4, "U")
# --- buck converter (LM5163 datasheet 7.4): input caps at VIN / GND, RON resistor at
#     its pin, bootstrap cap at BST / SW, inductor next to SW, feedback parts at FB
P("C3", 24.1, 2.75, "D")
P("C4", 26.6, 2.33, "D")
P("U1", 31.3, 3.6)
P("R4", 24.9, 6.3, "L")
P("R5", 24.9, 8.4, "R")
P("C5", 24.9, 10.0, "R")
P("R6", 27.95, 10.3, "R")
P("R7", 28.6, 7.95, "U")         # on-time resistor straight below its pin
P("C6", 35.9, 2.33, "D")
P("L1", 40.4, 2.6, "L")
# output capacitors directly below U1, ground pads up against the thermal pad: with the input
# capacitors they share one top-layer ground island (see ISLAND)
P("C10", 31.15, 8.75, "D")
P("C9", 34.45, 8.75, "D")
# feedback divider and ripple network in one column right of the FB pin, switch-node resistor beyond
# R9 (ground end) on top: the +3V3 via of R8 must not land under the switch node, where there is no +3V3 plane
P("R9", 37.65, 5.75, "L")
P("R8", 37.65, 7.35, "R")
P("C8", 37.65, 8.95, "R")
P("R10", 41.1, 7.3, "U")         # 1206: leaves room for the ground via of R9 beside its pad
P("C7", 43.1, 8.0, "U")
P("C13", 41.3, 10.55, "L")
# --- CAN transceiver next to the header
P("D8", 5.8, 14.7)
P("U5", 11.5, 14.7, 180)
P("C19", 16.6, 14.7, "U")
P("R35", 12.5, 18.3, "R")
# --- reset supervisor and EN
P("U3", 19.6, 7.3)
P("C16", 22.5, 9.2, "U")
P("R14", 19.6, 10.2, "L")
P("R11", 21.6, 16.17, "R")
P("C14", 22.8, 13.6, "D")
# --- CAN controller, clock, transmit gate
P("U4", 23.3, 21.6)
P("C17", 25.65, 15.45, "D")
P("U6", 16.2, 18.9, 180)
P("C20", 12.9, 21.6, "R")
P("R42", 16.4, 21.6, "L")
P("R39", 16.4, 23.2, "L")
P("Y1", 13.8, 25.9)
P("C18", 10.55, 25.9, "D")      # 1 mm from Y1: the +3V3 via goes between the two pads
P("R30", 17.4, 24.85, "R")
P("R31", 17.4, 26.4, "L")
P("R29", 13.1, 28.4, "L")
# --- JTAG header and its series resistors
P("J2", 3.6, 21.0)
P("R19", 4.0, 18.6, "R")
P("D7", 7.5, 18.6, "L")
P("R25", 8.3, 20.5, "R")
P("R24", 8.3, 22.06, "R")
P("R26", 8.3, 24.6, "R")
P("R22", 8.3, 26.16, "R")
P("R27", 11.4, 23.2, "L")
# --- PAIR button
P("SW1", 4.2, 33.6)
P("C15", 9.0, 34.6, "L")
P("R13", 9.0, 32.9, "R")
# --- UART header
P("J3", 42.1, 33.9, 270)
P("R20", 41.9, 29.0, "U")
P("R21", 40.3, 29.0, "U")
P("R23", 34.7, 33.6, "U")
P("R12", 29.1, 34.4, "L")
# --- LEDs
P("D4", 20.0, 12.9, "R")
P("R16", 20.0, 14.55, "R")
P("R15", 29.1, 28.9, "L")
P("D3", 32.2, 28.9, "R")
P("R18", 29.1, 30.65, "L")
P("D6", 32.2, 30.65, "R")
P("R17", 25.8, 13.0, "L")       # Bluetooth LED beside its module pin (13)
P("D5", 28.9, 13.0, "R")
# --- pull-ups / pull-downs and spare decoupling
P("R36", 5.8, 11.95, "R")
P("R37", 17.0, 29.6, "D")
P("R34", 18.6, 29.6, "D")
P("R40", 23.4, 29.6, "U")
P("R41", 25.0, 29.6, "U")
P("R28", 21.8, 29.6, "U")
P("R32", 20.2, 29.6, "U")
P("R33", 28.3, 17.3, "D")
P("R38", 26.6, 29.6, "D")
P("C11", 18.9, 33.9, "U")
P("C12", 17.0, 33.9, "U")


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
    """Simple block models for the three parts KiCad ships none for."""
    d = os.path.join(HW, MODEL_DIR)
    os.makedirs(d, exist_ok=True)
    head = "#VRML V2.0 utf8\n# block model written by gen_pcb.py, not a manufacturer model\n"
    out = [head, _box(GREEN, -6.6, 6.6, -9.5, 9.5, 0.0, 0.8),             # module board
           _box(METAL, -5.9, 5.9, -3.7, 9.0, 0.8, 2.4)]                    # shield can
    write_text(os.path.join(d, "ESP32-MINI-1.wrl"), "".join(out))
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
}
U2_NAME, L1_NAME, L2_NAME = "ESP32-MINI-1", "L_TaiTech_TMPC0402HP", "L_Murata_LQH3NPN"


# ---------------------------------------------------------------------------
# Project footprints
# ---------------------------------------------------------------------------
def _smd(num, x, y, w, h, layers='"F.Cu" "F.Mask" "F.Paste"'):
    return (f'\t(pad "{num}" smd roundrect\n\t\t(at {x:g} {y:g})\n\t\t(size {w:g} {h:g})\n'
            f'\t\t(layers {layers})\n\t\t(roundrect_rratio 0.1)\n\t)\n')


def _via_pad(num, x, y):
    return (f'\t(pad "{num}" thru_hole circle\n\t\t(at {x:g} {y:g})\n\t\t(size 0.6 0.6)\n\t\t(drill 0.3)\n'
            '\t\t(layers "*.Cu")\n\t\t(remove_unused_layers no)\n\t)\n')


def _rect(layer, x0, y0, x1, y1, w=0.05):
    return (f'\t(fp_rect\n\t\t(start {x0:g} {y0:g})\n\t\t(end {x1:g} {y1:g})\n\t\t(stroke\n\t\t\t(width {w:g})\n'
            f'\t\t\t(type solid)\n\t\t)\n\t\t(fill no)\n\t\t(layer "{layer}")\n\t)\n')


def _footprint(lib, name, descr, value, body, court, pads, silk=""):
    """body / court: (x0, y0, x1, y1).  Reference above the part, value on the fab layer."""
    text = ('\t(property "{k}" "{v}"\n\t\t(at 0 {y:g} 0)\n\t\t(layer "{layer}")\n'
            '\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)\n')
    s = (f'(footprint "{name}"\n\t(version 20260206)\n\t(generator "gen_pcb")\n\t(layer "F.Cu")\n'
         f'\t(descr "{descr}")\n'
         + text.format(k="Reference", v="REF**", y=court[1] - 1, layer="F.SilkS")
         + text.format(k="Value", v=value, y=court[3] + 1, layer="F.Fab")
         + '\t(attr smd)\n' + _rect("F.CrtYd", *court) + _rect("F.Fab", *body, w=0.1) + silk + "".join(pads)
         + '\t(model "${KIPRJMOD}/%s/%s.wrl"\n\t\t(offset\n\t\t\t(xyz 0 0 0)\n\t\t)\n'
           '\t\t(scale\n\t\t\t(xyz 1 1 1)\n\t\t)\n\t\t(rotate\n\t\t\t(xyz 0 0 0)\n\t\t)\n\t)\n' % (MODEL_DIR, name)
         + ")\n")
    write_text(os.path.join(lib, name + ".kicad_mod"), s)


def write_footprints():
    """The four footprints KiCad does not ship: bench header J1, module U2, inductors L1 and L2."""
    lib = os.path.join(HW, f"{PROJECT_LIB}.pretty")
    os.makedirs(lib, exist_ok=True)
    for old in ("J1962_Plug_Straddle_PLACEHOLDER", "ESP32-WROOM-32E_KeepoutOneSide"):   # earlier generator output
        if os.path.exists(os.path.join(lib, old + ".kicad_mod")):
            os.remove(os.path.join(lib, old + ".kicad_mod"))
    write_models()
    # --- U2: ESP32-MINI-1 datasheet v1.8 figure 14.  Origin = centre of the 13.2 x 19.0 mm
    #     module, antenna towards -y.  The pad field is centred 2.7 mm below the origin.
    cy = 2.7
    pads = []
    for k in range(13):                                 # pins 1-13 down the left side
        pads.append(_smd(1 + k, -5.9, cy - 4.8 + 0.8 * k, 0.8, 0.4))
    for k in range(14):                                 # pins 14-27 along the bottom
        pads.append(_smd(14 + k, -5.2 + 0.8 * k, cy + 6.05, 0.4, 0.8))
    for k in range(13):                                 # pins 28-40 up the right side
        pads.append(_smd(28 + k, 5.9, cy + 4.8 - 0.8 * k, 0.8, 0.4))
    for k in range(14):                                 # pins 41-54 along the top, right to left
        pads.append(_smd(41 + k, 5.2 - 0.8 * k, cy - 6.05, 0.4, 0.8))
    pads.append(_smd(55, 0, cy, 4.0, 4.0, '"F.Cu"'))    # copper under the nine ground lands
    for dx in (-1.5, 0, 1.5):
        for dy in (-1.5, 0, 1.5):
            pads.append(_smd(55, dx, cy + dy, 1.0, 1.0))
    for dx in (-0.75, 0.75):
        for dy in (-0.75, 0.75):
            pads.append(_via_pad(55, dx, cy + dy))      # ground vias between the lands
    silk = ('\t(fp_circle\n\t\t(center -7.1 -2.1)\n\t\t(end -6.95 -2.1)\n\t\t(stroke\n\t\t\t(width 0.2)\n'
            '\t\t\t(type solid)\n\t\t)\n\t\t(fill yes)\n\t\t(layer "F.SilkS")\n\t)\n'
            + _rect("F.SilkS", -6.4, -9.1, 6.4, -4.2, w=0.12))
    _footprint(lib, U2_NAME, "ESP32-MINI-1 module, 13.2 x 19.0 mm, land pattern from datasheet v1.8 figure 14",
               "ESP32-MINI-1", (-6.6, -9.5, 6.6, 9.5), (-6.85, -9.75, 6.85, 9.75), pads, silk)
    # --- L1: TAI-TECH TMPC0402HP, recommended pattern L 5.2, G 2.2, H 2.4
    _footprint(lib, L1_NAME, "TAI-TECH TMPC0402HP inductor, 4.45 x 4.06 x 1.8 mm, datasheet land pattern",
               "TMPC0402HP", (-2.225, -2.03, 2.225, 2.03), (-2.85, -2.3, 2.85, 2.3),
               [_smd(1, -1.85, 0, 1.5, 2.4), _smd(2, 1.85, 0, 1.5, 2.4)])
    # --- L2: Murata LQH3NPN, land 3.0 overall, 1.4 gap, 2.7 high
    _footprint(lib, L2_NAME, "Murata LQH3NPN inductor, 3.0 x 3.0 x 1.4 mm, datasheet land pattern",
               "LQH3NPN", (-1.5, -1.5, 1.5, 1.5), (-1.75, -1.75, 1.75, 1.75),
               [_smd(1, -1.1, 0, 0.8, 2.7), _smd(2, 1.1, 0, 0.8, 2.7)])
    # --- J1 (saved last: the library folder must already hold a footprint): library 1x05 2.54 mm header, pads renumbered to the J1962 pins they carry
    fp = pcbnew.FootprintLoad(os.path.join(FP_ROOT, "Connector_PinHeader_2.54mm.pretty"),
                              "PinHeader_1x05_P2.54mm_Vertical")
    pads = sorted(fp.Pads(), key=lambda q: q.GetPosition().y)
    assert len(pads) == len(J1_PINS)
    for pad, num in zip(pads, J1_PINS):
        pad.SetNumber(num)
    fp.SetFPID(pcbnew.LIB_ID(PROJECT_LIB, J1_FP))
    pcbnew.FootprintSave(lib, fp)
    write_text(os.path.join(HW, "fp-lib-table"),
               '(fp_lib_table\n\t(version 7)\n\t(lib (name "%s")(type "KiCad")'
               '(uri "${KIPRJMOD}/%s.pretty")(options "")(descr "project footprints"))\n)\n'
               % (PROJECT_LIB, PROJECT_LIB))
    return lib


def pt(x, y):
    return pcbnew.VECTOR2I(MM(OX + x), MM(OY + y))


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
    bds.m_SilkClearance = MM(RULES["silk_clearance"])
    bds.m_MinSilkTextHeight = MM(RULES["silk_height"])
    bds.m_MinSilkTextThickness = MM(RULES["silk_thickness"])
    bds.SetBoardThickness(MM(1.6))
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
    pw.SetViaDiameter(MM(VIA_DIA))
    pw.SetViaDrill(MM(VIA_DRILL))
    ns.SetNetclass("Power", pw)
    for n in POWER_NETS:
        ns.SetNetclassPatternAssignment(n, "Power")
    bus = pcbnew.NETCLASS("CAN bus")
    bus.SetClearance(MM(CLEAR_PWR))
    bus.SetTrackWidth(MM(TRACK))
    bus.SetViaDiameter(MM(VIA_DIA))
    bus.SetViaDrill(MM(VIA_DRILL))
    ns.SetNetclass("CAN bus", bus)
    for n in BUS_NETS:
        ns.SetNetclassPatternAssignment(n, "CAN bus")
    return board


def write_dru(path):
    """Custom rules: the same JLCPCB limits again, independent of the project file."""
    r = RULES
    write_text(path, f"""(version 1)
# JLCPCB 4-layer, 1 oz outer copper (jlcpcb.com/capabilities/pcb-capabilities, read 2026-11-20).
# Written by gen_pcb.py - edit RULES in project_settings.py, not here.
(rule "JLC track width"
	(condition "A.Type == 'track'")
	(constraint track_width (min {r['track']}mm)))
(rule "JLC copper clearance"
	(constraint clearance (min {r['clearance']}mm)))
(rule "JLC via size"
	(condition "A.Type == 'via'")
	(constraint via_diameter (min {r['via_dia']}mm))
	(constraint hole_size (min {r['via_drill']}mm))
	(constraint annular_width (min {r['annular']}mm)))
(rule "JLC hole to hole"
	(constraint hole_to_hole (min {r['hole_to_hole']}mm)))
(rule "JLC via hole to copper"
	(condition "A.Type == 'via'")
	(constraint hole_clearance (min {r['hole_clearance']}mm)))
(rule "JLC plated component hole to copper"
	(condition "A.Type == 'pad' && A.Pad_Type == 'Through-hole'")
	(constraint hole_clearance (min 0.28mm)))
(rule "JLC copper to board edge"
	(constraint edge_clearance (min {r['edge']}mm)))
(rule "JLC silkscreen"
	(layer outer)
	(condition "A.Type == 'text'")
	(constraint text_height (min {r['silk_height']}mm))
	(constraint text_thickness (min {r['silk_thickness']}mm)))
(rule "JLC plated component hole annular ring"
	(condition "A.Type == 'pad' && A.Pad_Type == 'Through-hole'")
	(constraint annular_width (min {r['pth_annular']}mm)))

# ---- Design rules of this board (not factory limits) ----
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

# CAN: the bus wires keep {CLEAR_PWR} mm from everything (net class "CAN bus") and never change layer;
# the logic-side CAN signals should not either (the router may only give way on CAN_RX).
(rule "CAN bus wires without vias"
	(condition "A.NetName == '/CANH' || A.NetName == '/CANL'")
	(constraint via_count (max 0)))
(rule "CAN logic signals without vias"
	(severity warning)
	(condition "A.NetName == '/CAN_TX' || A.NetName == '/CAN_TXD' || A.NetName == '/CAN_RX'")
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
(rule "Converter: enable divider and ripple network"
	(condition "A.NetName == '/UVLO' || A.NetName == 'Net-(C7-Pad2)'")
	(constraint length (max 12mm))
	(constraint via_count (max 0)))
(rule "Converter: feedback away from switch node and bootstrap"
	(condition "A.NetName == '/FB' && (B.NetName == '/SW' || B.NetName == 'Net-(U1-BST)')")
	(constraint clearance (min 1.5mm)))
(rule "Converter: only its own nets under the inductor"
	(condition "A.Type == 'track' && A.intersectsCourtyard('L1') && A.NetName != '/SW' && A.NetName != '+3V3'")
	(constraint disallow track))

# Fast digital nets
(rule "SPI length"
	(condition "A.NetName == '/SPI_*'")
	(constraint length (max 40mm)))
(rule "40 MHz clock length"
	(condition "A.NetName == 'Net-(U4-OSC1)' || A.NetName == 'Net-(Y1-OUT)'")
	(constraint length (max 6mm)))
""")


def patch_stackup(path):
    """Write the JLC04161H-7628 stackup into the saved board file."""
    with open(path, encoding="utf-8") as f:
        s = f.read()
    lay = ['\t\t(stackup']
    lay.append('\t\t\t(layer "F.SilkS"\n\t\t\t\t(type "Top Silk Screen")\n\t\t\t)')
    lay.append('\t\t\t(layer "F.Paste"\n\t\t\t\t(type "Top Solder Paste")\n\t\t\t)')
    lay.append('\t\t\t(layer "F.Mask"\n\t\t\t\t(type "Top Solder Mask")\n\t\t\t\t(thickness 0.01)\n\t\t\t)')
    d = 0
    for item in STACKUP:
        if len(item) == 2:
            lay.append(f'\t\t\t(layer "{item[0]}"\n\t\t\t\t(type "copper")\n\t\t\t\t(thickness {item[1]})\n\t\t\t)')
        else:
            d += 1
            kind = "core" if item[0] == "core" else "prepreg"
            lay.append(f'\t\t\t(layer "dielectric {d}"\n\t\t\t\t(type "{kind}")\n\t\t\t\t(thickness {item[1]})\n'
                       f'\t\t\t\t(material "FR4")\n\t\t\t\t(epsilon_r {item[2]})\n\t\t\t\t(loss_tangent 0.02)\n\t\t\t)')
    lay.append('\t\t\t(layer "B.Mask"\n\t\t\t\t(type "Bottom Solder Mask")\n\t\t\t\t(thickness 0.01)\n\t\t\t)')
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
    r = pcbnew.PCB_SHAPE(board)
    r.SetShape(pcbnew.SHAPE_T_RECT)
    r.SetStart(pt(0, 0))
    r.SetEnd(pt(BW, BH))
    r.SetLayer(pcbnew.Edge_Cuts)
    r.SetWidth(MM(0.1))
    board.Add(r)


def place_all(board, comps, nets, project_lib):
    netinfo = {}
    for name in nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    padnet = {(ref, pin): name for name, nodes in nets.items() for ref, pin in nodes}
    fps = {}
    missing = [r for r in comps if r not in PLACE]
    assert not missing, f"no placement for {missing}"
    for ref, c in sorted(comps.items()):
        lib, name = c["footprint"].split(":")
        libdir = project_lib if lib == PROJECT_LIB else os.path.join(FP_ROOT, lib + ".pretty")
        fp = pcbnew.FootprintLoad(libdir, name)
        assert fp, c["footprint"]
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
            fp.SetField(k, c[k])
        for f in fp.GetFields():
            if f.GetName() in ("Datasheet", "Description") + FIELDS:
                f.SetVisible(False)
        x, y, rot = PLACE[ref]
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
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


def add_planes(board, netinfo):
    zones = []
    for name, layer in PLANES.items():
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(netinfo[name])
        z.SetZoneName(name + " plane")
        o = z.Outline()
        o.NewOutline()
        e = 0.5                             # plane pull-back from the routed edge
        for x, y in ((e, e), (BW - e, e), (BW - e, BH - e), (e, BH - e)):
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
        o.NewOutline()
        for x, y in (TOP_FILL if layer == pcbnew.F_Cu else
                     ((0.5, 0.5), (BW - 0.5, 0.5), (BW - 0.5, BH - 0.5), (0.5, BH - 0.5))):
            o.Append(MM(OX + x), MM(OY + y))
        z.SetLocalClearance(MM(0.25))
        z.SetMinThickness(MM(0.25))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        board.Add(z)
        zones.append(z)
    # converter copper on the top layer: the power-ground island, and +3V3 at the inductor and
    # at the output capacitors (each +3V3 piece has its own vias into the +3V3 plane)
    for net, title, outline in (("GND", "converter power ground (single point: U1 thermal vias)", ISLAND),
                                ("+3V3", "+3V3 at the inductor", OUT_FILL),
                                ("+3V3", "+3V3 at the output capacitors", CAP_FILL)):
        z = pcbnew.ZONE(board)
        z.SetLayer(pcbnew.F_Cu)
        z.SetNet(netinfo[net])
        z.SetZoneName(title)
        z.SetAssignedPriority(1)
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
    o = z.Outline()
    o.NewOutline()
    x0, y0, x1, y1 = BUCK_AREA
    e = 0.3                                 # the router keeps track centres out of BUCK_AREA; the copper edge may reach it
    for x, y in ((x0 + e, y0 + e), (x1 - e, y0 + e), (x1 - e, y1 - e), (x0 + e, y1 - e)):
        o.Append(MM(OX + x), MM(OY + y))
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
    # nothing in copper under or beside the antenna, on any layer
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetLayerSet(pcbnew.LSET.AllCuMask())
    z.SetZoneName("antenna keep-out")
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    o = z.Outline()
    o.NewOutline()
    for x, y in ((ANT_X, -0.5), (BW + 0.5, -0.5), (BW + 0.5, BH + 0.5), (ANT_X, BH + 0.5)):
        o.Append(MM(OX + x), MM(OY + y))
    board.Add(z)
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


def make_router():
    """The router (../router, C core) with this board's grid, spacings and costs."""
    return gridrouter.Router(
        NX, NY, G, strict=STRICT,             # strict: 4 directions only
        wrong_way=WRONG_WAY, diagonal=DIAGONAL,
        via_cost=VIA_COST, rip_cost=150, max_rips=MAX_RIPS, bend_45=12, bend_90=40,
        track=TRACK, track_wide=TRACK_PWR,
        r_track=(3, 5), r_wide=(5, 7), r_via=(5, 7), r_via_space=8,
        pad_clear=(0.30, 0.50), pad_novia=VIA_DIA / 2 + 0.1,
        edge_margin=(RULES["edge"] + 0.15, RULES["edge"] + 0.35))


def route_all(board, fps, nets, netinfo):
    t0 = time.time()
    r = make_router()
    r.skip_joined_stubs = True
    codes ={name: k + 1 for k, name in enumerate(sorted(nets))}
    names = {v: k for k, v in codes.items()}
    padnet = {(ref, pin): name for name, nodes in nets.items() for ref, pin in nodes}
    free = len(codes) + 1
    pads_of = {}
    r.block_rect(ANT_X - 0.2, 0, BW, BH)    # antenna keep-out
    for ref, fp in fps.items():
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
            if name:
                if len(layers) == 1 and pad.GetNumber() in th_numbers and name in PLANES:
                    continue                # land that sits on its own plane vias (U1 pad, U2 centre)
                if f"{ref}.{pad.GetNumber()}" in ZONE_PADS:
                    continue                # joined by converter copper (zone), no stub and no via of its own
                pads_of.setdefault(name, []).append(
                    [cx, cy, layers, (x0, y0, x1, y1), f"{ref}.{pad.GetNumber()}"])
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
    # 0. fine-pitch ICs: every signal pin gets a short straight escape so that
    #    nothing routed later can wall it in
    for name, pads in pads_of.items():
        if name in PLANES or name in POWER_NETS:
            continue
        net = codes[name]
        for p in pads:
            ref = p[4].split(".")[0]
            if ref not in FINE_PITCH or not p[3] or len(pads) < 2 or name.lstrip("/") in NO_VIA_NETS:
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
            if (sx, sy) == (0, -1):
                sy = 1
            odd = int(round((p[1] if sx else p[0]) / 0.8)) % 2
            n += 1 if odd else 10
            i0, j0 = int(round(p[0] / G)), int(round(p[1] / G))
            path = [(0, (j0 + k * sy) * NX + i0 + k * sx) for k in range(n + 1)]
            end = path[-1][1]
            if path[0] in p[3] and all(r.T[0][idx] in (0, net) for _, idx in path) and r.via_ok(end, net):
                r.commit(net, path, False, False, end_via=True)
                p[3] = list(p[3]) + path + [(1, end)]
            else:
                print("no fan-out for", p[4])
    for name, x, y in EXTRA_VIAS:
        r.add_via(codes[name], int(round(x / G)), int(round(y / G)), 0)
    for x0, y0, x1, y1 in ISLAND_BLOCKS:    # converter copper: no track and no via through it
        r.block_rect(x0, y0, x1, y1)
    def widen(name):
        """The router's extra clearance keeps later nets away from a battery-side or CAN bus track.
        This does the other half: copper of other nets that is already there is grown by PX cells
        (free cells near it are blocked) while such a net is laid.  Returns the cells to free again."""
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
        for grid in (r.T[0], r.T[1], r.W[0], r.W[1]):
            rows = [grid[j * NX + i0:j * NX + i1 + 1] for j in range(j0, j1 + 1)]
            near = []
            for row in rows:                    # along the row
                f = [v != 0 and v != net for v in row]
                near.append([any(f[max(0, i - PX):i + PX + 1]) for i in range(w)] if any(f) else None)
            for j in range(h):                  # then down the columns
                band = [n for n in near[max(0, j - PX):j + PX + 1] if n is not None]
                if not band:
                    continue
                row, base = rows[j], (j0 + j) * NX + i0
                for i in range(w):
                    # free cells, and the clearance ring of the net's own pads (not the pads themselves)
                    if (row[i] == 0 or row[i] == net) and any(n[i] for n in band) \
                            and not (row[i] == net and on_pad(i0 + i, j0 + j)):
                        grid[base + i] = BLOCK
                        changed.append((grid, base + i, row[i]))
        return changed

    def unwiden(changed):
        for grid, idx, was in changed:
            if grid[idx] == BLOCK:
                grid[idx] = was

    # 0b. CAN bus wires first of all, on the top layer and with no via, so that the plane vias
    #     placed next keep their distance from them.  They are fixed from here on.
    for name in BUS_NETS:
        grown = widen(name)
        saved = bytes(r.novia)
        ctypes.memset(r.novia, 2, NC)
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
    # 1. GND / +3V3: every SMD pad gets a short stub and a via into its plane
    for name in PLANES:
        net = codes[name]
        # hand-placed vias that pads may link to (not the ones inside the converter's own copper)
        joined = {(0, int(round(y / G)) * NX + int(round(x / G))) for n, x, y in EXTRA_VIAS if n == name
                  and not any(a <= x <= c and b <= y <= d for a, b, c, d in ISLAND_BLOCKS)}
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
    todo = [n for n in pads_of if n not in PLANES and n not in POWER_NETS and n not in BUS_NETS and len(pads_of[n]) > 1]
    order = lambda n: (n not in data, -span(n))       # data lines first, then longest first
    queue = [n for n in POWER_NETS if n in pads_of]
    for k in range(len(MODULES)):                       # 1. inside each block, power supply first
        queue += sorted((n for n in todo if block(n) == k), key=order)
    queue += sorted((n for n in todo if block(n) is None), key=order)      # 2. across the board
    print("routing order:", len(POWER_NETS), "battery-side,", sum(block(n) is not None for n in todo),
          "inside a block,", sum(block(n) is None for n in todo), "across the board")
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
        grown = widen(name) if extra == PX else []
        # a net that stays inside its block (feedback, crystal, ...) is never locked out by one
        # that crosses the board: the long net is the one that has to go round
        local = block(name) is not None
        marked = protect([v for (n, v), k in feud.items() if n == name and k >= 2
                          and not (local and block(v) is None)])
        top_only = (name.lstrip("/") in NO_VIA_NETS and name not in via_allowed) if novia is None else novia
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
            again = sorted({f[0] for f in r.failed if f[0] in pads_of})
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

    settle()
    # Clean-up: with every net in place, lift each one and lay it again on the cheapest path
    # the finished board offers, without ripping anything else.  A net that cannot be put
    # back that way (rare) goes through settle() with ripping allowed.
    for _ in range(int(os.environ.get("GEN_PCB_POLISH", "3"))):
        if r.failed:
            break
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
    print(f"routed: {n_seg} segments, {n_via} vias, {r.rips} rip-ups, {time.time() - t0:.0f} s")
    if r.failed:
        print("FAILED:", r.failed)
        print("  ties:", {k: v for k, v in feud.items() if k[0] in {f[0] for f in r.failed} and v >= 2})
    return r


def prune(board, fps):
    """Remove what the router left unused: fan-out vias that carry copper on one side only,
    +3V3 vias under the switch node (no plane there), and the dead-end stubs that leaves."""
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
                q = v.GetPosition()
                x, y = pcbnew.ToMM(q.x) - OX, pcbnew.ToMM(q.y) - OY
                if name in PLANES:
                    if name == "+3V3" and SW_AREA[0] <= x <= SW_AREA[2] and SW_AREA[1] <= y <= SW_AREA[3]:
                        dead.append(v)
                    continue
                sides = [any(t.GetLayer() == layer and on_segment(t, q) for t in tracks.get(name, []))
                         or any(pd.IsOnLayer(layer) and pd.HitTest(q) for pd in pads.get(name, []))
                         for layer in (pcbnew.F_Cu, pcbnew.B_Cu)]
                if not all(sides):
                    dead.append(v)
        gone = {(v.GetNetname(), v.GetPosition().x, v.GetPosition().y) for v in dead}
        for name, ts in tracks.items():
            for t in ts:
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


def check_layout(board, fps, zones):
    """Things KiCad's rule check cannot express.  Returns a list of failures."""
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
        if k != 1 and (z.GetZoneName().endswith("plane") or z.GetAssignedPriority() == 1):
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
    print("layout checks:", "all passed" if not bad else "FAILED")
    for b in bad:
        print("    ", b)
    return bad


REPORT_NETS = ("SPI_SCK", "SPI_MOSI", "SPI_MISO", "SPI_CS", "Net-(U4-OSC1)", "CANH", "CANL", "CAN_TX", "CAN_RX",
               "CAN_INT", "CAN_INT1", "SW", "VIN", "FB", "EN")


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
SILK_W, SILK_H, SILK_T = 0.7, 0.8, 0.15
LABEL_GAPS = (0.2, 0.5, 0.8)    # label to its own part: touching, or one / two steps out when that is taken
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
                silk.append(bb(g, 0.25))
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
    vias = [bb(t, 0.05) for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    antenna = [bb(z) for fp in fps.values() for z in fp.Zones() if z.GetIsRuleArea()]
    area = lambda r: (body[r][2] - body[r][0]) * (body[r][3] - body[r][1])

    def attempt(order):
        placed, chosen, hidden = [], {}, []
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
                if box[0] < 0.4 or box[1] < 0.4 or box[2] > BW - 0.4 or box[3] > BH - 0.4:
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
                n_via = sum(hit(box, v) for v in vias)
                cost = pref + 1.5 * n_via - 0.1 * min(min(others), 1.5)
                if best is None or cost < best[0]:
                    best = (cost, tx, ty, rot, box, n_via, min(others))
            if best is None:
                hidden.append(ref)
            else:
                box = best[4]
                placed.append((box[0] - 0.35, box[1] - 0.2, box[2] + 0.35, box[3] + 0.2) if best[3] == 0 else
                              (box[0] - 0.2, box[1] - 0.35, box[2] + 0.2, box[3] + 0.35))   # two labels end to end must not read as one
                chosen[ref] = best[1:]
        return chosen, hidden

    # The order decides who gets a contested spot, so several are tried and the best kept:
    # most labels placed, ICs and connectors counting double.
    small = sorted(fps, key=area)               # small parts have the fewest choices
    key_parts = [r for r in small if r[0] in "UJ" or r.startswith("SW")]
    orders = [small, small[::-1], key_parts + [r for r in small if r not in key_parts]]
    for seed in (1, 2, 3):
        mixed = list(small)
        random.Random(seed).shuffle(mixed)
        orders.append(key_parts + [r for r in mixed if r not in key_parts])
    score = lambda res: len(res[0]) + sum(r in res[0] for r in key_parts)
    picked, hidden = max((attempt(o) for o in orders), key=score)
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
    off = [r for r, b in real.items() if b[0] < 0.3 or b[1] < 0.3 or b[2] > BW - 0.3 or b[3] > BH - 0.3]
    unclear = [r for r, b in real.items() if area(r) <= 30
               and min(gap(b, o) for r2, o in body.items() if r2 != r) < gap(b, body[r]) + 0.1]
    print(f"silk labels: {SILK_H} mm high, {len(chosen)} of {len(fps)} placed; "
          f"{sum(c[1] == 90 for c in chosen.values())} rotated, {sum(c[2] > 0 for c in chosen.values())} over a via, "
          f"nearest neighbouring part {min(c[3] for c in chosen.values()):.2f} mm")
    print(f"  scan: on a pad {on_pad}, overlapping {clash}, off the board {off}, ambiguous {unclear}")
    print(f"  fab layer only (no clear position): {sorted(hidden)}")


# ---------------------------------------------------------------------------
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
    comps, nets = read_netlist(netlist)
    global POWER_NETS
    global BUS_NETS
    POWER_NETS = tuple(n for n in nets if n.lstrip("/") in POWER_NETS)
    assert len(POWER_NETS) == 7, POWER_NETS
    BUS_NETS = tuple(n for n in nets if n.lstrip("/") in BUS_NETS)
    assert len(BUS_NETS) == 2, BUS_NETS
    if stage == "project":      # restore only the rules after KiCad has overwritten them
        write_project(os.path.splitext(out)[0] + ".kicad_pro")
        write_dru(os.path.splitext(out)[0] + ".kicad_dru")
        print("rewrote project rules; board untouched")
        return
    project_lib = write_footprints()
    board = setup_board(out)
    write_dru(os.path.splitext(out)[0] + ".kicad_dru")
    add_outline(board)
    if stage != "rules":
        fps, netinfo = place_all(board, comps, nets, project_lib)
        zones = add_planes(board, netinfo)
        if stage == "route":
            route_all(board, fps, nets, netinfo)
            prune(board, fps)
            report(board)
        place_labels(board, fps)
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
    if stage == "route":
        board = pcbnew.LoadBoard(out)           # as KiCad poured it
        failed = check_layout(board, {f.GetReference(): f for f in board.GetFootprints()}, list(board.Zones()))
    if stage != "rules" and failed:
        sys.exit("layout checks failed")


main()
