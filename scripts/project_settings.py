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

PROJECT = "obd2_dongle"
# Title block of the schematic and the board (the board's also goes into the Gerber headers).
TITLE = "Bluetooth OBD-II dongle (CAN / CAN FD)"
REVISION = "A (not built)"
COMPANY = "Teklabs Digital"
COPYRIGHT = "Circuit design copyright 2026 Trevor Attema, Teklabs Digital"

# ---------------------------------------------------------------------------
# JLCPCB capabilities (jlcpcb.com/capabilities/pcb-capabilities, read 2026-11-20)
# 4-layer FR-4, 1.6 mm, 1 oz outer / 0.5 oz inner, stackup JLC04161H-7628.
# "jlc" is what the page states, "rule" is what this board enforces (never
# tighter than JLCPCB, usually with margin and inside the no-surcharge range).
# ---------------------------------------------------------------------------
RULES = {                       # mm                          jlc limit
    "pth_annular": 0.15,        # plated component hole ring  (figure from memory, not re-read at JLC)
    "clearance": 0.127,         # track / pad spacing         0.09 (multilayer 1 oz)
    "track": 0.127,             # track width                 0.09
    "via_dia": 0.45,            # via pad diameter            0.25 (below 0.45 costs extra)
    "via_drill": 0.2,           # via / PTH drill             0.15 (0.2 preferred)
    "annular": 0.125,           # annular ring                via 0.05, PTH 0.15 abs min
    "hole_to_hole": 0.25,       # hole edge to hole edge      0.2
    "hole_clearance": 0.2,      # hole edge to other copper   0.2 (via), 0.28 (PTH) -> .kicad_dru
    "edge": 0.3,                # copper to routed edge       0.2
    "mask_bridge": 0.1,         # solder-mask dam             0.10 (green)
    "silk_clearance": 0.15,     # silk to pad                 0.15
    "silk_height": 0.8,         # silk text height            1.0 recommended; 0.8 used to fit the labels
    "silk_thickness": 0.15,     # silk line width             0.15
}
# What the board actually uses.
CLEAR = 0.15                    # default net-class clearance
CLEAR_PWR = 0.40                # battery side (VBAT .. SW): up to 94 V at the TVS clamp
TRACK = 0.20
TRACK_PWR = 0.50
VIA_DIA, VIA_DRILL = 0.60, 0.30
# CAN bus wires: rated for +/-58 V faults, so the same 0.4 mm clearance as the battery side.
BUS_NETS = ("CANH", "CANL")
POWER_NETS = ("VBAT", "Net-(D1-A)", "Net-(D1-K)", "Net-(L2-Pad2)", "VIN", "SW", "Net-(U1-BST)")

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
        "min_text_thickness": r["silk_thickness"], "solder_mask_to_copper_clearance": 0.0,
    })
    ds["rule_severities"].update({k: "error" for k in BOARD_ERRORS})

    # net classes: used by the netlist export, the router and DRC
    def cls(name, clr, w, prio):
        return {
            "name": name, "clearance": clr, "track_width": w, "via_diameter": VIA_DIA,
            "via_drill": VIA_DRILL, "priority": prio, "bus_width": 12, "wire_width": 6,
            "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)",
            "schematic_color": "rgba(0, 0, 0, 0.000)", "microvia_diameter": 0.3,
            "microvia_drill": 0.1, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.2, "tuning_profile": ""}
    d["net_settings"] = {        # KiCad's order: Default, then the others by name
        "classes": [cls("Default", CLEAR, TRACK, 2147483647), cls("CAN bus", CLEAR_PWR, TRACK, 1),
                    cls("Power", CLEAR_PWR, TRACK_PWR, 0)],
        "meta": {"version": 5},
        "net_colors": {}, "netclass_assignments": {},
        "netclass_patterns": [{"netclass": "Power", "pattern": p} for p in sorted(map(net_pattern, POWER_NETS))]
                             + [{"netclass": "CAN bus", "pattern": p} for p in sorted(map(net_pattern, BUS_NETS))],
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(d, indent=2, sort_keys=True) + "\n")
