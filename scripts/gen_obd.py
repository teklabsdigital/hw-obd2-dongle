"""Generate the Bluetooth-serial OBD-II (CAN) dongle schematic for KiCad 10.

    python3 scripts/gen_obd.py hardware/obd2_dongle.kicad_sch     (from the repository root)

The other schematic pages, the symbol library, both library tables and the project file
are written beside the given .kicad_sch.

Never hand-edit the .kicad_sch: change this file and re-run it.
All layout coordinates below are in units of 2.54 mm (U); half units are
still on KiCad's 1.27 mm grid.
"""
import os
import re
import sys
import textwrap
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kicad_env
import qc_report
import overview
import project_settings
import symlib

ROOT = "7221a5a3-2e29-4a24-8efe-2c8a59e9f267"
PROJECT = "obd2_dongle"
OUT = sys.argv[1]
U = 2.54

lib_cache = {}
items = []
counters = {}


_uid_seen = {}


def uid(*key):
    """Deterministic UUID from what the item is (kind, reference, pin, position, text), so an
    unchanged schematic regenerates byte for byte and an edit changes only the edited items."""
    k = "/".join(str(x) for x in key)
    _uid_seen[k] = _uid_seen.get(k, 0) + 1
    if _uid_seen[k] > 1:                    # two identical items: number them in emission order
        k += f"#{_uid_seen[k]}"
    return str(uuid.uuid5(uuid.UUID(ROOT), k))


def n(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def mm(v):
    return n(v * U)


def prop_blocks(block):
    """Return (start, end) spans of the top-level property blocks of a symbol."""
    spans = []
    for m in re.finditer(r'\n\t\t\(property "', block):
        b = symlib.balanced(block, m.start() + 3)
        spans.append((m.start(), m.start() + 3 + len(b)))
    return spans


def lib(lib_id):
    """Library symbol block renamed to lib_id, with derived symbols flattened."""
    if lib_id not in lib_cache:
        l, name = lib_id.split(":")
        block = symlib.extract(l, name)
        ext = re.search(r'\(extends "([^"]+)"\)', block)
        if ext:
            parent = symlib.extract(l, ext.group(1))
            if "(extends" in parent:
                raise ValueError("multi-level inheritance not handled")
            child_props = "".join(block[a:b] for a, b in prop_blocks(block))
            spans = prop_blocks(parent)
            flat = parent[: spans[0][0]] + child_props + parent[spans[-1][1]:]
            block = flat.replace(f'(symbol "{ext.group(1)}', f'(symbol "{name}')
        block = block.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)
        lib_cache[lib_id] = block
    return lib_cache[lib_id]


# ---------------------------------------------------------------------------
# Project symbols.  KiCad ships no ESP32-MINI-1 and no TLV803 symbol, so they
# are built here and also written to obd2_dongle.kicad_sym (see sym-lib-table).
# ---------------------------------------------------------------------------
custom = {}          # symbol name -> library block (name without library prefix)


def _sym_prop(name, value, x=0, y=0, hide=True, justify=None):
    h = "\n\t\t\t(hide yes)" if hide else ""
    j = f"\n\t\t\t\t(justify {justify})" if justify else ""
    return (
        f'\t\t(property "{name}" "{value}"\n\t\t\t(at {n(x)} {n(y)} 0)\n\t\t\t(show_name no)\n'
        f"\t\t\t(do_not_autoplace no){h}\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t){j}\n"
        "\t\t\t)\n\t\t)\n"
    )


def make_symbol(name, footprint, datasheet, description, rect, pin_list):
    """Box symbol; pin_list = (number, name, type, x, y, angle) in mm, library axes (y up)."""
    (x0, y0), (x1, y1) = rect
    s = (
        f'(symbol "{name}"\n\t\t(pin_names\n\t\t\t(offset 0.254)\n\t\t)\n\t\t(exclude_from_sim no)\n'
        "\t\t(in_bom yes)\n\t\t(on_board yes)\n\t\t(in_pos_files yes)\n"
        "\t\t(duplicate_pin_numbers_are_jumpers no)\n"
    )
    s += _sym_prop("Reference", "U", x0, y0 + 2.54, hide=False, justify="left")
    s += _sym_prop("Value", name, x0, y0 + 1.27, hide=False, justify="left")
    s += _sym_prop("Footprint", footprint)
    s += _sym_prop("Datasheet", datasheet)
    s += _sym_prop("Description", description)
    s += (
        f'\t\t(symbol "{name}_0_1"\n\t\t\t(rectangle\n\t\t\t\t(start {n(x0)} {n(y0)})\n\t\t\t\t(end {n(x1)} {n(y1)})\n'
        "\t\t\t\t(stroke\n\t\t\t\t\t(width 0.254)\n\t\t\t\t\t(type default)\n\t\t\t\t)\n"
        "\t\t\t\t(fill\n\t\t\t\t\t(type background)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n"
        f'\t\t(symbol "{name}_1_1"\n'
    )
    for num, nm, typ, x, y, ang in pin_list:
        fx = "\n\t\t\t\t\t\t(font\n\t\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t\t)\n\t\t\t\t\t"
        s += (
            f"\t\t\t(pin {typ} line\n\t\t\t\t(at {n(x)} {n(y)} {ang})\n\t\t\t\t(length 2.54)\n"
            f'\t\t\t\t(name "{nm}"\n\t\t\t\t\t(effects{fx})\n\t\t\t\t)\n'
            f'\t\t\t\t(number "{num}"\n\t\t\t\t\t(effects{fx})\n\t\t\t\t)\n\t\t\t)\n'
        )
    s += "\t\t)\n\t\t(embedded_fonts no)\n\t)"
    custom[name] = s
    lib_cache[f"{PROJECT}:{name}"] = s.replace(f'(symbol "{name}"', f'(symbol "{PROJECT}:{name}"', 1)


def lib_prop(block, name):
    m = re.search(r'\(property "%s" "((?:[^"\\]|\\.)*)"' % name, block)
    return m.group(1) if m else ""


def prop(name, value, x, y, rot=0, hide=False, justify=None):
    h = "\n\t\t\t(hide yes)" if hide else ""
    j = f"\n\t\t\t\t(justify {justify})" if justify else ""
    return (
        f'\t\t(property "{name}" "{value}"\n\t\t\t(at {mm(x)} {mm(y)} {rot})\n'
        f"\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no){h}\n"
        f"\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t){j}\n\t\t\t)\n\t\t)\n"
    )


def lib_fields(lib_id, x, y):
    """Reference/value positions taken from the library symbol (unrotated parts)."""
    out = []
    for name in ("Reference", "Value"):
        blk = symlib.balanced(lib(lib_id), lib(lib_id).index(f'(property "{name}"'))
        px, py = re.search(r"\(at ([-\d.]+) ([-\d.]+)", blk).groups()
        j = re.search(r"\(justify (\w+)", blk)
        out.append((x + float(px) / U, y - float(py) / U, j.group(1) if j else None))
    return out


# PCB footprints.  The board has to fit inside an OBD-II plug housing, so the
# passives are 0603 unless the voltage or capacitance needs a bigger case.
CAP_FP = {
    "100n": "Capacitor_SMD:C_0603_1608Metric",
    "10u": "Capacitor_SMD:C_0805_2012Metric",
    "100n 100V": "Capacitor_SMD:C_0603_1608Metric",
    "1u 100V": "Capacitor_SMD:C_0805_2012Metric",
    "4.7u 100V": "Capacitor_SMD:C_1210_3225Metric",
    "22u": "Capacitor_SMD:C_1210_3225Metric",
    "2.2n": "Capacitor_SMD:C_0603_1608Metric",
    "1n": "Capacitor_SMD:C_0603_1608Metric",
    "220p": "Capacitor_SMD:C_0603_1608Metric",
}
# resistors that are not 0603: 1206 where the part sees the battery voltage or a surge
RES_FP = {
    "1M 1206": "Resistor_SMD:R_1206_3216Metric",
    "1R 0.75W": "Resistor_SMD:R_1206_3216Metric",
    "140k": "Resistor_SMD:R_1206_3216Metric",      # ripple resistor: sees VIN - VOUT every cycle
}
DEFAULT_FP = {
    "Device:R": "Resistor_SMD:R_0603_1608Metric",
    "Device:LED": "LED_SMD:LED_0603_1608Metric",
    "Device:D": "Diode_SMD:D_SMA",                       # S1M
    "Device:Fuse": "Fuse:Fuse_1206_3216Metric",
    # TAI-TECH TMPC0402HP, 4.45 x 4.06 x 1.8 mm; not in the KiCad library, gen_pcb.py has to write it
    "Device:L": "obd2_dongle:L_TaiTech_TMPC0402HP",
    "Switch:SW_Push": "Button_Switch_SMD:SW_SPST_PTS810",
    "Connector:Conn_ARM_JTAG_SWD_10":
        "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical",
    "Connector_Generic:Conn_01x05":
        "Connector_PinHeader_1.27mm:PinHeader_1x05_P1.27mm_Vertical",
    # TCAN3414DR, SOIC-8 (D); the SOT-23-THIN (DDF) version is not stocked at JLCPCB
    "Interface_CAN_LIN:TCAN334": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    # J1: BENCH board - a 5-pin 2.54 mm header carrying J1962 pins 16, 4, 5, 14, 6 (written by
    # gen_pcb.py).  Replace with the real plug footprint when the enclosure is chosen.
    "Connector_Generic:Conn_02x08_Top_Bottom": "obd2_dongle:J1_Bench_PinHeader_1x05_P2.54mm",
}
NO_FP = set()
FP_ROOT = kicad_env.footprint_dir()


