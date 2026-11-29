"""Manufacturing files for JLCPCB from the routed board.

    KPY scripts/gen_fab.py hardware/obd2_dongle.kicad_pcb [hardware/jlcpcb]

Writes into the output folder (default: jlcpcb/ beside the board), which holds nothing else.
Every earlier output there is removed first, so no stale file survives a run; any other file in
the folder stops the run (nothing is removed then).
    obd2_dongle_gerbers.zip       copper, mask, paste, silkscreen, outline and drill files (JLCPCB takes a zip only)
    bom_jlcpcb.csv                Comment, Designator, Footprint, LCSC Part #  (parts JLCPCB fits)
    cpl_jlcpcb.csv                Designator, Mid X, Mid Y, Layer, Rotation    (same parts)
    not_fitted_by_jlcpcb.csv      parts JLCPCB does not fit, with the reason
    obd2_dongle_assembly.pdf      assembly drawing for the bench: F.Fab (all references), F.Silkscreen, outline
    ORDER_NOTES.md                what to select on JLCPCB's order form, and why

Refuses to run if KiCad's design-rule check reports anything drc_check.py does not accept by
name (J1's pin-4 parity note and the user's bottom-silk items).  A part is not
fitted by JLCPCB if it is marked do-not-populate, excluded from the BOM or position files (the
printed antenna), through-hole (footprint attribute), or has no LCSC number.  Rotations are
KiCad's own: JLCPCB's reel orientation differs for some packages and has to be checked in their
placement preview.  The counts in EXPECTED are checked after writing; exit code 4 if they differ.
"""
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_env                                        # noqa: E402  KiCad install locations
from drc_check import ACCEPTED, _key, problems, split_accepted, split_parity   # noqa: E402
from qc_report import REVIEW_DATE                       # noqa: E402
from project_settings import (TITLE, REVISION, RF_CLEAR, RF_NETS, BUS_NETS)   # noqa: E402

pcbnew = kicad_env.require_pcbnew("gen_fab.py")
LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"
ASSEMBLY_LAYERS = "F.Fab,F.Silkscreen,Edge.Cuts"
# ---- Stack-up and impedance figures: all of them in this one block, and in docs/STACKUP.md.  A new
# stack-up is one edit here and one there.  Source: the user's JLCPCB impedance-calculator run of
# 2026-11-29 (STACKUP_RECORD, the run in force); the order form's button name from
# datasheets/JLCPCB_order-form_stackup-dialog_1.0mm.txt.
STACKUP_RECORD = "datasheets/JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.txt"
STACKUP = "JLC04101H-7628(Standard/Finished thickness1.02mm±10%)"   # the calculator's tab, as printed
STACKUP_BUTTON = "JLC04101H-7628"                                    # the order form's button
ORDER_THICKNESS = 1.0                                                # mm, the order form's thickness
FINISHED = "1.02 mm ±10 %"
L1_L2 = 0.2104                       # mm, L1 to L2 dielectric (prepreg 7628, RC 49 %)
MIL = 0.0254
RF_SPEC = (50, "Coplanar Single Ended", 13.73, 20.0)               # ohm, type, track mil, trace to copper mil
CAN_SPEC = (120, "Differential Pair (Non coplanar)", 7.75, 15.7)   # ohm, type, track mil, spacing mil
MATCH = 0.005                        # mm: a routed figure within this of the specified one matches it
# ---- end of the stack-up block
# Counts this board must give (BR-02-75, board of 0790b4a).  Before: 13 files, 81 fitted parts in
# 44 BOM lines, not fitted J1 to J3 (BR-01-04, the 50 x 36 mm board).
EXPECTED = {"files": 13, "fitted": 87, "bom_lines": 53,
            "not_fitted": ("AE1", "C38", "C44", "C45", "C46", "C47", "D9", "D10", "J1", "J3", "J4")}
NAME_OUT = ("{n}_gerbers.zip", "bom_jlcpcb.csv", "cpl_jlcpcb.csv", "not_fitted_by_jlcpcb.csv",
            "{n}_assembly.pdf", "ORDER_NOTES.md")
