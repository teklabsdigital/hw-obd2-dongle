"""What counts as a clean KiCad DRC report for this board (used by gen_pcb.py and gen_fab.py).

J1, the OBD header, is keyed: its footprint has no pad 4 (DC-180 (6)), while the symbol keeps
pin 4 (NC).  KiCad reports that as one schematic-parity note, "No pad found for pin 4 in
schematic" on Footprint J1 (BR-02-71 to BR-02-73, and BR-02-75's DRC of the board of 0790b4a).
It is the only parity item allowed.

ACCEPTED lists, one by one, the DRC violations the user has accepted, each with its decision.
An item is matched by its type, the description of its one board item, and that item's position
(to 0.01 mm, KiCad's page coordinates as the JSON report gives them), so a new item of the same
kind elsewhere still stops the build.  An accepted item that is no longer reported is a problem
too ("accepted_item_gone"): the list must then be brought up to date, so it never hides anything.

check_stackup() (BR-02-83) reads the stack-up of a written board file back against the stack-up in
force (DC-229): the layer table of the user's JLCPCB calculator run (STACKUP_RECORD), the dielectric
constants of JLCPCB's impedance page (STACKUP_DK) and the ordered thickness.  It reads those files,
not the generator's STACKUP table, so a generator drifting back to another stack-up is caught.

    python3 scripts/drc_check.py        runs the planted-fault self-tests below
"""
import os
import re

EXPECTED_J1_PINS = ("4",)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STACKUP_NAME = "JLC04101H-7628"
STACKUP_RECORD = "datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.txt"   # layer table
STACKUP_DK = "datasheets/JLCPCB_controlled-impedance-stackup.txt"                 # Er, lines 13 and 22
STACKUP_ORDERED = 1.0   # mm, the order form's thickness (DC-229; finished 1.02 mm +/- 10 %)

# (type, item description, (x, y) in mm): reason
ACCEPTED = {
    # DC-222 / DC-228: the user's Arial texts on the bottom silkscreen (thin TrueType strokes against
    # the fab's 0.15 mm line); the user tests them at JLCPCB.  Positions as the user set them (DC-228).
    ("text_thickness", "PCB text 'CERN-OHL-P-2.0 License' on B.Silkscreen", (129.6, 109.7)):
        "DC-222 Arial licence text, kept by the user; DC-225 the hardware licence's name",
    ("text_thickness", "PCB text 'open hardware' on B.Silkscreen", (106.1, 88.3)):
        "DC-228 the user's OSHW caption in Arial",
    ("text_thickness", "PCB text 'https://github.com/teklabsdigital/hw-obd2-dongle\n"
     "Copyright (c) 2026 Teklabs Digital' on B.Silkscreen", (137.2, 104.5)):
        "DC-222 Arial copyright text, kept by the user",
    # DC-222 / DC-228: bottom silkscreen partly over exposed copper, clipped by the mask.
    ("silk_over_copper", "Polygon on B.Silkscreen", (106.11, 81.5)):
        "DC-222 OSHW logo over J1 pad 8, clipped by the mask",
    ("silk_over_copper", "PCB text 'open hardware' on B.Silkscreen", (106.1, 88.3)):
        "DC-228 OSHW caption over a J1 pad, clipped by the mask",
    ("silk_over_copper", "PCB text 'https://github.com/teklabsdigital/hw-obd2-dongle\n"
     "Copyright (c) 2026 Teklabs Digital' on B.Silkscreen", (137.2, 104.5)):
        "DC-228 copyright text over exposed copper, clipped by the mask",
    # BR-02-84: items that come from the user's own hand edits of commit 7404c9a, accepted by name so
    # the build carries the user's board as drawn; each was listed in report BR-02-84 and the user
    # kept them ("yes keep the changes", DC-231).
    ("too_many_vias", "Too many vias on a connection (rule 'CAN logic signals without vias' max count 0; actual 2)",
     "/CAN_RX"):
        "BR-02-84: the user's two CAN_RX vias (114.46, 91.28) and (114.62, 86.73), rule 'CAN logic signals "
        "without vias' max 0, actual 2; DC-231 the user's decision",
    ("silk_overlap", (("Segment of R11 on F.Silkscreen", (122.75, 89.61)), ("Segment of R37 on F.Silkscreen", (122.76, 89.83)))):
        "BR-02-84: R37 as the user moved it, silk outlines 0.105 mm apart (0.15 mm rule); DC-231 the user's decision",
    ("silk_overlap", (("Segment of R20 on F.Silkscreen", (123.09, 91.73)), ("Segment of R21 on F.Silkscreen", (122.8, 91.97)))):
        "BR-02-84: R20 as the user moved it, silk outlines 0.120 mm apart (0.15 mm rule); DC-231 the user's decision",
}


