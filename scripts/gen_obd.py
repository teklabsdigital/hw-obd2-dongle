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
import firmware_page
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
# Project symbols.  KiCad ships no ESP32-C5HF4, LM5163, TLV803 or OBD header symbol, so they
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
# passives are 0603 unless the voltage or capacitance needs a bigger case.  Since DC-192 (BR-02-58) the
# 3.3 V side resistors and capacitors are 0402 where a name-brand 0402 part of the same value, rating and
# dielectric is stocked; kept 0603: 1u (the one stocked X7R 0402 part found, Murata C528974, costs about
# 3.7 times as much: user's decision) and 249k (no 0402 part found at LCSC).
CAP_FP = {
    "100n": "Capacitor_SMD:C_0402_1005Metric",       # DC-192
    "10u": "Capacitor_SMD:C_0805_2012Metric",
    "100n 100V": "Capacitor_SMD:C_0603_1608Metric",
    "1u 100V": "Capacitor_SMD:C_0805_2012Metric",
    "4.7u 100V": "Capacitor_SMD:C_1210_3225Metric",
    "22u": "Capacitor_SMD:C_1210_3225Metric",
    "2.2n": "Capacitor_SMD:C_0603_1608Metric",
    "1n": "Capacitor_SMD:C_0402_1005Metric",         # DC-192
    "220p": "Capacitor_SMD:C_0402_1005Metric",       # DC-192
    # added for the ESP32-C5HF4 (BR-02-35).  RF match, RF supply filter and crystal-side parts are
    # 0402 by DC-084; everything else stays 0603 or larger (DC-026), except as DC-192 says.
    "1u": "Capacitor_SMD:C_0603_1608Metric",
    "10n": "Capacitor_SMD:C_0402_1005Metric",        # DC-192
    "0.6p": "Capacitor_SMD:C_0402_1005Metric",
    "1.0p": "Capacitor_SMD:C_0402_1005Metric",
    "2.7p": "Capacitor_SMD:C_0402_1005Metric",
    # crystal load capacitors: 0402, because BR-02-37 names no 0603 candidate (DC-171 item 3: 0603
    # where a candidate exists; looked at again at placement)
    "33p": "Capacitor_SMD:C_0402_1005Metric",
    "2.2p": "Capacitor_SMD:C_0402_1005Metric",       # RF match start value (DS-134 range 1.2 to 3.0 pF)
    "tune": "Capacitor_SMD:C_0402_1005Metric",
    "C dnp": "Capacitor_SMD:C_0402_1005Metric",      # not fitted, value not set (DS-110, DS-171); DC-192
    "10u 100V": "Capacitor_SMD:C_1210_3225Metric",   # bulk damper capacitor (DC-171), 2.7 mm max
}
# resistors that are not 0603: 1206 where the part sees the battery voltage or a surge
RES_FP = {
    "1M 1206": "Resistor_SMD:R_1206_3216Metric",
    "1R 0.75W": "Resistor_SMD:R_1206_3216Metric",
    "140k": "Resistor_SMD:R_1206_3216Metric",      # ripple resistor: sees VIN - VOUT every cycle
    "1R 0805": "Resistor_SMD:R_0805_2012Metric",   # bulk damper resistor (BR-02-39 Part 2, DC-171)
    "0R 0805": "Resistor_SMD:R_0805_2012Metric",   # +3V3 test link (DC-181 (1)): 2 A jumper rating
}
# 0402 on the 3.3 V side and for the LED resistors (DC-192, BR-02-58).  Highest working voltage: the
# 4.7M from +3V3_U1 to UVLO, about 18 V when VIN sits at the 93.6 V clamp (1M / 249k divider, hand
# calculation); every 0402 resistor here is rated 50 V.
RES_FP.update({v: "Resistor_SMD:R_0402_1005Metric"
               for v in ("33R", "330R", "499R", "1k", "10k", "11.8k", "33k", "57.6k", "100k", "4.7M")})
DEFAULT_FP = {
    "Device:R": "Resistor_SMD:R_0603_1608Metric",
    "Device:LED": "LED_SMD:LED_0603_1608Metric",
    "Device:D": "Diode_SMD:D_SMA",                       # S1M
    # F1 Bel 0680L1000-05 is a 2410 part (body 6.10 x 2.54 mm, BR-02-36).  KiCad 10.0.8 has no 2410
    # footprint, so gen_pcb.py write_footprints() writes this one: Fuse:Fuse_2512_6332Metric with the
    # maker's land (pads 1.96 x 3.15 mm, 2.95 mm between inner edges; datasheets/F1alt_0680L_Bel.pdf
    # p4; BR-02-41 section 3, BR-02-43).  ERC needs the file in hardware/obd2_dongle.pretty: the board
    # stage writes it, or alone: KPY scripts/gen_pcb.py <netlist> <board> --stage footprints.
    "Device:Fuse": "obd2_dongle:Fuse_Bel_0680L_2410",
    # TAI-TECH TMPC0402HP, 4.45 x 4.06 x 1.8 mm; not in the KiCad library, gen_pcb.py has to write it
    "Device:L": "obd2_dongle:L_TaiTech_TMPC0402HP",
    "Switch:SW_Push": "Button_Switch_SMD:SW_SPST_PTS810",
    "Connector_Generic:Conn_01x05":
        "Connector_PinHeader_1.27mm:PinHeader_1x05_P1.27mm_Vertical",
    # TCAN3414DR, SOIC-8 (D); the SOT-23-THIN (DDF) version is not stocked at JLCPCB
    "Interface_CAN_LIN:TCAN334": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    # J4: USB Serial/JTAG header, 1.27 mm through-hole, D-, D+, GND, no VBUS (DC-151)
    "Connector_Generic:Conn_01x03": "Connector_PinHeader_1.27mm:PinHeader_1x03_P1.27mm_Vertical",
    # Y1: 48 MHz crystal (DS-040), YXC X322548MSB4SI, 3225 four-pad (BR-02-37, DC-171)
    "Device:Crystal_GND24": "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
    # U2: ESP32-C5HF4, QFN-48 6 x 6 mm, 0.4 mm pitch.  The maker's land pattern has a 4.70 mm exposed
    # pad (datasheets/U2_ESP32-C5_land-pattern.txt); the nearest stock footprint has 4.66 mm, so the
    # board stage writes the maker's pattern into the project library (BR-02-54) and U2 names it
    # (BR-02-56).
    "obd2_dongle:ESP32-C5HF4": "obd2_dongle:QFN-48-1EP_6x6mm_P0.4mm_EP4.7x4.7mm_ESP32-C5",
    # AE1: the printed antenna is board copper, not a bought part (DC-083).  The board stage copies the
    # maker's antenna, mirrored (DC-187 (2)), into the project library (BR-02-54); AE1 names it (BR-02-56).
    "Device:Antenna_Shield": "obd2_dongle:PCB_Antenna_ESP32-C5-MINI-1_Mirrored",
}
NO_FP = set()          # every part names a footprint (BR-02-56)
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


def uniroyal_r(code, lcsc):
    """UNI-ROYAL 0402WGF series: 0402, 1 %, 62.5 mW, 50 V, 100 ppm/K (DC-192, BR-02-58)."""
    return ("UNI-ROYAL", f"0402WGF{code}TCE", f"{JLC}{lcsc}", "LCSC", lcsc)


def liteon(code, lcsc):
    return ("Lite-On", f"LTST-C191{code}", f"{JLC}LiteOn-LTSTC191{code}/{lcsc}", "LCSC", lcsc)