def footprint_for(lib_id, value, explicit):
    if lib_id.startswith("power:") or lib_id in NO_FP:
        return ""
    fp = explicit or (CAP_FP[value] if lib_id == "Device:C" else None) \
        or (RES_FP.get(value) if lib_id == "Device:R" else None) or DEFAULT_FP.get(lib_id) \
        or lib_prop(lib(lib_id), "Footprint")
    assert fp, f"no footprint for {lib_id} {value}"
    flib, name = fp.split(":")
    assert flib == PROJECT or os.path.exists(os.path.join(FP_ROOT, flib + ".pretty", name + ".kicad_mod")), fp
    return fp


# Bill of materials, looked up by library symbol first and by value second:
# (manufacturer, manufacturer part number, datasheet, supplier, supplier part number).
# Parts were chosen from what JLCPCB had in stock for assembly on 2026-11-21
# (supplier "LCSC" = the JLCPCB/LCSC "C" number); what JLCPCB does not stock is
# ordered from DigiKey and soldered by hand.  Every part must have an entry.
TI = "Texas Instruments"
SAMSUNG = "Samsung Electro-Mechanics"
JLC = "https://jlcpcb.com/partdetail/"                 # part page, carries the datasheet
SEM = "https://product.samsungsem.com/mlcc/"


def yageo_r(code, lcsc):
    return ("Yageo", f"RC0603FR-07{code}L", f"{JLC}YAGEO-RC0603FR07{code}L/{lcsc}", "LCSC", lcsc)


def liteon(code, lcsc):
    return ("Lite-On", f"LTST-C191{code}", f"{JLC}LiteOn-LTSTC191{code}/{lcsc}", "LCSC", lcsc)


PARTS = {
    # semiconductors
    # 6..100 V in (100 V abs max on VIN, EN and SW), 0.5 A synchronous constant-on-time buck, SO PowerPAD-8
    "LM5163": (TI, "LM5163DDAR", "https://www.ti.com/lit/gpn/lm5163", "LCSC", "C2873264"),
    "74xGxx:74LVC1G32": (TI, "SN74LVC1G32DBVR", "https://www.ti.com/lit/gpn/sn74lvc1g32", "LCSC", "C10096"),
    "TCAN3414": (TI, "TCAN3414DR", "https://www.ti.com/lit/gpn/tcan3414", "LCSC", "C22396693"),
    # 36 V stand-off so that a 24 V vehicle (and a jump start) does not turn it on
    "PESD2CANFD36UT-Q": ("Nexperia", "PESD2CANFD36UT-QR",
                         "https://assets.nexperia.com/documents/data-sheet/PESD2CANFD36UT-Q.pdf",
                         "LCSC", "C7508761"),
    "ESP32-MINI-1-H4": ("Espressif", "ESP32-MINI-1-H4",                     # -40..105 C version
                        "https://www.espressif.com/sites/default/files/documentation/esp32-mini-1_datasheet_en.pdf",
                        "LCSC", "C3013933"),
    "MCP2518FD": ("Microchip", "MCP2518FDT-E/SL", JLC + "MicrochipTech-MCP2518FDT_E_SL/C626758", "LCSC", "C626758"),
    "TLV803S": (TI, "TLV803SDBZR", "https://www.ti.com/lit/gpn/tlv803", "LCSC", "C132016"),
    # 40 MHz crystal oscillator, 3.2 x 2.5 mm, 3.3 V +/-5 %, +/-50 ppm, -40..85 C, 13 mA max, pin 1 =
    # standby (oscillation stops, output high impedance, 10 uA), start-up 2 ms max.  Chosen on
    # 2026-11-21: the first choice (SiTime SIT8008AI-13-33S-40.000000E, 2.5 x 2.0 mm, C1175940) had no
    # stock at JLCPCB.  Low stock (28 on a parts mirror).  Fall-backs on the same pads: YXC
    # OT32254MJBA4SL (C2831397), 4 MHz with the MCP2518FD x10 PLL - its standby current is not in
    # its datasheet; or on 2.5 x 2.0 mm pads Epson SG-8018CG 20 MHz (C390522), which halves SPI and
    # limits CAN FD to about 2 Mbit/s.
    "40MHz": ("Abracon", "ASE-40.000MHZ-L-C-T", JLC + "C1670009", "LCSC", "C1670009"),
    "S1M": ("onsemi", "S1M", "https://www.onsemi.com/pdf/datasheet/s1m-d.pdf", "LCSC", "C232826"),
    # 30 V 200 mA Schottky, SOD-323: keeps a probe from back-feeding +3V3 through VTREF
    "BAT54": ("onsemi", "BAT54HT1G", "https://www.onsemi.com/pdf/datasheet/bat54ht1-d.pdf", "LCSC", "C21107"),
    # bidirectional, 3000 W 10/1000 us, SMC: 58 V stand-off, 64.4 V min breakdown, 93.6 V clamp at 32.1 A
    # (MDD datasheet rev 2025A4).  MDD is NOT a name brand: it is the 58 V part JLCPCB stocks in quantity.
    # Littelfuse 3.0SMCJ58CA (LCSC C3717837, same ratings and footprint) is the name-brand alternative,
    # only 55 in stock on 2026-11-21.
    "SMDJ58CA": ("MDD", "SMDJ58CA", JLC + "MDD-SMDJ58CA/C2994144", "LCSC", "C2994144"),
    "GREEN": liteon("KGKT", "C125098"),
    "YELLOW": liteon("KSKT", "C125100"),
    # Vf 2.65 V typ / 3.0 V max at 2 mA, -40..85 C (the Lite-On blue needs more than +3V3 can give when cold)
    "BLUE": ("Kingbright", "APT1608LVBC/D", JLC + "Kingbright-APT1608LVBC_D/C5200747", "LCSC", "C5200747"),
    "RED": liteon("KRKT", "C125099"),
    # capacitors, X7R / X7S / C0G (-55..125 C); the 100 V parts sit on the battery side and are
    # Murata GCJ (AEC-Q200, soft resin terminations) so that a board-flex crack cannot short the battery
    "100n": ("Yageo", "CC0603KRX7R9BB104", JLC + "YAGEO-CC0603KRX7R9BB104/C14663", "LCSC", "C14663"),  # 50 V X7R
    "10u": (SAMSUNG, "CL21B106KOQNNNE", SEM + "CL21B106KOQNNN.do", "LCSC", "C95841"),          # 16 V X7R 0805
    "22u": (SAMSUNG, "CL32B226KOJVPNE", SEM + "CL32B226KOJVPN.do", "LCSC", "C472858"),          # 16 V X7R 1210
    # bootstrap: C0G 5 % so that it stays inside the 1.5 .. 2.5 nF window of U1 over temperature
    "2.2n": ("Yageo", "CC0603JRNPO9BN222", JLC + "YAGEO-CC0603JRNPO9BN222/C107043", "LCSC", "C107043"),  # 50 V C0G
    "1n": ("Yageo", "CC0603KRX7R9BB102", JLC + "YAGEO-CC0603KRX7R9BB102/C100040", "LCSC", "C100040"),    # 50 V X7R
    "220p": ("Yageo", "CC0603JRNPO9BN221", JLC + "YAGEO-CC0603JRNPO9BN221/C106210", "LCSC", "C106210"),  # 50 V C0G
    "100n 100V": ("Murata", "GCJ188R72A104KA01D", JLC + "MurataElectronics-GCJ188R72A104KA01D/C161117",
                  "LCSC", "C161117"),                                                           # X7R 0603
    "4.7u 100V": ("Murata", "GCJ32DC72A475KE01L", JLC + "MurataElectronics-GCJ32DC72A475KE01L/C437430",
                  "LCSC", "C437430"),                                                           # X7S 1210
    # input-filter capacitor on the battery side of L2: X7S 0805, AEC-Q200, soft termination
    "1u 100V": ("Murata", "GCJ21BC72A105KE02L", JLC + "MurataElectronics-GCJ21BC72A105KE02L/C524548",
                "LCSC", "C524548"),
    # resistors, 0603 1 %
    "33R": yageo_r("33R", "C108661"),
    "100R": yageo_r("100R", "C105588"),
    "220R": yageo_r("220R", "C107696"),
    "11.8k": yageo_r("11K8", "C185375"),
    "39k": yageo_r("39K", "C163424"),
    "57.6k": yageo_r("57K6", "C245983"),
    "249k": yageo_r("249K", "C137763"),
    "47k": yageo_r("47K", "C105579"),
    "4.7k": yageo_r("4K7", "C99782"),
    # ripple-injection resistor, 1206 (200 V): Yageo AC series (AEC-Q200); the RC series was out of stock
    "140k": ("Yageo", "AC1206FR-07140KL", JLC + "YAGEO-AC1206FR07140KL/C229316", "LCSC", "C229316"),
    "4.7M": yageo_r("4M7", "C123423"),
    "100k": yageo_r("100K", "C14675"),
    # 1206 (200 V working voltage) where a 1M resistor sees the clamped battery voltage
    "1M 1206": ("Yageo", "RC1206FR-071ML", JLC + "YAGEO-RC1206FR071ML/C108083", "LCSC", "C108083"),
    # input damping / inrush resistor: Vishay pulse-proof thick film, 0.75 W, 1206
    "1R 0.75W": ("Vishay", "CRCW12061R00FKEAHP", JLC + "VISHAY-CRCW12061R00FKEAHP/C844653",
                 "LCSC", "C844653"),
    "10k": yageo_r("10K", "C98220"),
    "1k": yageo_r("1K", "C22548"),
    "330R": yageo_r("330R", "C105881"),
    # everything else
    # one-time slow-blow chip fuse, 65 V DC, 50 A interrupt, I2t 0.889 A2s, -55..125 C
    "2A 65V": ("Bourns", "SF-1206S200W-2", JLC + "Bourns-SF1206S200W2/C1972534", "LCSC", "C1972534"),
    # buck inductor, moulded metal powder: Isat 1.4 A (above the 0.87 A max peak current limit of U1),
    # Irms 1.2 A, 500 mR max, 4.45 x 4.06 x 1.8 mm
    "22uH": ("TAI-TECH", "TMPC0402HP-220MG-Z02", JLC + "TAITECH-TMPC0402HP220MGZ02/C357133",
             "LCSC", "C357133"),
    # input-filter inductor, 3.0 x 3.0 mm wire-wound ferrite: 120 mR, 1.18 A (inductance -30 %),
    # 0.71 A (40 C rise at 85 C), -40..105 C; the input current is 0.33 A at most
    "4.7uH": ("Murata", "LQH3NPN4R7MJRL", JLC + "MurataElectronics-LQH3NPN4R7MJRL/C668452",
              "LCSC", "C668452"),
    "Switch:SW_Push": ("C&K", "PTS810SJG250SMTRLFS", "https://ckswitches.com/media/1476/pts810.pdf",
                       "LCSC", "C221895"),
    "Connector:Conn_ARM_JTAG_SWD_10": ("Samtec", "FTSH-105-01-L-D-K",
                                       "https://suddendocs.samtec.com/catalog_english/ftsh_th.pdf",
                                       "Mouser", "200-FTSH10501LDK"),
    # J2 / J3 are through-hole 1.27 mm headers (no pogo pads): not stocked at
    # JLCPCB, hand soldered
    "Connector_Generic:Conn_01x05": ("Harwin", "M52-040023V0545", "https://www.harwin.com/products/M52-040023V0545",
                                     "DigiKey", "952-3510-ND"),
    # PROVISIONAL: the only J1962 male plug found at a distributor; fit and pin
    # tails are unverified and the footprint is still a placeholder
    "Connector_Generic:Conn_02x08_Top_Bottom": ("SparkFun", "09911", "https://www.sparkfun.com/products/9911",
                                                "DigiKey", "1568-09911-ND"),
}