def _key(v):
    """The ACCEPTED key of a violation: (type, description, (x, y)) for one board item; for two board
    items (BR-02-84: a clearance between two named items) (type, ((description, (x, y)), ...)),
    the items sorted, since KiCad gives them in either order."""
    its = v.get("items", [])
    at = lambda i: (round(i["pos"]["x"], 2), round(i["pos"]["y"], 2))
    if v["type"] == "too_many_vias" and len(its) == 1:
        # BR-02-84: KiCad names any one item of the connection (a pad or a track, from run to run),
        # so this kind is keyed by its rule text (with the via count) and the net in brackets
        net = re.search(r"\[([^\]]*)\]", its[0]["description"])
        return v["type"], v["description"], net.group(1) if net else None
    if len(its) == 1:
        return v["type"], its[0]["description"], at(its[0])
    if len(its) == 2:
        return v["type"], tuple(sorted((i["description"], at(i)) for i in its))
    return None


def split_parity(report):
    """(expected J1 notes, other schematic-parity items) of a kicad-cli DRC JSON report."""
    parity = report.get("schematic_parity", [])
    expected = [v for v in parity if v["items"][0]["description"] == "Footprint J1"
                and any(v["description"] == f"No pad found for pin {p} in schematic" for p in EXPECTED_J1_PINS)]
    other = [v for v in parity if v not in expected]
    return expected, other


def split_accepted(report):
    """(accepted violations, other violations, accepted keys no longer reported)."""
    acc, other = [], []
    for v in report.get("violations", []):
        (acc if _key(v) in ACCEPTED else other).append(v)
    gone = [k for k in ACCEPTED if k not in {_key(v) for v in acc}]
    return acc, other, gone


def problems(report):
    """Every item that makes the board unfit to build: violations not in ACCEPTED, unconnected
    items, schematic-parity items other than the expected J1 note, and accepted items gone."""
    acc, other, gone = split_accepted(report)
    stale = [{"type": "accepted_item_gone", "description": f"{k[0]} on {k[1]!r}{' at ' + str(k[2]) if len(k) == 3 else ''}: "
              "not reported any more, update ACCEPTED in drc_check.py", "items": []} for k in gone]
    return other + report.get("unconnected_items", []) + split_parity(report)[1] + stale


def stackup_spec(record_text, dk_text):
    """The stack-up in force, from the calculator record and the Er page: (copper mm list L1..L4,
    dielectric list of (type, prepreg name or None, mm, Er), total mm)."""
    assert STACKUP_NAME in record_text, f"{STACKUP_RECORD} is not the {STACKUP_NAME} record"
    table = record_text[record_text.index("Stack-up table:"):]
    rows = re.findall(r"^(L\d|Prepreg|Core)\s*\|\s*([^|]*?)\s*\|\s*[\d.]+\s*\|\s*([\d.]+)\s*$", table, re.M)
    assert [r[0] for r in rows] == ["L1", "Prepreg", "L2", "Core", "L3", "Prepreg", "L4"], rows
    er = {m: float(v) for m, v in re.findall(r"^(7628|3313|1080|2116) ([\d.]+)$", dk_text, re.M)}
    core = float(re.search(r"3\. ?Core dielectric constant\n[^\n]*\n([\d.]+)", dk_text).group(1))
    copper = [float(r[2]) for r in rows if r[0].startswith("L")]
    diel = []
    for kind, mat, t in rows:
        if kind == "Prepreg":
            name = mat.split(",")[0].strip()
            diel.append(("prepreg", name, float(t), er[name]))
        elif kind == "Core":
            diel.append(("core", None, float(t), core))
    return copper, diel, round(sum(float(r[2]) for r in rows), 4)