PARTS = {
    # semiconductors
    # 6..100 V in (100 V abs max on VIN, EN and SW), 0.5 A synchronous constant-on-time buck, SO PowerPAD-8
    "LM5163": (TI, "LM5163DDAR", "https://www.ti.com/lit/gpn/lm5163", "LCSC", "C2873264"),
    "TCAN3414": (TI, "TCAN3414DR", "https://www.ti.com/lit/gpn/tcan3414", "LCSC", "C22396693"),
    # 36 V stand-off so that a 24 V vehicle (and a jump start) does not turn it on
    "PESD2CANFD36UT-Q": ("Nexperia", "PESD2CANFD36UT-QR",
                         "https://assets.nexperia.com/documents/data-sheet/PESD2CANFD36UT-Q.pdf",
                         "LCSC", "C7508761"),
    # ESP32-C5HF4 chip, revision v1.2, QFN-48 (DC-001, DC-002, DC-151; design/parts.csv row U2)
    "ESP32-C5HF4": ("Espressif", "ESP32-C5HF4-V1.2", "https://documentation.espressif.com/esp32-c5_datasheet_en.pdf",
                    "LCSC", "C54951939"),
    "TLV803S": (TI, "TLV803SDBZR", "https://www.ti.com/lit/gpn/tlv803", "LCSC", "C132016"),
    "S1M": ("onsemi", "S1M", "https://www.onsemi.com/pdf/datasheet/s1m-d.pdf", "LCSC", "C232826"),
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
    # 0402 since DC-192 (BR-02-58); LCSC and JLCPCB pages read 2026-11-28: 16 V X7R, JLCPCB Basic, JLCPCB
    # stock 28211004, USD 0.0029 (1-999); the highest working voltage is 3.3 V (VBAT_SENSE at most 3.0 V)
    "100n": (SAMSUNG, "CL05B104KO5NNNC", JLC + "C1525", "LCSC", "C1525"),
    "10u": (SAMSUNG, "CL21B106KOQNNNE", SEM + "CL21B106KOQNNN.do", "LCSC", "C95841"),          # 16 V X7R 0805
    "22u": (SAMSUNG, "CL32B226KOJVPNE", SEM + "CL32B226KOJVPN.do", "LCSC", "C472858"),          # 16 V X7R 1210
    # bootstrap: C0G 5 % so that it stays inside the 1.5 .. 2.5 nF window of U1 over temperature
    "2.2n": ("Yageo", "CC0603JRNPO9BN222", JLC + "YAGEO-CC0603JRNPO9BN222/C107043", "LCSC", "C107043"),  # 50 V C0G
    # 0402 since DC-192 (pages read 2026-11-28): 1n 50 V X7R, JLCPCB stock 1226779, USD 0.0027; 220p 50 V
    # C0G (NP0) 5 %, JLCPCB stock 205294, USD 0.0031; both Extended.  50 V as before: C5 sits on UVLO
    # (about 18 V at the 93.6 V clamp), C7 and C8 in the ripple-injection network
    "1n": (SAMSUNG, "CL05B102KB5NNNC", JLC + "C14442", "LCSC", "C14442"),
    "220p": ("Yageo", "CC0402JRNPO9BN221", JLC + "C107001", "LCSC", "C107001"),
    "100n 100V": ("Murata", "GCJ188R72A104KA01D", JLC + "MurataElectronics-GCJ188R72A104KA01D/C161117",
                  "LCSC", "C161117"),                                                           # X7R 0603
    "4.7u 100V": ("Murata", "GCJ32DC72A475KE01L", JLC + "MurataElectronics-GCJ32DC72A475KE01L/C437430",
                  "LCSC", "C437430"),                                                           # X7S 1210
    # input-filter capacitor on the battery side of L2: X7S 0805, AEC-Q200, soft termination
    "1u 100V": ("Murata", "GCJ21BC72A105KE02L", JLC + "MurataElectronics-GCJ21BC72A105KE02L/C524548",
                "LCSC", "C524548"),
    # resistors, 1 %: 0402 since DC-192 except 249k (0603: no 0402 part found at LCSC).  LCSC and JLCPCB
    # pages read 2026-11-28 (BR-02-58); JLCPCB stock and USD price at 1-999 in the comments.
    "33R": uniroyal_r("330J", "C25105"),       # Basic, 3763631, 0.0010
    "11.8k": uniroyal_r("1182", "C93752"),     # Extended, 74024, 0.0012
    # battery-sense lower resistor (DC-178 (1)); at most 3.0 V across it
    "33k": uniroyal_r("3302", "C25779"),       # Basic, 1932244, 0.0019
    # Panasonic: no UNI-ROYAL or Yageo 0402 57.6k found at LCSC; 100 mW, 1 %, 100 ppm/K
    "57.6k": ("Panasonic", "ERJ2RKF5762X", JLC + "C416562", "LCSC", "C416562"),   # Extended, 29115, 0.0054
    "249k": yageo_r("249K", "C137763"),
    "47k": yageo_r("47K", "C105579"),
    "4.7k": yageo_r("4K7", "C99782"),
    # ripple-injection resistor, 1206 (200 V): Yageo AC series (AEC-Q200); the RC series was out of stock
    "140k": ("Yageo", "AC1206FR-07140KL", JLC + "YAGEO-AC1206FR07140KL/C229316", "LCSC", "C229316"),
    "4.7M": ("Yageo", "RC0402FR-074M7L", JLC + "C354978", "LCSC", "C354978"),     # Extended, 7116, 0.0016
    "100k": uniroyal_r("1003", "C25741"),      # Basic, 10925510, 0.0009
    # 1206 (200 V working voltage) where a 1M resistor sees the clamped battery voltage
    "1M 1206": ("Yageo", "RC1206FR-071ML", JLC + "YAGEO-RC1206FR071ML/C108083", "LCSC", "C108083"),
    # input damping / inrush resistor: Vishay pulse-proof thick film, 0.75 W, 1206
    "1R 0.75W": ("Vishay", "CRCW12061R00FKEAHP", JLC + "VISHAY-CRCW12061R00FKEAHP/C844653",
                 "LCSC", "C844653"),
    "10k": uniroyal_r("1002", "C25744"),       # Basic, 31143461, 0.0009
    "1k": uniroyal_r("1001", "C11702"),        # Basic, 25152249, 0.0010
    "330R": uniroyal_r("3300", "C25104"),      # Basic, 1942823, 0.0011
    # everything else
    # one-time slow-blow ceramic fuse, 2410: 1 A; 125 V DC at 100 A and 75 V DC at 500 A breaking;
    # melting I2t 1.3 A2s; cold resistance 0.175 ohm typ; -55..125 C (datasheets/F1alt_0680L_Bel.pdf
    # p1-p2, BR-02-36 Part 1).  Replaces the Bourns 1206 part, which breaks only 50 A (DC-171).
    "1A 125V": ("Bel Fuse", "0680L1000-05", "https://datasheet.lcsc.com/datasheet/pdf/956ea579ca18a4b9d5aad0ca57e559ab.pdf",
                "LCSC", "C3156416"),
    # buck inductor, moulded metal powder: Isat 1.4 A (above the 0.87 A max peak current limit of U1),
    # Irms 1.2 A, 500 mR max, 4.45 x 4.06 x 1.8 mm
    "22uH": ("TAI-TECH", "TMPC0402HP-220MG-Z02", JLC + "TAITECH-TMPC0402HP220MGZ02/C357133",
             "LCSC", "C357133"),
    # input-filter inductor, Murata LQH3NPZ_ME, AEC-Q200 (infotainment/comfort scope, accepted DC-171),
    # 3.0 x 3.0 x 1.4 mm: 4.7 uH +/-20 %, DCR 0.10 ohm, 1300 mA (inductance -30 %), 1700 mA (85 C),
    # 1000 mA at 105 C, -40..105 C, same land as before (JELF243A_9140J-01, BR-02-36 Part 2); the input
    # current is 0.33 A at most
    "4.7uH": ("Murata", "LQH3NPZ4R7MMEL", "https://pim.murata.com/asset/pim4/inductor/JELF243A-9140_PDF_INDUCTOR",
              "LCSC", "C527613"),
    "Switch:SW_Push": ("C&K", "PTS810SJG250SMTRLFS", "https://ckswitches.com/media/1476/pts810.pdf",
                       "LCSC", "C221895"),
    # J3 is a through-hole 1.27 mm header (no pogo pads): not stocked at JLCPCB, hand soldered
    "Connector_Generic:Conn_01x05": ("Harwin", "M52-040023V0545", "https://www.harwin.com/products/M52-040023V0545",
                                     "DigiKey", "952-3510-ND"),
}
# Parts for the roles the ESP32-C5 change added, from the candidates of design/reports/BR-02-37.md
# (stock and price read 2026-11-27) with the user's and the coordinator's answers (DC-162, DC-171).
PARTS.update({
    # 48 MHz crystal, 3225, CL 20 pF, +/-10 ppm at 25 C, +/-20 ppm over -40..85 C (YSX321SL series sheet)
    "48MHz": ("YXC", "X322548MSB4SI", JLC + "C70579", "LCSC", "C70579"),
    "33p": ("Murata", "GJM1555C1H330JB01D", JLC + "C426031", "LCSC", "C426031"),     # C0G 0402, crystal load
    "24nH": ("TDK", "MLG1005S24NHTD25", JLC + "C404641", "LCSC", "C404641"),          # 0402, 350 mA, XTAL_P series
    # 0402, 850 mA, 0.11 ohm max (datasheets/Lrf_Murata_LQG15HS.pdf p1, rendered): the RF match start
    # value and, since DC-176, the VDDA1/2 LC inductor of the module reference V1.3 (DS-098 asks 500 mA
    # or more); LCSC page read 2026-11-27 (BR-02-48): stock 10340, 20+ USD 0.0356
    "2.4nH": ("Murata", "LQG15HS2N4S02D", JLC + "C97997", "LCSC", "C97997"),
    # VIN reverse clamp (DC-179 (5)): Nexperia PMEG10010ELR, 100 V 1 A low-leakage Schottky, CFP3
    # (SOD123W); IR 40 nA typ, 150 nA max at 100 V, 25 C; 70 uA typ, 500 uA max at 125 C (datasheets/
    # D12_PMEG10010ELR.pdf Table 7 p5, rendered).  LCSC page read 2026-11-27 (BR-02-48): C179426,
    # PMEG10010ELRX, stock 31525, 5+ USD 0.1141
    "PMEG10010ELR": ("Nexperia", "PMEG10010ELRX", "https://assets.nexperia.com/documents/data-sheet/PMEG10010ELR.pdf",
                     "LCSC", "C179426"),
    "1u": ("Yageo", "CC0603KRX7R8BB105", JLC + "C106858", "LCSC", "C106858"),         # 25 V X7R 0603 (DC-162)
    # 50 V X7R 0402 (DC-162, DC-192): JLCPCB Basic, stock 3709944, USD 0.0032 (page read 2026-11-28)
    "10n": (SAMSUNG, "CL05B103KB5NNNC", JLC + "C15195", "LCSC", "C15195"),
    # supply pF parts, module reference schematic V1.3 (DS-100, DC-175): C0G 0402 50 V +/-0.05 pF
    "0.6p": ("Murata", "GJM1555C1HR60WB01D", JLC + "C88901", "LCSC", "C88901"),
    "1.0p": ("Murata", "GJM1555C1H1R0WB01D", JLC + "C72134", "LCSC", "C72134"),
    "2.7p": ("Murata", "GJM1555C1H2R7WB01D", JLC + "C88890", "LCSC", "C88890"),
    "2.2p": ("Murata", "GJM1555C1H2R2WB01D", JLC + "C88887", "LCSC", "C88887"),       # RF match start value
    # antenna-side series position: a 0 ohm link until the network is tuned (DC-160 choice 2)
    "0R 0402": ("UNI-ROYAL", "0402WGF0000TCE", JLC + "C17168", "LCSC", "C17168"),
    # U0TXD series resistor (DS-113); 0402 since DC-192: JLCPCB Extended, stock 542075, USD 0.0010
    # (LCSC and JLCPCB pages read 2026-11-28, BR-02-58)
    "499R": uniroyal_r("4990", "C4125"),
    # bulk input damper (BR-02-39 Part 2, DC-171): 10 uF 100 V X7S 1210, 2.7 mm max, general purpose
    # (hobby board, DC-020), in series with a 1 ohm 0805 that gives the damping loss
    "10u 100V": ("Murata", "GRM32EC72A106KE05L", JLC + "C576517", "LCSC", "C576517"),
    "1R 0805": ("Yageo", "RC0805FR-071RL", JLC + "C131397", "LCSC", "C131397"),
    # +3V3 test link (DC-181 (1), TS-14): 0 ohm 0805 jumper, below 50 mohm, rated 2 A, overload 5 A
    # (datasheets/R50_0R_0805W8F0000T5E.pdf section 7 p5, rendered) against 0.5 A (DS-381) plus the
    # 130 mA bus-fault case (DS-620).  LCSC page read 2026-11-27 (BR-02-51): C17477, 0805W8F0000T5E,
    # stock 707300, 100+ USD 0.0031
    "0R 0805": ("UNI-ROYAL", "0805W8F0000T5E", JLC + "C17477", "LCSC", "C17477"),
    "Power_Protection:TPD2E2U06DRL": (TI, "TPD2E2U06DRLR", "https://www.ti.com/lit/gpn/tpd2e2u06", "LCSC",
                                      "C1972959"),                                     # USB ESD, not fitted
    # antenna ESD, not fitted (DC-162): the 1.0 x 0.6 mm DPY package (BR-02-37 decision 5); LCSC had
    # none in stock on 2026-11-27 (the stocked DPL is 0.6 x 0.3 mm)
    "TPD1E0B04": (TI, "TPD1E0B04DPYR", "https://www.ti.com/lit/gpn/tpd1e0b04", "LCSC", "C1976014"),
    # OBD 8-pin 2.54 mm right-angle male header, through hole (DC-171); the board edge at its pins is
    # castellated (DC-198, gen_pcb.py)
    "obd2_dongle:OBD_HEADER_1x8": ("XFCN", "PZ254R-11-08P", JLC + "C492416", "LCSC", "C492416"),
    # USB debug header, 3-pin 1.27 mm through-hole (hand soldered, as J3)
    "Connector_Generic:Conn_01x03": ("Harwin", "M52-040023V0345",
                                     "https://content.harwin.com/asset/03a036f5-e4d5-4954-a504-0960ce458718/"
                                     "DRG-00694-Technical-Drawing-Datasheet-M52-040023VXX45-pdf.pdf",
                                     "DigiKey", "952-3508-ND"),
})
# Parts with no candidate in BR-02-37 or BR-02-39: placeholder sourcing fields, a stated break of
# CLAUDE.md golden rule 7 until a part is chosen (DC-155).  Listed on the sheet and in BR-02-41.
TBC = ("to be chosen", "to be chosen", "", "to be chosen", "to be chosen")
for _key in ("tune", "C dnp"):
    PARTS[_key] = TBC
