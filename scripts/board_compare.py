#!/usr/bin/env python3
"""Compare two KiCad boards by meaning, not by bytes.

usage:
    python3 scripts/board_compare.py A.kicad_pcb B.kicad_pcb    # prints every difference, exit 1 if any
    python3 scripts/board_compare.py --self-test BOARD.kicad_pcb # plants faults in memory, each must be caught

What is compared: the header items (general, paper, title block, layers, setup with the stack-up,
embedded fonts), every footprint by reference (all its fields, texts, pads, graphics and models,
in any order), every segment, arc and via (all attributes), every zone (outline, layer, net,
priority, clearance, connection, fill settings, keep-outs) and every board graphic and text.

What is ignored, as having no meaning: UUIDs, the order of items, and the zone fills
(filled_polygon), which depend on the fill engine.  So a rebuilt board that pours its zones again
compares equal to the board it was read back from.

Written here for BR-02-84 (stdlib only, no pcbnew; it reads the files as they are).
"""
import collections
import re
import sys

TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')
DROP = {"uuid", "tstamp", "filled_polygon", "fill_segments"}
HEADER = ("version", "generator", "generator_version", "general", "paper", "title_block", "layers",
          "setup", "embedded_fonts")
COPPER = ("segment", "arc", "via")


def parse(text):
    stack = [[]]
    for m in TOKEN.finditer(text):
        t = m.group(0)
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(t)
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError("unbalanced brackets")
    return stack[0][0]


def head(n):
    return n[0] if isinstance(n, list) and n else None


def canon(n, sort_children=False):
    """Text form of a node without UUIDs and fills.  sort_children sorts the sub-nodes of this node."""
    if not isinstance(n, list):
        return n
    parts = [canon(c) for c in n if head(c) not in DROP]
    if sort_children:
        atoms = [p for p in parts if not p.startswith("(")]
        nodes = sorted(p for p in parts if p.startswith("("))
        parts = atoms + nodes
    return "(" + " ".join(parts) + ")"


def child(n, name):
    for c in n:
        if head(c) == name:
            return c
    return None


def val(n, name):
    c = child(n, name)
    return " ".join(x if not isinstance(x, list) else canon(x) for x in c[1:]) if c else ""


def ref_of(fp):
    for c in fp:
        if head(c) == "property" and len(c) > 2 and c[1] == '"Reference"':
            return c[2].strip('"')
    return "?"


def load(path_or_text, is_text=False):
    tree = parse(path_or_text if is_text else open(path_or_text, encoding="utf-8").read())
    if head(tree) != "kicad_pcb":
        raise ValueError("not a kicad_pcb file")
    board = {"header": {}, "fp": {}, "copper": collections.Counter(), "zone": collections.Counter(),
             "graphic": collections.Counter(), "other": collections.Counter(), "nodes": {}}
    for item in tree[1:]:
        h = head(item)
        if h in HEADER:
            board["header"][h] = item
        elif h == "footprint":
            ref = ref_of(item)
            if ref in board["fp"]:
                ref = ref + "#" + str(len([k for k in board["fp"] if k.split("#")[0] == ref]))
            board["fp"][ref] = item
        elif h in COPPER:
            c = canon(item)
            board["copper"][c] += 1
            board["nodes"][c] = item
        elif h == "zone":
            c = canon(item)
            board["zone"][c] += 1
            board["nodes"][c] = item
        elif h and h.startswith("gr_") or h in ("dimension", "image", "target", "group", "table"):
            board["graphic"][canon(item)] += 1
        else:
            board["other"][canon(item)] += 1
    return board


def short(s, n=160):
    return s if len(s) <= n else s[:n] + " ..."


def diff_nodes(path, a, b, out):
    """Report the sub-nodes that differ between two nodes of the same kind."""
    ca = collections.Counter(canon(c, True) if isinstance(c, list) else c for c in a[1:] if head(c) not in DROP)
    cb = collections.Counter(canon(c, True) if isinstance(c, list) else c for c in b[1:] if head(c) not in DROP)
    for x in sorted((ca - cb).elements()):
        out.append(f"{path}: only in A: {short(x)}")
    for x in sorted((cb - ca).elements()):
        out.append(f"{path}: only in B: {short(x)}")


def copper_key(n):
    h = head(n)
    if h == "via":
        return ("via", val(n, "net"), val(n, "at"))
    return (h, val(n, "net"), val(n, "layer"), val(n, "start"), val(n, "end"))