def board_stackup(board_text):
    """(general thickness, [(layer name, type, [thickness], [material], [epsilon_r])]) of a board file."""
    g = re.search(r"\(general\s*\(thickness ([\d.]+)\)", board_text)
    if "(stackup" not in board_text:
        return (float(g.group(1)) if g else None), []
    a = board_text.index("(stackup")
    depth, i = 0, a
    while True:
        depth += board_text[i] == "("
        depth -= board_text[i] == ")"
        i += 1
        if depth == 0:
            break
    block = board_text[a:i]
    layers = []
    for part in re.split(r'\(layer "', block)[1:]:
        name = part[:part.index('"')]
        typ = re.search(r'\(type "([^"]*)"\)', part).group(1)
        layers.append((name, typ, [float(v) for v in re.findall(r"\(thickness ([\d.]+)\)", part)],
                       re.findall(r'\(material "([^"]*)"\)', part),
                       [float(v) for v in re.findall(r"\(epsilon_r ([\d.]+)\)", part)]))
    return (float(g.group(1)) if g else None), layers


def check_stackup(board_text, record_text=None, dk_text=None):
    """Every way the board file's stack-up differs from the stack-up in force (empty: matches)."""
    if record_text is None:
        with open(os.path.join(REPO, STACKUP_RECORD), encoding="utf-8") as f:
            record_text = f.read()
    if dk_text is None:
        with open(os.path.join(REPO, STACKUP_DK), encoding="utf-8") as f:
            dk_text = f.read()
    copper, diel, total = stackup_spec(record_text, dk_text)
    thick, layers = board_stackup(board_text)
    bad = []
    if thick is None or abs(thick - STACKUP_ORDERED) > 1e-6:
        bad.append(f"board thickness {thick} mm, not the ordered {STACKUP_ORDERED} mm")
    if not layers:
        return bad + ["the board file has no stack-up"]
    cu = [lay for lay in layers if lay[1] == "copper"]
    dl = [lay for lay in layers if lay[1] in ("prepreg", "core")]
    order = [lay[0] for lay in layers if lay[1] in ("copper", "prepreg", "core")]
    want = ["F.Cu", "dielectric 1", "In1.Cu", "dielectric 2", "In2.Cu", "dielectric 3", "B.Cu"]
    if order != want:
        bad.append(f"copper and dielectric layers {order}, not {want}")
    for lay, t in zip(cu, copper):
        if len(lay[2]) != 1 or abs(lay[2][0] - t) > 1e-6:
            bad.append(f"{lay[0]} thickness {lay[2]}, not {t} mm")
    for lay, (typ, name, t, er) in zip(dl, diel):
        if lay[1] != typ:
            bad.append(f"{lay[0]} is {lay[1]}, not {typ}")
        if len(lay[2]) != 1 or len(lay[3]) != 1 or len(lay[4]) != 1:
            bad.append(f"{lay[0]} has {len(lay[2])} sub-layers, not 1")
        if lay[2] and abs(lay[2][0] - t) > 1e-6:
            bad.append(f"{lay[0]} thickness {lay[2][0]}, not {t} mm")
        if lay[4] and abs(lay[4][0] - er) > 1e-6:
            bad.append(f"{lay[0]} epsilon_r {lay[4][0]}, not {er}")
        mat = lay[3][0].replace(" ", "") if lay[3] else ""
        if (name and not mat.startswith(name)) or (not name and not mat.lower().startswith("core")):
            bad.append(f"{lay[0]} material {lay[3]}, not {name or 'core'}")
    got = round(sum(sum(lay[2]) for lay in cu + dl), 4)
    if abs(got - total) > 1e-6:
        bad.append(f"copper and dielectric layers sum to {got} mm, not {total} mm")
    return bad


# ---------------------------------------------------------------------------
# Self-test with planted faults (WR-02): each fault must be caught.
# ---------------------------------------------------------------------------
def _item(desc, x, y):
    return {"description": desc, "pos": {"x": x, "y": y}}