def part_for(lib_id, value):
    if lib_id.startswith("power:"):
        return None
    part = PARTS.get(lib_id) or PARTS.get(value)
    assert part, f"no BOM entry for {lib_id} {value}"
    return part


def place(lib_id, prefix, value, x, y, rot=0, mirror=None, ref=None, val=None,
          above=None, fields=None, hide_ref=False, footprint=None, dnp=False):
    """Place a symbol at (x, y) and return {pin number / pin name: (x, y)}.

    Field placement: default = right of a vertical two-pin part; above=d puts
    value d units above the centre and the reference one unit higher;
    fields="lib" copies the library positions; ref=/val= give (x, y, justify).
    """
    block = lib(lib_id)
    counters[prefix] = counters.get(prefix, 0) + 1
    num = counters[prefix]
    refdes = f"{prefix}{num:02d}" if prefix.startswith("#") else f"{prefix}{num}"
    r = (x + 1, y - 0.5, "left")
    v = (x + 1, y + 0.5, "left")
    if above is not None:
        r, v = (x, y - above - 1, None), (x, y - above, None)
    if fields == "lib":
        r, v = lib_fields(lib_id, x, y)
    r, v = ref or r, val or v
    s = f'\t(symbol\n\t\t(lib_id "{lib_id}")\n\t\t(at {mm(x)} {mm(y)} {rot})\n'
    if mirror:
        s += f"\t\t(mirror {mirror})\n"
    s += (
        "\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n"
        "\t\t(on_board yes)\n\t\t(in_pos_files yes)\n"
        f'\t\t(dnp {"yes" if dnp else "no"})\n\t\t(uuid "{uid("symbol", refdes)}")\n'
    )
    # Field angles are stored relative to the symbol, so a symbol rotated 90
    # needs its fields at 90 for the text to read horizontally.
    frot = 90 if rot in (90, 270) else 0
    if rot == 90:        # a 90-degree symbol mirrors the horizontal justification
        flip = {"left": "right", "right": "left", None: None}
        r, v = (r[0], r[1], flip[r[2]]), (v[0], v[1], flip[v[2]])
    s += prop("Reference", refdes, r[0], r[1], rot=frot, hide=hide_ref, justify=r[2])
    s += prop("Value", value, v[0], v[1], rot=frot, justify=v[2])
    fp = footprint_for(lib_id, value, footprint)
    s += prop("Footprint", fp, x, y, hide=True)
    part = part_for(lib_id, value)
    s += prop("Datasheet", part[2] if part else lib_prop(block, "Datasheet"), x, y, hide=True)
    s += prop("Description", lib_prop(block, "Description"), x, y, hide=True)
    if part:
        s += prop("Manufacturer", part[0], x, y, hide=True)
        s += prop("MPN", part[1], x, y, hide=True)
        s += prop("Supplier", part[3], x, y, hide=True)
        s += prop("Supplier PN", part[4], x, y, hide=True)
    pos = {}
    for p in symlib.pins(block):
        s += f'\t\t(pin "{p[0]}"\n\t\t\t(uuid "{uid("pin", refdes, p[0])}")\n\t\t)\n'
        px, py = p[3] / U, p[4] / U
        if mirror == "y":
            px = -px
        if mirror == "x":
            py = -py
        dx, dy = {0: (px, -py), 90: (-py, -px), 180: (-px, py), 270: (py, px)}[rot]
        pt = (round(x + dx, 3), round(y + dy, 3))
        pos[p[0]] = pt
        if p[1]:
            pos.setdefault(p[1], pt)
    s += (
        f'\t\t(instances\n\t\t\t(project "{PROJECT}"\n\t\t\t\t(path "/{ROOT}"\n'
        f'\t\t\t\t\t(reference "{refdes}")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n'
    )
    items.append(s)
    return pos


def last(prefix):
    """Reference designator of the part placed most recently with this prefix."""
    return f"{prefix}{counters[prefix]}"


def wire(*pts):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        assert x1 == x2 or y1 == y2, f"diagonal wire {pts}"
        items.append(
            f"\t(wire\n\t\t(pts\n\t\t\t(xy {mm(x1)} {mm(y1)}) (xy {mm(x2)} {mm(y2)})\n\t\t)\n"
            f"\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid \"{uid("wire", x1, y1, x2, y2)}\")\n\t)\n"
        )


def junction(x, y):
    items.append(
        f"\t(junction\n\t\t(at {mm(x)} {mm(y)})\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n"
        f'\t\t(uuid "{uid("junction", x, y)}")\n\t)\n'
    )


def nc(pt):
    items.append(f'\t(no_connect\n\t\t(at {mm(pt[0])} {mm(pt[1])})\n\t\t(uuid "{uid("nc", *pt)}")\n\t)\n')


def label(name, x, y, right=False):
    """Net label; right=True right-aligns the text so it ends at (x, y)."""
    ang, just = (180, "right") if right else (0, "left")
    items.append(
        f'\t(label "{name}"\n\t\t(at {mm(x)} {mm(y)} {ang})\n'
        f"\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {just} bottom)\n\t\t)\n"
        f'\t\t(uuid "{uid("label", name, x, y)}")\n\t)\n'
    )


def text(s, x, y, size=1.27):
    items.append(
        f'\t(text "{s}"\n\t\t(exclude_from_sim no)\n\t\t(at {mm(x)} {mm(y)} 0)\n'
        f"\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {size} {size})\n\t\t\t)\n\t\t\t(justify left bottom)\n\t\t)\n"
        f'\t\t(uuid "{uid("text", s, x, y)}")\n\t)\n'
    )


def pwr(name, x, y):
    prefix = "#FLG" if name == "PWR_FLAG" else "#PWR"
    dy = {"GND": 1.5, "+3V3": -1.4, "PWR_FLAG": -2}[name]
    place(f"power:{name}", prefix, name, x, y, hide_ref=True,
          ref=(x, y + (2.5 if dy > 0 else -2.5), None), val=(x, y + dy, None))


def gnd(x, y):
    pwr("GND", x, y)


def v3(x, y):
    pwr("+3V3", x, y)


def vpart(lib_id, prefix, value, x, top, **kw):
    """Vertical two-pin part hanging from (x, top); returns the y of its lower pin."""
    wire((x, top), (x, top + 1))
    place(lib_id, prefix, value, x, top + 2.5, **kw)
    return top + 4


def vcap(value, x, top, gnd_y=None):
    """Vertical capacitor from (x, top) down to a ground symbol or a ground rail."""
    b = vpart("Device:C", "C", value, x, top)
    if gnd_y is None:
        gnd(x, b)
    else:
        wire((x, b), (x, gnd_y))


def stub(pt, name, length=5):
    """Labelled wire stub leaving a pin to the right (length > 0) or left (< 0).

    The label is anchored on the free end (ERC wants every wire end connected)
    and justified so its text runs back over the wire towards the pin.
    """
    x, y = pt
    wire((x, y), (x + length, y))
    label(name, x + length, y, right=length > 0)


