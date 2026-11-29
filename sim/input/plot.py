"""Plots of the input-stage waveforms as SVG files in sim/input/plots/ (standard library only).
Each plot draws one column of one or more waveform files from sim/input/results/. An aid for the
engineer, never a check. Written here for BR-02-46.
    python3 sim/input/plot.py
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
COLS = ["#c0392b", "#2471a3", "#1e8449", "#7d3c98", "#b9770e"]
RUN = "BR-02-51, with D12"           # the unit whose run the plots show (first run BR-02-46)

PLOTS = [
    ("hotplug_28V8_sourceA.svg", "Hot plug-in at 28.8 V, source A (46 mohm, 1 uH), nominal C", "us", 1e6,
     [("S02-35_28.8V_A_kc1_kl21.csv", "/vin", "VIN (V)", 1), ("S02-36_28.8V_A_kc1_kl21.csv", "net-_d1-k_", "C2 node (V)", 1),
      ("S02-34_28.8V_A_kc1_kl21.csv", "il", "I L2 (A)", 1), ("S02-33_28.8V_A_kc1_kl21.csv", "vb#branch", "I F1 (A)", -1)]),
    ("hotplug_58V_sourceA.svg", "Hot plug-in at 58 V, source A, nominal C", "us", 1e6,
     [("S02-49_58V_A_kc1_kl21.csv", "/vin", "VIN (V)", 1), ("S02-50_58V_A_kc1_kl21.csv", "net-_d1-k_", "C2 node (V)", 1),
      ("S02-48_58V_A_kc1_kl21.csv", "il", "I L2 (A)", 1), ("S02-47_58V_A_kc1_kl21.csv", "vb#branch", "I F1 (A)", -1)]),
    ("loadstep_12V_sourceC.svg", "Load step 0 to 2.2 W at 20 us, 12 V, source C (46 mohm, 4 uH), derated C", "us", 1e6,
     [("S03-07_12V_no_damper.csv", "/vin", "VIN, no damper", 1), ("S03-09_12V_one_C21.csv", "/vin", "VIN, one C21", 1),
      ("S03-11_12V_two_C21.csv", "/vin", "VIN, two C21", 1)]),
    ("first_run_24V.svg", "First run at 24 V: plug in, load ramp 1 to 4 ms, unplug at 8 ms", "ms", 1e3,
     [("S01-04_24V.csv", "/vin", "VIN (V)", 1)]),
    ("loaddump_24V_58V.svg", "Suppressed load dump, 24 V system, 58 V, Ri 1 ohm", "ms", 1e3,
     [("S05-04_24V_system_58V.csv", "/vin", "VIN (V)", 1)]),
]


def read(name, col):
    with open(os.path.join(RES, name), newline="") as fh:
        r = csv.reader(fh)
        head = next(r)
        k = head.index(col)
        t, y = [], []
        for row in r:
            t.append(float(row[0]))
            y.append(float(row[k]))
    return t, y


def plot(fname, title, unit, tscale, traces):
    W, H, L, B, T = 820, 420, 60, 40, 30
    data = [(read(f, c), lab, s) for f, c, lab, s in traces]
    tmax = max(max(t) for (t, _), _, _ in data)
    ymin = min(min(v * s for v in y) for (_, y), _, s in data)
    ymax = max(max(v * s for v in y) for (_, y), _, s in data)
    ymin, ymax = min(ymin, 0.0), ymax * 1.05 + 1e-9

    def X(t):
        return L + t / tmax * (W - L - 20)

    def Y(v):
        return H - B - (v - ymin) / (ymax - ymin) * (H - B - T)
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="12">' % (W, H),
           '<rect width="100%" height="100%" fill="white"/>', '<text x="%d" y="18">%s (simulation result, %s)</text>' % (L, title, RUN)]
    for k in range(6):
        v = ymin + k * (ymax - ymin) / 5
        t = k * tmax / 5
        out.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#ddd"/><text x="%d" y="%.1f" text-anchor="end">%.3g</text>'
                   % (L, Y(v), W - 20, Y(v), L - 4, Y(v) + 4, v))
        out.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#ddd"/><text x="%.1f" y="%d" text-anchor="middle">%.3g %s</text>'
                   % (X(t), T, X(t), H - B, X(t), H - B + 16, t * tscale, unit))
    for n, ((t, y), lab, s) in enumerate(data):
        step = max(1, len(t) // 3000)
        pts = " ".join("%.1f,%.1f" % (X(t[i]), Y(y[i] * s)) for i in range(0, len(t), step))
        out.append('<polyline fill="none" stroke="%s" stroke-width="1.5" points="%s"/>' % (COLS[n], pts))
        out.append('<text x="%d" y="%d" fill="%s">%s</text>' % (W - 200, T + 16 + 16 * n, COLS[n], lab))
    out.append("</svg>")
    with open(os.path.join(HERE, "plots", fname), "w") as fh:
        fh.write("\n".join(out) + "\n")


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "plots"), exist_ok=True)
    for p in PLOTS:
        plot(*p)
        print("sim/input/plots/%s" % p[0])