def _clean():
    vs = [{"type": k[0], "description": k[1], "items": [_item(f"Track [{k[2]}] on B.Cu", 0, 0)]}
          if k[0] == "too_many_vias" else
          {"type": k[0], "description": "", "items": [_item(k[1], *k[2])] if len(k) == 3
           else [_item(d, *xy) for d, xy in k[1]]} for k in ACCEPTED]
    return {"violations": vs, "unconnected_items": [],
            "schematic_parity": [{"type": "net_conflict", "description": "No pad found for pin 4 in schematic",
                                  "items": [_item("Footprint J1", 104.04, 104.69)]}]}


def _selftest():
    import copy
    assert problems(_clean()) == [], "the present accepted state must pass"
    r = _clean()       # BR-02-84: KiCad gives a two-item violation's items in either order
    for v in r["violations"]:
        v["items"].reverse()
    assert problems(r) == [], "two-item accepted violations must pass in either item order"
    faults = {}
    r = _clean()
    r["violations"].append({"type": "clearance", "description": "", "items": [_item("Track", 1, 2), _item("Pad", 1, 2)]})
    faults["new violation"] = r
    r = _clean()
    r["violations"].append({"type": "text_thickness", "description": "", "items": [_item("PCB text 'X' on F.Silkscreen", 120, 90)]})
    faults["same type, other text"] = r
    r = _clean()
    r["violations"][2]["items"][0]["pos"]["x"] += 1.0
    faults["accepted type and item at a new place"] = r
    r = _clean()
    r["violations"].pop(0)
    faults["accepted item gone"] = r
    r = _clean()
    r["unconnected_items"].append({"type": "unconnected_items", "description": "", "items": []})
    faults["unconnected item"] = r
    r = _clean()
    r["schematic_parity"].append({"type": "net_conflict", "description": "No pad found for pin 5 in schematic",
                                  "items": [_item("Footprint J1", 0, 0)]})
    faults["other J1 parity note"] = r
    r = _clean()
    r["schematic_parity"][0]["items"][0]["description"] = "Footprint J3"
    faults["pin-4 note on another part"] = r
    r = copy.deepcopy(_clean())
    r["violations"][0]["items"].append(_item("Pad", 0, 0))
    faults["accepted item with a second board item"] = r
    r = _clean()       # BR-02-84: the accepted via count on CAN_RX, but one via more
    tv = next(v for v in r["violations"] if v["type"] == "too_many_vias")
    tv["description"] = tv["description"].replace("actual 2", "actual 3")
    faults["accepted too_many_vias with one via more"] = r
    r = _clean()
    r["violations"].append({"type": "too_many_vias", "description": tv["description"].replace("actual 3", "actual 1"),
                            "items": [_item("Track [/CAN_TX] on F.Cu", 0, 0)]})
    faults["too_many_vias on another net"] = r
    r = _clean()       # BR-02-84: a two-item accepted clearance with one item elsewhere
    two = next(v for v in r["violations"] if len(v["items"]) == 2)
    two["items"][1]["pos"]["y"] += 0.5
    faults["accepted two-item violation, one item moved"] = r
    r = _clean()
    r["violations"].append({"type": "silk_overlap", "description": "", "items": [_item("Segment of R11 on F.Silkscreen", 122.75, 89.61)]})
    faults["one item of an accepted two-item violation on its own"] = r
    for name, rep in faults.items():
        assert problems(rep), f"planted fault not caught: {name}"
        print("caught:", name, "->", [p["type"] for p in problems(rep)])
    print(f"drc_check self-test: {len(faults)} planted faults caught, clean state passes")


def _board_7628():
    """A board-file head with the stack-up in force, in the form KiCad saves it."""
    cu = lambda n, t: f'\t\t\t(layer "{n}"\n\t\t\t\t(type "copper")\n\t\t\t\t(thickness {t})\n\t\t\t)\n'
    de = lambda n, typ, t, m, er: (f'\t\t\t(layer "{n}"\n\t\t\t\t(type "{typ}")\n\t\t\t\t(thickness {t})\n'
                                   f'\t\t\t\t(material "{m}")\n\t\t\t\t(epsilon_r {er})\n\t\t\t\t(loss_tangent 0.02)\n\t\t\t)\n')
    return ('(kicad_pcb\n\t(general\n\t\t(thickness 1)\n\t)\n\t(setup\n\t\t(stackup\n'
            '\t\t\t(layer "F.Mask"\n\t\t\t\t(type "Top Solder Mask")\n\t\t\t\t(thickness 0.0152)\n\t\t\t)\n'
            + cu("F.Cu", 0.035) + de("dielectric 1", "prepreg", 0.2104, "7628 RC49%", 4.4) + cu("In1.Cu", 0.0152)
            + de("dielectric 2", "core", 0.5, "Core 0.5mm H/HOZ", 4.6) + cu("In2.Cu", 0.0152)
            + de("dielectric 3", "prepreg", 0.2104, "7628 RC49%", 4.4) + cu("B.Cu", 0.035)
            + '\t\t\t(layer "B.Mask"\n\t\t\t\t(type "Bottom Solder Mask")\n\t\t\t\t(thickness 0.0152)\n\t\t\t)\n'
            '\t\t\t(copper_finish "HAL lead-free")\n\t\t)\n\t)\n)\n')