def shift(start, end, dx, dy):
    """Move the items emitted between two marks (len(items)) by whole units."""
    def f(m):
        return f"({m.group(1)} {n(float(m.group(2)) + dx * U)} {n(float(m.group(3)) + dy * U)}"
    for i in range(start, end):
        items[i] = re.sub(r"\((at|xy) (-?[\d.]+) (-?[\d.]+)", f, items[i])


def frame(title, x0, y0, x1, y1):
    """Border around a functional block with its heading in the top-left corner."""
    items.append(
        f"\t(rectangle\n\t\t(start {mm(x0)} {mm(y0)})\n\t\t(end {mm(x1)} {mm(y1)})\n"
        "\t\t(stroke\n\t\t\t(width 0.25)\n\t\t\t(type default)\n\t\t)\n"
        f"\t\t(fill\n\t\t\t(type none)\n\t\t)\n\t\t(uuid \"{uid("frame", title)}\")\n\t)\n"
    )
    text(title, x0 + 1.5, y0 + 2.2, 2)


def rail(y, xs):
    xs = sorted(set(xs))
    wire(*[(x, y) for x in xs])
    for x in xs[1:-1]:
        junction(x, y)


def pullup(net, x, y, value):
    """Resistor from +3V3 down to (x, y), net label on a stub to the left."""
    v3(x, y - 5)
    wire((x, y - 5), (x, y - 4))
    place("Device:R", "R", value, x, y - 2.5)
    wire((x, y - 1), (x, y), (x - 5, y))
    label(net, x - 5, y)


def pulldown(net, x, y, value):
    """Resistor from (x, y) down to ground, net label on a stub to the left."""
    wire((x - 5, y), (x, y), (x, y + 1))
    label(net, x - 5, y)
    place("Device:R", "R", value, x, y + 2.5)
    gnd(x, y + 4)


# ============================================================================
# POWER: J1962 -> fuse -> TVS -> reverse diode -> RC input filter -> buck -> +3V3
# ============================================================================
FUSE, TVS = "2A 65V", "SMDJ58CA"
m_power = len(items)
Y, G = 20, 34            # main power line and ground rail of the power block

J1 = place("Connector_Generic:Conn_02x08_Top_Bottom", "J", "OBD-II J1962", 14, 16, fields="lib")
wire(J1["4"], (10, 16), (5, 16))             # pin 4 chassis ground
wire(J1["5"], (10, 17), (10, 16))            # pin 5 signal ground
junction(10, 16)
gnd(5, 16)
wire((7, 18), J1["6"])                       # pin 6 CAN-H
label("CANH", 7, 18)
wire(J1["14"], (21, 18))                     # pin 14 CAN-L
label("CANL", 21, 18, right=True)
for p in ("1", "2", "3", "7", "8", "9", "10", "11", "12", "13", "15"):
    nc(J1[p])

F1 = place("Device:Fuse", "F", FUSE, 23, Y, rot=90, above=1)
assert F1["1"][0] < F1["2"][0]
wire(J1["16"], F1["1"])                      # pin 16 battery, always live
label("VBAT", 18, Y)
# D2 is bidirectional and sits ahead of D1, so it also clamps negative
# transients and ESD that D1 alone would have to block
D1 = place("Device:D", "D", "S1M", 31, Y, rot=180, above=1.5)
assert D1["A"][0] < D1["K"][0]
wire(F1["2"], D1["A"])
D2 = place("Device:D_TVS", "D", TVS, 27, 22.5, rot=270, footprint="Diode_SMD:D_SMC")
wire((27, Y), D2["A1"])
wire(D2["A2"], (27, G))
junction(27, Y)

REF = {"F": last("F"), "D1": "D1", "D2": last("D")}

# Battery-voltage sense behind D1 (ahead of it the pin would see negative
# voltage): VIN x 39k / 1039k.  14.4 V gives 0.54 V, 28 V gives 1.05 V and a
# 58 V load dump 2.18 V; firmware adds the D1 drop back.  93.6 V (D2 clamping)
# gives 3.51 V at the pin (limit: VDD + 0.3 V) through 1M, and C1 (tau 3.75 ms) filters short pulses.
# These voltages are at the D1 cathode.  ADC: use 6 dB attenuation (0 dB saturates above 25 V).
# The 1M is a 1206 part: an 0603 is only rated for 75 V.
wire((39, Y), (39, 23))
place("Device:R", "R", "1M 1206", 39, 24.5)
wire((39, 26), (39, 27), (39, 28))
place("Device:R", "R", "39k", 39, 29.5)
REF["sense"] = last("R")
wire((39, 31), (39, G))
wire((29, 27), (35, 27), (39, 27))
label("VBAT_SENSE", 29, 27)
junction(39, 27)
junction(35, 27)
wire((35, 27), (35, 28))
place("Device:C", "C", "100n", 35, 29.5, ref=(34, 29, "right"), val=(34, 30, "right"))
wire((35, 31), (35, G))

# U1 LM5163, SO PowerPAD-8 (DDA): pin numbers from datasheet SNVSBB3A table 4-1.  The exposed
# pad has no internal connection and is soldered to GND; it is pad 9 of TI_SO-PowerPAD-8
# (the footprint with thermal vias, as the TI land pattern has).
make_symbol(
    "LM5163", "Package_SO:TI_SO-PowerPAD-8_ThermalVias", "https://www.ti.com/lit/gpn/lm5163",
    "6 V to 100 V, 0.5 A synchronous constant-on-time buck converter, SO PowerPAD-8",
    ((-10.16, 7.62), (10.16, -7.62)),
    [("2", "VIN", "power_in", -12.7, 5.08, 0), ("3", "EN/UVLO", "input", -12.7, 0, 0),
     ("4", "RON", "passive", -12.7, -5.08, 0),
     ("7", "BST", "passive", 12.7, 5.08, 180), ("8", "SW", "output", 12.7, 0, 180),
     ("6", "PGOOD", "open_collector", 12.7, -2.54, 180), ("5", "FB", "input", 12.7, -5.08, 180),
     ("[1,9]", "GND", "power_in", 0, -10.16, 90)],
)
U1 = place("obd2_dongle:LM5163", "U", "LM5163", 77, 22, ref=(77, 17.2, None), val=(77, 18.3, None))
assert U1["VIN"] == (72, Y) and U1["GND"] == (77, 26), U1

# Input filter: C2 1 uF - L2 4.7 uH - R3 1 R - C3 4.7 uF.  L2 with C3 (about 2.5 uF under bias)
# is a low-pass at 46 kHz, about 45 dB at the 700 kHz switching frequency, which sits in the AM
# broadcast band; C2 gives the ripple a short path on the battery side.  R3 damps the filter
# (Q about 1.4; filter impedance 1.4 R against a converter input resistance of 20 R or more) and
# the ringing of the wiring inductance on hot plug-in, and limits the inrush; 0.07 V at 70 mA.
wire(D1["K"], (39, Y), (44, Y), (45, Y))
for x in (39, 44):
    junction(x, Y)
vcap("1u 100V", 44, Y, G)
counters["L"] = 1                             # the filter inductor is L2, the buck inductor stays L1
place("Device:L", "L", "4.7uH", 46.5, Y, rot=90, above=1, footprint="obd2_dongle:L_Murata_LQH3NPN")
REF["filt"] = last("L")
counters["L"] = 0
wire((48, Y), (49, Y))
place("Device:R", "R", "1R 0.75W", 50.5, Y, rot=90, above=1)
REF["damp"] = last("R")
wire((52, Y), (53.5, Y), (55, Y), (61, Y), U1["VIN"])
for x in (55, 61, 65):
    junction(x, Y)
pwr("PWR_FLAG", 53.5, Y)
label("VIN", 66, Y)
vcap("4.7u 100V", 55, Y, G)
vcap("100n 100V", 61, Y, G)
# EN/UVLO as an under-voltage lock-out with hysteresis (thresholds 1.5 V rising, 1.4 V falling):
# 1M / 249k from VIN plus 4.7M from +3V3.  Off, the 4.7M is in parallel with the 249k: on at
# 1.5 V x (1M + 236.5k) / 236.5k = 7.8 V.  On, it feeds 0.4 uA into the node: off at 6.6 V
# (typical, at VIN; worst case with the threshold spread and 1 % resistors 7.5 .. 8.2 V on and
# 6.2 .. 7.0 V off, so the converter always stops above its 6 V minimum input; add the D1 and R3
# drops, about 1 V, for the battery voltage).  93.6 V at VIN puts 19 V on the pin (100 V abs
# max).  The top resistor is a 1206 part because it sees the clamped battery voltage.  1 nF on
# the node (213k source, tau 0.2 ms) keeps switch-node noise out of the comparator.
wire((65, Y), (65, 22))
place("Device:R", "R", "1M 1206", 66.5, 22, rot=90, ref=(66.2, 21.1, "right"), val=(65.2, 23.9, None))
wire((68, 22), U1["EN/UVLO"])
junction(68, 22)
label("UVLO", 68.5, 22)
wire((68, 22), (68, 24))
place("Device:R", "R", "249k", 68, 25.5, ref=(67, 25, "right"), val=(67, 26, "right"))
wire((68, 27), (68, G))
pullup("UVLO", 88, 30, "4.7M")
REF["hyst"] = last("R")
wire((83, 30), (83, 31))
place("Device:C", "C", "1n", 83, 32.5, ref=(82, 32, "right"), val=(82, 33, "right"))
# RON: 11.8k = 700 kHz (FSW[kHz] = 2500 x VOUT / RON[k]); on-time 337 ns at 14 V, 81 ns at 58 V
wire(U1["RON"], (72, 24), (72, 25))
place("Device:R", "R", "11.8k", 72, 26.5)
REF["ron"] = last("R")
wire((72, 28), (72, G))
wire(U1["GND"], (77, G))
nc(U1["PGOOD"])                              # open drain, not used

