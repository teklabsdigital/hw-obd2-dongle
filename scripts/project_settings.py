"""project_settings.py - what this project puts in obd2_dongle.kicad_pro.

The .kicad_pro is generated like everything else: gen_obd.py writes it before ERC and the
netlist export (KiCad only loads the project symbol and footprint tables, the ERC rules and
the net classes when this file exists), and gen_pcb.py writes it again after saving the board,
because pcbnew rewrites the file with its own copy of the settings.

The build owns the whole file.  write_project() ignores what is on disk and writes
kicad_pro_defaults.json (everything KiCad keeps in the file that this project does not set:
editor defaults, BOM dialog settings, board text and dimension defaults, ...) with the values
below on top, in the form KiCad itself saves (keys sorted, two-space indent, Default net class
first).  So the result is the same byte for byte whether the build starts from the committed
file, from a file the KiCad editors saved, or from no file.  A setting changed in the KiCad
editors is therefore overwritten by the next build: put it here, or in kicad_pro_defaults.json.
Plain Python, no pcbnew: gen_obd.py runs with any Python 3.
"""
import json
import os
import re
from decimal import Decimal, ROUND_HALF_UP

PROJECT = "obd2_dongle"
# Title block of the schematic and the board (the board's also goes into the Gerber headers).
TITLE = "Bluetooth OBD-II dongle (CAN / CAN FD)"
REVISION = "A (not built)"
COMPANY = "Teklabs Digital"
COPYRIGHT = "Circuit design copyright 2026 Trevor Attema, Teklabs Digital"

