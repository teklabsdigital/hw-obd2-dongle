"""Minimal helpers to pull symbols out of KiCad's bundled libraries."""
import os
import re
import sys

import kicad_env


def balanced(text, start):
    depth = 0
    in_str = False
    i = start
    while i < len(text):
        c = text[i]
        if in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
        i += 1
    raise ValueError("unbalanced")


def extract(lib, name):
    with open(os.path.join(kicad_env.symbol_dir(), lib + ".kicad_sym"), encoding="utf-8") as f:
        text = f.read()
    m = re.search(r'\n\t\(symbol "%s"\s' % re.escape(name), text)
    if not m:
        raise KeyError(f"{lib}:{name}")
    return balanced(text, m.start() + 2)


def pins(block):
    out = []
    for m in re.finditer(r"\(pin (\w+) (\w+)\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\)", block):
        sub = balanced(block, m.start())
        nm = re.search(r'\(name "([^"]*)"', sub).group(1)
        num = re.search(r'\(number "([^"]*)"', sub).group(1)
        out.append((num, nm, m.group(1), float(m.group(3)), float(m.group(4)), int(m.group(5))))
    return out


if __name__ == "__main__":
    for spec in sys.argv[1:]:
        lib, name = spec.split(":")
        b = extract(lib, name)
        ext = re.search(r'\(extends "([^"]+)"', b)
        print(spec, "extends", ext.group(1) if ext else None, "len", len(b))
        for p in pins(b):
            print("   ", p)