OLD_OUT = ("gerbers", "drc.json")       # left by earlier versions or a stopped run
# KiCad stamps every Gerber and drill file with the export time (and the local time zone).
# The stamps are set to the review date instead, and the zip entries get the same date, so an
# unchanged board gives a byte-identical zip.
STAMP = (int(REVIEW_DATE[:4]), int(REVIEW_DATE[5:7]), int(REVIEW_DATE[8:10]), 0, 0, 0)
STAMPS = ((re.compile(r"(TF\.CreationDate,)[0-9T:+-]+"), r"\g<1>" + REVIEW_DATE + "T00:00:00+00:00"),
          (re.compile(r"(\) date )\d{4}-\d\d-\d\d \d\d:\d\d:\d\d"), r"\g<1>" + REVIEW_DATE + " 00:00:00"),
          (re.compile(r"(DRILL file KiCad .* date )[0-9T:+-]+"), r"\g<1>" + REVIEW_DATE + "T00:00:00"),
          # the PDF's info date, same length so the cross-reference offsets stay right
          (re.compile(r"(/CreationDate \(D:)\d{4}:\d\d:\d\d:\d\d:\d\d:\d\d"),
           r"\g<1>" + REVIEW_DATE.replace("-", ":") + ":00:00:00"))


def fix_stamps(path):
    with open(path, encoding="latin-1", newline="") as f:
        text = f.read()
    for pat, rep in STAMPS:
        text = pat.sub(rep, text)
    with open(path, "w", encoding="latin-1", newline="") as f:
        f.write(text)


def run(*args):
    res = subprocess.run([kicad_env.kicad_cli(), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode:
        sys.exit("kicad-cli failed: " + " ".join(args) + "\n" + res.stdout + res.stderr)
    return res.stdout


def clear_outputs(out, name):
    """Remove every earlier output; stop if the folder holds anything else."""
    ours = {p.format(n=name) for p in NAME_OUT} | set(OLD_OUT)
    if not os.path.isdir(out):
        return
    other = sorted(f for f in os.listdir(out) if f not in ours and f != ".DS_Store")
    if other:
        sys.exit(f"{out} holds files this script did not make: {', '.join(other)}; nothing removed or written")
    for f in os.listdir(out):
        p = os.path.join(out, f)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)


def ref_key(ref):
    return re.sub(r"\d", "", ref), int("".join(c for c in ref if c.isdigit()) or 0)


def _seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    n = dx * dx + dy * dy
    t = 0 if n == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / n))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _edges(ps):
    """The outline and hole edges of a SHAPE_POLY_SET, in mm."""
    mm = pcbnew.ToMM
    out = []
    for i in range(ps.OutlineCount()):
        for ch in [ps.Outline(i)] + [ps.Hole(i, h) for h in range(ps.HoleCount(i))]:
            n = ch.PointCount()
            for j in range(n):
                a, c = ch.CPoint(j), ch.CPoint((j + 1) % n)
                out.append((mm(a.x), mm(a.y), mm(c.x), mm(c.y)))
    return out


def _samples(t, step=0.05):
    mm = pcbnew.ToMM
    pts = [t.GetStart(), t.GetMid(), t.GetEnd()] if t.GetClass() == "PCB_ARC" else [t.GetStart(), t.GetEnd()]
    pts = [(mm(p.x), mm(p.y)) for p in pts]
    out = []
    for (ax, ay), (cx, cy) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(cx - ax, cy - ay) / step))
        out += [(ax + (cx - ax) * k / n, ay + (cy - ay) * k / n) for k in range(n + 1)]
    return out