# ---------------------------------------------------------------------------
# JLCPCB capabilities: datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt (read 2026-11-28; line
# numbers below), design/fab-capabilities.csv; applied by DC-193 (report BR-02-59).
# 4-layer FR-4, 1.0 mm ordered, 1 oz outer / 0.5 oz inner, stackup JLC04101H-7628 (DC-229).
# "jlc" is what the page states, "rule" is what this board enforces: never finer than JLCPCB,
# inside the no-fee range.  The page gives no 0.5 oz figures: the 1 oz multilayer ones are used.
# ---------------------------------------------------------------------------
RULES = {                       # mm                          jlc limit (capabilities line)
    "pth_annular": 0.15,        # plated component hole ring  0.15 absolute minimum, 0.20 recommended (277-283)
    "clearance": 0.10,          # copper floor                0.09 track spacing; 0.1 pad to track (305)
    "track": 0.09,              # track width floor           0.09 (multilayer 1 oz)
    "via_dia": 0.45,            # via pad diameter floor      0.25; under 0.45 with a 0.2/0.25 hole costs more (195-203)
    "via_drill": 0.2,           # via / PTH drill floor       0.15; 0.2 preferred (U2's and AE1's own vias) (195-202)
    "annular": 0.05,            # via ring floor              diameter 0.1 (0.15 preferred) over the hole (201)
    "hole_to_hole": 0.2,        # via hole to via hole        0.2 (219-220)
    "hole_clearance": 0.2,      # via hole to copper          0.2 outer (312-313) and inner (301-302) -> .kicad_dru
    "edge": 0.2,                # copper to routed edge       0.2 (379)
    "mask_bridge": 0.1,         # solder-mask dam             0.10 (green) (328-331)
    "silk_clearance": 0.15,     # silk to pad                 0.15 (369-371)
    "silk_height": 1.0,         # silk text height            1.0 (360-362; BR-02-71: was 0.8, FD-014)
    "silk_thickness": 0.15,     # silk line width             0.15 (357-359)
    # rules of the .kicad_dru only (KiCad has no project setting for them)
    "pth_hole_inner": 0.30,     # PTH pad hole to copper, inner layers   0.3 (303-304)
    "pth_hole_outer": 0.28,     # PTH pad hole to copper, outer layers   0.28 minimum, 0.35 recommended (314-316)
    "pad_hole_to_hole": 0.45,   # pad hole to pad hole                   0.45 (221-222)
    "smd_pad_to_pad": 0.15,     # SMD pad to pad, different nets         0.15 (308-309)
    "mask_to_copper": 0.09,     # mask opening to a neighbouring trace   0.09 (327); board setup
}
# What the board actually uses (DC-193).
CLEAR = 0.127                   # default net-class clearance (track and pad spacing)
CLEAR_PWR = 0.40                # battery side (VBAT .. SW): up to 94 V at the TVS clamp
TRACK = 0.127                   # default net-class track width
TRACK_PWR = 0.50
# Supply nets: at least 0.20 mm wide wherever they are tracks (BR-02-59 side remark: no current
# rating was read for 0.127 mm), by a rule in the .kicad_dru.  The nets on the inner +3V3 plane
# and the ground plane carry their current there; this only stops a thin supply track.
# Netlist spellings: GND and +3V3 are power-symbol nets (no sheet path); the others are labels.
# (VDD is a pin name of U2, not a net: its pins are on +3V3.)
SUPPLY_NETS = ("GND", "+3V3", "/+3V3_U1", "/VDDA_RF")
TRACK_SUPPLY = 0.20
# Vias: signal classes (Default, RF, CAN bus) 0.45 / 0.30 mm, free by both JLCPCB pages (DC-193);
# the Power class keeps 0.60 / 0.30 (per-class via size).
VIA_DIA, VIA_DRILL = 0.45, 0.30
VIA_DIA_PWR, VIA_DRILL_PWR = 0.60, 0.30
# CAN bus wires: rated for +/-58 V faults, so the same 0.4 mm clearance as the battery side.  The
# a.c. termination positions are gone from the schematic (DC-190), so only the two bus wires.
BUS_NETS = ("CANH", "CANL")
# CAN bus pair (DC-229, replaces DC-204's figures): 120 ohm differential (non coplanar), L1 over L2
# on JLC04101H-7628, the user's JLCPCB calculator run in force
# (datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.txt): 7.75 mil = 0.1969 mm tracks,
# 15.7 mil = 0.3988 mm spacing.  The spacing is the class's diff-pair gap (KiCad's interactive
# router only: the two nets are not named as a KiCad pair, and on this board they are not a coupled
# pair, DC-206 (a)); the class clearance stays CLEAR_PWR, 0.40 mm, for the +/-58 V fault rating.
TRACK_BUS = 0.1969
BUS_GAP = 0.3988
POWER_NETS = ("VBAT", "Net-(D1-A)", "Net-(D1-K)", "Net-(L2-Pad2)", "VIN", "SW", "Net-(U1-BST)")
# RF line: chip pin to the chip-side match (RF_2G), the 50 ohm line (RF_50R), the antenna feed.
# 50 ohm coplanar on L1 over the In1 ground plane, JLC04101H-7628 (DC-229, replaces DC-205's
# figures): the user's JLCPCB calculator run in force
# (datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.txt), Coplanar Single Ended, L1 over
# L2: 13.73 mil = 0.3487 mm track, 20.0 mil = 0.508 mm to copper.  The class clearance stays the
# default (pads of the match network and U2's 0.4 mm pitch pins); the line itself keeps RF_CLEAR
# from other copper by a .kicad_dru rule (DC-195), with the two exceptions written there (U2's
# pins; the match parts' own ground pads, DC-206 (b)).  Espressif's 50 ohm example
# (datasheets/U2_ESP32-C5_hardware-design-guidelines.pdf, 1.4.4, Fig. 17, PDF page 23) is the
# layout pattern (ground copper beside the line); the figures are JLCPCB's for 7628.
RF_NETS = ("RF_2G", "RF_50R", "Net-(AE1-A)")
RF_TRACK = 0.3487               # 13.73 mil
RF_CLEAR = 0.508                # 20.0 mil

