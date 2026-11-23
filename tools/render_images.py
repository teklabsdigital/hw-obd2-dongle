"""Pictures of the board and schematic for the README, written to docs/images/.

    python3 tools/render_images.py

Writes 3d_angled.png, 3d_top.png, 3d_converter.png, schematic.pdf and, on macOS only
(tools/pdfpage.swift), schematic_p1..3.png.  Needs only kicad-cli (found through
scripts/kicad_env.py).  Run it after build.py; it works from any current directory.

The 3D renders use --quality user, which is KiCad's 3D-viewer settings on this machine
(KiCad's defaults: shadows and reflections on, back floor off).  --quality high turns the back
floor on, and in the straight-down views that leaves blurred ghost shadows around the board.
"""
import os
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
PAGES = 3                       # schematic pages (gen_obd.py)

LOOK = ["--quality", "user", "--background", "opaque"]
BIG = ["--width", "1600", "--height", "1200"]
RENDERS = {
    "3d_angled.png": BIG + ["--rotate", "-45,0,45", "--perspective", "--floor", "--zoom", "0.95",
                            "--pan", "0.6,1.75,0"],     # board centred, filling the frame
    "3d_top.png": BIG + ["--side", "top"],
    # buck converter close-up: U1, L1, input capacitors C3 / C4 and output capacitors C9 / C10
    "3d_converter.png": ["--width", "1600", "--height", "900", "--side", "top", "--zoom", "3.6",
                         "--pan", "-2.25,-2.93,0"],
}


def cli(*args):
    res = subprocess.run([kicad_env.kicad_cli(), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode:
        sys.exit("kicad-cli failed: " + " ".join(args) + "\n" + res.stdout[-2000:] + res.stderr[-2000:])


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, args in RENDERS.items():
        print("render", name, flush=True)
        cli("pcb", "render", *LOOK, *args, "-o", os.path.join(OUT, name), PCB)

    print("schematic", flush=True)
    pdf = os.path.join(OUT, "schematic.pdf")
    cli("sch", "export", "pdf", "-o", pdf, SCH)
    if sys.platform == "darwin" and shutil.which("swift"):
        tool = os.path.join(ROOT, "tools", "pdfpage.swift")
        for page in range(1, PAGES + 1):
            png = os.path.join(OUT, f"schematic_p{page}.png")
            subprocess.run(["swift", tool, pdf, str(page), png, "2"], check=True, capture_output=True)
            print("  ", os.path.basename(png))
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