# The printed antenna is board copper, not a bought part (DC-083)
PARTS["Device:Antenna_Shield"] = ("none: PCB copper", "printed antenna (maker's MINI-1 shape)", "",
                           "none", "none")


def part_for(lib_id, value):
    if lib_id.startswith("power:"):
        return None
    part = PARTS.get(lib_id) or PARTS.get(value)
    assert part, f"no BOM entry for {lib_id} {value}"
    return part


used_refs = set()
dnp_refs = []          # not-fitted parts, in placing order, for the sheet note
tbc_refs = []          # parts with placeholder sourcing fields ("to be chosen"), for the sheet note
LAST = [None]          # designator of the part placed last


def place(lib_id, prefix, value, x, y, rot=0, mirror=None, ref=None, val=None,
          above=None, fields=None, hide_ref=False, footprint=None, dnp=False, refnum=None,
          in_bom=True):
    """Place a symbol at (x, y) and return {pin number / pin name: (x, y)}.

    Field placement: default = right of a vertical two-pin part; above=d puts
    value d units above the centre and the reference one unit higher;
    fields="lib" copies the library positions; ref=/val= give (x, y, justify).
    refnum= keeps the designator a kept part had before the ESP32-C5 change (BR-02-35);
    without it the next number of the prefix is taken.
    """
    block = lib(lib_id)
    if refnum is None:
        counters[prefix] = counters.get(prefix, 0) + 1
        num = counters[prefix]
    else:
        num = refnum
    refdes = f"{prefix}{num:02d}" if prefix.startswith("#") else f"{prefix}{num}"
    assert refdes not in used_refs, f"designator {refdes} used twice"
    used_refs.add(refdes)
    if dnp:
        dnp_refs.append(refdes)
    if not prefix.startswith("#"):                # power symbols and flags are not parts
        LAST[0] = refdes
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
        f"\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n\t\t(in_bom {'yes' if in_bom else 'no'})\n"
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
    if part and part[1] == "to be chosen":
        tbc_refs.append(refdes)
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


# Designators across the ESP32-C5 change (BR-02-35): every part that stays keeps the designator it
# had in the committed design (refnum=), so the tables and findings that name it still hold.  Parts
# that are added take numbers above the highest the committed design used, and the numbers of
# removed parts are not used again.  Two roles keep their designator with a new part: U2 (the
# module, now the bare chip) and J1 (the bench header, now the 8-pin OBD header); Y1 (the 40 MHz
# oscillator) becomes the 48 MHz crystal.
_new = {"R": 42, "C": 20, "D": 8, "L": 2, "J": 3, "AE": 0}


def nxt(prefix):
    """Number for the next added part with this prefix."""
    _new[prefix] += 1
    return _new[prefix]


def last_new(prefix):
    return f"{prefix}{_new[prefix]}"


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


def vcap(value, x, top, gnd_y=None, **kw):
    """Vertical capacitor from (x, top) down to a ground symbol or a ground rail."""
    b = vpart("Device:C", "C", value, x, top, **kw)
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


def shift_right(start, end, x0, dx):
    """Move every point at or right of x0 (units) in the items between two marks by dx units.

    Wires that cross x0 stretch, since only their right-hand points move.
    """
    lim = x0 * U - 1e-6

    def f(m):
        x = float(m.group(2))
        return f"({m.group(1)} {n(x + dx * U) if x >= lim else m.group(2)} {m.group(3)}"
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


def pullup(net, x, y, value, **kw):
    """Resistor from +3V3 down to (x, y), net label on a stub to the left."""
    v3(x, y - 5)
    wire((x, y - 5), (x, y - 4))
    place("Device:R", "R", value, x, y - 2.5, **kw)
    wire((x, y - 1), (x, y), (x - 5, y))
    label(net, x - 5, y)


def pulldown(net, x, y, value, **kw):
    """Resistor from (x, y) down to ground, net label on a stub to the left."""
    wire((x - 5, y), (x, y), (x, y + 1))
    label(net, x - 5, y)
    place("Device:R", "R", value, x, y + 2.5, **kw)
    gnd(x, y + 4)


def series(left, right, x, y, w_left, w_right, value="1k", **kw):
    """Row: left label - resistor - right label, reference and value on one line above."""
    wire((x - w_left, y), (x - 1.5, y))
    label(left, x - w_left, y)
    place("Device:R", "R", value, x, y, rot=90, ref=(x - 0.3, y - 0.9, "right"), val=(x + 0.3, y - 0.9, "left"), **kw)
    wire((x + 1.5, y), (x + w_right, y))
    label(right, x + w_right, y, right=True)


# ============================================================================
# POWER: J1962 -> fuse -> TVS -> reverse diode -> RC input filter -> buck -> +3V3
# ============================================================================
FUSE, TVS = "1A 125V", "SMDJ58CA"
m_power = len(items)
Y, G = 20, 34            # main power line and ground rail of the power block

# J1: 8-pin 2.54 mm right-angle header to the daughter board that holds the OBD plug (DC-154).
# Pin order, the user's (DC-165): 1 VBAT, 2 GND, 3 to 6 not connected, 7 CANH, 8 CANL.  A mating
# part fitted the other way round puts the battery on CANL and ground on CANH (filed as a risk for
# the basics review, DC-171 item 8).  Through-hole (DC-171 item 7); castellated half-holes on the
# board edge at its pins since DC-198 (board only: the symbol is unchanged).
# The symbol groups the pins by function (pin numbers as on the header): CAN and battery on the
# right, ground at the bottom, the four unconnected pins on the left, each with a no-connect mark.
J1_PINS = {"1": "VBAT", "2": "GND", "3": None, "4": None, "5": None, "6": None, "7": "CANH", "8": "CANL"}
make_symbol(
    # footprint: the stock 1x08 right-angle header with pad 4 removed (the key, DC-178 (2)), written
    # into the project library by the board stage (BR-02-54); named here since BR-02-56
    "OBD_HEADER_1x8", "obd2_dongle:PinHeader_1x08_P2.54mm_Horizontal_NoPin4", "",
    "OBD interface: 8-pin 2.54 mm right-angle header to the OBD plug daughter board (DC-154, DC-165)",
    ((-5.08, 5.08), (5.08, -10.16)),
    [("7", "CANH", "passive", 7.62, 2.54, 180), ("8", "CANL", "passive", 7.62, 0, 180),
     ("1", "VBAT", "passive", 7.62, -5.08, 180), ("2", "GND", "passive", 0, -12.7, 90),
     ("3", "NC", "no_connect", -7.62, 2.54, 0), ("4", "NC", "no_connect", -7.62, 0, 0),
     ("5", "NC", "no_connect", -7.62, -2.54, 0), ("6", "NC", "no_connect", -7.62, -5.08, 0)],
)
J1 = place("obd2_dongle:OBD_HEADER_1x8", "J", "OBD header 1x8", 12, 18,
           ref=(12, 14.3, None), val=(12, 15.3, None))
assert J1["1"] == (15, Y) and J1["7"] == (15, 17) and J1["2"] == (12, 23) and J1["3"] == (9, 17), J1
for _p in ("3", "4", "5", "6"):
    nc(J1[_p])
F1 = place("Device:Fuse", "F", FUSE, 23, Y, rot=90, above=1)
assert F1["1"][0] < F1["2"][0]
wire(J1["1"], (17, Y), F1["1"])              # pin 1: battery, always live
label("VBAT", 18, Y)
stub(J1["7"], "CANH", 5)                     # pins 7 and 8: the CAN pair
stub(J1["8"], "CANL", 5)
wire(J1["2"], (12, 24))                      # pin 2: ground
gnd(12, 24)

# D2 is bidirectional and sits ahead of D1, so it also clamps negative
# transients and ESD that D1 alone would have to block
D1 = place("Device:D", "D", "S1M", 31, Y, rot=180, above=1.5)
assert D1["A"][0] < D1["K"][0]
wire(F1["2"], D1["A"])
D2 = place("Device:D_TVS", "D", TVS, 27, 22.5, rot=270, footprint="Diode_SMD:D_SMC")
wire((27, Y), D2["A1"])
wire(D2["A2"], (27, G))
junction(27, Y)

REF = {"F": last("F"), "D1": "D1", "D2": last("D"), "J": last("J")}