# ERC rule severities (KiCad 10 values, written out so that a KiCad upgrade cannot change them)
# and the pin conflict map (0 ok, 1 warning, 2 error; rows and columns: input, output, bidi,
# tri-state, passive, free, unspecified, power in, power out, open collector, open emitter,
# not connected).
ERC_SEVERITIES = {
    "error": ("bus_definition_conflict", "bus_entry_needed", "bus_to_bus_conflict",
              "bus_to_net_conflict", "different_unit_footprint", "different_unit_net",
              "duplicate_reference", "duplicate_sheet_names", "extra_units", "hier_label_mismatch",
              "label_dangling", "missing_power_pin", "pin_not_connected", "pin_not_driven",
              "power_pin_not_driven", "unannotated", "undefined_netclass", "unit_value_mismatch",
              "unresolved_variable", "wire_dangling"),
    "warning": ("endpoint_off_grid", "field_name_whitespace", "footprint_link_issues",
                "ground_pin_not_ground", "isolated_pin_label", "label_multiple_wires",
                "lib_symbol_issues", "lib_symbol_mismatch", "missing_bidi_pin", "missing_input_pin",
                "missing_unit", "multiple_net_names", "net_not_bus_member", "no_connect_connected",
                "no_connect_dangling", "pin_to_pin", "same_local_global_label",
                "same_local_global_power", "similar_label_and_power", "similar_labels",
                "similar_power", "stacked_pin_name", "unconnected_wire_endpoint"),
    "ignore": ("footprint_filter", "four_way_junction", "simulation_model_issue",
               "single_global_label"),
}
ERC_PIN_MAP = [
    [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2], [0, 2, 0, 1, 0, 0, 1, 0, 2, 2, 2, 2],
    [0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 2], [0, 1, 0, 0, 0, 0, 1, 1, 2, 1, 1, 2],
    [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2], [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2],
    [1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 2], [0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 2],
    [0, 2, 1, 2, 0, 0, 1, 0, 2, 2, 2, 2], [0, 2, 0, 1, 0, 0, 1, 0, 2, 0, 0, 2],
    [0, 2, 1, 1, 0, 0, 1, 0, 2, 0, 0, 2], [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2],
]
# board checks that are errors, not warnings: leftovers and weak copper
BOARD_ERRORS = ("connection_width", "copper_sliver", "isolated_copper", "track_dangling",
                "via_dangling", "starved_thermal", "creepage", "items_not_allowed",
                "length_out_of_range", "too_many_vias")


def net_pattern(name):
    """Net name as the netlist spells it: labelled nets carry the root sheet path."""
    return name if name.startswith("Net-(") else "/" + name


# Ratsnest colours (BR-02-67): one per net class, and per net for two groups of the Default class
# that the placement review follows on their own (BR-02-66 floor plan): the CAN logic lines and the
# crystal lines.  Colours of BR-02-66's floor plan.
CLASS_COLOURS = {"Default": "rgba(32, 80, 255, 1.000)", "CAN bus": "rgba(128, 0, 192, 1.000)",
                 "Power": "rgba(208, 0, 0, 1.000)", "RF": "rgba(255, 128, 0, 1.000)",
                 "Supply": "rgba(0, 0, 0, 0.000)"}     # BR-02-84: no colour of its own (KiCad's "none")
NET_GROUP_COLOURS = ((("CAN_TX", "CAN_RX", "CAN_SHDN", "CAN_STB"), "rgba(224, 0, 224, 1.000)"),
                     (("Net-(U2-XTAL_P)", "Net-(U2-XTAL_N)", "Net-(C39-Pad1)"), "rgba(0, 160, 160, 1.000)"))

