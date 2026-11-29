"""Pictures of the board and schematic for the README, written to docs/images/.

    python3 tools/render_images.py

Writes 3d_angled.png, 3d_top.png, 3d_bottom.png, 3d_rf.png, schematic.pdf and, on macOS only
(tools/pdfpage.swift), one schematic_pN.png per schematic page.  Needs only kicad-cli (found
through scripts/kicad_env.py).  Run it after build.py; it works from any current directory.

The schematic PDF holds every sheet of hardware/obd2_dongle.kicad_sch.  The script counts the
sheets in the schematic (the root sheet plus one per sub-sheet) and stops if the PDF has a
different number of pages.  Page PNGs left over from a schematic with more pages are deleted.

The 3D renders use --quality user, which is KiCad's 3D-viewer settings on this machine
(KiCad's defaults: shadows and reflections on, back floor off).  --quality high turns the back
floor on, and in the straight-down views that leaves blurred ghost shadows around the board.
"""
import glob
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import kicad_env  # noqa: E402

NAME = "obd2_dongle"
PCB = os.path.join(ROOT, "hardware", NAME + ".kicad_pcb")
SCH = os.path.join(ROOT, "hardware", NAME + ".kicad_sch")
OUT = os.path.join(ROOT, "docs", "images")

LOOK = ["--quality", "user", "--background", "opaque"]
BIG = ["--width", "1600", "--height", "1200"]
RENDERS = {
    "3d_angled.png": BIG + ["--rotate", "-45,0,45", "--perspective", "--floor", "--zoom", "0.95",
                            "--pan", "0.6,1.75,0"],     # board centred, filling the frame
    "3d_top.png": BIG + ["--side", "top"],
    # bottom: licence text, open hardware logo and the castellated J1 edge
    "3d_bottom.png": BIG + ["--side", "bottom"],
    # radio close-up: the ESP32-C5 (U2), its crystal (Y1), the RF match parts, the printed
    # antenna in the top-right corner and the notch cut below it
    "3d_rf.png": ["--width", "1600", "--height", "1000", "--side", "top", "--zoom", "2.2",
                  "--pan", "-2.75,-1.85,0"],
}


def cli(*args):
    res = subprocess.run([kicad_env.kicad_cli(), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode:
        sys.exit("kicad-cli failed: " + " ".join(args) + "\n" + res.stdout[-2000:] + res.stderr[-2000:])


def sheet_count():
    """Pages the schematic should give: the root sheet plus each sub-sheet it places."""
    with open(SCH, encoding="utf-8") as f:
        text = f.read()
    return 1 + len(re.findall(r'\(property "Sheetfile" ', text))


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, args in RENDERS.items():
        print("render", name, flush=True)
        cli("pcb", "render", *LOOK, *args, "-o", os.path.join(OUT, name), PCB)

    pages = sheet_count()
    print(f"schematic ({pages} sheets)", flush=True)
    pdf = os.path.join(OUT, "schematic.pdf")
    cli("sch", "export", "pdf", "-o", pdf, SCH)
    if sys.platform == "darwin" and shutil.which("swift"):
        tool = os.path.join(ROOT, "tools", "pdfpage.swift")
        made = set()
        page = 1
        while True:            # pdfpage.swift exits non-zero past the last page
            png = os.path.join(OUT, f"schematic_p{page}.png")
            res = subprocess.run(["swift", tool, pdf, str(page), png, "2"], capture_output=True)
            if res.returncode:
                break
            made.add(png)
            print("  ", os.path.basename(png))
            page += 1
        if len(made) != pages:
            sys.exit(f"schematic.pdf has {len(made)} pages, the schematic has {pages} sheets")
        for old in sorted(set(glob.glob(os.path.join(OUT, "schematic_p*.png"))) - made):
            os.remove(old)
            print("   removed", os.path.basename(old), "(no such page now)")
    else:
        print("PNG copies of the schematic pages are made only on macOS (tools/pdfpage.swift): skipped")

    total = 0
    for f in sorted(os.listdir(OUT)):
        size = os.path.getsize(os.path.join(OUT, f))
        total += size
        print(f"  {f:24} {size / 1e6:6.2f} MB")
    print(f"  {'total':24} {total / 1e6:6.2f} MB")


if __name__ == "__main__":
    main()