# Battery-voltage sense behind D1 (ahead of it the pin would see negative
# voltage): D1 cathode x 33k / 1033k = / 31.3 (DC-178 (1), BR-02-45 N01; was 39k).  Hand figures
# (BR-02-48), at the D1 cathode, D1 drop not added: 36 V gives 1.15 V, 58 V 1.85 V (inside ATTEN2's
# 0 to 1900 mV, DS-147; 1.89 V with both resistors 1 % the wrong way) and 93.6 V (D2 clamping, 25 C)
# 2.99 V, 3.05 V with 1 % the wrong way, against VDD + 0.3 V = 3.49 V at the lowest rail (DS-102,
# DS-388).  Firmware adds the D1 drop back.  C1 (tau 3.2 ms) filters short pulses.
# The 1M is a 1206 part: an 0603 is only rated for 75 V.
wire((39, Y), (39, 23))
place("Device:R", "R", "1M 1206", 39, 24.5)
wire((39, 26), (39, 27), (39, 28))
place("Device:R", "R", "33k", 39, 29.5)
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
REF["buck"] = last("U")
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
REF["c_filt"] = last("C")
counters["L"] = 1                             # the filter inductor is L2, the buck inductor stays L1
place("Device:L", "L", "4.7uH", 46.5, Y, rot=90, above=1, footprint="obd2_dongle:L_Murata_LQH3NPN")
REF["filt"] = last("L")
counters["L"] = 0
wire((48, Y), (49, Y))
place("Device:R", "R", "1R 0.75W", 50.5, Y, rot=90, above=1)
REF["damp"] = last("R")
wire((52, Y), (55, Y))                       # the gap 55 .. 59.5 is closed after shift_right below
wire((59.5, Y), (61, Y), U1["VIN"])
for x in (55, 59.5, 61, 65):
    junction(x, Y)
pwr("PWR_FLAG", 59.5, Y)
label("VIN", 66, Y)
vcap("4.7u 100V", 55, Y, G, ref=(53.8, 22, "right"), val=(53.8, 23, "right"))   # text left: C21 sits right
vcap("100n 100V", 61, Y, G)
BULK_NUM = nxt("C")                           # the bulk input capacitor: numbered here, drawn below
# EN/UVLO as an under-voltage lock-out with hysteresis (thresholds 1.5 V rising, 1.4 V falling):
# 1M / 249k from VIN plus 4.7M from +3V3_U1.  Off, the 4.7M is in parallel with the 249k: on at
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
# R6 hangs from +3V3_U1, the converter side of the test link R50 (BR-02-53, DC-183 (5)), so the
# hysteresis stays when R50 is lifted.  Drawn as pullup() but with a +3V3_U1 label for the +3V3
# symbol; the #PWR number that symbol took is skipped, so no later #PWR number changes.
label("+3V3_U1", 88, 25, right=True)          # text to the left: R10's wire runs at x 90
counters["#PWR"] = counters.get("#PWR", 0) + 1
wire((88, 25), (88, 26))
place("Device:R", "R", "4.7M", 88, 27.5)
wire((88, 29), (88, 30), (83, 30))
label("UVLO", 83, 30)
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
# The converter side of the +3V3 test link is the net +3V3_U1: L1, the ripple network, the feedback
# divider and every output capacitor.  The link R50 at the rail's end joins
# it to +3V3, which feeds every load (DC-181 (1), TS-14): lift R50 and put an ammeter across its pads to
# measure the rail current.  +3V3_U1 holds no power-input pin, so it needs no PWR_FLAG; the flag that
# sat here moves to the load side, at R50's top, where the power-input pins are (same place in the
# emission order, so no #FLG or #PWR number changes).  R6, the UVLO hysteresis, is on +3V3_U1 too (BR-02-53),
# so U1 keeps its hysteresis with R50 lifted (every other part keeps its net).
LINK_R = 50                                   # the next free R number after DAMP_R (asserted below)
wire((94.5, 22), (96, 22), (100, 22), (104, 22), (108, 22), (112, 22), (116, 22),
     (122.5, 22))
for x in (96, 100, 104, 108, 112, 116):
    junction(x, 22)
label("+3V3_U1", 108.4, 22)
LINK = place("Device:R", "R", "0R 0805", 122.5, 20.5, refnum=LINK_R,
             ref=(121.5, 20, "right"), val=(121.5, 21, "right"))
assert LINK["1"] == (122.5, 19) and LINK["2"] == (122.5, 22), LINK
REF["link"] = LAST[0]
wire((118, 19), (122.5, 19))
pwr("PWR_FLAG", 118, 19)
v3(122.5, 19)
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
vcap("22u", 108, 22, G)
vcap("100n", 112, 22, G)
# More +3V3 output capacitance, a placeholder (DC-114, DC-151: one to two positions of the C9
# kind): one fitted, one not fitted, until the electrical stage sets the count by simulation.
vpart("Device:C", "C", "22u", 116, 22, refnum=nxt("C"))
wire((116, 26), (116, G))
REF["out1"] = last_new("C")
# The not-fitted second position C23 is dropped (DC-190, BR-02-56): its number is taken and not used
# again, so no later designator moves.
nxt("C")

# Room for the bulk input capacitor (BR-02-35): everything drawn so far right of x = 57 moves 4
# units right.  The coordinates above are those before this move; the ones below are after it.
shift_right(m_power, len(items), 57, 4)
wire((55, Y), (61.5, Y), (63.5, Y))
junction(61.5, Y)
# Bulk input damper (DC-151, DC-171; LM5163 7.2.2.5, DS-348: "some bulk capacitance is required if
# the LM5163 is not located within approximately 5 cm from the input voltage source.  This capacitor
# provides parallel damping"; 7.3 p23 gives the damping figure as an electrolytic of 10 uF with a
# typical ESR of 0.5 ohm).  The user ruled out a can (DC-162), so a low-profile ceramic (2.7 mm max)
# with a 1 ohm 0805 in series gives the loss instead (BR-02-39 Part 2, AN-2162 4.4).  One capacitor;
# a second only if the input-filter simulation shows the damping is short (DC-171).  The capacitor
# is rated 100 V like the other input capacitors: 6.4 % above the 93.6 V D2 clamp.
DAMP_R = 49                                   # the next free R number after the added parts (asserted below)
vpart("Device:C", "C", "10u 100V", 61.5, Y, refnum=BULK_NUM, ref=(60.3, 22, "right"), val=(60.3, 23, "right"))
REF["bulk"] = LAST[0]
assert REF["bulk"] == f"C{BULK_NUM}"
vpart("Device:R", "R", "1R 0805", 61.5, 24, refnum=DAMP_R, ref=(60.6, 26, "right"), val=(60.6, 27, "right"))
REF["bulk_r"] = LAST[0]
wire((61.5, 28), (61.5, G))
# Reverse-battery clamp on VIN (DC-179 (5), BR-02-46 F2): with the battery reversed, D1 blocks, but
# its leakage flows from GND through the two dividers and pulls VIN below U1's -0.3 V minimum (DS-368).
# A low-leakage 100 V Schottky from GND (anode) to VIN (cathode) carries that leakage instead.  On the
# board it sits at U1's input beside C4; on the sheet it is drawn in the free space left of C3 and
# joined to VIN by its label (no room for a wire between C3 and C4 without crossing their text).
# Designator: D12, the next number after the added diodes D9 to D11 (asserted at the end of the sheet),
# so no existing designator changes.  Standing leakage (Figure 5, typical, read from graph): about
# 5 nA at 13.6 V and 7 nA at 28.8 V at 25 C, about 1.1 and 1.4 uA at 85 C.
CLAMP_D = 12
wire((46, 25.5), (46, 27))
label("VIN", 46, 25.5)
DCL = place("Device:D_Schottky", "D", "PMEG10010ELR", 46, 28.5, rot=270, refnum=CLAMP_D,
            ref=(47, 28, "left"), val=(47, 29, "left"), footprint="Diode_SMD:Nexperia_CFP3_SOD-123W")
REF["clamp"] = LAST[0]
assert DCL["K"] == (46, 27) and DCL["A"] == (46, 30), DCL
wire((46, 30), (46, G))
rail(G, [27, 35, 39, 44, 46, 55, 61.5, 65, 72, 76, 81, 87, 96, 104, 108, 112, 116, 120])
gnd(81, G)
pwr("PWR_FLAG", 96, G)

m_after_power = len(items)
shift(m_power, m_after_power, 2, 5)          # drawn 2 units left of its frame; 5 down below the notes (BR-02-52)

# ============================================================================
# PROCESSOR: ESP32-C5HF4 (bare chip, DC-001, DC-002), crystal, supply network, enable, straps.
# Each section below is drawn in its old place and moved to its box by shift() at its end (BR-02-52).
# ============================================================================
# Symbol: pad numbers, names and types from the 49 confirmed rows of design/pins.csv (DC-135).
# Type from datasheet Table 7-1 p90 (Power, Analog, IO) and Figure 2-2 (pad 49): Power -> power_in,
# IO -> bidirectional, Analog -> passive (XTAL, ANT) or input (CHIP_PU), NC -> no_connect.  An IO
# pad whose row name is not GPIOn is drawn as GPIOn/<row name>, so the GPIO number shows.
# Each tuple: (pad, name, type, slot); slot = row from the top, 1 row = 2.54 mm.
C5_LEFT = [("1", "VDDA6", "power_in", 0), ("3", "VDDA7", "power_in", 1), ("6", "VDDA8", "power_in", 2),
           ("8", "VDDPST1", "power_in", 3), ("24", "VDDPST2", "power_in", 4),
           ("39", "VDDPST3", "power_in", 5), ("44", "VDDA3", "power_in", 6), ("45", "VDDA4", "power_in", 7),
           ("46", "VDDA5", "power_in", 8), ("40", "VDDA1", "power_in", 10), ("41", "VDDA2", "power_in", 11),
           ("7", "CHIP_PU", "input", 13), ("5", "XTAL_P", "passive", 16), ("4", "XTAL_N", "passive", 17)]
C5_RIGHT = [("42", "ANT_2G", "passive", 0), ("48", "ANT_5G", "passive", 1),
            ("9", "GPIO0/XTAL_32K_P", "bidirectional", 3), ("10", "GPIO1/XTAL_32K_N", "bidirectional", 4),
            ("11", "GPIO2/MTMS", "bidirectional", 5), ("12", "GPIO3/MTDI", "bidirectional", 6),
            ("13", "GPIO4/MTCK", "bidirectional", 7), ("14", "GPIO5/MTDO", "bidirectional", 8),
            ("15", "GPIO6", "bidirectional", 9), ("16", "GPIO7", "bidirectional", 10),
            ("17", "GPIO8", "bidirectional", 11), ("18", "GPIO9", "bidirectional", 12),
            ("19", "GPIO10", "bidirectional", 13), ("20", "GPIO11/U0TXD", "bidirectional", 14),
            ("21", "GPIO12/U0RXD", "bidirectional", 15), ("22", "GPIO13", "bidirectional", 16),
            ("23", "GPIO14", "bidirectional", 17), ("25", "GPIO15/SPICS1", "bidirectional", 18),
            ("33", "GPIO23", "bidirectional", 19), ("34", "GPIO24", "bidirectional", 20),
            ("35", "GPIO25", "bidirectional", 21), ("36", "GPIO26", "bidirectional", 22),
            ("37", "GPIO27", "bidirectional", 23), ("38", "GPIO28", "bidirectional", 24)]
