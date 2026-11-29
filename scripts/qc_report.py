"""Text of the quality-control report sheet (page 3 of the schematic).

gen_obd.py imports SECTIONS and writes qc_report.kicad_sch from it, so the report is
regenerated with the schematic.  Each section is (heading, [paragraphs]); a paragraph is
wrapped to the column width by the generator.  Do not use double quotes in the text.

Designators are those of the schematic generated on REVIEW_DATE; when parts are added or
removed, check them against the BOM again.  Parts added for the ESP32-C5 change are named by
their role here, not by designator (BR-02-35).
"""

REVIEW_DATE = "2026-11-29"

TITLE = "Quality control report: Bluetooth OBD-II dongle (ESP32-C5HF4 design, not built)"
SUBTITLE = (f"Status of {REVIEW_DATE}. "
            "Not a reviewed design: only the input stage is simulated (BR-02-46, BR-02-51), nothing is built or "
            "bench-tested, and the reviews done are the basics review (BR-02-45), the test sweep (BR-02-49) and a "
            "layout review (BR-02-74), partly fixed since (BR-02-81). Other numbers are hand calculations from "
            "datasheet values. The board and JLCPCB files in hardware/ are made from this schematic (DC-224).")

SECTIONS = [
    ("1. What this design is", [
        "The schematic of the first published board (git tag v1-esp32-mini), changed for the ESP32-C5HF4 chip (DC-001, DC-002) as the "
        "logical design accepted on 2026-11-27 sets out (DC-151 to DC-154). Each choice that was settled as a "
        "default is marked on page 1 so the user can change it.",
        "Removed: the ESP32-MINI-1 module and its capacitors; the MCP2518FD CAN FD controller with its 40 MHz "
        "oscillator, SPI and interrupt resistors; the transmit gate U6 and its capacitor; the JTAG header J2 with "
        "its resistors and its reference diode; the 5-pin bench header.",
        "Added: the ESP32-C5HF4 chip with its 48 MHz crystal, supply capacitors and RF supply filter; the RF "
        "match at the chip and at the antenna, and the printed antenna; an 8-pin OBD header J1; a USB header "
        "with two series resistors; a bulk input capacitor position; one more 22 uF output capacitor and a "
        "second empty position; not-fitted positions for the a.c. termination, the wake detector, antenna and "
        "USB ESD, the USB capacitors and the GPIO28 capacitor.",
        "Kept parts keep their designators. New parts have numbers above the old highest, so a number that "
        "named a removed part is not used again (the crystal takes Y1, the chip U2 and the header J1).",
        "Second schematic (BR-02-41): the user's J1 pin order (DC-165); the transceiver SHDN pin on chip GPIO5 with "
        "R36 100k to ground (DC-169, DC-171); R11 100k; the parts chosen from the research reports (DC-162, "
        "DC-171), among them the YXC crystal with 33 pF load capacitors, the Bel 0680L fuse F1, the Murata "
        "LQH3NPZ inductor L2, and a ceramic bulk damper (10 uF 100 V with 1 ohm in series) in place of the "
        "bulk capacitor position. The BOM now has a DNP column.",
        "Since then (BR-02-43): supply pF values from the module reference schematic V1.3 (DC-175); F1 on "
        "its project 2410 footprint; the 499 ohm U0TXD resistor has its part.",
        "Fourth build (BR-02-48): the RF supply inductor is 2.4 nH as the module reference V1.3 (DC-176); "
        "R2 33k, so the battery-sense pin stays under the chip's limit at the D2 clamp; R22 10k on the CHIP_PU "
        "header line; J1 keyed at pin 4; sheet notes corrected (DC-178); a low-leakage clamp diode at the "
        "regulator input against reverse-battery leakage (DC-179).",
        "Fifth build (BR-02-51): a 0 ohm 0805 link in +3V3 between the regulator's output capacitors and the "
        "rest of the rail, for the rail-current test (DC-181, TS-14); the regulator side is the net +3V3_U1. "
        "Page 4 lists the firmware duties, built from firmware/README.md at each build.",
        "Sixth build (BR-02-53 to BR-02-56): R6 moved to the regulator side of the link (DC-185); the board "
        "set-up for the new outline (DC-186, DC-187); to make room on the board, the not-fitted a.c. "
        "termination, wake detector, GPIO28 capacitor and second output capacitor position were dropped "
        "(DC-190), and their designators are not used again; GPIO4 is now a spare pin; the antenna has a "
        "second pin, its ground point, on GND; U2, the antenna and J1 name their project footprints.",
        "Board (BR-02-54 to BR-02-85): 4 layers, 45.7 x 31.6 mm, on JLCPCB stack-up JLC04101H-7628 with the RF "
        "and CAN tracks sized to it (DC-229, DC-230); J1 on castellated edge pads (DC-198); the buck converter "
        "re-laid to the LM5163 layout rules (DC-227); the user's hand edits read back into the generator "
        "(DC-231). The JLCPCB files are made from it (DC-224).",
    ]),
    ("2. What was checked, and how", [
        "- KiCad ERC through the build: 0 violations.",
        "- A script read the chip symbol back against the 49 confirmed pin rows (pad, name, type) and read "
        "the netlist back against the pin plan and the pin table: every chip pad, the pins of U5, J1, J3, J4 "
        "and D8, the control nets, the SHDN net, the bulk damper, the crystal and the RF path, and every net "
        "against the first schematic; for the fifth build also the test link, the parts on each side of it and "
        "page 4 against its source file; for the sixth build also that only the dropped parts left the "
        "netlist, the antenna's ground pin and the three footprint fields. All passed; the script was shown "
        "to catch planted faults.",
        "- The page plots were looked at for overlapping text and label alignment. That is a style check, "
        "not a check of the circuit.",
        "- Basics review (BR-02-45): no severity 1 or 2 item; its changes are in the fourth build.",
        "- Input-stage simulation (BR-02-46; harness resistance and inductance, DC-bias fractions and ESRs "
        "assumed; no maker models): one damper capacitor keeps the filter stable with a margin of 10 or more; "
        "plug-in at 28.8 V peaks at 14.8 A in L2 and 23 A in F1, F1 I2t at most 0.020 A2s against 1.3; no "
        "overshoot at the regulator input. Run again with R2 33k and the clamp diode (BR-02-51): only the "
        "reverse-battery rows changed. The regulator input now stays at -0.14 V with D1's 25 C maximum "
        "leakage and -0.27 V with its 125 C maximum, against the -0.3 V limit (both failed before); the "
        "clamp's drop at these currents is a typical 25 C figure read from a graph, with no maximum given.",
        "- Test sweep (BR-02-49): 43 tests. It asked for one piece of test access, "
        "the +3V3 link, now drawn (DC-181).",
        "- Board, each build: DRC 0 unconnected, only the 9 items accepted by name (bottom silkscreen, DC-222, "
        "DC-228; two silk outline gaps and two CAN_RX vias, DC-231); stack-up read back; layout and silk checks.",
        "- Not done yet: the schematic review, the worst-case calculations and the simulation of "
        "the other blocks. They follow on later steps.",
    ]),
    ("3. Parts not chosen yet", [
        "Four parts still carry the placeholder to be chosen in their manufacturer, part number and supplier "
        "fields, because their values are not set: the two antenna-side shunt capacitors (tuned on the first "
        "boards) and the two not-fitted USB capacitors. The page 1 sheet lists them by designator.",
        "The RF match and RF supply filter parts are 0402 (DC-084). The crystal load capacitors and the 24 nH "
        "are 0402 too, because no 0603 candidate was found (DC-171); looked at again at placement. For board "
        "room the 3.3 V side resistors and capacitors and the LED resistors are 0402 too (DC-192), except the "
        "1 uF capacitors and the 249k (still 0603). The LEDs and everything else are 0603 or larger.",
        "Supply pF values: 0.6, 1.0, 2.7 pF and one not fitted, as the module reference V1.3 (DC-175).",
    ]),
    ("4. Known limits and accepted risks", [
        "- Load dump: built for vehicles with central load-dump suppression (about 35 V on 12 V systems, 58 V on "
        "24 V). An unsuppressed load dump destroys D2.",
        "- TVS margin: D2 clamps at 93.6 V (more when hot) and U1 is rated 100 V, so only a few volts to spare. "
        "D2 is not a name-brand part; Littelfuse 3.0SMCJ58CA is a drop-in alternate.",
        "- F1 is now a Bel 0680L 1 A slow-blow fuse that breaks 500 A at 75 V DC (DC-171); its LCSC stock is "
        "small (101 on 2026-11-27). L2 is a Murata AEC-Q200 part rated for automotive infotainment and comfort "
        "equipment, accepted for this hobby board (DC-171).",
        "- Current: 0.5 A regulator. The hand-calculated load is 0.404 A with Bluetooth LE at 20 dBm and 0.253 A "
        "at 9 dBm; firmware caps the transmit power (DC-113). Wi-Fi does not fit.",
        "- No ride-through: the dongle resets on cold crank and on any supply gap.",
        "- U3 trips at 2.87 to 2.99 V, just under the 3.0 V minimum of the chip and of U5. Enable the chip "
        "brown-out detector too.",
        "- 700 kHz is inside the AM broadcast band. The filter is sized by calculation; needs an EMC pre-scan.",
        "- Commercial-grade parts (U1, D2, the bulk damper capacitor, most passives): not AEC-Q qualified.",
        "- The bulk damper capacitor is rated 100 V against the 93.6 V clamp of D2: 6.4 % margin.",
        "- A CAN wire shorted to 24 V during a 48 V jump start would make D8 conduct continuously.",
        "- Battery reading is about +/-1 V without calibration.",
        "- F1 breaking capacity: by hand from two makers' notes, a dead short during a suppressed load dump "
        "draws at most about 200 A against F1's 500 A at 75 V DC (BR-02-46, DC-179).",
        "- 24 V load dump: 58 V is the design figure; one table gives 65 V, at which a D2 at the low end of "
        "its breakdown range conducts about 0.36 A for up to 350 ms (about 8 J, by hand). D2's pulse curve "
        "stops at 1 ms and its steady rating is 6.5 W, so no published rating covers that pulse. Accepted "
        "(DC-179, DC-180) and not tested: there is no generator for it.",
        "- Reverse battery: D1 blocks; the clamp diode at the regulator input carries D1's leakage (DC-179). "
        "Its own leakage is about 1.1 uA at 13.6 V and 85 C (typical, read from graph). Simulated at -28.8 V: "
        "-0.27 V at the regulator input in the worst leakage case, 30 mV inside the limit at typical figures.",
    ]),
    ("5. Not verified: check on the first boards", [
        "- The crystal: +/-10 ppm at 25 C but +/-20 ppm over -40 to 85 C (maker's family sheet) against the "
        "chip's +/-10 ppm, open (DC-178). Load capacitance, ESR and drive level are not given by the chip maker; "
        "load capacitors and the 24 nH are starting values. Frequency and amplitude above 500 mV on a board. "
        "Kept because no better part is in stock (DC-180); filed as a risk; the carrier frequency offset is "
        "measured hot and cold on the first boards (TS-23).",
        "- Not covered by the test sweep, accepted (DC-181): the 58 V load-dump pulse and the 65 V case (no "
        "generator), the fast transient pulses, ESD and the radio approval tests.",
        "- The RF match and antenna: all values are the maker's starting ranges or to be tuned; antenna "
        "performance is unverified until a range test (DC-083).",
        "- The supply capacitors per pin follow the maker's reference drawing; which reading of 10 uF per pin "
        "applies is open (DS-099).",
        "- The wake from Deep-sleep on the transceiver's short receive pulses: bench test first (DC-124).",
        "- The +3V3 dip at the radio's transmit bursts against U5's 3.0 V minimum; the damper capacitor's "
        "DC-bias loss and the 1 ohm resistor's pulse rating; the added output capacitance (simulation).",
        "- Footprints: the chip's is the maker's land pattern, the antenna's from the maker's reference board; F1's "
        "is the stock 2512 one adapted to the maker's 2410 land; several 0402 parts, the 1210 capacitors and the USB "
        "protection part sit on stock lands that differ slightly from their makers'; J1 is the stock right-angle "
        "header, pad 4 removed, castellated edge pads added (DC-198). None of these, nor L1, L2 and the crystal, is checked against a real part.",
        "- The chip's flash size (4 MB by its name) is from memory. JLCPCB assembly stock and CPL rotations.",
        "- Regulator stability, ripple, start-up, lockout thresholds, heat, EMC and transient immunity.",
        "- The 0.4 mm clearance for battery-side copper and the CAN wires is not tied to a named standard.",
        "- The impedance of the routed RF and CAN lines (no field solver, no coupon).",
    ]),
    ("6. What firmware must do", [
        "- The full list, with its references and status, is page 4 (built from firmware/README.md). In short: "
        "Bluetooth LE only with the transmit power capped (value not set), never the 5 GHz radio, brown-out "
        "detector on; CAN transmit on GPIO8, receive on GPIO0, the STB and SHDN (GPIO5) order of page 4; CAN FD "
        "at 5 Mbit/s from the 80 MHz PLL; GPIO13 and GPIO14 kept for USB; sleep on bus silence and low "
        "battery, wake on GPIO0 and GPIO6; battery sense on GPIO1 at 1/31.3. None of these is decided with "
        "the user unless firmware/README.md says so.",
    ]),
    ("7. Decisions", [
        "Decided: Bluetooth LE only (DC-008); the bare ESP32-C5HF4 chip with a printed antenna (DC-001, DC-002); "
        "CAN FD up to 5 Mbit/s data (DC-052); USB serial and JTAG for debug, no eFuse burned (DC-086); a fuse "
        "and the input EMI filter stay; TVS stays the MDD part; 4-layer board; the logical design with its "
        "marked defaults (DC-151), the LED order (DC-152) and the 8-pin OBD header (DC-154). Since the first "
        "schematic: the J1 pin order (DC-165); SHDN on a chip pin (DC-169); the crystal, the bulk damper, R11 and "
        "R36 100k, the F1 and L2 parts (DC-171); the supply pF values and the F1 "
        "footprint (DC-175); L3 2.4 nH (DC-176); R2 33k, R22 10k and the J1 key (DC-178); one damper "
        "capacitor, the clamp diode and F1's breaking capacity (DC-179); the crystal kept, the clamp part, D2 "
        "at 65 V accepted untested (DC-180); the +3V3 test link and the tests not covered (DC-181); J1's castellated "
        "pads (DC-198); the stack-up JLC04101H-7628 (DC-229); the CAN lines as two single lines (DC-206(a)).",
        "Still open: the four parts above; the crystal's stability over temperature; the 24 V load-dump level; "
        "the sleep and wake strategy; automotive-grade parts; the standard behind the 0.4 mm clearance.",
    ]),
]
