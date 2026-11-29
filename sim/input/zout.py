"""Output impedance of the input filter seen from U1 VIN, against the regulator's negative input
resistance. A calculation (complex arithmetic, standard library), not a simulation: frequency sweeps
are not supported by spice.py. It is tied to the generated circuit by --check, which compares it
with the simulator's transient points (scenario rows S04 in sim/input/results/results.csv) and fails
on a difference above 5 %.

Topology (from hardware/obd2_dongle.net via sim/input/input.cir): source (Rw, Lw) - F1 - D1 - node K
(C2 to GND; R1+R2 to GND) - L2 - R3 - VIN (C3, C4, C21+R49, R4+R5 to GND). D2 is off below 64 V and
left out. D1 is its small-signal resistance N Vt / I at the DC load current, in parallel with its\ndiffusion capacitance TT I / (N Vt), plus RS (model S1M_SI).
Values as in sim/models/ and the netlist; source corners and DC-bias fractions as in scenarios.csv
(assumed, from memory, not verified).

Criterion used (BR-02-46): peak |Zout| at most half the magnitude of the regulator's negative input
resistance V^2 / P at the same input voltage (a 6 dB margin on Middlebrook's |Zout| < |Zin|; the 6 dB
figure is a choice, from memory, not from a file). Also AN-2162 4.4 eq 6 and 7 (datasheets/
U1_AN-2162_conducted-EMI_SNVA489C.txt lines 256 to 260): Cd >= 4 x CIN, ESRd about sqrt(Lf / CIN).

Written here for BR-02-46.
    python3 sim/input/zout.py [--check]
"""
import cmath
import csv
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
P = 2.2                       # W, as scenarios.csv
VT = 1.380649e-23 * 300.15 / 1.602176634e-19
D1_N, D1_RS, D1_TT = 1.8, 0.04, 4.4e-6   # sim/models/D1_S1M_standin.lib
R_F1, R_L2, L2, R3, R49 = 0.175, 0.10, 4.7e-6, 1.0, 1.0
C2, C3, C4, C21, ESR = 1e-6, 4.7e-6, 100e-9, 10e-6, 0.010
R12, R45 = 1.039e6, 1.249e6
SRC = {"A": (0.046, 1e-6), "B": (0.262, 4e-6), "C": (0.046, 4e-6)}
KC = {8: 0.85, 12: 0.8, 24: 0.6, 28.8: 0.55}
DAMP = {"no damper": 1e-9, "one C21": 1.0, "two C21": 2.0}


def par(*zs):
    return 1 / sum(1 / z for z in zs)


def zc(c, w):
    return ESR + 1 / (1j * w * c)


def zout(f, v, src, kc, kd, kl2=1.0):
    w = 2 * math.pi * f
    rw, lw = SRC[src]
    i_dc = P / v
    rd = D1_N * VT / i_dc
    cdif = D1_TT * i_dc / (D1_N * VT)          # diffusion capacitance of D1 at the DC current
    zd = par(rd + 0j, 1 / (1j * w * cdif)) + D1_RS
    zk = par(zc(C2 * kc, w), R12 + 0j, zd + R_F1 + rw + 1j * w * lw)
    zser = R3 + R_L2 + 1j * w * L2 * kl2
    zv = par(zc(C3 * kc, w), zc(C4 * kc, w), zc(C21 * kc * kd, w) + R49, R45 + 0j)
    return par(zv, zser + zk)


FREQS = [1e3 * 10 ** (k / 100.0) for k in range(0, 301)]   # 1 kHz to 1 MHz


def peak(v, src, kc, kd):
    best = max(FREQS, key=lambda f: abs(zout(f, v, src, kc, kd)))
    return best, abs(zout(best, v, src, kc, kd))


def table():
    out = ["V,source,C,damper,peak_f_kHz,peak_Z_ohm,Rneg_ohm,ratio,criterion (peak <= Rneg/2)"]
    for v in (8, 12, 24, 28.8):
        for src in ("A", "B", "C"):
            for cname, kc in (("nominal", 1.0), ("derated", KC[v])):
                for dname, kd in DAMP.items():
                    f, z = peak(v, src, kc, kd)
                    rn = v * v / P
                    out.append("%g,%s,%s,%s,%.1f,%.3f,%.1f,%.1f,%s" % (v, src, cname, dname, f / 1e3, z, rn, rn / z,
                                                                       "pass" if z <= rn / 2 else "FAIL"))
    return out