C5_BOTTOM = [("2", "GND", "power_in", -12.7), ("43", "GND", "power_in", -10.16),
             ("47", "GND", "power_in", -7.62), ("49", "GND", "power_in", -5.08)] + [
    (str(p), "NC", "no_connect", -2.54 + 2.54 * i) for i, p in enumerate(range(26, 33))]
make_symbol(
    "ESP32-C5HF4", "obd2_dongle:QFN-48-1EP_6x6mm_P0.4mm_EP4.7x4.7mm_ESP32-C5",
    "https://documentation.espressif.com/esp32-c5_datasheet_en.pdf",
    "ESP32-C5HF4 chip v1.2: RISC-V, Wi-Fi 6 2.4/5 GHz, Bluetooth LE, CAN FD, flash in package, QFN-48 6 x 6 mm",
    ((-15.24, 33.02), (15.24, -35.56)),
    [(p, nm, t, -17.78, 30.48 - 2.54 * s, 0) for p, nm, t, s in C5_LEFT]
    + [(p, nm, t, 17.78, 30.48 - 2.54 * s, 180) for p, nm, t, s in C5_RIGHT]
    + [(p, nm, t, x, -38.1, 90) for p, nm, t, x in C5_BOTTOM],
)
assert len({p for p, *_ in C5_LEFT + C5_RIGHT + C5_BOTTOM}) == 49
CX, CY = 60, 74
m_cpu = len(items)       # BR-02-52: the processor groups are drawn at their old places and moved at the end
U2 = place("obd2_dongle:ESP32-C5HF4", "U", "ESP32-C5HF4", CX, CY, refnum=2,
           ref=(CX, 59.6, None), val=(CX, 60.5, None))
REF["chip"] = LAST[0]
assert U2["1"] == (53, 62) and U2["42"] == (67, 62) and U2["38"] == (67, 86) and U2["2"] == (55, 89), U2

# --- Supply pins.  One +3V3 rail; VDDA1 and VDDA2 are fed through the LC filter below
# (VDDA_RF, a filtered branch of +3V3, not a separate rail).
for pad in ("1", "3", "6", "8", "24", "39", "44", "45", "46"):
    wire(U2[pad], (50, U2[pad][1]))
wire((50, 60), (50, 70))
for y in range(62, 70):
    junction(50, y)
v3(50, 60)
wire(U2["40"], (51, 72))
wire(U2["41"], (51, 73), (51, 72), (45, 72))
label("VDDA_RF", 45, 72)
stub(U2["7"], "CHIP_PU", -8)
for pad in ("2", "43", "47", "49"):
    wire(U2[pad], (U2[pad][0], 90))
rail(90, [55, 56, 57, 58])
gnd(55, 90)

# --- Decoupling, after the maker's module reference schematic V1.3 (DS-100, rendered: datasheets/
# U2_ESP32-C5-MINI-1_ref-schematic.pdf p2), which is newer than guidelines Fig. 1 (DS-101, before
# PCN20251201) and is used for the pF values (DC-175): C16 0.6 pF and C17 1.0 pF with the 10 uF at
# VDDA6 and VDDA7; C10 2.7 pF on the VDD33 side of the VDDA1/2 inductor; C11, on the chip side of it,
# not fitted ("Add a stub to the ground pad").  Every capacitor sits at the pin named above it.  10 uF at the rail's entry (DS-097, DS-186); 10 uF and one extra
# capacitor each at pins 1 and 3 (DS-096, DS-099, DS-189); 1 uF at VDDPST1 and 0.1 uF at VDDPST2 and
# VDDPST3 (DS-094); decoupling at the other supply pins (DS-196); LC filter on VDDA1 and VDDA2 with
# an inductor rated 500 mA or more (DS-098, DS-190).  The pF parts and the filter are 0402 (DC-084).
m_dec = len(items)
RAIL_Y = 48
DEC = [(11, "10u", "entry"), (15.5, "10u", "pins 1, 3"), (19.5, "0.6p", None), (23.5, "1.0p", None),
       (28.5, "1u", "pin 6"), (33, "1u", "pin 8"), (38.5, "10n", "pins 44, 45"), (42.5, "100n", None),
       (47.5, "1u", "pin 46"), (52, "100n", "pin 24"), (56.5, "100n", "pin 39"),
       (61, "10u", "pins 40, 41"), (65, "100n", None), (69, "2.7p", None)]   # 4 units or more apart
v3(8, RAIL_Y)
rail(RAIL_Y, [8] + [x for x, *_ in DEC] + [71.5])
for x, value, note in DEC:
    vcap(value, x, RAIL_Y, refnum=nxt("C"))
    if note:
        text(note, x - 1, RAIL_Y - 1.4)
place("Device:L", "L", "2.4nH", 73, RAIL_Y, rot=90, above=1, refnum=nxt("L"),
      footprint="Inductor_SMD:L_0402_1005Metric")
REF["vdda_l"] = last_new("L")
wire((74.5, RAIL_Y), (77, RAIL_Y), (80.5, RAIL_Y), (85.5, RAIL_Y))
junction(77, RAIL_Y)
junction(80.5, RAIL_Y)
# C11 position: not fitted in V1.3; BR-02-37 priced it as the 2.7 pF part, so the land and the
# fields are there if tuning needs it
vcap("2.7p", 77, RAIL_Y, refnum=nxt("C"), dnp=True)
pwr("PWR_FLAG", 80.5, RAIL_Y)
label("VDDA_RF", 85.5, RAIL_Y, right=True)

# --- CHIP_PU: never floating (DS-087); high only after +3V3 is up (DS-090).  Supervisor U3 kept
# (DC-151; DS-089 asks for a monitor chip for slow or unstable supplies): U3 holds CHIP_PU low
# through R14 1k until +3V3 is above 2.87 to 2.99 V and for 120 to 280 ms after (DS-769), so the rails
# are up long before tSTBL (50 us, DS-082) runs out.  R11 100k (user rule 35, BR-02-40 4.2, DC-171):
# with C14 100n, tau = 10 ms after U3 lets go (DS-088 suggests 10k x 1 uF, also 10 ms), and 3.45 V x
# 1k / 101k = 34 mV on CHIP_PU while U3 holds it, far below VIL_nRST 0.25 x VDD (DS-086).
m_pu = len(items)
label("CHIP_PU", 8, 62)
wire((8, 62), (14, 62))
v3(14, 57)
wire((14, 57), (14, 58))
place("Device:R", "R", "100k", 14, 59.5, refnum=11)
wire((14, 61), (14, 62), (20, 62), (20, 63))
junction(14, 62)
place("Device:C", "C", "100n", 20, 64.5, refnum=14)
gnd(20, 66)
m_sup = len(items)
make_symbol(
    "TLV803S", "Package_TO_SOT_SMD:SOT-23", "https://www.ti.com/lit/gpn/tlv803",
    "3-pin voltage supervisor, 2.93 V threshold, 200 ms delay, open-drain active-low reset, SOT-23",
    ((-5.08, 5.08), (7.62, -5.08)),
    [("3", "VDD", "power_in", 0, 7.62, 270), ("1", "GND", "power_in", 0, -7.62, 90),
     ("2", "~{RESET}", "open_collector", 10.16, 0, 180)],
)
SUP = place("obd2_dongle:TLV803S", "U", "TLV803S", 15, 74, refnum=3,
            ref=(19.5, 76.6, "left"), val=(19.5, 77.6, "left"))
REF["sup"] = LAST[0]
assert SUP["~{RESET}"] == (19, 74) and SUP["VDD"] == (15, 71), SUP
wire(SUP["VDD"], (8, 71), (8, 72))
v3(*SUP["VDD"])
place("Device:C", "C", "100n", 8, 73.5, refnum=16, ref=(5.2, 73, "left"), val=(5.2, 74, "left"))
wire((8, 75), (8, 77), SUP["GND"])
gnd(*SUP["GND"])
wire((19, 74), (20.5, 74))
place("Device:R", "R", "1k", 22, 74, rot=90, refnum=14, ref=(21.7, 73.1, "right"), val=(22.3, 73.1, "left"))
wire((23.5, 74), (27, 74))
label("CHIP_PU", 27, 74, right=True)
m_xt = len(items)

# --- 48 MHz crystal (DS-039, DS-040: the firmware supports only 48 MHz; +/-10 ppm, DS-118), 24 nH
# in series on XTAL_P at the chip (DS-041, DS-119, DS-211), load capacitors from CL = C1 x C2 /
# (C1 + C2) + Cstray, tuned to +/-10 ppm (DS-120, DS-121, DS-212).  Crystal YXC X322548MSB4SI, CL
# 20 pF (DC-171): C = 2 x (CL - Cstray) = 30 to 34 pF with Cstray 3 to 5 pF assumed, so 33 pF
# (BR-02-37 role 1).  The chip maker gives no ESR or drive level (DS-156).
place("Device:L", "L", "24nH", 48.5, 78, rot=90, above=1, refnum=nxt("L"),
      footprint="Inductor_SMD:L_0402_1005Metric")
REF["xtal_l"] = last_new("L")
wire(U2["5"], (50, 78))
XT = place("Device:Crystal_GND24", "Y", "48MHz", 39.5, 82, refnum=1,
           ref=(39.5, 79, None), val=(39.5, 80.1, None))   # clear of the body outline and the wire
REF["xtal"] = LAST[0]
assert XT["1"] == (38, 82) and XT["3"] == (41, 82) and XT["2"] == (39.5, 84), XT
wire((47, 78), (36, 78), (36, 82), XT["1"])
wire(U2["4"], (43, 79), (43, 82), XT["3"])
junction(36, 82)
junction(43, 82)
wire((36, 82), (36, 83))
place("Device:C", "C", "33p", 36, 84.5, refnum=nxt("C"), ref=(35, 84, "right"), val=(35, 85, "right"))
gnd(36, 86)
wire((43, 82), (43, 83))
place("Device:C", "C", "33p", 43, 84.5, refnum=nxt("C"))
gnd(43, 86)
wire(XT["2"], (39.5, 86))
gnd(39.5, 86)
REF["xtal_c"] = (f"C{_new['C'] - 1}", last_new("C"))