# Bootstrap capacitor (2.2 nF is mandatory: abs max 1.5 .. 2.5 nF, hence C0G 5 %) and inductor
wire(U1["BST"], (83, 20), (83, 17), (87, 17))
place("Device:C", "C", "2.2n", 87, 18.5)
wire((87, 20), (87, 22))
wire(U1["SW"], (87, 22), (90, 22), (91.5, 22))
junction(87, 22)
junction(90, 22)
label("SW", 87.5, 22)
place("Device:L", "L", "22uH", 93, 22, rot=90, above=1)
assert last("L") == "L1"
counters["L"] = 2

# Output and feedback divider: 1.2 V x (1 + 100k / 57.6k) = 3.283 V, plus half the injected
# ripple referred to the output (13 mV at 14 V, 15 mV at 28 V) = 3.30 V; 3.20 .. 3.42 V worst case
wire((94.5, 22), (96, 22), (100, 22), (104, 22), (109, 22), (111.5, 22), (114, 22), (117, 22))
for x in (96, 100, 104, 109, 114):
    junction(x, 22)
pwr("PWR_FLAG", 111.5, 22)
v3(117, 22)
wire((100, 22), (100, 23))
place("Device:R", "R", "100k", 100, 24.5)
wire((100, 26), (100, 27), (100, 28))
place("Device:R", "R", "57.6k", 100, 29.5)
wire((100, 31), (100, G))
junction(100, 27)
stub((100, 27), "FB", 2.5)
stub(U1["FB"], "FB", 3)
# Type-3 ripple injection (datasheet 7.2.2.6): the ceramic output capacitors have too little ESR
# for a constant-on-time loop.  RA 140k from SW and CA 1 nF to the output make a ramp in phase
# with the inductor current, CB 220 pF couples it into FB: about 13 mV at 6.25 V in and 0.5 A
# (with the drop of the hot high-side switch), 26 mV at 14 V, 30 mV at 28 V (12 mV minimum,
# 20 mV recommended).  CA >= 10 / (FSW x RFB1||RFB2) = 0.39 nF.  RA is a 1206 part: it sees
# VIN - VOUT every cycle.
wire((90, 22), (90, 23))
place("Device:R", "R", "140k", 90, 24.5)
wire((90, 26), (90, 27), (96, 27), (96.5, 27))
wire((96, 22), (96, 23))
place("Device:C", "C", "1n", 96, 24.5)
wire((96, 26), (96, 27))
junction(96, 27)
place("Device:C", "C", "220p", 98, 27, rot=90, ref=(98, 28.2, None), val=(98, 29.2, None))
wire((99.5, 27), (100, 27))
vcap("22u", 104, 22, G)
vcap("22u", 109, 22, G)
vcap("100n", 114, 22, G)

rail(G, [27, 35, 39, 44, 55, 61, 68, 72, 77, 83, 92, 100, 104, 109, 114])
gnd(77, G)
pwr("PWR_FLAG", 92, G)

# ============================================================================
# MCU + BLUETOOTH: ESP32-MINI-1-H4 (Bluetooth Classic SPP + BLE)
# ============================================================================
# ESP32-MINI-1 symbol: pin numbers and names from the module datasheet v1.8, Table 3
_left = [("8", "EN", "input"), ("4", "I36", "input"), ("5", "I37", "input"), ("6", "I38", "input"),
         ("7", "I39", "input"), ("9", "I34", "input"), ("10", "I35", "input"), ("11", "IO32", "bidirectional"),
         ("12", "IO33", "bidirectional"), ("13", "IO25", "bidirectional"), ("14", "IO26", "bidirectional"),
         ("15", "IO27", "bidirectional"), ("16", "IO14", "bidirectional"), ("17", "IO12", "bidirectional"),
         ("18", "IO13", "bidirectional"), ("19", "IO15", "bidirectional")]
_right = [("36", "TXD0", "bidirectional"), ("35", "RXD0", "bidirectional"), ("21", "IO0", "bidirectional"),
          ("20", "IO2", "bidirectional"), ("22", "IO4", "bidirectional"), ("29", "IO5", "bidirectional"),
          ("25", "IO9", "bidirectional"), ("26", "IO10", "bidirectional"), ("30", "IO18", "bidirectional"),
          ("32", "IO19", "bidirectional"), ("34", "IO21", "bidirectional"), ("33", "IO22", "bidirectional"),
          ("31", "IO23", "bidirectional"), ("23", "NC", "no_connect"), ("24", "NC", "no_connect"),
          ("28", "NC", "no_connect"), ("37", "NC", "no_connect")]
# ground pins 1, 2, 27 and 38..55 stacked on one symbol pin; KiCad's range notation keeps the
# drawn pin number short (the full list of 21 numbers was an unreadable smear on the page)
_gnd = "[1-2,27,38-55]"
make_symbol(
    "ESP32-MINI-1", "obd2_dongle:ESP32-MINI-1",
    "https://www.espressif.com/sites/default/files/documentation/esp32-mini-1_datasheet_en.pdf",
    "ESP32-U4WDH module, Wi-Fi + Bluetooth 4.2 BR/EDR + BLE, 4 MB flash, PCB antenna, 13.2 x 19 mm",
    ((-15.24, 22.86), (15.24, -22.86)),
    [(num, nm, typ, -17.78, 20.32 - 2.54 * i, 0) for i, (num, nm, typ) in enumerate(_left)]
    + [(num, nm, typ, 17.78, 20.32 - 2.54 * i, 180) for i, (num, nm, typ) in enumerate(_right)]
    + [("3", "3V3", "power_in", 0, 25.4, 270), (_gnd, "GND", "power_in", 0, -25.4, 90)],
)
assert len({p[0] for p in _left + _right}) == 33

MOD = "obd2_dongle:ESP32-MINI-1"
U2 = place(MOD, "U", "ESP32-MINI-1-H4", 60, 72, ref=(58.5, 61.2, "right"), val=(58.5, 62.2, "right"))
NETS = {
    "EN": "EN", "IO0": "IO0",                         # reset and boot strap
    "TXD0": "DBG_TX_M", "RXD0": "DBG_RX_M",           # UART0: download + log
    "IO12": "TDI", "IO13": "TCK", "IO14": "TMS", "IO15": "TDO",   # JTAG
    # CAN FD controller on the native VSPI pins (no GPIO-matrix delay)
    "IO18": "SPI_SCK", "IO19": "SPI_MISO", "IO23": "SPI_MOSI", "IO5": "SPI_CS",
    "I35": "CAN_INT",                                 # RTC pin: the controller can wake the module
    "IO4": "CAN_INT1",                                # receive interrupt; pulled down at reset
    "I37": "CAN_RX",                                  # RTC pin: bus activity can wake the module directly
    "IO27": "CAN_STB",
    "IO33": "TX_INH",                                 # high (pull-up, reset default) blocks CAN transmission
    # IO10 is in the flash-supply (VDD_SDIO) domain and is pulled up inside the chip at reset:
    # only the non-critical shutdown line goes there, with a 10k pull-down that wins
    "IO10": "CAN_SHDN",
    # LEDs, active low; these four pins are high impedance during reset (LEDs off)
    "IO21": "LED_PWR", "IO22": "LED_CAN", "IO25": "LED_BT", "IO26": "LED_LINK",
    "IO32": "PAIR_BTN",
    "I34": "VBAT_SENSE",                              # ADC1_CH6, input only
    # IO2 is a strapping pin that must be low for serial download: the 10k pull-down of OSC_EN
    # keeps it there.  It is an RTC pin, and high-Z (clock off) in reset and deep sleep.
    "IO2": "OSC_EN",
}
used = set()
for p in symlib.pins(lib(MOD)):
    name = p[1]
    if name in ("3V3", "GND", "NC"):
        continue
    if name in NETS:
        stub(U2[name], NETS[name], 6 if U2[name][0] > 60 else -6)
        used.add(name)
    else:
        nc(U2[name])
assert used == set(NETS), set(NETS) - used

# Supply and decoupling
wire(U2["3V3"], (60, 58), (76, 58), (81, 58))
junction(76, 58)
v3(60, 58)
vcap("10u", 76, 58)
vcap("100n", 81, 58)
gnd(*U2["GND"])


def button(net, title, pull, cap, y):
    """Net with pull-up to +3V3, optional capacitor and optional push button to ground."""
    wire((10, y), (14, y))
    label(net, 10, y)
    v3(14, y - 5)
    wire((14, y - 5), (14, y - 4))
    place("Device:R", "R", pull, 14, y - 2.5)
    wire((14, y - 1), (14, y))
    if not cap:
        return
    junction(14, y)
    wire((14, y), (20, y), (20, y + 1))
    place("Device:C", "C", cap, 20, y + 2.5)
    gnd(20, y + 6)
    if not title:
        wire((20, y + 4), (20, y + 6))
        return
    junction(20, y)
    wire((20, y), (26, y), (26, y + 1))
    place("Switch:SW_Push", "SW", title, 26, y + 3, rot=90)
    wire((20, y + 4), (20, y + 6), (26, y + 6), (26, y + 5))


