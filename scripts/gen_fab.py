"""Manufacturing files for JLCPCB from the routed board.

    KPY scripts/gen_fab.py hardware/obd2_dongle.kicad_pcb [hardware/jlcpcb]

Writes into the output folder (default: jlcpcb/ beside the board), which holds nothing else:
    obd2_dongle_gerbers.zip       copper, mask, paste, silkscreen, outline and drill files (JLCPCB takes a zip only)
    bom_jlcpcb.csv                Comment, Designator, Footprint, LCSC Part #  (parts JLCPCB fits)
    cpl_jlcpcb.csv                Designator, Mid X, Mid Y, Layer, Rotation    (same parts)
    not_fitted_by_jlcpcb.csv      parts with no LCSC number or with through-hole pins

Refuses to run if KiCad's design-rule check reports any violation, any unconnected item or
any schematic-parity item other than the expected unused-J1962-pin notes of the bench header
J1 (see drc_check.py).  Rotations are KiCad's own: JLCPCB's reel orientation differs for
some packages and has to be checked in their placement preview.
"""
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_env                                        # noqa: E402  KiCad install locations
from drc_check import problems, split_parity            # noqa: E402
from qc_report import REVIEW_DATE                       # noqa: E402

pcbnew = kicad_env.require_pcbnew("gen_fab.py")
LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"
# KiCad stamps every Gerber and drill file with the export time (and the local time zone).
# The stamps are set to the review date instead, and the zip entries get the same date, so an
# unchanged board gives a byte-identical zip.
STAMP = (int(REVIEW_DATE[:4]), int(REVIEW_DATE[5:7]), int(REVIEW_DATE[8:10]), 0, 0, 0)
STAMPS = ((re.compile(r"(TF\.CreationDate,)[0-9T:+-]+"), r"\g<1>" + REVIEW_DATE + "T00:00:00+00:00"),
          (re.compile(r"(\) date )\d{4}-\d\d-\d\d \d\d:\d\d:\d\d"), r"\g<1>" + REVIEW_DATE + " 00:00:00"),
          (re.compile(r"(DRILL file KiCad .* date )[0-9T:+-]+"), r"\g<1>" + REVIEW_DATE + "T00:00:00"))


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
    print(f"DRC clean ({len(split_parity(drc)[0])} expected J1 notes: unused J1962 pins on the bench header)")

    # 2. Gerbers and drill files
    shutil.rmtree(os.path.join(out, "gerbers"), ignore_errors=True)      # left by an earlier version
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

    # 3. BOM and placement, straight from the board
    board = pcbnew.LoadBoard(pcb)
    origin = board.GetDesignSettings().GetAuxOrigin()
    fitted, skipped = [], []
    for fp in sorted(board.GetFootprints(), key=lambda f: (f.GetReference()[0], int("".join(c for c in f.GetReference() if c.isdigit()) or 0))):
        get = lambda k: fp.GetFieldText(k) if fp.HasField(k) else ""
        row = {"ref": fp.GetReference(), "value": fp.GetValue(), "fp": str(fp.GetFPID().GetLibItemName()),
               "mfr": get("Manufacturer"), "mpn": get("MPN"), "supplier": get("Supplier"), "pn": get("Supplier PN"),
               "x": pcbnew.ToMM(fp.GetPosition().x - origin.x), "y": -pcbnew.ToMM(fp.GetPosition().y - origin.y),
               "rot": fp.GetOrientationDegrees() % 360,
               "side": "Top" if fp.GetLayer() == pcbnew.F_Cu else "Bottom",
               "tht": any(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for p in fp.Pads() if p.GetNumber())
                      and not any(p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for p in fp.Pads())}
        if row["supplier"] == "LCSC" and row["pn"].startswith("C") and not row["tht"]:
            fitted.append(row)
        else:
            row["why"] = "through-hole" if row["tht"] else f"no LCSC number (supplier: {row['supplier'] or 'none'})"
            skipped.append(row)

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

    bb = board.GetBoardEdgesBoundingBox()
    print(f"board {pcbnew.ToMM(bb.GetWidth()):.2f} x {pcbnew.ToMM(bb.GetHeight()):.2f} mm, "
          f"{board.GetCopperLayerCount()} layers, {pcbnew.ToMM(board.GetDesignSettings().GetBoardThickness()):.2f} mm thick")
    print(f"gerbers: {len(files)} files -> {zpath}")
    for f in files:
        print("   ", f, sizes[f])
    print(f"assembly: {len(fitted)} parts in {len(groups)} BOM lines; not fitted: "
          + ", ".join(f"{r['ref']} ({r['why']})" for r in skipped))


main()