# --- Signal pins.  Pin plan: design/reports/BR-02-34.md section 1.2 (DC-151).
C5_NETS = {"42": "RF_2G", "9": "CAN_RX", "10": "VBAT_SENSE", "15": "PAIR_BTN",
           "16": "GPIO7_PU", "17": "CAN_TX", "18": "LED_PWR", "19": "LED_CAN", "20": "DBG_TX_C",
           "21": "DBG_RX_C", "22": "USB_DN_C", "23": "USB_DP_C", "33": "LED_LINK", "34": "LED_PAIR",
           "37": "CAN_STB", "38": "BOOT",
           # U5 SHDN driven from the chip (DC-169) on GPIO5: no strapping pin (DS-019), no output at
           # reset or boot (DS-012, DS-1166), an LP GPIO that firmware can drive and hold in Deep-sleep
           # (guidelines 1.3.10 p16); pad JTAG on MTDO needs an eFuse burn, which is not done (DS-028).
           "14": "CAN_SHDN"}
# unused: ANT_5G (DS-139, DC-151) and the spare GPIOs, on internal pulls set by firmware (DC-151);
# pad 13 (GPIO4) joined them when the wake detector was dropped (DC-190, BR-02-56)
C5_UNUSED = ("48", "11", "12", "13", "25", "35", "36")
for pad, nm, t, s in C5_RIGHT:
    if pad in C5_NETS:
        stub(U2[pad], C5_NETS[pad], 6)
    else:
        assert pad in C5_UNUSED, pad
        nc(U2[pad])
# GPIO7 strap: no internal pull, must not be high impedance (DS-027): R37 10k pull-up fixes it at 1.
wire((73, 72), (78, 72))
v3(78, 67)
wire((78, 67), (78, 68))
place("Device:R", "R", "10k", 78, 69.5, refnum=37)
wire((78, 71), (78, 72))
# GPIO28 strap, 1 = SPI boot: R12 10k pull-up (DS-109), and R23 to the UART header so a first
# download can pull it low (FD-197).  The not-fitted capacitor position C41 (DS-110) is dropped
# (DC-190, BR-02-56): its number is taken and not used again, so no later designator moves.
wire((73, 86), (78, 86))
v3(78, 81)
wire((78, 81), (78, 82))
place("Device:R", "R", "10k", 78, 83.5, refnum=12)
wire((78, 85), (78, 86))
nxt("C")
# BR-02-52 page layout: the processor box grew from 39..97 to 46..118 (and 7 units wider).  Each
# group moves by its own offset (units); groups meet only through labels, except the crystal and the
# strap network, which are wired to U2 and move with it.
shift(m_cpu, m_dec, 5, 17)       # U2, its supply bus, ground and VDDA_RF feed
shift(m_dec, m_pu, 0, 7)         # decoupling row
shift(m_pu, m_sup, 0, 16)        # CHIP_PU pull-up R11 and C14
shift(m_sup, m_xt, 0, 22)        # supervisor U3
shift(m_xt, len(items), 5, 17)   # crystal, right-hand stubs and straps (wired to U2)

# ============================================================================
# RF: chip-side CLC match at the chip (DS-053, DS-165, DS-223; starting ranges of guidelines
# Table 4, DS-134), 50 ohm line, antenna-side CLC at the antenna (DS-233, DS-234), antenna ESD
# not fitted (DS-138, DC-151), the maker's printed antenna (DC-083).  All 0402 (DC-084).
# ============================================================================
RY = 50
m_rf = len(items)
label("RF_2G", 91, RY)
wire((91, RY), (94, RY), (96, RY))
junction(94, RY)
vcap("2.2p", 94, RY, refnum=nxt("C"))           # start values in the middle of DS-134 (DC-160 choice 1)
place("Device:L", "L", "2.4nH", 97.5, RY, rot=90, above=1, refnum=nxt("L"),
      footprint="Inductor_SMD:L_0402_1005Metric")
wire((99, RY), (101, RY), (106, RY))
junction(101, RY)
vcap("2.2p", 101, RY, refnum=nxt("C"))
label("RF_50R", 106, RY, right=True)
wire((106, RY), (110, RY), (112, RY))
junction(110, RY)
vcap("tune", 110, RY, refnum=nxt("C"), dnp=True)
# series position: a 0 ohm link in the 0402 inductor land until the network is tuned (DC-160 choice 2)
place("Device:L", "L", "0R 0402", 113.5, RY, rot=90, above=1, refnum=nxt("L"),
      footprint="Inductor_SMD:L_0402_1005Metric")
REF["ant_l"] = last_new("L")
wire((115, RY), (117, RY), (122, RY), (126, RY))
junction(117, RY)
junction(122, RY)
vcap("tune", 117, RY, refnum=nxt("C"), dnp=True)
ESDA = place("Device:D_TVS", "D", "TPD1E0B04", 122, 52.5, rot=90, refnum=nxt("D"), dnp=True,
             footprint="Package_SON:Texas_DPY0002A_0.6x1mm_P0.65mm")    # DPY package (DC-162)
assert ESDA["2"] == (122, 51) and ESDA["1"] == (122, 54), ESDA
wire((122, RY), (122, 51))
gnd(122, 54)
# AE1: two pins (BR-02-54 decision 1, DC-187 (5), BR-02-56).  The maker's antenna is one copper piece
# from the feed (terminal 1) to the ground point (terminal 2) (datasheets/U2_ESP32-C5-MINI-1_antenna.txt
# line 10), so pin 2 (Shield) goes to GND.
ANT = place("Device:Antenna_Shield", "AE", "PCB antenna", 126, 48, refnum=nxt("AE"), in_bom=False,
            ref=(124.8, 46, "right"), val=(124.8, 47, "right"))
REF["ant"] = LAST[0]
assert ANT["1"] == (126, RY) and ANT["2"] == (127, RY), ANT
wire((127, RY), (127, RY + 1))
gnd(127, RY + 1)
# BR-02-52 page layout: the RF box grew to 97..147 x 46..70.  Three gaps of the chain open by 2 units
# each (right of x = 119.5, 104 and 95, widest first so the marks stay in old coordinates), then the
# whole section moves by its box offset.
for _x0 in (119.5, 104, 95):
    shift_right(m_rf, len(items), _x0, 2)
shift(m_rf, len(items), 8, 8)

# ============================================================================
# DEBUG: USB Serial/JTAG header and UART header (DC-086, DC-151; rule 20: 1.27 mm through-hole)
# ============================================================================
# Series resistors sit at the chip (DS-113 for U0TXD, DS-171 for USB); the header-side ones limit
# what a powered adapter on an unpowered board can push into the pins.
m_dbg = len(items)
series("DBG_TX_C", "DBG_TX", 101, 68, 8, 9, value="499R", refnum=20)     # DS-063, DS-113
REF["tx_r"] = LAST[0]
series("DBG_RX", "DBG_RX_C", 101, 70, 8, 9, value="1k", refnum=21)
# R22 10k (DC-178 (4), BR-02-45 N07; was 220R): the supervisor wins over an adapter that holds CHIP_PU_J
# high (CHIP_PU at most 0.54 V with U3's VOL 0.2 V, DS-798, against VIL_nRST 0.25 VDD, DS-086), and an
# adapter that drives it low still resets the chip (0.31 V, 0.68 V with an adapter VOL of 0.4 V, from
# memory).  C14 then falls to VIL_nRST in about 1.6 ms (tRST 50 us after that, DS-083).  Hand figures,
# BR-02-48.  10k is already a BOM line.
series("CHIP_PU", "CHIP_PU_J", 101, 72, 8, 9, value="10k", refnum=22)
REF["pu_j_r"] = LAST[0]
series("BOOT", "BOOT_J", 101, 74, 8, 9, value="1k", refnum=23)
m_j3 = len(items)
J3 = place("Connector_Generic:Conn_01x05", "J", "UART 1x5 1.27", 124, 71, fields="lib", refnum=3)
REF["uart_j"] = LAST[0]
for num, name in (("1", "DBG_TX"), ("2", "DBG_RX"), ("3", "CHIP_PU_J"), ("4", "BOOT_J")):
    stub(J3[num], name, -5)
wire(J3["5"], (120, 73), (120, 74))
gnd(120, 74)
# USB: 33 ohm in each line (22 or 33 ohm, DS-171), a not-fitted capacitor to GND on each line at
# the chip (DS-171), a not-fitted ESD diode at the header; no VBUS (DC-151).
m_usb = len(items)
USB_R = []
for y, chip, hdr in ((80, "USB_DN_C", "USB_DN"), (88, "USB_DP_C", "USB_DP")):
    label(chip, 93, y)
    wire((93, y), (96, y), (99.5, y))
    junction(96, y)
    place("Device:R", "R", "33R", 101, y, rot=90, refnum=nxt("R"),
          ref=(100.7, y - 0.9, "right"), val=(101.3, y - 0.9, "left"))
    USB_R.append(last_new("R"))
    wire((102.5, y), (110, y))
    label(hdr, 110, y, right=True)
    vcap("C dnp", 96, y, refnum=nxt("C"), dnp=True)
m_j4 = len(items)
J4 = place("Connector_Generic:Conn_01x03", "J", "USB 1x3 1.27", 126, 85, fields="lib", refnum=nxt("J"))
REF["usb_j"] = last_new("J")
stub(J4["1"], "USB_DN", -5)
stub(J4["2"], "USB_DP", -5)
wire(J4["3"], (122, 86), (122, 87))
gnd(122, 87)
# USB ESD, not fitted: TI TPD2E2U06DRLR, SOT-553 (BR-02-37): IO1 pin 3, IO2 pin 5, GND pin 4, pins 1
# and 2 not connected (datasheets/USB-ESD_TPD2E2U06.txt, Pin Functions)
m_esdu = len(items)
ESDU = place("Power_Protection:TPD2E2U06DRL", "D", "TPD2E2U06", 110, 91, refnum=nxt("D"), dnp=True,
             ref=(113, 94, "left"), val=(113, 95, "left"))
assert ESDU["3"] == (107, 90) and ESDU["5"] == (107, 92) and ESDU["4"] == (110, 94), ESDU
wire((101.5, 90), ESDU["3"])
label("USB_DN", 101.5, 90)
wire((101.5, 92), ESDU["5"])
label("USB_DP", 101.5, 92)
nc(ESDU["1"])
nc(ESDU["2"])
gnd(*ESDU["4"])
# BR-02-52 page layout: the debug box grew to 97..147 x 72..118.  Offsets per group (units): the
# headers move further right than their rows, and the USB rows and the USB ESD move down.
shift(m_dbg, m_j3, 8, 11)       # UART series rows
shift(m_j3, m_usb, 14, 11)      # UART header J3
shift(m_usb, m_j4, 8, 15)       # USB series rows and capacitors
shift(m_j4, m_esdu, 14, 15)     # USB header J4
shift(m_esdu, len(items), 8, 20)  # USB ESD