# EN: 47k pull-up + 100n (tau 4.7 ms), held low by the supervisor U3 (open drain, through 1k:
# its output is rated for 5 mA only) until the rail is above 2.93 V for 200 ms and whenever it
# dips below (brown-out).  EN low level: 0.2 V + 3.3 V x 1k / 48k = 0.27 V (0.6 V max).  No
# reset button (unplug the dongle) and no boot button: a programmer on J2/J3
# pulls EN and IO0 itself, IO0 low at reset = serial download.  PAIR is read by
# firmware (tau = 10 ms).
button("EN", None, "47k", "100n", 62)
button("IO0", None, "10k", None, 75)
button("PAIR_BTN", "PAIR", "100k", "100n", 88)

# Reset supervisor: TLV803S, SOT-23 (1 GND, 2 RESET open drain, 3 VDD)
make_symbol(
    "TLV803S", "Package_TO_SOT_SMD:SOT-23", "https://www.ti.com/lit/gpn/tlv803",
    "3-pin voltage supervisor, 2.93 V threshold, 200 ms delay, open-drain active-low reset, SOT-23",
    ((-5.08, 5.08), (7.62, -5.08)),
    [("3", "VDD", "power_in", 0, 7.62, 270), ("1", "GND", "power_in", 0, -7.62, 90),
     ("2", "~{RESET}", "open_collector", 10.16, 0, 180)],
)
SUP = place("obd2_dongle:TLV803S", "U", "TLV803S", 15, 100, ref=(16, 96.2, "left"), val=(16, 97.2, "left"))
wire(SUP["VDD"], (8, 97), (8, 98))
v3(*SUP["VDD"])
place("Device:C", "C", "100n", 8, 99.5, ref=(5.2, 99, "left"), val=(5.2, 100, "left"))
wire((8, 101), (8, 103), SUP["GND"])
gnd(*SUP["GND"])
# 1k between the supervisor and EN (TLV803 datasheet 8.3.3): limits the current when a probe
# drives EN high against the supervisor and when it discharges the EN capacitor
assert SUP["~{RESET}"] == (19, 100), SUP
wire((19, 100), (20.5, 100))
place("Device:R", "R", "1k", 22, 100, rot=90, ref=(21.7, 99.1, "right"), val=(22.3, 99.1, "left"))
wire((23.5, 100), (26, 100))
label("EN", 26, 100, right=True)

# Status LEDs, driven directly: +3V3 - resistor - LED - GPIO, lit when the pin
# is low.  The pins are high impedance during reset, so the LEDs stay off.
for name, colour, res, x in (("LED_CAN", "RED", "1k", 34), ("LED_LINK", "YELLOW", "1k", 50),
                             ("LED_BT", "BLUE", "330R", 66), ("LED_PWR", "GREEN", "330R", 82)):
    v3(x, 87)
    wire((x, 87), (x, 88))
    place("Device:R", "R", res, x, 89.5)
    led = place("Device:LED", "D", colour, x, 93.5, rot=90)
    assert led["A"][1] < led["K"][1]
    wire((x, 91), led["A"])
    wire(led["K"], (x, 97), (x - 6, 97))
    label(name, x - 6, 97)


def series(left, right, x, y, w_left, w_right, value="1k", **kw):
    """Row: left label - resistor - right label, reference and value on one line above."""
    wire((x - w_left, y), (x - 1.5, y))
    label(left, x - w_left, y)
    place("Device:R", "R", value, x, y, rot=90, ref=(x - 0.3, y - 0.9, "right"), val=(x + 0.3, y - 0.9, "left"), **kw)
    wire((x + 1.5, y), (x + w_right, y))
    label(right, x + w_right, y, right=True)


# ============================================================================
# DEBUG: 10-pin JTAG header (J-Link through OpenOCD) and UART0 programming header
# ============================================================================
m_dbg = len(items)
J2 = place("Connector:Conn_ARM_JTAG_SWD_10", "J", "JTAG 10p 1.27mm THT", 100, 78,
           ref=(96, 72, "left"), val=(101, 72, "left"))
# VTREF is only a reference for the probe: +3V3 through a Schottky diode and 1k (about 3.0 V
# into a high-impedance probe input).  The diode keeps a probe that drives the pin (ESP-Prog
# "JTAG PWR" jumper at 3.3 V or 5 V) from pushing current into +3V3, which the buck cannot sink.
wire(J2["1"], (100, 71))
label("VTREF", 100, 71)
v3(105, 97)
wire((105, 97), (105, 98))
DREF = place("Device:D_Schottky", "D", "BAT54", 105, 99.5, rot=90, footprint="Diode_SMD:D_SOD-323")
assert DREF["A"] == (105, 98) and DREF["K"] == (105, 101), DREF
wire((105, 101), (105, 102))
place("Device:R", "R", "1k", 105, 103.5)
wire((105, 105), (105, 106), (100, 106))
label("VTREF", 100, 106)
wire((105, 106), (110, 106))
junction(105, 106)
pwr("PWR_FLAG", 110, 106)                    # J2 pin 1 is a power input in the library symbol
wire(J2["3"], (100, 85), (99, 85), J2["9"])
junction(100, 85)
gnd(100, 85)
stub(J2["10"], "EN_J")
stub(J2["4"], "TCK_J")
stub(J2["2"], "TMS_J")
stub(J2["6"], "TDO")
stub(J2["8"], "TDI_J")

# Series resistors in the UART / reset / boot lines limit what a powered probe on an unpowered
# dongle can push into the ESP32 pin diodes (3 mA at 3.3 V through 1k).  EN gets only 220 R:
# with the 10k pull-up, 1k would leave the auto-program circuit of a probe too little margin
# below the 0.6 V input-low level.  The supervisor has its own 1k, so a probe driving EN high
# against it is limited to 3.3 mA at the supervisor.
for i, (a, b, v) in enumerate((("DBG_TX_M", "DBG_TX", "1k"), ("DBG_RX_M", "DBG_RX", "1k"),
                               ("EN", "EN_J", "220R"), ("IO0", "IO0_J", "1k"))):
    series(a, b, 98, 63 + 2 * i, 8, 9, value=v)
# 220 R in the JTAG inputs: edge damping; a powered probe on an unpowered dongle can still push
# about 12 mA per line into the pin diodes (TDO is an output)
for i, (a, b) in enumerate((("TCK", "TCK_J"), ("TMS", "TMS_J"), ("TDI", "TDI_J"))):
    series(a, b, 98, 115 + 2 * i, 8, 9, value="220R")

J3 = place("Connector_Generic:Conn_01x05", "J", "UART0 / PROG", 100, 98, fields="lib")
for num, name in (("1", "DBG_TX"), ("2", "DBG_RX"), ("3", "EN_J"), ("4", "IO0_J")):
    stub(J3[num], name, -5)
p5 = J3["5"]
wire(p5, (p5[0] - 2, p5[1]), (p5[0] - 2, p5[1] + 1))
gnd(p5[0] - 2, p5[1] + 1)

# IO12 (MTDI) is a strapping pin: high at power-up selects a 1.8 V flash supply
# and the module does not boot.  10k keeps it low against the weak pull of an idle
# probe; it cannot win against a probe that actively drives TDI high at power-up.
# Firmware should burn the flash-voltage eFuse (espefuse.py set_flash_voltage 3.3V),
# which removes the strap altogether.
wire((93, 107), (99, 107), (99, 108))
label("TDI", 93, 107)
place("Device:R", "R", "10k", 99, 109.5)
gnd(99, 111)

# ============================================================================
# CAN FD: MCP2518FD controller (SPI) + TCAN3414 transceiver (same pinout as the
# TCAN334 symbol) + ESD diode, no termination
# ============================================================================
m_can = len(items)
# U4 MCP2518FD CAN FD controller, SOIC-14: same pinout as the MCP2517FD-xSL symbol
# (datasheet DS20006027B, Table 1-1).  Final sheet coordinates, not shifted.
U4 = place("Interface_CAN_LIN:MCP2517FD-xSL", "U", "MCP2518FD", 136, 54,
           ref=(137, 47.2, "left"), val=(137, 48.2, "left"))
