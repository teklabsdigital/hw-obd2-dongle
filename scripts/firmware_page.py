"""Text of the firmware sheet (page 4 of the schematic): what firmware must and can do with this hardware.

gen_obd.py imports this and writes firmware.kicad_sch from it, in the format of overview.py and
qc_report.py: TITLE, SUBTITLE and SECTIONS, each section (heading, [paragraphs]).

The text is not typed here.  It is read from firmware/README.md every time the schematic is built, so
the page cannot drift from that file: change firmware/README.md and rebuild (python3 build.py sch).
Each duty line of the file becomes one entry: its kind (MUST, CAN, OPEN, PROPOSED MUST), the instruction
(the line's text up to its reads / threshold / respond-within clauses), the threshold and the timing
where the line gives them (a missing time is left out), every DS-, DC- and FD- reference in the line,
and the first clause of its status with any clause that starts 'missing' or names a decision with the
user (so a line stated by a worker whose use the user decided does not read as undecided).  The reasoning (Source, Reason and the rest of Status) stays in firmware/README.md.  Lines
marked lapsed are counted, not shown.  A line in a form this script does not know stops the build.

Written for BR-02-51 (standard library only).  BR-02-78 (DC-225): the source moved from design/
firmware.md to firmware/README.md, the public home of the firmware duties.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(os.path.dirname(HERE), "firmware", "README.md")   # BR-02-78: was design/firmware.md

# kind prefixes of a duty line in firmware/README.md, longest first
KINDS = (
    ("proposed: must:", "PROPOSED MUST"),
    ("proposed: can:", "PROPOSED CAN"),
    ("lapsed: must:", None),
    ("lapsed: can:", None),
    ("must:", "MUST"),
    ("can:", "CAN"),
)
OPEN = re.compile(r"^open \(([^)]*)\):\s*")          # open (a bench test, not a duty): ...
UNKNOWN = re.compile(r"^[a-z][a-z ]*(\([^)]*\))?:")   # any other lower-case 'word:' start
REF = re.compile(r"\b(?:DS|DC|FD)-\d+")
ASCII = {"≤": "<=", "≥": ">=", "µ": "u", "μ": "u", "±": "+/-", "–": "-",
         "—": "-", "’": "'", "‘": "'", "“": "'", "”": "'", "°": " deg"}

# Topics a firmware page is expected to cover (BR-02-51 brief).  The page says which have a line in
# firmware/README.md and which have none yet, by these patterns, so the statement follows the file.
TOPICS = (
    ("pin states at reset and their order", r"pin states? at reset|state at reset|level at reset"),
    ("CAN SHDN and STB sequencing", r"SHDN.*STB|STB.*SHDN"),
    ("drive strengths", r"drive strength|default drive"),
    ("ADC scale and attenuation", r"attenuation"),
    ("brown-out detector", r"brown-out"),
    ("sleep and wake", r"Deep-sleep|Light-sleep"),
    ("strapping pins", r"strap"),
)


def clean(s):
    for a, b in ASCII.items():
        s = s.replace(a, b)
    return s.replace('"', "'").replace("\\", "/").strip()


def split_clauses(text):
    """Split at '; ' outside brackets."""
    out, depth, cur = [], 0, ""
    i = 0
    while i < len(text):
        c = text[i]
        depth += c == "("
        depth -= c == ")"
        if depth == 0 and text.startswith("; ", i):
            out.append(cur)
            cur = ""
            i += 2
            continue
        cur += c
        i += 1
    out.append(cur)
    return [c.strip() for c in out if c.strip()]


def cut(body, *marks):
    """body up to the first of the marks (sentence starts such as ' Source: ')."""
    idx = [body.find(m) for m in marks if body.find(m) >= 0]
    return (body[:min(idx)], body[min(idx):]) if idx else (body, "")


def entry(kind, body):
    main, rest = cut(body, " Source: ", " Reason: ", " Status: ")
    instr, thr, when, other = [], None, None, []
    field = "instr"
    for cl in split_clauses(main.rstrip(". ")):
        low = cl.lower()
        if low.startswith("reads"):
            field = "reads"
        elif low.startswith("threshold"):
            field, thr = "thr", re.sub(r"^threshold:?\s*", "", cl, flags=re.I)
        elif low.startswith("respond within"):
            field, when = "when", re.sub(r"^respond within:?\s*", "", cl, flags=re.I)
        elif field == "instr":
            instr.append(cl)
        elif field == "thr":
            thr += "; " + cl
        else:
            other.append(cl)
    text = "; ".join(instr).rstrip(".")
    parts = [f"{kind}: {text}."]
    if thr and thr.strip(". ").lower() not in ("none", "none stated"):
        parts.append(f"Threshold: {thr.rstrip('.')}.")
    if when and not when.lower().startswith("missing"):         # a missing time is left out
        parts.append(f"When: {when.rstrip('.')}.")
    st = re.search(r"Status: (.*)$", body)
    status = ""
    if st:
        cl = split_clauses(st.group(1))
        keep = [cl[0]] + [c for c in cl[1:] if c.lower().startswith("missing") or "decided with the user" in c]
        status = "; ".join(keep).rstrip(".")
    refs = list(dict.fromkeys(REF.findall(body)))
    shown = " ".join(parts)
    if refs:
        parts.append("Refs: " + ", ".join(refs) + ".")
    if status:
        parts.append(f"Status: {status}.")
    if "from memory" in body and "from memory" not in shown:
        parts.append("(Part from memory, not verified: see firmware/README.md.)")
    if re.search(r"[Ss]ources (disagree|differ)", body):
        parts.append("(Sources disagree: see firmware/README.md.)")
    return clean(" ".join(parts))


def read(path=SOURCE):
    """(sections, counts): sections as [(heading, [entries])], counts of shown and lapsed lines."""
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    sections, cur, counts, lapsed = [], None, {"shown": 0, "lapsed": 0}, {}
    for line in lines:
        s = line.strip()
        if s.startswith("## "):
            cur = (clean(s[3:]), [])
            sections.append(cur)
            continue
        m = OPEN.match(s)
        if m:
            assert cur, "firmware.md: a duty line before the first heading"
            cur[1].append(entry(f"OPEN ({m.group(1)})", s[m.end():]))
            counts["shown"] += 1
            continue
        for prefix, kind in KINDS:
            if s.startswith(prefix):
                assert cur, "firmware.md: a duty line before the first heading"
                if kind is None:
                    counts["lapsed"] += 1
                    lapsed.setdefault(cur[0], []).append(s)
                else:
                    cur[1].append(entry(kind, s[len(prefix):].strip()))
                    counts["shown"] += 1
                break
        else:
            assert not UNKNOWN.match(s), "firmware.md: a line in a form firmware_page.py does not know: " + s[:60]
    for head, items in sections:
        if head in lapsed:
            dcs = list(dict.fromkeys(r for l in lapsed[head] for r in REF.findall(l.split("Status:")[-1])
                                     if r.startswith("DC-")))
            items.append(clean(f"LAPSED: {len(lapsed[head])} lines, no duty of this design; kept in "
                               f"firmware/README.md for the record ({', '.join(dcs) or 'no DC- given'})."))
    return [(h, e) for h, e in sections if e], counts


SECTIONS, COUNTS = read()
with open(SOURCE, encoding="utf-8") as _fh:
    _all = _fh.read()
_have = [t for t, pat in TOPICS if re.search(pat, _all)]
_none = [t for t, pat in TOPICS if not re.search(pat, _all)]
SECTIONS.append(("Coverage of firmware/README.md", [
    f"This page shows {COUNTS['shown']} lines of firmware/README.md; {COUNTS['lapsed']} lapsed lines are counted, not shown. "
    "Topics with no line yet: " + (", ".join(_none) or "none") + " (with lines: " + (", ".join(_have) or "none")
    + "). A topic with no line is not a duty yet: the firmware-instructions work adds it, not this page.",
]))

TITLE = "Firmware duties: what firmware must and can do with this hardware (from firmware/README.md)"
SUBTITLE = ("Built from firmware/README.md each time the schematic is built (scripts/firmware_page.py): one entry per "
            "line, with its references and the first clause of its status; the reasoning stays in that file. There is no "
            "firmware yet. An entry is decided with the user only where its status says so. Kinds: MUST, CAN, OPEN "
            "(a bench test), PROPOSED (not decided). Values marked from memory are not verified.")