def line_figures(board, nets):
    """As-built figures of one group of nets (the RF line or the CAN pair), measured on the board:
    track widths and lengths, vias, layers, the gap from each top-layer track's edge to the nearest
    copper of any other net on the top layer (sampled every 0.05 mm, fills included), and the
    length with no In1 fill of GND under it.  Written for BR-02-82."""
    mm, F = pcbnew.ToMM, pcbnew.F_Cu
    want = {n.lstrip("/") for n in nets}
    on = lambda it: it.GetNetname().lstrip("/") in want
    ts = [t for t in board.GetTracks() if on(t) and t.GetClass() != "PCB_VIA"]
    r = {"vias": sum(1 for t in board.GetTracks() if on(t) and t.GetClass() == "PCB_VIA"),
         "layers": sorted({board.GetLayerName(t.GetLayer()) for t in ts}),
         "widths": {}, "length": {}}
    for t in ts:
        w = round(mm(t.GetWidth()), 4)
        r["widths"][w] = r["widths"].get(w, 0) + mm(t.GetLength())
        n = t.GetNetname().lstrip("/")
        r["length"][n] = r["length"].get(n, 0) + mm(t.GetLength())
    if not ts:
        return r
    xs = [mm(v) for t in ts for v in (t.GetStart().x, t.GetEnd().x)]
    ys = [mm(v) for t in ts for v in (t.GetStart().y, t.GetEnd().y)]
    x0, y0, x1, y1 = min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2
    edges = []

    def add(ps, label):
        for e in _edges(ps):
            if not (max(e[0], e[2]) < x0 or min(e[0], e[2]) > x1 or max(e[1], e[3]) < y0 or min(e[1], e[3]) > y1):
                edges.append(e + (label,))

    def poly(it):
        ps = pcbnew.SHAPE_POLY_SET()
        it.TransformShapeToPolygon(ps, F, 0, pcbnew.FromMM(0.002), pcbnew.ERROR_INSIDE)
        return ps
    for z in board.Zones():
        if z.IsOnLayer(F) and not on(z) and z.IsFilled():
            add(z.GetFilledPolysList(F), f"{z.GetNetname() or 'no-net'} fill")
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.IsOnLayer(F) and not on(p):
                add(poly(p), f"{fp.GetReference()} pad {p.GetNumber()} ({p.GetNetname().lstrip('/')})")
    for t in board.GetTracks():
        if t.IsOnLayer(F) and not on(t):
            add(poly(t), f"{'via' if t.GetClass() == 'PCB_VIA' else 'track'} ({t.GetNetname().lstrip('/')})")
    gnd = [z for z in board.Zones() if z.IsOnLayer(pcbnew.In1_Cu) and z.GetNetname() == "GND"]
    r["gaps"], r["no_plane"] = [], 0.0
    for t in ts:
        if t.GetLayer() != F:
            continue
        pts = _samples(t)
        hw, w = mm(t.GetWidth()) / 2, round(mm(t.GetWidth()), 4)
        for (px, py) in pts:
            d, lab = min(((_seg_dist(px, py, *e[:4]), e[4]) for e in edges), default=(1e9, ""))
            r["gaps"].append((d - hw, w, t.GetNetname().lstrip("/"), lab))
            v = pcbnew.VECTOR2I(pcbnew.FromMM(px), pcbnew.FromMM(py))
            if not any(z.GetFilledPolysList(pcbnew.In1_Cu).Contains(v) for z in gnd):
                r["no_plane"] += mm(t.GetLength()) / max(1, len(pts) - 1)
    return r


def pair_spacing(board, a, b):
    """Edge-to-edge spacing between the top-layer tracks of nets a and b, sampled along a."""
    mm = pcbnew.ToMM
    ta = [t for t in board.GetTracks() if t.GetNetname().lstrip("/") == a and t.GetClass() != "PCB_VIA"]
    tb = [t for t in board.GetTracks() if t.GetNetname().lstrip("/") == b and t.GetClass() != "PCB_VIA"]
    out = []
    for t in ta:
        for (px, py) in _samples(t):
            out.append(min(_seg_dist(px, py, mm(u.GetStart().x), mm(u.GetStart().y), mm(u.GetEnd().x),
                                     mm(u.GetEnd().y)) - mm(u.GetWidth()) / 2 for u in tb) - mm(t.GetWidth()) / 2)
    return sorted(out)