def _selftest_stackup():
    clean = _board_7628()
    assert check_stackup(clean) == [], check_stackup(clean)
    old = ('\t\t\t\t(thickness 0.2104)\n\t\t\t\t(material "7628 RC49%")\n\t\t\t\t(epsilon_r 4.4)\n'
           '\t\t\t\t(loss_tangent 0.02)\n')
    sub = ('\t\t\t\t(thickness 0.107)\n\t\t\t\t(material "3313 RC57%")\n\t\t\t\t(epsilon_r 4.1)\n'
           '\t\t\t\t(loss_tangent 0.02) addsublayer\n\t\t\t\t(thickness 0.0764)\n\t\t\t\t(material "1080 RC67%")\n'
           '\t\t\t\t(epsilon_r 3.91)\n\t\t\t\t(loss_tangent 0.02)\n')
    core = '(layer "dielectric 2"\n\t\t\t\t(type "core")'
    faults = {
        "3313A prepreg back (two sub-layers)": clean.replace(old, sub, 1),
        "prepreg thickness": clean.replace("(thickness 0.2104)", "(thickness 0.2)", 1),
        "prepreg material": clean.replace('"7628 RC49%"', '"2116 RC54%"', 1),
        "prepreg epsilon_r": clean.replace("(epsilon_r 4.4)", "(epsilon_r 4.1)", 1),
        "core epsilon_r": clean.replace("(epsilon_r 4.6)", "(epsilon_r 4.4)", 1),
        "core thickness": clean.replace("(thickness 0.5)", "(thickness 0.53)", 1),
        "core typed as prepreg": clean.replace(core, core.replace('"core"', '"prepreg"'), 1),
        "outer copper 0.5 oz": clean.replace("(thickness 0.035)", "(thickness 0.0152)", 1),
        "inner copper 1 oz": clean.replace('"In2.Cu"\n\t\t\t\t(type "copper")\n\t\t\t\t(thickness 0.0152)',
                                           '"In2.Cu"\n\t\t\t\t(type "copper")\n\t\t\t\t(thickness 0.035)', 1),
        "board thickness 1.6 mm": clean.replace("(general\n\t\t(thickness 1)", "(general\n\t\t(thickness 1.6)", 1),
        "board thickness missing": clean.replace("(general\n\t\t(thickness 1)\n\t)", "(general\n\t)", 1),
        "no stack-up": clean[:clean.index("\t\t(stackup")] + "\t)\n)\n",
        "a dielectric missing": re.sub(r'\t\t\t\(layer "dielectric 3".*?\n\t\t\t\)\n', "", clean, count=1, flags=re.S),
    }
    for name, text in faults.items():
        assert text != clean, f"planted fault did not change the text: {name}"
        got = check_stackup(text)
        assert got, f"planted fault not caught: {name}"
        print("caught:", name, "->", got[0])
    other = open(os.path.join(REPO, STACKUP_RECORD), encoding="utf-8").read().replace(STACKUP_NAME, "JLC04101H-3313A")
    try:
        check_stackup(clean, record_text=other)
        raise SystemExit("planted fault not caught: record of another stack-up")
    except AssertionError:
        print("caught: record of another stack-up -> refused")
    print(f"stack-up self-test: {len(faults) + 1} planted faults caught, the 7628 stack-up passes")


if __name__ == "__main__":
    _selftest()
    _selftest_stackup()
