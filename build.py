"""Build everything from the generator scripts (scripts/), in order.  All output goes into
the KiCad project folder hardware/:

    sch      gen_obd.py   -> obd2_dongle.kicad_sch (+ overview, qc_report and firmware pages, symbol
                             library, library tables, project file; the firmware page is read from
                             firmware/README.md)
    erc      kicad-cli    electrical rule check; stops on any violation
    netlist  kicad-cli    -> obd2_dongle.net (its absolute source path made relative)
    bom      kicad-cli    -> obd2_dongle_bom.csv (grouped, with manufacturer and supplier numbers
                             and a DNP column for not-fitted parts)
                          -> obd2_dongle_bom_lcsc.csv (parts order for LCSC: quantity per board,
                             fitted parts with an LCSC number only)
    board    gen_pcb.py   -> obd2_dongle.kicad_pcb, placed and routed, then KiCad's DRC (DRC.json)
    fab      gen_fab.py   -> jlcpcb/ (Gerber zip, JLCPCB BOM and placement files)

    python3 build.py                 all stages
    python3 build.py board fab       only these (they always run in the order above)

Works from any current directory.  board and fab need KiCad's pcbnew module.  If this Python
cannot import it, they are run with KiCad's own Python (set KICAD_PYTHON to choose it;
`python3 scripts/kicad_env.py` shows the default).  KiCad's locations come from
scripts/kicad_env.py.
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(ROOT, "scripts")
HW = os.path.join(ROOT, "hardware")         # the KiCad project; every command runs in here
sys.path.insert(0, SCRIPTS)
import kicad_env  # noqa: E402

NAME = "obd2_dongle"
SCH, NET, PCB, BOM = NAME + ".kicad_sch", NAME + ".net", NAME + ".kicad_pcb", NAME + "_bom.csv"
STAGES = ("sch", "erc", "netlist", "bom", "board", "fab")
# ${DNP} is KiCad's do-not-populate attribute of each symbol ("DNP" or empty).  It is a column and a
# grouping key, so fitted and not-fitted parts of the same value never share a line (DC-165).
BOM_FIELDS = ("Reference", "${QUANTITY}", "Value", "Manufacturer", "MPN", "Supplier", "Supplier PN",
              "Footprint", "Datasheet", "${DNP}")
BOM_LABELS = ("Reference", "Qty", "Value", "Manufacturer", "MPN", "Supplier", "Supplier PN",
              "Footprint", "Datasheet", "DNP")
BOM_GROUP = ("Value", "Footprint", "MPN", "${DNP}")
# The parts order for LCSC (write_lcsc_bom): counts for one board, fitted LCSC parts only.
BOM_LCSC = NAME + "_bom_lcsc.csv"
BOM_LCSC_LABELS = ("Quantity", "LCSC Part #", "MPN", "Manufacturer", "Value", "Package", "Designator")


def run(cmd, what):
    print(f"--- {what}", flush=True)
    res = subprocess.run(cmd, cwd=HW)
    if res.returncode:
        sys.exit(f"{what} failed (exit code {res.returncode}): {' '.join(cmd)}")


def cli(*args):
    run([kicad_env.kicad_cli(), *args], "kicad-cli " + " ".join(args[:3]))


def pcbnew_python():
    """An interpreter that can import pcbnew: this one, $KICAD_PYTHON or KiCad's own."""
    try:
        import pcbnew  # noqa: F401
        return sys.executable
    except ImportError:
        pass
    path = os.environ.get("KICAD_PYTHON") or kicad_env.kicad_python()
    if not os.path.exists(path):
        sys.exit(kicad_env.pcbnew_hint("build.py (stages board and fab)")
                 + "\nor set KICAD_PYTHON to an interpreter that has pcbnew.")
    return path


def stage_sch():
    run([sys.executable, os.path.join(SCRIPTS, "gen_obd.py"), SCH], "schematic")