# ============================================================================
# CAN FD: the chip's own CAN FD controller (DC-001) through the GPIO matrix; U5 TCAN3414 transceiver
# (same pinout as the TCAN334 symbol), D8 bus ESD, no 120 R termination (rule 27)
# ============================================================================
# The internal STB / SHDN / TXD bias "should not be relied upon" (TCAN3414 7.3.8, DS-576), so each
# has its own resistor.  U6 is dropped (DC-151, BR-02-33 option B): CAN_TX goes straight to TXD.
# R42 on TXD: it must hold TXD at or above 0.7 VCC (DS-636) against the chip pin's 50 nA leakage
# (DS-106), which any value up to megohms does (50 nA x 100k = 5 mV).  U5's own pull-up sinks 20 to
# 200 uA at TXD = 0 V, VCC 3.6 V (DS-637), the same as 18k to 180k from 3.6 V (36k at 100 uA typical,
# a hand calculation).  R42 is made stiffer than that bias, 10k, so it and not the bias sets TXD in a
# noisy place (DS-576).  The chip then sinks 3.3 V / 10k + 200 uA = 0.53 mA when TXD is low, against
# its 20 mA default drive (DS-107).  The committed 100k would be weaker than U5's own bias.
m_can = len(items)
pullup("CAN_TX", 141, 24, "10k", refnum=42)
REF["txd_pu"] = LAST[0]
pullup("CAN_RX", 151, 24, "100k", refnum=39)   # RXD is high impedance only below U5's undervoltage level
pullup("CAN_STB", 141, 35, "100k", refnum=35)  # standby while the chip pins float (DC-115)
REF["stb_pu"] = LAST[0]
# SHDN on chip pad 14 (GPIO5, DC-169).  R36 100k to GND (user rule 35, DC-171 item 1) holds it low
# (not shut down: standby under the STB pull-up, bus wake alive) before boot and whenever the pin is
# not driven: SHDN IIL is -2 to 2 uA at 0 V (DS-640) and the chip pin leaks 50 nA at most (DS-106),
# so at most 0.21 V across 100k, below VIL 0.3 VCC (0.9 V at 3.0 V).  About 33 uA flows while firmware
# holds SHDN high (3.3 V / 100k, plus the pin's own 2 to 5.5 uA pull-down).  Hand figures.
pulldown("CAN_SHDN", 151, 30, "100k", refnum=36)
REF["shdn_pd"] = LAST[0]
XCVR = place("Interface_CAN_LIN:TCAN334", "U", "TCAN3414", 165, 30, refnum=5,
             ref=(167, 34.5, "left"), val=(167, 35.5, "left"))
REF["xcvr"] = LAST[0]
assert XCVR["TXD"] == (160, 28) and XCVR["CANH"] == (170, 29) and XCVR["VCC"] == (165, 26), XCVR
wire(XCVR["VCC"], (165, 22), (173, 22))
junction(165, 22)
v3(165, 22)
vcap("100n", 173, 22, refnum=19)
gnd(*XCVR["GND"])
stub(XCVR["TXD"], "CAN_TX", -5)
stub(XCVR["RXD"], "CAN_RX", -5)
stub(XCVR["SHDN"], "CAN_SHDN", -5)
stub(XCVR["STB"], "CAN_STB", -5)
DCAN = place("Device:D_TVS_Dual_AAC", "D", "PESD2CANFD36UT-Q", 181, 30, rot=90, refnum=8,
             ref=(179, 24, "left"), val=(179, 25, "left"), footprint="Package_TO_SOT_SMD:SOT-23")
hi, lo = sorted((DCAN["1"], DCAN["2"]), key=lambda p: p[1])
wire(XCVR["CANH"], (177, 29), (177, hi[1]), hi, (185, hi[1]))
junction(*hi)
label("CANH", 185, hi[1], right=True)
wire(XCVR["CANL"], (177, 31), (177, lo[1]), lo, (185, lo[1]))
junction(*lo)
label("CANL", 185, lo[1], right=True)
wire(DCAN["3"], (187, 30))
gnd(187, 30)
# Dropped (DC-190, BR-02-56): the not-fitted ISO 15765-4 a.c. termination R45, C48, R46, C49 (the
# decision "no 120 ohm termination" stands) and the not-fitted wake detector R47, D11, R48, C50
# (DC-151 option B).  Their numbers are taken in the old order and not used again, so the damper R49,
# the link R50 and the clamp D12 keep theirs (asserted below).  GPIO4 (pad 13) is a spare pin now.
for _prefix in ("R", "C", "R", "C", "R", "D", "R", "C"):
    nxt(_prefix)
# BR-02-52 page layout: the CAN FD box is now 132..229 x 7..44; its parts move with it
shift(m_can, len(items), 1, 5)
assert DAMP_R == _new["R"] + 1, (DAMP_R, _new["R"])   # the damper resistor took the next free R number
assert CLAMP_D == _new["D"] + 1, (CLAMP_D, _new["D"])  # the VIN clamp took the next free D number
assert LINK_R == DAMP_R + 1, (LINK_R, DAMP_R)         # the +3V3 test link took the next R after the damper

# ============================================================================
# USER INTERFACE: four LEDs, left to right on the board power, CAN, link, pairing (DC-152), and the
# top-face PAIR button (DC-093).  LEDs driven directly, active low: +3V3 - resistor - LED - pin; the
# pins have no driven level in reset (DS-012), so the LEDs stay off.  Designators kept.
# ============================================================================
m_ui = len(items)
for name, colour, res, x, rn, dn in (("LED_PWR", "GREEN", "330R", 143, 18, 6), ("LED_CAN", "RED", "1k", 153, 15, 3),
                                     ("LED_LINK", "YELLOW", "1k", 163, 16, 4), ("LED_PAIR", "BLUE", "330R", 173, 17, 5)):
    v3(x, 46)
    wire((x, 46), (x, 47))
    place("Device:R", "R", res, x, 48.5, refnum=rn)
    led = place("Device:LED", "D", colour, x, 52.5, rot=90, refnum=dn)
    assert led["A"] == (x, 51) and led["K"] == (x, 54), led
    wire((x, 50), led["A"])
    wire(led["K"], (x, 56), (x - 6, 56))
    label(name, x - 6, 56)
# PAIR: 100k pull-up and 100 nF (tau 10 ms) at the button; pressed = low
label("PAIR_BTN", 180, 56)
wire((180, 56), (186, 56))
v3(186, 51)
wire((186, 51), (186, 52))
place("Device:R", "R", "100k", 186, 53.5, refnum=13)
wire((186, 55), (186, 56), (192, 56), (192, 57))
junction(186, 56)
place("Device:C", "C", "100n", 192, 58.5, refnum=15)
wire((192, 56), (198, 56), (198, 57))
junction(192, 56)
SWP = place("Switch:SW_Push", "SW", "PAIR", 198, 59, rot=90, refnum=1)
assert SWP["2"] == (198, 57) and SWP["1"] == (198, 61), SWP
wire((192, 60), (192, 62), (198, 62), (198, 61))
gnd(192, 62)
# BR-02-52 page layout: the user-interface box is now 149..229 x 46..80; its parts move with it
shift(m_ui, len(items), 16, 9)

# ============================================================================
# Frames and notes.  Designators in the notes come from the placing code, never typed by hand.
# ============================================================================
text("Bluetooth LE OBD-II dongle (CAN / CAN FD, ISO 15765-4) on the ESP32-C5HF4 chip: not built", 4.5, 6, 2.54)
frame("POWER", 4.5, 7, 130, 44)
# The POWER notes: five lines, each kept inside the box (BR-02-45 N04: the first line used to run over
# the right border).
text(f"12 V / 24 V vehicles with central load-dump suppression only (35 V / 58 V). {REF['F']} 1 A one-time slow-blow fuse, breaks 500 A at 75 V DC. {REF['buck']} abs max 100 V. Input stage simulated (BR-02-46, BR-02-51); nothing bench-tested: page 3.", 26, 10)
text(f"{REF['D2']} 3 kW (10/1000 us, 25 C) ahead of {REF['D1']}: 58 V stand-off, clamps at 93.6 V at 32 A, 25 C (more when hot). {REF['D1']} blocks reverse polarity; {REF['clamp']} holds VIN above -0.3 V against {REF['D1']}'s leakage (DC-179).", 26, 12)
text(f"{REF['filt']} / {REF['c_filt']} filter the 700 kHz input ripple (AM band); {REF['damp']} (1 R, pulse-proof) damps the filter and the hot-plug ringing and limits inrush. {REF['buck']} LM5163, 6 - 100 V, 0.5 A: Bluetooth LE only.", 26, 14)
text(f"+3V3 = 1.2 V x (1 + 100k / 57.6k) + ripple offset = 3.30 V. {REF['ron']} 11.8k = 700 kHz. 140k / 1n / 220p inject the ripple the loop needs into FB. UVLO 1M / 249k + {REF['hyst']} 4.7M: on above 7.8 V, off below 6.6 V at VIN (typical).", 26, 16)
text(f"1M / 33k: battery sense, {REF['D1']} cathode / 31.3 to GPIO1 (ADC1_CH0); the ADC attenuation is not set yet (DS-147). No cold-crank ride-through. Firmware must sleep on bus silence and on low battery.", 26, 18)
# J1 notes, the key of DC-178 (2) included (the pad of pin 4 is removed at the board stage)
_j1 = [f"{REF['J']} pin order (DC-165):",
       "  " + "  ".join(f"{p} {n or 'NC'}" for p, n in sorted(J1_PINS.items())[:4]),
       "  " + "  ".join(f"{p} {n or 'NC'}" for p, n in sorted(J1_PINS.items())[4:]),
       "Right-angle 8-pin header, through-hole, with",
       "castellated board-edge pads (DC-198).",
       "Fitted reversed: VBAT on CANL, GND on CANH.",
       "Pin 4 absent (key, no pad): block hole 4 of",
       "the mating socket. Pin 1 marked on silk."]
for i, t in enumerate(_j1):
    text(t, 5.5, 32 + 1.4 * i)
text(f"{REF['bulk']} + {REF['bulk_r']}: bulk input damper (DC-171)", 50, 41.2)
text(f"{REF['out1']} fitted (DC-114); C23 dropped (DC-190)", 105, 41.2)
# the +3V3 test link (DC-181 (1)): the note sits above the converter's output rail, left of the link
text("0R link: lift to measure the +3V3", 101.5, 23)
text(f"current (TS-14). {REF['link']}: 2 A jumper.", 101.5, 24.4)