def _mm4(v):
    """mm text -> float rounded to 0.0001 mm, half up (0.19685 -> 0.1969)."""
    return float(Decimal(v).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def board_sizes(path):
    """BR-02-84 item 8: the track widths and via (diameter, drill) pairs the board beside the project
    file uses, read from the .kicad_pcb as written (none if there is no board yet)."""
    pcb = os.path.splitext(path)[0] + ".kicad_pcb"
    if not os.path.exists(pcb):
        return set(), set()
    with open(pcb, encoding="utf-8") as f:
        s = f.read()
    widths = {_mm4(w) for w in re.findall(r'\n\t\((?:segment|arc)\n(?:\t\t[^\n]*\n)*?\t\t\(width ([\d.]+)\)', s)}
    vias = {(_mm4(d), _mm4(h)) for d, h in
            re.findall(r'\n\t\(via\n(?:\t\t[^\n]*\n)*?\t\t\(size ([\d.]+)\)\n\t\t\(drill ([\d.]+)\)', s)}
    return widths, vias


DEFAULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kicad_pro_defaults.json")


def write_project(path):
    with open(DEFAULTS, encoding="utf-8") as f:
        d = json.load(f)
    d["meta"] = {"filename": os.path.basename(path), "version": 3}

    # schematic: the root sheet, and the ERC rules
    d.setdefault("schematic", {})["top_level_sheets"] = [
        {"filename": PROJECT + ".kicad_sch", "name": PROJECT, "uuid": "00000000-0000-0000-0000-000000000000"}]
    d["erc"] = {
        "erc_exclusions": [],
        "meta": {"version": 0},
        "pin_map": ERC_PIN_MAP,
        "rule_severities": dict(sorted((k, sev) for sev, keys in ERC_SEVERITIES.items() for k in keys)),
    }

    # board: constraints and severities (the .kicad_dru repeats the JLCPCB limits)
    r = RULES
    ds = d.setdefault("board", {}).setdefault("design_settings", {})
    ds["rules"].update({
        "min_clearance": r["clearance"], "min_track_width": r["track"],
        "min_via_diameter": r["via_dia"], "min_via_annular_width": r["annular"],
        "min_through_hole_diameter": r["via_drill"], "min_hole_to_hole": r["hole_to_hole"],
        "min_hole_clearance": r["hole_clearance"], "min_copper_edge_clearance": r["edge"],
        "min_silk_clearance": r["silk_clearance"], "min_text_height": r["silk_height"],
        "min_text_thickness": r["silk_thickness"],
        "solder_mask_to_copper_clearance": r["mask_to_copper"],
    })
    ds["rule_severities"].update({k: "error" for k in BOARD_ERRORS})
    # BR-02-84 item 8 (the user: "The board should have standard track widths configured so that they
    # can be easily selected"): Board Setup's pre-defined track widths and via sizes, every one the
    # board uses plus every net class's, sorted.  KiCad keeps them in the project file.
    widths, vias = board_sizes(path)
    widths |= {TRACK, TRACK_PWR, TRACK_BUS, RF_TRACK, TRACK_SUPPLY}
    vias |= {(VIA_DIA, VIA_DRILL), (VIA_DIA_PWR, VIA_DRILL_PWR)}
    ds["track_widths"] = sorted(widths)
    ds["via_dimensions"] = [{"diameter": d, "drill": h} for d, h in sorted(vias)]

    # net classes: used by the netlist export, the router and DRC
    # BR-02-67 (BR-02-65 Addition 1 item 2): each class has its own board colour, which KiCad uses
    # for the ratsnest (and for copper only when the net colour mode is "all"); the colours of
    # BR-02-66's floor plan.  A display setting only: no rule depends on it.
    def cls(name, clr, w, prio, via=(VIA_DIA, VIA_DRILL), dp=(0.2, 0.25)):    # dp: diff-pair width, gap
        return {
            "name": name, "clearance": clr, "track_width": w, "via_diameter": via[0],
            "via_drill": via[1], "priority": prio, "bus_width": 12, "wire_width": 6,
            "line_style": 0, "pcb_color": CLASS_COLOURS[name],
            "schematic_color": "rgba(0, 0, 0, 0.000)", "microvia_diameter": 0.3,
            "microvia_drill": 0.1, "diff_pair_gap": dp[1], "diff_pair_via_gap": 0.25,
            "diff_pair_width": dp[0], "tuning_profile": ""}
    # BR-02-84 item 8 ("Net list presets with track widths and clearances"): Supply, the nets of
    # SUPPLY_NETS at TRACK_SUPPLY (their .kicad_dru minimum) and the default clearance, so that a
    # supply net picks up 0.20 mm in the editor.  No other group has a figure of its own here.
    d["net_settings"] = {        # KiCad's order: Default, then the others by name
        "classes": [cls("Default", CLEAR, TRACK, 2147483647), cls("CAN bus", CLEAR_PWR, TRACK_BUS, 1, dp=(TRACK_BUS, BUS_GAP)),
                    cls("Power", CLEAR_PWR, TRACK_PWR, 0, (VIA_DIA_PWR, VIA_DRILL_PWR)), cls("RF", CLEAR, RF_TRACK, 2),
                    cls("Supply", CLEAR, TRACK_SUPPLY, 3)],
        "meta": {"version": 5},
        "net_colors": {net_pattern(n): c for ns, c in NET_GROUP_COLOURS for n in ns}, "netclass_assignments": {},
        "netclass_patterns": [{"netclass": "Power", "pattern": p} for p in sorted(map(net_pattern, POWER_NETS))]
                             + [{"netclass": "CAN bus", "pattern": p} for p in sorted(map(net_pattern, BUS_NETS))]
                             + [{"netclass": "RF", "pattern": p} for p in sorted(map(net_pattern, RF_NETS))]
                             + [{"netclass": "Supply", "pattern": p} for p in sorted(SUPPLY_NETS)],
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(d, indent=2, sort_keys=True) + "\n")