def svg(path):
    W, H, L, B = 760, 440, 70, 50
    zmin, zmax = 0.01, 100.0

    def X(f):
        return L + (math.log10(f) - 3) / 3 * (W - L - 20)

    def Y(z):
        return H - B - (math.log10(max(z, zmin)) - math.log10(zmin)) / (math.log10(zmax) - math.log10(zmin)) * (H - B - 20)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="12">' % (W, H),
             '<rect width="100%" height="100%" fill="white"/>']
    for e in range(3, 7):
        parts.append('<line x1="%.1f" y1="20" x2="%.1f" y2="%d" stroke="#ddd"/><text x="%.1f" y="%d" text-anchor="middle">%s</text>'
                     % (X(10 ** e), X(10 ** e), H - B, X(10 ** e), H - B + 16, {3: "1 kHz", 4: "10 kHz", 5: "100 kHz", 6: "1 MHz"}[e]))
    for e in range(-2, 3):
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#ddd"/><text x="%d" y="%.1f" text-anchor="end">%g ohm</text>'
                     % (L, Y(10 ** e), W - 20, Y(10 ** e), L - 4, Y(10 ** e) + 4, 10 ** e))
    cases = [("no damper, 24 V, source C, derated", 24, "C", KC[24], DAMP["no damper"], "#c0392b"),
             ("one C21, 24 V, source C, derated", 24, "C", KC[24], DAMP["one C21"], "#2471a3"),
             ("two C21, 24 V, source C, derated", 24, "C", KC[24], DAMP["two C21"], "#1e8449"),
             ("one C21, 8 V, source C, derated", 8, "C", KC[8], DAMP["one C21"], "#7d3c98")]
    for k, (name, v, src, kc, kd, col) in enumerate(cases):
        pts = " ".join("%.1f,%.1f" % (X(f), Y(abs(zout(f, v, src, kc, kd)))) for f in FREQS)
        parts.append('<polyline fill="none" stroke="%s" stroke-width="2" points="%s"/>' % (col, pts))
        parts.append('<text x="%d" y="%d" fill="%s">%s</text>' % (L + 10, 36 + 16 * k, col, name))
    for v, col in ((6.62, "#555"), (24, "#999")):
        rn = v * v / P
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" stroke-dasharray="6,4"/><text x="%d" y="%.1f" fill="%s" text-anchor="end">|Rneg| = V^2/P at %g V: %.1f ohm</text>'
                     % (L, Y(rn), W - 20, Y(rn), col, W - 24, Y(rn) - 4, col, v, rn))
    pts = csv_points()
    for (dname, f), zsim in sorted(pts.items()):
        parts.append('<circle cx="%.1f" cy="%.1f" r="4" fill="none" stroke="black"/>' % (X(f), Y(zsim)))
    parts.append('<text x="%d" y="%d">circles: simulator points (scenario S04, 24 V, source C, derated)</text>' % (L + 10, 36 + 16 * 4))
    parts.append('<text x="%d" y="14">|Zout| at U1 VIN (calculation, sim/input/zout.py); BR-02-46</text>' % L)
    parts.append("</svg>")
    with open(path, "w") as fh:
        fh.write("\n".join(parts) + "\n")


def csv_points():
    pts = {}
    path = os.path.join(HERE, "results", "results.csv")
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            if r["id"].startswith("S04-") and r["value"]:
                dname, fk = r["corner"].rsplit(" ", 1)
                pts[(dname, float(fk.replace("kHz", "")) * 1e3)] = float(r["value"])
    return pts


def main(argv):
    lines = table()
    os.makedirs(os.path.join(HERE, "plots"), exist_ok=True)
    with open(os.path.join(HERE, "plots", "zout_table.csv"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    svg(os.path.join(HERE, "plots", "zout.svg"))
    cin = (C3 + C4)
    print("AN-2162 eq 6: Cd >= 4 x CIN: C21 %.1f uF against 4 x %.1f uF = %.1f uF nominal: %s"
          % (C21 * 1e6, cin * 1e6, 4 * cin * 1e6, "met" if C21 >= 4 * cin else "not met"))
    print("AN-2162 eq 7: ESRd about sqrt(Lf/CIN) = %.2f ohm; R49 %.2f ohm" % (math.sqrt(L2 / cin), R49))
    worst = {}
    for ln in lines[1:]:
        c = ln.split(",")
        key = c[3]
        if key not in worst or float(c[7]) < float(worst[key][7]):
            worst[key] = c
    for k, c in worst.items():
        print("worst ratio, %s: %s V source %s %s: peak %.3f ohm at %s kHz, |Rneg| %s ohm, ratio %s, %s"
              % (k, c[0], c[1], c[2], float(c[5]), c[4], c[6], c[7], c[8]))
    bad = 0
    if "--check" in argv:
        for (dname, f), zsim in sorted(csv_points().items()):
            zcal = abs(zout(f, 24, "C", KC[24], DAMP[dname]))
            ok = abs(zcal - zsim) <= 0.05 * zsim
            bad += not ok
            print("%s  %s %g kHz: calculation %.3f ohm, simulator %.3f ohm" % ("pass" if ok else "FAIL", dname, f / 1e3, zcal, zsim))
    print("zout: %s" % ("FAIL" if bad else "done"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