frame("PROCESSOR: ESP32-C5HF4", 4.5, 46, 95, 118)
frame("RF 2.4 GHz", 97, 46, 147, 70)
text("Chip side: start values inside the maker's ranges (DS-134), to tune.", 98.5, 66.4)
text("Antenna side: 0R link; shunt C and ESD not fitted, to tune (DC-151).", 98.5, 67.8)
frame("DEBUG: USB, UART", 97, 72, 147, 118)
text("Headers: default, DC-151. Series R at the chip.", 98.5, 76)
# bring-up note at J3 (DC-178 (6), BR-02-45 N09): J3 has no 3.3 V pin to reference the adapter
text(f"{REF['uart_j']}: 3.3 V adapter only;", 126, 89)
text(f"power the board from {REF['J']} first.", 126, 90.4)
frame("CAN FD", 132, 7, 229, 44)
text("CAN FD controller inside the ESP32-C5, through the GPIO matrix: CAN_TX on GPIO8, CAN_RX on GPIO0 (an LP pin: bus activity can wake the chip from Deep-sleep), CAN_STB on GPIO27.", 134, 10.5)
text(f"{REF['xcvr']} TCAN3414: STB high = standby (listens, cannot drive the bus). {REF['stb_pu']} holds STB high while the chip pins float in reset. SHDN on GPIO5 (DC-169); {REF['shdn_pd']} 100k holds it low until firmware drives it.", 134, 12.5)
text(f"U6 dropped (DC-151, BR-02-33 option B): {REF['txd_pu']} 10k holds TXD recessive, stiffer than the transceiver's own bias (DS-576, DS-637). No 120 R termination (a stub on the bus).", 134, 14.5)
text(f"Firmware: CAN_TX recessive (push-pull) before STB goes low; STB high before CAN_TX is released, reset or put to sleep. {REF['xcvr']} ends a stuck dominant after 1.2 to 4 ms (DS-651).", 134, 16.5)
frame("USER INTERFACE", 149, 46, 229, 80)
text("Left to right on the board: power, CAN, link, pairing (default, DC-152). PAIR: top-face button (DC-093).", 151, 78)

frame("STATUS AND HISTORY", 149, 82, 229, 118)
_draft = [
    "Second schematic for the ESP32-C5HF4 chip change (BR-02-41, 2026-11-27): the user's answers on the first schematic and the chosen parts.",
    "Basics review (BR-02-45), input simulation (BR-02-46, BR-02-51), test sweep (BR-02-49), layout review (BR-02-74) done. Not built.",
    f"Decided since the first schematic: J1 pin order (DC-165); SHDN on GPIO5 with {REF['shdn_pd']} 100k (DC-169, DC-171); CHIP_PU pull-up 100k;",
    f"the YXC crystal; bulk damper {REF['bulk']} + {REF['bulk_r']}; {REF['F']} Bel 0680L 2410 and {REF['filt']} Murata LQH3NPZ (DC-171); {REF['J']} castellated (DC-198).",
    f"Since then (BR-02-43): supply pF values from the module reference V1.3, chip-side VDDA1/2 position not fitted (DC-175); {REF['F']} on its project 2410 land.",
    f"BR-02-48: {REF['vdda_l']} 2.4 nH (DC-176); {REF['sense']} 33k, {REF['pu_j_r']} 10k, {REF['J']} key, notes (DC-178); VIN clamp {REF['clamp']} (DC-179).",
    f"BR-02-51: {REF['link']} 0R link in +3V3 for the rail current (DC-181, TS-14); page 4 lists the firmware duties.",
    f"BR-02-53 to BR-02-56: {REF['hyst']} on +3V3_U1 (DC-185); board set-up (DC-186, DC-187); unused not-fitted parts dropped (DC-190);",
    f"  {REF['ant']} ground pin on GND; {REF['chip']}, {REF['ant']} and {REF['J']} name their project footprints. BR-02-58: 3.3 V side R and C in 0402 (DC-192). Board, JLCPCB files: DC-224.",
    "Defaults of DC-151, each open to change: LED order (DC-152); supervisor kept; output capacitance one more 22 uF fitted;",
    "- USB header with no VBUS; UART header kept, with GPIO28 for download; U6 dropped, 10k TXD pull-up.",
    "- Not fitted: antenna ESD, USB ESD and capacitors; no v1.0 chip allowance. Dropped for board room (DC-190): a.c. termination,",
    "  wake detector (GPIO4 spare), GPIO28 capacitor, second output capacitor position; their designators are not used again.",
    "- Unused pins on internal pulls (firmware); ANT_5G unconnected; GPIO0 and GPIO1 used, so no 32 kHz crystal; no ESD diode on +3V3.",
]
_draft += textwrap.wrap("Not fitted (DNP): " + ", ".join(dnp_refs) + ".", 140)
_draft += textwrap.wrap("Still to be chosen (no candidate in BR-02-37 or BR-02-39; placeholder sourcing fields, DC-155): "
                        + ", ".join(tbc_refs) + ".", 140)
_draft.append("Values marked tune, and the RF and crystal start values, are set on the first boards.")
assert len(_draft) <= 17, len(_draft)
for i, t in enumerate(_draft):
    text(t, 150.5, 86.5 + 1.85 * i)

frame("NOTES", 4.5, 120, 229, 146)
_col1 = [
    f"PROCESSOR: {REF['chip']} ESP32-C5HF4 (v1.2, QFN-48), a bare chip with a printed antenna (DC-001, DC-002). Pin plan: report BR-02-34 1.2 (DC-151).",
    "Supply: one +3V3 rail. Decoupling as the module reference schematic V1.3 (DS-100, DC-175); place each capacitor at the pin named above it.",
    f"VDDA1 and VDDA2 through the LC filter {REF['vdda_l']} 2.4 nH (module reference V1.3, DC-176; rated 850 mA, DS-098 asks 500 mA or more). 0402 parts: DC-084, DC-192.",
    f"CHIP_PU: {REF['sup']} holds it low until +3V3 is above 2.87 to 2.99 V and for 120 to 280 ms after (DS-089, DS-090).",
    f"Crystal {REF['xtal']}: 48 MHz, YXC X322548MSB4SI: +/-10 ppm at 25 C, +/-20 ppm over -40 to 85 C (maker's family sheet; the LCSC listing agrees).",
    f"The chip asks +/-10 ppm (DS-118): open, DC-178 (3). CL 20 pF (LCSC listing). {REF['xtal_l']} 24 nH on XTAL_P at the chip (DS-119). Load C 33 pF from CL = C1 x C2 / (C1 + C2) + Cstray.",
    "Straps, sampled at reset: GPIO28 pulled up = SPI boot; GPIO7 pulled up (it has no internal pull, DS-027); GPIO27 = CAN_STB, pulled up.",
    "GPIO2, GPIO3, GPIO4, GPIO25, GPIO26 left free at their defaults; GPIO5 drives CAN_SHDN. No GPIO28 capacitor: a large value forces download mode (DS-110).",
    "Pads 26 to 32 are NC on the v1.2 chip (DS-008). ANT_5G unconnected: firmware never starts the 5 GHz radio (DS-139).",
]
_col2 = [
    "RF: 50 ohm line between the chip-side and antenna-side CLC matches (DS-053). The maker's printed antenna, range-tested on the first boards (DC-083).",
    f"DEBUG: USB Serial/JTAG on GPIO13 and GPIO14 (DC-086): console, reset, download, JTAG; lost in Deep-sleep. {REF['usb_j']} has no VBUS: power from J1.",
    f"UART {REF['uart_j']}: TX, RX, CHIP_PU, GPIO28, GND. A blank chip needs GPIO28 low at reset for its first download (FD-197). {REF['tx_r']} 499 R on U0TXD (DS-113).",
    "CAN: transceiver in standby while the chip is in reset (STB pulled up, SHDN pulled down); the TXD pull-up holds the bus recessive; a stuck dominant ends after 1.2 to 4 ms (DS-651).",
    "Wake: CAN_RX on GPIO0 and PAIR_BTN on GPIO6 are LP pins and can wake the chip from Deep-sleep (DC-107, DC-124; bench test first).",
    "UI: an LED lights when its pin drives low; PAIR pressed = low. Firmware duties: page 4, from firmware/README.md.",
    "Values come from datasheets/ and the filed rows; anything else is marked. Not verified on hardware: see page 3.",
]
for i, t in enumerate(_col1):
    text(t, 6, 125.5 + 2.3 * i)
for i, t in enumerate(_col2):
    text(t, 117, 125.5 + 2.3 * i)

# ============================================================================
# Pages 2 to 4: text sheets (overview.py, qc_report.py, firmware_page.py)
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
    # BR-02-51: the firmware duties, read from firmware/README.md at build time (firmware_page.py;
    # moved from design/firmware.md by BR-02-78, DC-225)
    (firmware_page, "Firmware", "firmware.kicad_sch", "c1a2dfc8-91f6-4536-a53f-2859d5efffaa",
     "c4de0f1a-6b8a-4a99-9319-3eba008baf6b", "4", 35.5),
)
for _m, _name, _file, _suid, _ruid, _page, _x in PAGES:
    _sx, _sy, _sw, _sh = _x * U, 151.5 * U, 14 * U, 3 * U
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
text("Page 2: overview (what each key part does, start-up timing, sleep and wake)", 51, 152.7)
text("Page 3: quality-control report (areas reviewed, results, known limits, what is not verified)", 51, 154.3)
text("Page 4: firmware duties (what firmware must and can do with this hardware, from firmware/README.md)", 51, 155.9)


def text_sheet(mod, root_uuid):
    """Lay the text out in two columns of an A3 page; returns the sheet file contents."""
    root_items = items[:]
    del items[:]
    PITCH, WIDTH, BOTTOM = 2.75, 150, (283, 248)       # mm, characters, last line of column 1 / 2
    col, y = 0, 30.0
    text(mod.TITLE, 15 / U, 17 / U, 2.54)
    sub = textwrap.wrap(mod.SUBTITLE, 260, break_on_hyphens=False)        # one line under the title, more stack downwards
    assert len(sub) <= 2, mod.TITLE + ": subtitle longer than two lines"
    for i, line in enumerate(sub):
        text(line, 15 / U, (22.5 + PITCH * i) / U)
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
    f'\t(uuid "{ROOT}")\n\t(paper "A2")\n' + TITLE_BLOCK + "\t(lib_symbols\n"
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