def stage_erc():
    with tempfile.TemporaryDirectory() as tmp:
        report = os.path.join(tmp, "erc.json")
        cli("sch", "erc", "--format", "json", "--severity-all", "-o", report, SCH)
        with open(report, encoding="utf-8") as f:
            erc = json.load(f)
    bad = [v for sheet in erc.get("sheets", []) for v in sheet.get("violations", [])]
    for v in bad:
        print(f"    {v.get('severity')} {v.get('type')}: {v.get('description')}")
    if bad:
        sys.exit(f"ERC: {len(bad)} violations")
    print("ERC: 0 violations")


def stage_netlist():
    cli("sch", "export", "netlist", "--format", "kicadsexpr", "-o", NET, SCH)
    sanitise_netlist(os.path.join(HW, NET))


def sanitise_netlist(path):
    """KiCad writes the schematic's absolute path and the export time into the netlist; keep
    only the file name and drop the time, so the file is the same on every machine and run."""
    with open(path, encoding="utf-8") as f:
        text = f.read()

    def rel(m):
        return '(source "%s")' % re.split(r"[\\/]", m.group(1))[-1]
    text = re.sub(r'\(source "([^"]*[\\/][^"]*)"\)', rel, text)
    text = re.sub(r'\(date "\d{4}-\d\d-\d\dT[\d:]+"\)', '(date "")', text)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def stage_bom():
    cli("sch", "export", "bom", "--fields", ",".join(BOM_FIELDS), "--labels", ",".join(BOM_LABELS),
        "--group-by", ",".join(BOM_GROUP), "--ref-range-delimiter", "", "-o", BOM, SCH)
    write_lcsc_bom(os.path.join(HW, BOM), os.path.join(HW, BOM_LCSC))


def write_lcsc_bom(src, dst):
    """A parts order for LCSC, from the grouped BOM: one line per LCSC part number with the count
    for one board.  Only fitted parts whose supplier is LCSC; the rest are printed, not ordered."""
    with open(src, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    lines, skipped = {}, []
    for r in rows:
        refs, qty = r["Reference"].split(","), int(r["Qty"])
        if len(refs) != qty:
            sys.exit(f"LCSC BOM: {r['Reference']} has Qty {qty}, not {len(refs)}")
        if r["DNP"]:
            skipped.append((r["Reference"], "not fitted"))
        elif r["Supplier"] != "LCSC" or not re.fullmatch(r"C\d+", r["Supplier PN"]):
            skipped.append((r["Reference"], f"supplier {r['Supplier']} {r['Supplier PN']}"))
        else:
            line = lines.setdefault(r["Supplier PN"], {"refs": [], "rows": []})
            line["refs"] += refs
            line["rows"].append(r)
    with open(dst, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(BOM_LCSC_LABELS)
        for pn, line in lines.items():
            r = line["rows"][0]
            if any(o["MPN"] != r["MPN"] for o in line["rows"]):
                sys.exit(f"LCSC BOM: {pn} is listed with more than one MPN")
            w.writerow([len(line["refs"]), pn, r["MPN"], r["Manufacturer"], r["Value"],
                        r["Footprint"].split(":")[-1], ",".join(line["refs"])])
    total = sum(len(line["refs"]) for line in lines.values())
    left = sum(len(refs.split(",")) for refs, _ in skipped)
    if total + left != sum(int(r["Qty"]) for r in rows):
        sys.exit("LCSC BOM: part counts do not add up")
    print(f"LCSC BOM: {total} parts in {len(lines)} lines -> {BOM_LCSC}")
    for refs, why in skipped:
        print(f"    not in the LCSC BOM: {refs} ({why})")


def stage_board():
    run([pcbnew_python(), os.path.join(SCRIPTS, "gen_pcb.py"), NET, PCB], "board (place, route, DRC)")


def stage_fab():
    run([pcbnew_python(), os.path.join(SCRIPTS, "gen_fab.py"), PCB, "jlcpcb"], "fabrication files")


def main():
    want = sys.argv[1:] or list(STAGES)
    unknown = [s for s in want if s not in STAGES]
    if unknown:
        sys.exit(f"unknown stage {', '.join(unknown)}; stages: {' '.join(STAGES)}")
    for s in STAGES:
        if s in want:
            globals()["stage_" + s]()
    print("done:", " ".join(s for s in STAGES if s in want))


if __name__ == "__main__":
    main()