def compare(a, b):
    out = []
    for h in HEADER:
        na, nb = a["header"].get(h), b["header"].get(h)
        if (na is None) != (nb is None):
            out.append(f"header {h}: present in {'A' if na is not None else 'B'} only")
        elif na is not None and canon(na) != canon(nb):
            n = len(out)
            diff_nodes(f"header {h}", na, nb, out)
            if len(out) == n:
                out.append(f"header {h}: same entries in another order")
    for ref in sorted(set(a["fp"]) | set(b["fp"])):
        fa, fb = a["fp"].get(ref), b["fp"].get(ref)
        if fa is None or fb is None:
            out.append(f"footprint {ref}: in {'A' if fa is not None else 'B'} only")
        elif canon(fa, True) != canon(fb, True):
            diff_nodes(f"footprint {ref}", fa, fb, out)
    oa, ob = a["copper"] - b["copper"], b["copper"] - a["copper"]
    ka = collections.defaultdict(list)
    for c in oa.elements():
        ka[copper_key(a["nodes"][c])].append(c)
    left = collections.Counter(oa)
    for c in sorted(ob.elements()):
        k = copper_key(b["nodes"][c])
        if ka.get(k):
            o = ka[k].pop()
            left[o] -= 1
            n = len(out)
            diff_nodes(f"{k[0]} {k[1]} {' '.join(k[2:])}", a["nodes"][o], b["nodes"][c], out)
            if len(out) == n:           # same sub-nodes in another order
                out.append(f"{k[0]} {k[1]} {' '.join(k[2:])}: same attributes in another order")
        else:
            out.append(f"copper only in B: {short(c)}")
    for c in sorted(left.elements()):
        out.append(f"copper only in A: {short(c)}")
    za, zb = a["zone"] - b["zone"], b["zone"] - a["zone"]
    zkey = lambda n: (val(n, "net_name") or val(n, "net"), val(n, "layer") or val(n, "layers"), val(n, "name"))
    zl = collections.defaultdict(list)
    for c in za.elements():
        zl[zkey(a["nodes"][c])].append(c)
    zleft = collections.Counter(za)
    for c in sorted(zb.elements()):
        k = zkey(b["nodes"][c])
        if zl.get(k):
            o = zl[k].pop()
            zleft[o] -= 1
            n = len(out)
            diff_nodes(f"zone {' '.join(x for x in k if x)}", a["nodes"][o], b["nodes"][c], out)
            if len(out) == n:
                out.append(f"zone {' '.join(x for x in k if x)}: same settings in another order")
        else:
            out.append(f"zone only in B: {short(c)}")
    for c in sorted(zleft.elements()):
        out.append(f"zone only in A: {short(c)}")
    for kind in ("graphic", "other"):
        for c in sorted((a[kind] - b[kind]).elements()):
            out.append(f"{kind} only in A: {short(c)}")
        for c in sorted((b[kind] - a[kind]).elements()):
            out.append(f"{kind} only in B: {short(c)}")
    return out


def counts(b):
    kinds = collections.Counter()
    for c, k in b["copper"].items():
        kinds[c[1:c.index(" ")]] += k
    return (f"{len(b['fp'])} footprints, {kinds['segment']} segments, {kinds['arc']} arcs, {kinds['via']} vias, "
            f"{sum(b['zone'].values())} zones, {sum(b['graphic'].values())} graphics")


def plant(text):
    """The planted faults of the self-test: (name, changed text).  Each must give a difference."""
    faults = []
    m = re.search(r'(\(footprint "[^"]*"\n(?:\t\t[^\n]*\n)*?\t\t\(at )([-\d.]+)', text)
    faults.append(("part moved 0.01 mm", text[:m.start(2)] + f"{float(m.group(2)) + 0.01:g}" + text[m.end(2):]))
    m = re.search(r'\n\t\(via\n(?:\t\t[^\n]*\n)*?\t\)', text)
    faults.append(("via dropped", text[:m.start()] + text[m.end():]))
    m = re.search(r'(\n\t\(segment\n(?:\t\t[^\n]*\n)*?\t\t\(width )([\d.]+)', text)
    faults.append(("track width changed", text[:m.start(2)] + f"{float(m.group(2)) + 0.001:g}" + text[m.end(2):]))
    m = re.search(r'(\n\t\(zone\n(?:\t\t[^\n]*\n)*?\t\t\(connect_pads[^\n]*\n\t\t\t\(clearance )([\d.]+)', text)
    faults.append(("zone clearance changed", text[:m.start(2)] + f"{float(m.group(2)) + 0.01:g}" + text[m.end(2):]))
    m = re.search(r'(\n\t\t\(filled_polygon\n\t\t\t\(layer "[^"]+"\)\n\t\t\t\(pts\n\t\t\t\t\(xy )([-\d.]+)', text)
    if not m:
        raise ValueError("self-test needs a board with zone fills")
    faults.append(("fill point moved (must NOT be a difference)", text[:m.start(2)] + f"{float(m.group(2)) + 0.01:g}"
                   + text[m.end(2):]))
    faults.append(("UUIDs changed (must NOT be a difference)",
                   re.sub(r'\(uuid "[0-9a-f]', '(uuid "0', text)))
    return faults


def self_test(path):
    text = open(path, encoding="utf-8").read()
    base = load(text, True)
    ok = not compare(base, base)
    print(f"board against itself: {'0 differences' if ok else 'DIFFERENCES'}")
    for name, t in plant(text):
        if t == text:
            ok = False
            print(f"  {name}: not planted (pattern not found) -> FAIL")
            continue
        n = len(compare(base, load(t, True)))
        want_none = "must NOT" in name
        good = (n == 0) if want_none else (n > 0)
        ok &= good
        print(f"  {name}: {n} difference(s) -> {'pass' if good else 'FAIL'}")
    print("self-test:", "all passed" if ok else "FAILED")
    return 0 if ok else 1


def main(argv):
    if len(argv) == 3 and argv[1] == "--self-test":
        return self_test(argv[2])
    if len(argv) != 3 or argv[1].startswith("-"):
        print(__doc__)
        return 2
    a, b = load(argv[1]), load(argv[2])
    print("A:", counts(a))
    print("B:", counts(b))
    out = compare(a, b)
    for line in out:
        print(line)
    print(f"differences: {len(out)}")
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