assert U4["VDD"] == (136, 49) and U4["OSC1"] == (130, 57) and U4["OSC2"] == (130, 56), U4
wire(U4["VDD"], (136, 44), (146, 44))
junction(136, 44)
v3(136, 44)
vcap("100n", 146, 44)
wire(U4["VSS"], (136, 60))
gnd(136, 60)
stub(U4["SDI"], "SPI_MOSI", -6)
stub(U4["SDO"], "SPI_MISO", -6)
stub(U4["~{CS}"], "SPI_CS", -6)
stub(U4["SCK"], "SPI_SCK", -6)
stub(U4["RXCAN"], "CAN_RX", 6)
stub(U4["TXCAN"], "CAN_TX", 6)
nc(U4["CLKO/SOF"])                          # clock out after reset; firmware can select SOF instead (no "off")
stub(U4["~{INT}"], "CAN_INT", 6)
stub(U4["~{INT1}/GPIO1"], "CAN_INT1", 6)
# INT0/GPIO0 is unused and is an input after reset: 100k keeps it from floating
wire(U4["~{INT0}/GPIO0/XSTBY"], (153, 56), (153, 58))
place("Device:R", "R", "100k", 153, 59.5)
gnd(153, 61)
# 40 MHz clock from an oscillator into OSC1 (external clock: 2 .. 40 MHz, 45 .. 55 % duty,
# datasheet table 7-3); OSC2 stays open.  Pin 1 of Y1 is standby: OSC_EN is pulled low, so the
# clock is off (10 uA) until firmware drives IO2 high, and off again whenever the ESP32 is in
# reset or deep sleep.  Y1 oscillates with pin 1 high or open, so it has a pull-up inside whose
# value Abracon does not give: the 10k must hold pin 1 below 0.3 x VDD - to be measured.
# 33 R slows the clock edge; 100k keeps OSC1 low in standby (Y1's output is high impedance then).
# The footprint is Abracon's recommended land: 1.3 x 1.1 mm pads on 2.10 x 1.65 mm.
make_symbol(
    "XO-STBY", "Oscillator:Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm",
    "https://abracon.com/Oscillators/ASEseries.pdf",
    "Crystal oscillator with standby, CMOS output, 3.2 x 2.5 mm (1 STBY, 2 GND, 3 OUT, 4 VDD)",
    ((-7.62, 5.08), (7.62, -5.08)),
    [("1", "~{ST}", "input", -10.16, 0, 0), ("3", "OUT", "output", 10.16, 0, 180),
     ("4", "VDD", "power_in", 0, 7.62, 270), ("2", "GND", "power_in", 0, -7.62, 90)],
)
Y1 = place("obd2_dongle:XO-STBY", "Y", "40MHz", 124, 62, ref=(125.7, 65.9, "left"), val=(125.7, 66.9, "left"))
assert Y1["VDD"] == (124, 59) and Y1["OUT"] == (128, 62) and Y1["~{ST}"] == (120, 62), Y1
nc(U4["OSC2"])
wire(Y1["VDD"], (124, 58), (125.5, 58))
v3(125.5, 58)
junction(124, 58)
wire((124, 58), (123, 58))
place("Device:C", "C", "100n", 121.5, 58, rot=90, ref=(121.2, 57.1, "right"), val=(121.8, 57.1, "left"))
gnd(120, 58)
gnd(*Y1["GND"])
wire(Y1["~{ST}"], (118, 62), (117, 62))
label("OSC_EN", 117, 62)
junction(118, 62)
wire((118, 62), (118, 63))
place("Device:R", "R", "10k", 118, 64.5)
gnd(118, 66)
wire(Y1["OUT"], (129, 62), (129, 61))
place("Device:R", "R", "33R", 129, 59.5, ref=(128.3, 58.5, "right"), val=(128.3, 59.5, "right"))
wire((129, 58), (129, 57), U4["OSC1"])
junction(129, 62)
wire((129, 62), (129, 63))
place("Device:R", "R", "100k", 129, 64.5)
gnd(129, 66)
# INT1 is an input on both ends until firmware configures it: 100k keeps it from floating
pulldown("CAN_INT1", 147, 59, "100k")
pullup("SPI_CS", 150, 71, "10k")            # deselected while the ESP32 is in reset
pullup("CAN_INT", 158, 71, "10k")           # I35 has no internal pull-up

m_xcvr = len(items)
XCVR = place("Interface_CAN_LIN:TCAN334", "U", "TCAN3414", 134, 78,
             ref=(136, 82.5, "left"), val=(136, 83.5, "left"))
wire(XCVR["VCC"], (134, 70), (142, 70))
junction(134, 70)
v3(134, 70)
vcap("100n", 142, 70)
wire(XCVR["GND"], (134, 83))
gnd(134, 83)
# The internal STB / SHDN bias "should not be relied upon" (TCAN3414 datasheet 7.3.8):
# STB high = standby and SHDN low = enabled while the ESP32 pins are still floating.
# SHDN is on IO10, which the ESP32 pulls up weakly at reset (45k typ): 4.7k holds it at 0.3 V
# (0.99 V max for a low).
pullup("CAN_STB", 134, 63, "100k")
pulldown("CAN_SHDN", 141, 58, "4.7k")
stub(XCVR["TXD"], "CAN_TXD", -5)            # driven by U6 (push-pull), which idles high: no pull-up needed
stub(XCVR["RXD"], "CAN_RX", -5)
stub(XCVR["SHDN"], "CAN_SHDN", -5)
stub(XCVR["STB"], "CAN_STB", -5)
DCAN = place("Device:D_TVS_Dual_AAC", "D", "PESD2CANFD36UT-Q", 150, 78, rot=90,
             ref=(148, 72, "left"), val=(148, 73, "left"), footprint="Package_TO_SOT_SMD:SOT-23")
hi, lo = sorted((DCAN["1"], DCAN["2"]), key=lambda p: p[1])
wire(XCVR["CANH"], (146, 77), (146, hi[1]), hi, (154, hi[1]))
junction(*hi)
label("CANH", 154, hi[1], right=True)
wire(XCVR["CANL"], (146, 79), (146, lo[1]), lo, (154, lo[1]))
junction(*lo)
label("CANL", 154, lo[1], right=True)
wire(DCAN["3"], (156, 78))
gnd(156, 78)

# ============================================================================
# Notes
# ============================================================================
m_end = len(items)
# Each block is drawn at its own coordinates above, then moved into its frame
shift(m_power, m_dbg, 2, 0)
shift(m_dbg, m_can, 2, -15)
shift(m_xcvr, m_end, 2, 8)

# --- Added after the review; final sheet coordinates -------------------------
# TX inhibit: U6 ORs TX_INH into the transmit data.  TX_INH is pulled high, so the
# transceiver sees recessive until firmware is running and drives IO33 low: an MCU
# that is in reset, unpowered or not yet configured cannot hold the vehicle bus
# dominant.  (An MCU that crashes with IO33 still driven low is not covered until
# its watchdog resets it; the TCAN3414 dominant time-out limits that case.)
U6 = place("74xGxx:74LVC1G32", "U", "74LVC1G32", 126, 76, ref=(127, 72.5, "left"), val=(127, 73.5, "left"),
           footprint="Package_TO_SOT_SMD:SOT-23-5")
assert U6["1"] == (120, 75) and U6["2"] == (120, 77) and U6["4"] == (131, 76), U6
stub(U6["1"], "CAN_TX", -3)
stub(U6["2"], "TX_INH", -3)
stub(U6["4"], "CAN_TXD", 4)
v3(*U6["5"])
gnd(*U6["3"])
v3(119, 90)
vcap("100n", 119, 90)
text("(at U6)", 120, 95.2)
pullup("TX_INH", 146, 98, "10k")
pullup("SPI_MISO", 154, 98, "100k")         # SDO is high-Z while CS is high: keeps IO19 from floating
# RXD is high-Z only while the transceiver supply is below its under-voltage threshold (it is
# driven high in standby and shutdown): keeps I37 and RXCAN defined on the way up and down
pullup("CAN_RX", 129, 98, "100k")
# SCK and MOSI are high-Z while the ESP32 is in reset or deep sleep (GPIO18 / GPIO23 have no
# pull): 100k keeps the CMOS inputs of U4 off mid-rail.  TXCAN is not specified as driven in
# every low-power mode of U4: 100k keeps the U6 input recessive.
pulldown("SPI_SCK", 156, 40, "100k")
pulldown("SPI_MOSI", 156, 47.5, "100k")
pullup("CAN_TX", 129, 46, "100k")