def main():
    pcb = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(pcb)), "jlcpcb")
    name = os.path.splitext(os.path.basename(pcb))[0]

    # 1. the board must be clean.  KiCad rewrites the project file while it is open, which can
    #    loosen or tighten the rules, so the generator's rules are written back first.
    here = os.path.dirname(os.path.abspath(__file__))
    res = subprocess.run([sys.executable, os.path.join(here, "gen_pcb.py"), os.path.splitext(pcb)[0] + ".net",
                          pcb, "--stage", "project"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode:
        sys.exit("could not restore the project rules:\n" + res.stdout + res.stderr)
    clear_outputs(out, name)
    report = os.path.join(out, "drc.json")
    os.makedirs(out, exist_ok=True)
    run("pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity", "-o", report, pcb)
    with open(report, encoding="utf-8") as f:
        drc = json.load(f)
    bad = problems(drc)
    if bad:
        sys.exit(f"design-rule check reports {len(bad)} problems (see {report}): nothing written\n"
                 + "\n".join(f"    {v['type']}: {v['description']}" for v in bad[:20]))
    os.remove(report)
    print(f"DRC clean: {len(split_parity(drc)[0])} expected J1 note (keyed pin 4), "
          f"{len(split_accepted(drc)[0])} accepted items:")
    for v in split_accepted(drc)[0]:
        print(f"    {v['type']}: {ACCEPTED[_key(v)]}")     # BR-02-85: drc_check's key (two-item and via-count kinds)

    # 2. Gerbers and drill files.  Castellated pads (J1) are plated holes on the outline: KiCad
    #    writes them to the PTH drill file, which is how JLCPCB wants them.
    gdir = tempfile.mkdtemp()                # the loose files are only needed to build the zip
    run("pcb", "export", "gerbers", "--layers", LAYERS, "--subtract-soldermask", "--check-zones",
        "--no-x2", "--no-netlist", "-o", gdir + os.sep, pcb)
    run("pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
        "--excellon-separate-th", "--excellon-oval-format", "alternate", "-o", gdir + os.sep, pcb)
    files = sorted(f for f in os.listdir(gdir) if not f.endswith(".gbrjob"))
    sizes = {f: os.path.getsize(os.path.join(gdir, f)) for f in files}
    zpath = os.path.join(out, name + "_gerbers.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            fix_stamps(os.path.join(gdir, f))
            info = zipfile.ZipInfo(f, date_time=STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(os.path.join(gdir, f), "rb") as src:
                z.writestr(info, src.read())
    shutil.rmtree(gdir)

    # 3. assembly drawing for the bench (not uploaded): black and white so it does not follow the
    #    editor's colour theme; DNP parts crossed out; pads sketched with their numbers.
    apdf = os.path.join(out, name + "_assembly.pdf")
    run("pcb", "export", "pdf", "--mode-single", "--layers", ASSEMBLY_LAYERS, "--black-and-white",
        "--include-border-title", "--scale", "0", "--sketch-pads-on-fab-layers",
        "--crossout-DNP-footprints-on-fab-layers", "--no-property-popups", "-o", apdf, pcb)
    fix_stamps(apdf)

    # 4. BOM and placement, straight from the board
    board = pcbnew.LoadBoard(pcb)
    origin = board.GetDesignSettings().GetAuxOrigin()
    fitted, skipped, no_fab_ref, castell, plated = [], [], [], [], []
    for fp in sorted(board.GetFootprints(), key=lambda f: ref_key(f.GetReference())):
        get = lambda k: fp.GetFieldText(k) if fp.HasField(k) else ""
        ref = fp.GetReference()
        row = {"ref": ref, "value": fp.GetValue(), "fp": str(fp.GetFPID().GetLibItemName()),
               "mfr": get("Manufacturer"), "mpn": get("MPN"), "supplier": get("Supplier"), "pn": get("Supplier PN"),
               "x": pcbnew.ToMM(fp.GetPosition().x - origin.x), "y": -pcbnew.ToMM(fp.GetPosition().y - origin.y),
               "rot": fp.GetOrientationDegrees() % 360,
               "side": "Top" if fp.GetLayer() == pcbnew.F_Cu else "Bottom"}
        if fp.IsExcludedFromBOM() or fp.IsExcludedFromPosFiles():
            row["why"] = "not a part: excluded from BOM and position files (board copper)"
        elif fp.IsDNP():
            row["why"] = "do not populate (DNP)"
        elif fp.GetAttributes() & pcbnew.FP_THROUGH_HOLE:
            row["why"] = "through-hole, fitted by hand"
        elif not (row["supplier"] == "LCSC" and row["pn"].startswith("C")):
            row["why"] = f"no LCSC number (supplier: {row['supplier'] or 'none'})"
        (skipped if "why" in row else fitted).append(row)
        # the assembly drawing needs every reference on F.Fab: the field itself, or a ${REFERENCE} text
        on_fab = (fp.Reference().GetLayer() == pcbnew.F_Fab and fp.Reference().IsVisible()) or any(
            isinstance(t, pcbnew.PCB_TEXT) and t.GetLayer() == pcbnew.F_Fab and t.IsVisible()
            and t.GetText() == "${REFERENCE}" for t in fp.GraphicalItems())
        if not on_fab:
            no_fab_ref.append(ref)
        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and p.GetDrillSizeX() > 0:
                s = p.GetSize(pcbnew.F_Cu)
                plated.append((pcbnew.ToMM(p.GetDrillSizeX()), pcbnew.ToMM(min(s.x, s.y)), ref))
            if p.GetProperty() == pcbnew.PAD_PROP_CASTELLATED:
                castell.append((ref, p.GetNumber(), pcbnew.ToMM(p.GetDrillSizeX()),
                                pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))
    n_parts = len(fitted) + len(skipped)

    groups = {}
    for r in fitted:
        groups.setdefault((r["pn"], r["value"], r["fp"]), []).append(r)
    with open(os.path.join(out, "bom_jlcpcb.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Manufacturer", "MPN"])
        for (pn, value, fpname), rows in groups.items():
            w.writerow([value, ",".join(r["ref"] for r in rows), fpname, pn, rows[0]["mfr"], rows[0]["mpn"]])
    with open(os.path.join(out, "cpl_jlcpcb.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in fitted:
            w.writerow([r["ref"], f"{r['x']:.4f}mm", f"{r['y']:.4f}mm", r["side"], f"{r['rot']:.0f}"])
    with open(os.path.join(out, "not_fitted_by_jlcpcb.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Value", "Footprint", "Manufacturer", "MPN", "Supplier", "Supplier PN", "Reason"])
        for r in skipped:
            w.writerow([r["ref"], r["value"], r["fp"], r["mfr"], r["mpn"], r["supplier"], r["pn"], r["why"]])

    # 5. board figures for the order notes, from the board itself
    edges = [d for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]
    stroke = max(d.GetWidth() for d in edges)
    bb = board.GetBoardEdgesBoundingBox()
    size = (pcbnew.ToMM(bb.GetWidth() - stroke), pcbnew.ToMM(bb.GetHeight() - stroke))
    corners = [(pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)) for d in edges for p in (d.GetStart(), d.GetEnd())]
    corner_gap = min(math.dist(c[3:5], k) for c in castell for k in corners) if castell else None
    plated += [(pcbnew.ToMM(v.GetDrillValue()), pcbnew.ToMM(v.GetWidth(pcbnew.F_Cu)), "via")
               for v in board.GetTracks() if v.GetClass() == "PCB_VIA"]
    smallest = min(h[0] for h in plated)
    small = [h for h in plated if h[0] == smallest]
    small_ring = min(h[1] for h in small)
    small_where = sorted({h[2] for h in small}, key=ref_key)
    # as-built impedance lines, castellation spacing and the board file's own stack-up (BR-02-82)
    fig = {"rf": line_figures(board, RF_NETS), "can": line_figures(board, BUS_NETS)}
    fig["can"]["spacing"] = pair_spacing(board, *BUS_NETS)
    holes = sorted(castell, key=lambda c: (c[3], c[4]))
    fig["hole_gap"] = min((math.dist(p[3:5], q[3:5]) - (p[2] + q[2]) / 2 for p, q in zip(holes, holes[1:])),
                          default=None)
    with open(pcb, encoding="utf-8") as f:
        m = re.search(r'\(layer "dielectric 1".*?\(thickness ([\d.]+)\).*?\(material "([^"]*)"\)', f.read(), re.S)
    fig["kicad_d1"] = (float(m.group(1)), m.group(2)) if m else None
    fig["inner_tracks"] = sum(1 for t in board.GetTracks() if t.GetClass() != "PCB_VIA"
                              and t.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu))
    write_notes(os.path.join(out, "ORDER_NOTES.md"), name, size, board.GetCopperLayerCount(),
                pcbnew.ToMM(board.GetDesignSettings().GetBoardThickness()), castell, corner_gap,
                (smallest, small_ring, len(small), small_where), skipped, len(fitted), len(groups), fig)

    print(f"board {size[0]:.2f} x {size[1]:.2f} mm, {board.GetCopperLayerCount()} layers, "
          f"{pcbnew.ToMM(board.GetDesignSettings().GetBoardThickness()):.2f} mm nominal")
    print(f"gerbers: {len(files)} files -> {zpath}")
    for f in files:
        print("   ", f, sizes[f])
    print(f"castellated holes: {len(castell)} ({', '.join(f'{c[0]}.{c[1]}' for c in castell)}), "
          f"nearest outline corner {corner_gap:.2f} mm" if castell else "castellated holes: none")
    print(f"assembly drawing: {apdf} ({n_parts} parts; references not on F.Fab: {no_fab_ref or 'none'})")
    print(f"assembly: {len(fitted)} parts in {len(groups)} BOM lines; not fitted: "
          + ", ".join(f"{r['ref']} ({r['why']})" for r in skipped))

    # 6. read-back: the counts this board must give, and BOM / CPL / board agreement
    errs = []
    got = {"files": len(files), "fitted": len(fitted), "bom_lines": len(groups),
           "not_fitted": tuple(r["ref"] for r in skipped)}
    for k, v in EXPECTED.items():
        if got[k] != v:
            errs.append(f"{k}: expected {v}, got {got[k]}")
    if no_fab_ref:
        errs.append(f"references not on F.Fab: {no_fab_ref}")
    with open(os.path.join(out, "cpl_jlcpcb.csv"), encoding="utf-8") as f:
        cpl = [r["Designator"] for r in csv.DictReader(f)]
    with open(os.path.join(out, "bom_jlcpcb.csv"), encoding="utf-8") as f:
        bom = [d for r in csv.DictReader(f) for d in r["Designator"].split(",")]
    fit = [r["ref"] for r in fitted]
    if sorted(cpl) != sorted(fit) or sorted(bom) != sorted(fit) or len(set(cpl)) != len(cpl):
        errs.append("BOM, CPL and board disagree on the fitted parts")
    if set(fit) & set(got["not_fitted"]):
        errs.append("a part is both fitted and not fitted")
    if errs:
        print("read-back check FAILED:\n    " + "\n    ".join(errs))
        sys.exit(4)
    print(f"read-back check: counts as EXPECTED; BOM, CPL and board agree on {len(fit)} fitted parts")


def _mil(v):
    """A calculator figure as printed (13.73, 20.0) with its mm value, rounded half up."""
    return f"{v} mil ({math.floor(v * MIL * 1e4 + 0.5 + 1e-9) / 1e4} mm)"


def _silk_items():
    """The accepted bottom-silkscreen DRC items, by kind, as short names."""
    def nm(desc):
        m = re.match(r"PCB text '(.*)' on", desc, re.S)
        if not m:
            return "the logo polygon"
        lines = m.group(1).split("\n")
        return "'" + lines[0] + ("' and the line under it" if len(lines) > 1 else "'")
    kinds = {}
    for key in ACCEPTED:     # BR-02-85: only the one-item silkscreen kinds; other keys have other shapes
        if key[0] in ("text_thickness", "silk_over_copper") and len(key) == 3:
            kinds.setdefault(key[0], []).append(nm(key[1]))
    return kinds


def impedance_lines(fig):
    """The impedance section: specified figures, as-built figures measured by line_figures(), and
    what to ask JLCPCB for: only what the routed board matches."""
    rf, can = fig["rf"], fig["can"]
    r4 = lambda v: math.floor(v * MIL * 1e4 + 0.5 + 1e-9) / 1e4
    rf_w, rf_g = r4(RF_SPEC[2]), r4(RF_SPEC[3])
    can_w, can_s = r4(CAN_SPEC[2]), r4(CAN_SPEC[3])
    L = [
        "Specified (docs/STACKUP.md; the user's JLCPCB impedance-calculator run in force, "
        f"{STACKUP_RECORD}):",
        "",
        f"- RF line ({', '.join(RF_NETS)}): {RF_SPEC[0]} ohm, \"{RF_SPEC[1]}\", L1 over L2: track "
        f"{_mil(RF_SPEC[2])}, trace to copper {_mil(RF_SPEC[3])}.",
        f"- CAN bus ({', '.join(BUS_NETS)}): {CAN_SPEC[0]} ohm, \"{CAN_SPEC[1]}\", L1 over L2: tracks "
        f"{_mil(CAN_SPEC[2])}, spacing {_mil(CAN_SPEC[3])}.",
        "",
        "As routed (measured on the board by `scripts/gen_fab.py`: track edge to the nearest copper of "
        "another net on L1, sampled every 0.05 mm, fills included):",
        "",
    ]
    ask = []
    # RF: the widest track is the series line; narrower ones are stubs to the shunt parts
    if rf["widths"]:
        w = max(rf["widths"])
        stubs = sorted(x for x in rf["widths"] if x != w)
        g = sorted(r[0] for r in rf["gaps"] if r[1] == w)
        under = {}
        for r in rf["gaps"]:
            if r[1] == w and r[0] < RF_CLEAR - 0.005:
                k = under.setdefault(r[3], [9.0, 0])
                k[0], k[1] = min(k[0], r[0]), k[1] + 1
        L.append(f"- RF line: track {w:.4f} mm, {rf['widths'][w]:.1f} mm long, on {', '.join(rf['layers'])}, "
                 f"{rf['vias']} vias" + (f"; stubs to the shunt parts {', '.join(f'{s:.2f}' for s in stubs)} mm"
                                         if stubs else "") +
                 f". Gap to other copper: typical (median) {g[len(g) // 2]:.3f} mm, smallest {g[0]:.3f} mm.")
        if under:
            L.append(f"  Under {RF_CLEAR:.3f} mm along about {sum(v[1] for v in under.values()) * 0.05:.1f} mm: "
                     + "; ".join(f"{v[0]:.3f} mm to {k}" for k, v in sorted(under.items(), key=lambda kv: kv[1][0]))
                     + ". The board's rules allow 0.127 mm there: at U2's pins and at the match parts' ground pads "
                     "(hardware/obd2_dongle.kicad_dru, \"RF line at U2's pins\" and \"RF line at the match parts' "
                     "ground pads\").")
        if rf.get("no_plane", 0) > 0.01:
            L.append(f"  About {rf['no_plane']:.2f} mm of it has no L2 ground under it (at its ends).")
        ok = abs(w - rf_w) <= MATCH and abs(g[len(g) // 2] - rf_g) <= MATCH
        if ok:
            ask.append(f"the RF line at {RF_SPEC[0]} ohm")
        else:
            L.append(f"  Does not match the specification: track {w:.4f} mm against {rf_w:.4f} mm "
                     f"({(w - rf_w) / rf_w * 100:+.0f} %), gap {g[len(g) // 2]:.3f} mm against {rf_g:.3f} mm "
                     f"({(g[len(g) // 2] - rf_g) / rf_g * 100:+.0f} %). Its impedance on this stack-up is not calculated.")
    # CAN: one width each, and the spacing between the two lines
    if can["widths"]:
        ws = sorted(can["widths"])
        g = sorted(r[0] for r in can["gaps"])
        sp = can["spacing"]
        coupled = bool(sp) and abs(sp[0] - can_s) <= MATCH and abs(sp[len(sp) // 2] - can_s) <= MATCH
        L.append(f"- CAN bus: tracks {', '.join(f'{x:.3f}' for x in ws)} mm, "
                 + ", ".join(f"{n} {v:.1f} mm" for n, v in sorted(can["length"].items()))
                 + f" long, on {', '.join(can['layers'])}, {can['vias']} vias. Gap to other copper: smallest {g[0]:.3f} mm.")
        if sp:
            L.append(f"  The two lines are {sp[0]:.2f} to {sp[-1]:.2f} mm apart (edge to edge): "
                     + ("routed as a coupled pair." if coupled else
                        f"they are routed as two single lines, not as a coupled pair at {can_s:.4f} mm, so a "
                        "differential impedance does not describe them."))
        if can.get("no_plane", 0) > 0.01:
            L.append(f"  About {can['no_plane']:.1f} mm of the two lines in all has no L2 ground under it, next to "
                     "the connector's header pads (the plane's clearance round them).")
        w_ok = all(abs(x - can_w) <= MATCH for x in ws)
        if w_ok and coupled:
            ask.append(f"the CAN pair at {CAN_SPEC[0]} ohm differential")
        elif not w_ok:
            L.append(f"  Track width does not match the specification: {', '.join(f'{x:.3f}' for x in ws)} mm "
                     f"against {can_w:.4f} mm ({(ws[0] - can_w) / can_w * 100:+.0f} %).")
    L += ["", "What to ask JLCPCB for:", ""]
    if ask:
        L.append(f"- Impedance control on {' and '.join(ask)}, with the figures above; nothing else.")
    else:
        L.append("- No impedance control with these files: neither line as routed matches the specified figures. "
                 "The board must be re-routed to them first (or the figures recalculated for the routed copper).")
    L += [
        "- Testing: JLCPCB's laminated-structures page offers standard impedance testing free at +/-20 % and "
        "precision testing at a charge (datasheets/JLCPCB_laminated-structures.txt, line 134); its capability "
        "page gives +/-10 % as standard, +/-5 % on request (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt, "
        "lines 406-407). The two pages differ.",
        "- The impedance of the routed lines is not verified (no field solver, no coupon).",
    ]
    return L


def write_notes(path, name, size, layers, nominal, castell, corner_gap, small, skipped, n_fit, n_lines, fig):
    """ORDER_NOTES.md: plain notes for the person ordering.  Figures from the board where it has
    them; everything else cites a public file in the repository (design/ is private)."""
    holes = ", ".join(f"pin {c[1]}" for c in castell)
    drill = sorted({c[2] for c in castell})
    standard = "Standard" in STACKUP
    d1 = fig.get("kicad_d1")
    L = [
        f"# JLCPCB order notes: {name}",
        "",
        f"{TITLE}, revision {REVISION}. Made by `scripts/gen_fab.py` from the board in this repository; "
        f"do not edit by hand. Dates in the files: {REVIEW_DATE}.",
        "Prices are not given here: read them from the order form.",
        "",
        "## Files",
        "",
        f"- `{name}_gerbers.zip`: upload as the Gerber file (4 copper layers, masks, silkscreens, pastes, outline, PTH and NPTH drill files).",
        "- `bom_jlcpcb.csv` and `cpl_jlcpcb.csv`: upload for PCB assembly.",
        "- `not_fitted_by_jlcpcb.csv`: parts JLCPCB does not fit (below).",
        f"- `{name}_assembly.pdf`: assembly drawing for the bench, all references; not uploaded.",
        "",
        "## Board",
        "",
        f"- Size {size[0]:.1f} x {size[1]:.1f} mm (from the outline). The outline has routed notches, including the "
        "antenna notch in one corner; they are in the Edge_Cuts file.",
        f"- {layers} layers, 1 oz outer and 0.5 oz inner copper. Thickness: select {ORDER_THICKNESS:.1f} mm "
        f"(the board file says {nominal:.1f} mm nominal); finished thickness {FINISHED}.",
        f"- Stack-up: in the order form's Layer Stackup dialog select `{STACKUP_BUTTON}` "
        "(datasheets/JLCPCB_order-form_stackup-dialog_1.0mm.txt). JLCPCB's impedance calculator names it "
        f"`{STACKUP}`" + (", a standard stack-up" if standard else "") + f" ({STACKUP_RECORD}). Layer table: "
        "docs/STACKUP.md.",
    ]
    if d1 and abs(d1[0] - L1_L2) > 0.001:
        L.append(f"- The board file's own KiCad stack-up still has {d1[1]} {d1[0]:g} mm under L1, not this stack-up's "
                 f"{L1_L2:g} mm. JLCPCB does not receive it (the zip holds no job file); it matters to KiCad only.")
    L += [
        "- L1 top (parts), L2 In1 ground plane, L3 In2 +3V3 plane, L4 bottom. "
        + (f"{fig['inner_tracks']} short track pieces on L2 and L3." if fig["inner_tracks"] else "No tracks on L2 or L3."),
        f"- Smallest plated hole: {small[0]:.2f} mm drill with a {small[1]:.2f} mm pad, {small[2]} holes "
        f"({', '.join(small[3])}). JLCPCB charges more for \"0.2mm or 0.25mm hole size with via diameter less than "
        "0.45mm\" (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt, line 203): "
        + ("these pads are not less than 0.45 mm; check which via option the order form needs."
           if small[1] >= 0.45 - 1e-6 else "this applies; select the matching via option on the order form."),
        "",
        "## Impedance control",
        "",
    ]
    L += impedance_lines(fig)
    L += [
        "",
        "## Castellated holes",
        "",
        f"- {len(castell)} plated half-holes on the J1 edge ({holes}; pin 4 is the key and has none), "
        f"drill {', '.join(f'{d:.1f}' for d in drill)} mm, centred on the outline, copper and mask open on both sides.",
        "- Select \"Castellated Holes: Yes\". With No, JLCPCB makes them with the ordinary process and does not "
        "promise the quality; Yes costs extra (datasheets/JLCPCB_castellated-holes_help.txt, Notes 1 and 2).",
        f"- JLCPCB minimums met: hole 0.6 mm and hole to hole 0.6 mm (datasheets/JLCPCB_castellated-holes_help.txt, "
        f"Note 3; here {min(drill):.1f} mm and {fig['hole_gap']:.2f} mm edge to edge); board 10 x 10 mm and "
        "thickness 0.6 mm (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt, lines 223-230, which give 0.5 mm "
        "for hole and hole to hole).",
        f"- JLCPCB's blog recommends at least 3.0 mm (5.0 mm preferred) from a hole to a board corner; the nearest "
        f"outline corner here is {corner_gap:.2f} mm from a castellated hole centre "
        "(datasheets/JLCPCB_castellated-PCBs_design-requirements.txt, Table 2).",
        "- No V-cut on the castellated edge: JLCPCB mills it (same file, Panelising).",
        "",
        "## Assembly",
        "",
        f"- JLCPCB fits {n_fit} parts in {n_lines} BOM lines, top side only.",
        "- Economic PCBA cannot be used: it does not support castellated holes"
        + (" (the stack-up, a standard one, would be allowed)" if standard else
           " or special stack-ups") + ". Standard PCBA supports both, but its smallest single board is 70 x 70 mm, "
        "so this board must be ordered as a panel of at least 70 x 70 mm (datasheets/JLCPCB_pcba-capabilities.txt "
        "lines 85-122). These files are a single board: the panel (JLCPCB's or the user's) is still to be decided.",
        "- Rotations in the CPL are KiCad's; check every part in JLCPCB's placement preview before paying.",
        "- Parts not assembled by JLCPCB:",
    ]
    L += [f"  - {r['ref']} {r['value']}: {r['why']}" for r in skipped]
    silk = _silk_items()
    L += [
        "",
        "## Silkscreen",
        "",
        f"- KiCad's DRC reports {len(silk.get('text_thickness', []))} bottom texts with strokes under the minimum "
        f"line width ({', '.join(silk.get('text_thickness', []))}) and {len(silk.get('silk_over_copper', []))} "
        f"bottom items partly over exposed copper, where the mask clips them ({', '.join(silk.get('silk_over_copper', []))}). "
        "JLCPCB's minimum line width is 0.15 mm (datasheets/JLCPCB_pcb-capabilities_2026-11-28.txt, lines 357-359). "
        "Each is accepted by name in scripts/drc_check.py: the texts are in Arial, and the user judges them on the "
        "first boards.",
        "",
        "## From memory, not verified",
        "",
        "- The Gerber and drill settings in scripts/gen_fab.py (Protel extensions, no X2, no netlist, mask "
        "subtracted from silk, Excellon in mm, PTH and NPTH in separate files, alternate oval drill mode) are "
        "JLCPCB's KiCad guide as remembered; the guide is not on file.",
    ]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")


main()
