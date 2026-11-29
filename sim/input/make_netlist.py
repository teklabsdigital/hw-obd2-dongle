"""Module netlist for the input stage: sim/input/input.net, made from hardware/obd2_dongle.net.

Why this exists: the schematic is one sheet, so `spice.py netlist <module>` cannot pick a module by its
sheet. This script copies the exported netlist byte for byte and changes one thing: the Sheetname
property of each part listed in PARTS becomes "input". Every other part, every net and every pin stay
as exported, so `spice.py netlist input --netlist sim/input/input.net` takes exactly these parts and
names the nets that join other parts as edge nodes. Nothing is typed: the circuit still comes from the
schematic. Run it again after every netlist export; `--check` fails when input.net is out of date.

Written here for BR-02-46 (standard library only).

    python3 sim/input/make_netlist.py [--check]
"""
import hashlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "hardware", "obd2_dongle.net")
OUT = os.path.join(ROOT, "sim", "input", "input.net")
MODULE = "input"

# The input stage from J1 pin 1 (VBAT) to U1 pin 2 (VIN), and what hangs on those nets.
PARTS = {
    "F1": "fuse",
    "D1": "reverse-battery diode",
    "D2": "TVS",
    "C2": "filter capacitor, battery side of L2",
    "L2": "filter inductor",
    "R3": "series damping resistor",
    "C3": "regulator input capacitor",
    "C21": "damper capacitor",
    "R49": "damper resistor",
    "C4": "regulator input capacitor, high frequency",
    "R1": "battery sense divider, top",
    "R2": "battery sense divider, bottom",
    "C1": "battery sense filter",
    "R4": "UVLO divider, top (a load on VIN)",
    "R5": "UVLO divider, bottom",
    "C5": "UVLO filter",
    "D12": "VIN reverse clamp, anode GND, cathode VIN (DC-179; added by BR-02-51, DC-180 (7))",
}
# Left out on purpose: J1 (the scenario's source model drives /VBAT), U1 (the scenario's constant-power
# load stands in for it at /VIN), R6 (UVLO hysteresis to +3V3: 4.7 Mohm, under 1 % of the VIN load).


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def make():
    with open(SOURCE, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    out, ref, depth, found, k = [], None, 0, set(), 0
    while k < len(lines):
        line = lines[k]
        if re.match(r"^\s*\(comp\s*$", line):
            ref, depth = None, 0
        m = re.match(r'^\s*\(ref "([^"]+)"\)\s*$', line)
        if m:
            ref = m.group(1)
        if (ref in PARTS and line.strip() == '(name "Sheetname")' and k + 1 < len(lines)
                and re.match(r'^\s*\(value "[^"]*"\)\s*$', lines[k + 1])):
            out.append(line)
            out.append(re.sub(r'\(value "[^"]*"\)', '(value "%s")' % MODULE, lines[k + 1]))
            found.add(ref)
            k += 2
            continue
        out.append(line)
        k += 1
    missing = sorted(set(PARTS) - found)
    if missing:
        raise SystemExit("make_netlist: no Sheetname property found for %s in %s" % (", ".join(missing), SOURCE))
    return sanitise("\n".join(out))


def sanitise(text):
    """BR-02-48 (brief amendment 1): no export time, no absolute path and no user or host name in the
    module netlist, which is committed.  As build.py sanitise_netlist() does for the project netlist:
    a (source "...") keeps its file name only, and the export (date "...") is blanked.  Further, since this
    file is not the published design: every title-block (date "...") is blanked too, and the title-block
    comment values (the author attribution line) are emptied.  Parts, nets and pins are untouched, so the
    circuit spice.py reads is the same."""
    def rel(m):
        return '(source "%s")' % re.split(r"[\\/]", m.group(1))[-1]
    text = re.sub(r'\(source "([^"]*[\\/][^"]*)"\)', rel, text)
    text = re.sub(r'\(date "[^"]*"\)', '(date "")', text)
    text = re.sub(r'(\(comment\s*\(number "\d+"\)\s*\(value )"[^"]*"', r'\1""', text)
    return text


def main(argv):
    text = make()
    if "--check" in argv:
        with open(OUT, encoding="utf-8") as fh:
            same = fh.read() == text
        print("input.net %s hardware/obd2_dongle.net (sha256 %s)" % ("matches" if same else "is OUT OF DATE against",
                                                                     sha(SOURCE)))
        return 0 if same else 1
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    print("sim/input/input.net written from hardware/obd2_dongle.net sha256 %s; %d parts relabelled %s: %s"
          % (sha(SOURCE), len(PARTS), MODULE, " ".join(sorted(PARTS))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