text("Bluetooth-serial OBD-II dongle (CAN / CAN FD, ISO 15765-4)", 4.5, 6, 2.54)
frame("POWER", 4.5, 7, 122, 37)
text(f"12 V / 24 V vehicles with central load-dump suppression only (35 V / 58 V). {REF['F']} one-time fuse. D2 3 kW (10/1000 us, 25 C) ahead of D1: 58 V stand-off, clamps at 93.6 V at 32 A, 25 C (more when hot); U1 abs max 100 V.", 26, 9.5)
text(f"D1 blocks reverse polarity. {REF['filt']} / C2 filter the 700 kHz input ripple (AM band); {REF['damp']} (1 R, pulse-proof) damps the filter and the hot-plug ringing and limits inrush. U1 LM5163, 6 - 100 V, 0.5 A: Bluetooth only, keep Wi-Fi off.", 26, 11)
text(f"+3V3 = 1.2 V x (1 + 100k / 57.6k) + ripple offset = 3.30 V. {REF['ron']} 11.8k = 700 kHz. 140k / 1n / 220p inject the ripple the loop needs into FB. UVLO 1M / 249k + {REF['hyst']} 4.7M: on above 7.8 V, off below 6.6 V at VIN (typical).", 26, 12.5)
text("1M / 39k: battery sense behind D1, VIN / 26.6 to the ADC (6 dB attenuation); firmware adds the D1 drop. No cold-crank ride-through. Firmware must sleep on bus silence and on low battery.", 26, 14)
text("Not simulated or bench-tested: see the QC report (page 3).", 26, 15.5)
frame("MCU + BLUETOOTH", 4.5, 38, 88.5, 105)
text("U2 ESP32-MINI-1-H4: Bluetooth Classic (SPP) + BLE, 13.2 x 19 mm. Use only the original ESP32 (S3 / C3 / C6 are BLE only). Strapping pins keep their defaults; IO0 = BOOT.", 6, 42.5)
text("Design for -40 to 85 C: the module datasheet says 105 C, the chip datasheet 85 C for the ESP32-U4WDH inside it, and the LEDs are 85 C parts.", 6, 44)
text("U3 holds EN low (through 1k) until +3V3 is above 2.93 V and for 200 ms after. Also enable the ESP32 brown-out detector. IO10 = CAN_SHDN only.", 6, 45.5)
text("LEDs are driven directly, active low; the pins are high-Z at reset so the LEDs stay off.", 6, 47)
text("CAN_RX also goes to I37 (RTC pin) so bus traffic can wake the module from deep sleep (ext0 / ext1: at most two of CAN_RX, CAN_INT, PAIR_BTN).", 6, 48.5)
text("Keep copper and the J1962 shell clear of the antenna end of the module.", 6, 50)
text("J2 / J3: 1.27 mm through-hole headers. VTREF is +3V3 through a Schottky diode and 1k, a reference only: the dongle is always powered", 6, 51.5)
text("from J1 (12 / 24 V) when flashing or debugging. A probe must not drive TDI (IO12) high at reset (1.8 V flash supply, no boot):", 6, 53)
text("the 10k pull-down only beats weak pulls. Burn the eFuse once in production: espefuse.py set_flash_voltage 3.3V.", 6, 54.5)
frame("DEBUG", 89.5, 38, 115, 105)
text("J2: JTAG (J-Link via OpenOCD).", 91, 42)
text("J3: UART0 download + log; EN / IO0", 91, 43.5)
text("allow auto-program (ESP-Prog). 1k in", 91, 45)
text("UART / IO0, 220 R in EN and JTAG inputs.", 91, 46.3)
frame("CAN FD", 116, 38, 161, 99)       # stops above the title block
text("CAN FD notes", 124, 9, 1.8)
text("U4 MCP2518FD: CAN FD controller on SPI (VSPI pins,", 124, 11.5)
text("up to 17 MHz), 40 MHz clock for data rates to 8 Mbit/s.", 124, 13)
text("Y1: 40 MHz oscillator with standby. OSC_EN (IO2)", 124, 14.5)
text("is pulled low: the clock is off until firmware turns it", 124, 16)
text("on, and off in reset and deep sleep. 33 R slows the edge.", 124, 17.5)
text("INT0 / INT1 are inputs after reset: INT0 is tied low,", 124, 19)
text("INT1 goes to the MCU. CLKO is not connected (clock or SOF).", 124, 20.5)
text("U5 TCAN3414: STB high = standby with wake on RXD,", 124, 22)
text("SHDN high = shutdown. The pulls give standby (listening,", 124, 23.5)
text("not driving) while the MCU pins are high-Z in reset.", 124, 25)
text("No 120 R termination: the dongle is a stub on the bus.", 124, 26.5)
for i, t in enumerate((
        "U6: TX_INH (IO33) high = transmit blocked. It is pulled high, so the bus stays",
        "recessive while the MCU is in reset or unpowered. U4 has no reset pin and is not",
        "reset with the MCU. Firmware start-up, TX_INH still high: OSC_EN high, wait 5 ms,",
        "wake U4, OSCRDY, abort (ABAT), Configuration mode (wait, time-out), SPI RESET,",
        "configure, STB low, then TX_INH low and Normal mode. Before a deliberate restart",
        "drive TX_INH high first. Never apply GPIO hold to IO33 while it is low.")):
    text(t, 124, 29 + 1.4 * i)

# ============================================================================
# Page 2: quality-control report (text only, from qc_report.py)
# ============================================================================
TITLE_BLOCK = (
    f'\t(title_block\n\t\t(title "{project_settings.TITLE}")\n'
    f'\t\t(date "{qc_report.REVIEW_DATE}")\n\t\t(rev "{project_settings.REVISION}")\n'
    f'\t\t(company "{project_settings.COMPANY}")\n'
    f'\t\t(comment 1 "{project_settings.COPYRIGHT}")\n\t)\n')
_eff = "(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left {})\n\t\t\t)"
# (module, sheet name, file, sheet-symbol uuid, root uuid of the file, page, x of the symbol)
PAGES = (
    (overview, "Overview", "overview.kicad_sch", "8e2f4b6a-1c3d-4e5f-9a7b-2d4c6e8f0a13",
     "f3a9c2d4-6b1e-4a7c-8d5f-0e2b4c6a8d17", "2", 4.5),
    (qc_report, "QC report", "qc_report.kicad_sch", "5d0c1c0e-7b1e-4c55-9a43-0d6f2f1a9b11",
     "c1b7a3de-52f4-4f0a-8b7e-3e9a4d6c2f55", "3", 20),
)
for _m, _name, _file, _suid, _ruid, _page, _x in PAGES:
    _sx, _sy, _sw, _sh = _x * U, 107 * U, 14 * U, 3 * U
    items.append(
        f"\t(sheet\n\t\t(at {n(_sx)} {n(_sy)})\n\t\t(size {n(_sw)} {n(_sh)})\n"
        "\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n\t\t(dnp no)\n"
        "\t\t(stroke\n\t\t\t(width 0.1524)\n\t\t\t(type solid)\n\t\t)\n"
        "\t\t(fill\n\t\t\t(color 0 0 0 0.0000)\n\t\t)\n"
        f'\t\t(uuid "{_suid}")\n'
        f'\t\t(property "Sheetname" "{_name}"\n\t\t\t(at {n(_sx)} {n(_sy - 0.7)} 0)\n\t\t\t{_eff.format("bottom")}\n\t\t)\n'
        f'\t\t(property "Sheetfile" "{_file}"\n\t\t\t(at {n(_sx)} {n(_sy + _sh + 0.6)} 0)\n\t\t\t{_eff.format("top")}\n\t\t)\n'
        f'\t\t(instances\n\t\t\t(project "{PROJECT}"\n\t\t\t\t(path "/{ROOT}"\n\t\t\t\t\t(page "{_page}")\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n'
    )
text("Page 2: overview (what each key part does, start-up timing, sleep and wake)", 35.5, 108.2)
text("Page 3: quality-control report (areas reviewed, results, known limits, what is not verified)", 35.5, 109.8)


def text_sheet(mod, root_uuid):
    """Lay the text out in two columns of an A3 page; returns the sheet file contents."""
    root_items = items[:]
    del items[:]
    PITCH, WIDTH, BOTTOM = 2.75, 150, (283, 248)       # mm, characters, last line of column 1 / 2
    col, y = 0, 30.0
    text(mod.TITLE, 15 / U, 17 / U, 2.54)
    for line in textwrap.wrap(mod.SUBTITLE, 190):
        text(line, 15 / U, 22.5 / U)
    for head, paras in mod.SECTIONS:
        lines = [(head, 1.6)]
        for para in paras:
            assert '"' not in para and "\\" not in para, para
            lines += [(t, 1.27) for t in textwrap.wrap(para, WIDTH, subsequent_indent="   ")]
            lines.append(("", 1.27))
        # keep a heading with at least the first lines of its section
        if y + 5 * PITCH > BOTTOM[col]:
            col, y = col + 1, 30.0
        y += 1.5
        for t, size in lines:
            if y > BOTTOM[col]:
                col, y = col + 1, 30.0
            assert col < 2, mod.TITLE + ": does not fit on one A3 page"
            if t:
                text(t, (15 + 200 * col) / U, y / U, size)
            y += PITCH if size == 1.27 else PITCH + 1
    out = items[:]
    items[:] = root_items
    return (
        "(kicad_sch\n\t(version 20260306)\n\t(generator \"eeschema\")\n\t(generator_version \"10.0\")\n"
        f'\t(uuid "{root_uuid}")\n\t(paper "A3")\n' + TITLE_BLOCK + "\t(lib_symbols)\n" + "".join(out) + "\t(embedded_fonts no)\n)\n"
    )


doc = (
    "(kicad_sch\n\t(version 20260306)\n\t(generator \"eeschema\")\n\t(generator_version \"10.0\")\n"
    f'\t(uuid "{ROOT}")\n\t(paper "A3")\n' + TITLE_BLOCK + "\t(lib_symbols\n"
    + "".join("\t\t" + b + "\n" for b in lib_cache.values())
    + "\t)\n"
    + "".join(items)
    + '\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n'
)
def write(path, text):
    """UTF-8 with \\n line ends on every OS, so the files are the same wherever they are made."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


DIR = os.path.dirname(os.path.abspath(OUT))
write(OUT, doc)
for _m, _name, _file, _suid, _ruid, _page, _x in PAGES:
    write(os.path.join(DIR, _file), text_sheet(_m, _ruid))

# Project symbol library for the symbols defined in this file, so that KiCad
# and ERC find "obd2_dongle:..." in a library and not only in the schematic
write(os.path.join(DIR, PROJECT + ".kicad_sym"),
      '(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "kicad_symbol_editor")\n\t(generator_version "10.0")\n'
      + "".join("\t" + b + "\n" for b in custom.values()) + ")\n")
write(os.path.join(DIR, "sym-lib-table"),
      '(sym_lib_table\n\t(version 7)\n\t(lib (name "%s")(type "KiCad")'
      '(uri "${KIPRJMOD}/%s.kicad_sym")(options "")(descr "project symbols"))\n)\n' % (PROJECT, PROJECT))
# ERC checks that the footprint library named by the symbols exists, so its table is written
# here too (gen_pcb.py writes the same file, and the footprints themselves).
write(os.path.join(DIR, "fp-lib-table"),
      '(fp_lib_table\n\t(version 7)\n\t(lib (name "%s")(type "KiCad")'
      '(uri "${KIPRJMOD}/%s.pretty")(options "")(descr "project footprints"))\n)\n' % (PROJECT, PROJECT))

# The .kicad_pro: without it KiCad does not load the two tables above, the ERC rules or the
# net classes that the netlist export writes into obd2_dongle.net.
project_settings.write_project(os.path.join(DIR, PROJECT + ".kicad_pro"))
print("wrote", OUT, len(doc), "bytes")
