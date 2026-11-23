"""Where KiCad 10 lives on this machine: the only place the scripts look it up.

Each location is taken from the first of
  1. this project's environment variable (KICAD_CLI, KICAD_FOOTPRINT_DIR,
     KICAD_SYMBOL_DIR, KICAD_3DMODEL_DIR),
  2. KiCad's own variable, if it is set (KICAD10_FOOTPRINT_DIR, KICAD10_SYMBOL_DIR,
     KICAD10_3DMODEL_DIR),
  3. the default install location of KiCad 10 on macOS, Windows or Linux,
and must exist; otherwise the script stops and says which variable to set.

    python3 scripts/kicad_env.py        prints what was found
"""
import os
import shutil
import sys

KICAD_VERSION = "10.0"


def _program_files():
    return os.environ.get("ProgramFiles", r"C:\Program Files")


def _defaults(what):
    """Default install locations of KiCad 10, most likely first."""
    if sys.platform == "darwin":
        app = "/Applications/KiCad/KiCad.app/Contents"
        return {"cli": [os.path.join(app, "MacOS", "kicad-cli")],
                "share": [os.path.join(app, "SharedSupport")],
                "python": [os.path.join(app, "Frameworks", "Python.framework", "Versions", "Current",
                                        "bin", "python3")]}[what]
    if sys.platform == "win32":
        root = os.path.join(_program_files(), "KiCad", KICAD_VERSION)
        return {"cli": [os.path.join(root, "bin", "kicad-cli.exe")],
                "share": [os.path.join(root, "share", "kicad")],
                "python": [os.path.join(root, "bin", "python.exe")]}[what]
    return {"cli": [p for p in (shutil.which("kicad-cli"),) if p] + ["/usr/bin/kicad-cli"],
            "share": ["/usr/share/kicad", "/usr/local/share/kicad"],
            "python": ["/usr/bin/python3"]}[what]


def _find(own_var, kicad_var, defaults, what):
    for var in (own_var, kicad_var):
        if var and os.environ.get(var):
            path = os.environ[var]
            if not os.path.exists(path):
                sys.exit(f"{var} is set to {path!r}, which does not exist.")
            return path
    for path in defaults:
        if os.path.exists(path):
            return path
    sys.exit(f"KiCad {KICAD_VERSION}: cannot find the {what} (looked in: {', '.join(defaults) or 'PATH'}).\n"
             f"Install KiCad {KICAD_VERSION}, or set the environment variable {own_var} to its location.")


def _share(sub):
    return [os.path.join(d, sub) for d in _defaults("share")]


def kicad_cli():
    """Path of the kicad-cli program."""
    return _find("KICAD_CLI", None, _defaults("cli"), "kicad-cli program")


def footprint_dir():
    """KiCad's footprint library folder (holds the *.pretty folders)."""
    return _find("KICAD_FOOTPRINT_DIR", "KICAD10_FOOTPRINT_DIR", _share("footprints"), "footprint libraries")


def symbol_dir():
    """KiCad's symbol library folder (holds the *.kicad_sym files)."""
    return _find("KICAD_SYMBOL_DIR", "KICAD10_SYMBOL_DIR", _share("symbols"), "symbol libraries")


def model_dir():
    """KiCad's 3D model folder (holds the *.3dshapes folders)."""
    return _find("KICAD_3DMODEL_DIR", "KICAD10_3DMODEL_DIR", _share("3dmodels"), "3D model libraries")


def kicad_python():
    """KiCad's own Python, the one that can import pcbnew (best guess for this OS)."""
    for path in _defaults("python"):
        if os.path.exists(path):
            return path
    return _defaults("python")[0]


def pcbnew_hint(script):
    """Message for a script that needs pcbnew but was started with another Python."""
    if sys.platform == "linux":
        how = ("the system Python that KiCad's package installed pcbnew for (usually /usr/bin/python3;\n"
               "on Debian / Ubuntu the kicad package provides it)")
    else:
        how = "KiCad's own Python:\n    " + kicad_python()
    return (f"{script} needs KiCad's pcbnew module, which this Python ({sys.executable}) does not have.\n"
            f"Run it with {how}")


def require_pcbnew(script):
    """Import and return pcbnew, or stop with a message naming the right interpreter."""
    try:
        import pcbnew
    except ImportError:
        sys.exit(pcbnew_hint(script))
    return pcbnew


if __name__ == "__main__":
    for name, fn in (("kicad-cli", kicad_cli), ("footprints", footprint_dir), ("symbols", symbol_dir),
                     ("3D models", model_dir)):
        print(f"{name:11} {fn()}")
    print(f"{'pcbnew':11} {kicad_python()} (KiCad's Python)")
