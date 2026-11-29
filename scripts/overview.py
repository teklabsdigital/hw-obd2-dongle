"""Text of the overview sheet (page 2 of the schematic): what the parts do and start-up timing.

gen_obd.py imports this and writes overview.kicad_sch from it.  Same format as qc_report.py:
each section is (heading, [paragraphs]).  Do not use double quotes in the text.

Designators are those of the generated schematic; check them against the BOM after any
change that adds or removes parts.  Parts added for the ESP32-C5 change are named by their role
here, not by designator (BR-02-35): only designators that stayed through the change are used.
"""

TITLE = "Overview: how the Bluetooth OBD-II dongle works (ESP32-C5HF4 design, not built)"
SUBTITLE = ("A plain-English guide to the schematic on page 1: the design for the ESP32-C5HF4 chip, with the "
            "user's answers on the first schematic. A basics review, a simulation of the input stage, a test sweep "
            "and a layout review of the board are done; it has not been built. "
            "Timings are datasheet values, not measurements. Page 3 is the quality-control report, page 4 the "
            "firmware duties. The board and JLCPCB files in hardware/ are made from this schematic.")

SECTIONS = [
    ("1. What it is", [
        "A small dongle that connects to the OBD-II socket of a car or truck and links the vehicle CAN bus to a "
        "phone app over Bluetooth LE. Bluetooth Classic (SPP) is not provided, so apps that speak only SPP will "
        "not connect (DC-008).",
        "Vehicle side: CAN and CAN FD only (ISO 15765-4): classical CAN at 250 and 500 kbit/s, CAN FD at 500 "
        "kbit/s nominal with data up to 5 Mbit/s. No K-line.",
        "The OBD plug sits on a separate daughter board (not this design). It joins this board through J1, an "
        "8-pin 2.54 mm right-angle through-hole header at the board edge (DC-154, DC-171), with castellated "
        "half-holes on the board edge at its pins for soldering to the daughter board (DC-198).",
        "Power comes from the battery pin of the OBD socket, which is live even with the ignition off, on 12 V "
        "and 24 V vehicles. The dongle must therefore sleep when the bus is quiet.",
    ]),
    ("2. Signal path in one line", [
        "Power: J1 pin 1 > fuse F1 > TVS D2 > diode D1 > filter C2 / L2 / R3 > regulator U1 (with a clamp diode "
        "at its input) > +3V3.",
        "Data: J1 pins 7 and 8 > ESD diode D8 > transceiver U5 > the CAN FD controller inside the ESP32-C5 U2 > "
        "Bluetooth LE > the printed antenna.",
    ]),
    ("3. Key components", [
        "J1: 8-pin header to the OBD plug board. Pin order, the user's (DC-165): 1 battery, 2 ground, 3 to 6 "
        "not connected, 7 CAN-H, 8 CAN-L. A mating part fitted the other way round would put the battery on "
        "CAN-L and ground on CAN-H, so the header is keyed: pin 4 is absent (not loaded, no pad), hole 4 of the mating socket is "
        "blocked, and pin 1 is marked on the silkscreen (DC-178).",
        "F1: 1 A one-time slow-blow fuse (Bel 0680L, 2410), which breaks up to 500 A at 75 V DC, enough for a "
        "short on a 24 V vehicle (DC-171); by hand, a dead short during a suppressed load dump draws at most "
        "about 200 A (DC-179). D2: 58 V TVS diode, clamps spikes in both directions. D1: blocks reverse "
        "battery; a low-leakage 100 V Schottky diode from ground to the regulator input carries D1's small "
        "reverse leakage, so the input cannot be pulled below the regulator's -0.3 V limit (DC-179; in "
        "simulation -0.27 V at D1's highest leakage, BR-02-51). "
        "L2, C2, R3: input filter for the 700 kHz regulator noise; R3 also damps ringing and "
        "limits inrush. L2 is a Murata AEC-Q200 inductor. A 10 uF 100 V ceramic in series with a 1 ohm resistor "
        "damps the input as the bulk capacitor the regulator maker asks for; it is 2.7 mm high at most, to be checked against the enclosure.",
        "U1 (LM5163) with L1: step-down regulator, 6 to 100 V in, 3.3 V out at up to 0.5 A. R4 / R5 / R6 set the "
        "under-voltage lockout: on above about 7.8 V, off below about 6.6 V. One more 22 uF output capacitor is "
        "fitted; the empty second position was dropped to make room on the board (DC-190). A 0 ohm link "
        "joins the regulator's output to the +3V3 rail that feeds every load: lifted, it lets an ammeter "
        "measure the rail current against the 0.5 A rating (test TS-14, DC-181).",
        "R1 / R2 (1M / 33k): divider that lets the chip measure the battery voltage (GPIO1): the voltage at "
        "D1's cathode divided by 31.3, so the 93.6 V clamp of D2 gives under 3.1 V at the pin (DC-178).",
        "U2 (ESP32-C5HF4): the processor, the Bluetooth LE radio and the CAN FD controller in one chip, with "
        "its flash inside the package (4 MB by its name, not verified). It runs from a 48 MHz crystal through a 24 nH series inductor, and has its "
        "supply capacitors and an LC filter on its RF supply pins as the maker draws them.",
        "RF: a three-part match at the chip, a 50 ohm line, a three-part match at the antenna and the maker's "
        "printed antenna. All values are starting points, to be tuned on the first boards.",
        "U3 (TLV803S): reset supervisor. Holds the chip enable (CHIP_PU) low until +3V3 is good, and again if "
        "it sags.",
        "U5 (TCAN3414): CAN transceiver. In standby it only listens and flags bus traffic on its receive pin, "
        "which can wake the chip. Its SHDN pin is driven from GPIO5 (DC-169); R36, 100k to ground, keeps it out of "
        "shutdown until firmware drives it.",
        "D8: ESD protection on CAN-H and CAN-L. The not-fitted slot for the ISO 15765-4 a.c. termination and "
        "the not-fitted wake detector were dropped to make room on the board (DC-190).",
        "D3 to D6: four status LEDs, left to right on the board power (green), CAN (red), link (yellow) and "
        "pairing (blue). SW1: the PAIR button, pressed from the top face.",
        "J3: UART header (TX, RX, CHIP_PU, GPIO28, ground). USB header: D-, D+ and ground for the chip's built-in "
        "USB serial and JTAG port, no VBUS. Both are 1.27 mm through-hole headers. J3 takes a 3.3 V adapter "
        "only; power the board from J1 first. Its CHIP_PU line has 10k in series (R22), so the supervisor "
        "still holds the chip in reset against an adapter that drives the line high (DC-178).",
    ]),
    ("4. Why the vehicle bus is safe", [
        "While the chip is held in reset or is starting up, none of its pins drives a level. Resistors set every "
        "line the transceiver reads: STB high puts U5 in standby, where it ignores its transmit input; a 10k "
        "pull-up holds the transmit line recessive; R36 holds SHDN low.",
        "The gate U6 of the first board (ESP32-MINI-1 module) is gone (DC-151): the transmit line runs straight from the chip to U5, "
        "and the standby pull-up does the job U6 did.",
        "If firmware ever held the transmit line active by mistake, U5 cuts its driver off by itself after 1.2 "
        "to 4 ms.",
        "There is no 120 ohm termination: the dongle is a short stub on a bus that is already terminated.",
    ]),
    ("5. Start-up timing, from plug-in", [
        "0 ms: plug in. The input capacitors charge through R3. In simulation (BR-02-46, with an assumed harness "
        "of 46 milliohm and 1 uH) a plug-in at 28.8 V peaks at 14.8 A in L2 and 23 A in F1, with no overshoot "
        "at the regulator input; these are simulation results, not measurements.",
        "VIN above about 7.8 V: U1 starts and ramps +3V3 up over a few milliseconds.",
        "+3V3 above 2.87 to 2.99 V: U3 starts its delay and releases CHIP_PU 120 to 280 ms later.",
        "CHIP_PU high: the chip samples its strapping pins (GPIO28 pulled high, so it boots from its own "
        "flash) and loads the firmware. How long this takes depends on the firmware build.",
        "Firmware sets up the CAN FD controller with its transmit line recessive, then drives STB low and waits "
        "30 microseconds before the first frame. The total time to being on the bus is not estimated yet.",
    ]),
    ("6. Sleep, wake and unplug", [
        "Sleep: when the bus goes quiet or the battery is low, firmware puts U5 in standby and the chip in "
        "Deep-sleep. The sleep current is not summed yet: U5 alone takes about 10 microamps in standby.",
        "Wake: bus traffic makes U5 pull its receive line low; that line is on GPIO0, a pin that can wake the "
        "chip. The PAIR button is on GPIO6, which can too. Whether the chip catches the short wake pulses is to "
        "be shown on a bench before it is relied on; the not-fitted fallback detector was dropped to make room "
        "on the board (DC-190).",
        "Cold crank or a supply dip: below about 6.6 V at VIN the regulator stops and the dongle restarts when "
        "the voltage returns. There is no ride-through.",
        "Unplug: +3V3 falls, U3 pulls CHIP_PU low and U5 releases the bus.",
    ]),
    ("7. What firmware must do", [
        "Bluetooth LE only, with its transmit power capped so the 0.5 A regulator is not overloaded (cap value "
        "not set yet). Never start the 5 GHz radio: its antenna pin is not connected.",
        "Follow the CAN start-up order in section 5; drive STB high before releasing the transmit pin, before "
        "a software reset and before sleep. Drive SHDN (GPIO5) low before STB, and hold it in Deep-sleep.",
        "Set internal pulls on the unused pins. Sleep on bus silence and on low battery.",
        "The full list is on page 4, built from firmware/README.md; section 6 of the quality-control report "
        "(page 3) gives the short form.",
    ]),
]
