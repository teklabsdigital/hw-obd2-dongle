"""Text of the quality-control report sheet (page 3 of the schematic).

gen_obd.py imports SECTIONS and writes qc_report.kicad_sch from it, so the report is
regenerated with the schematic.  Each section is (heading, [paragraphs]); a paragraph is
wrapped to the column width by the generator.  Do not use double quotes in the text.

Designators are those of the schematic generated on REVIEW_DATE; when parts are added or
removed, check them against the BOM again.
"""

REVIEW_DATE = "2026-11-22"

TITLE = "Quality control report: Bluetooth OBD-II dongle schematic"
SUBTITLE = (f"Review of {REVIEW_DATE}. This is a paper review: nothing in this design has been simulated, "
            "built or bench-tested. Every number below is a hand calculation from datasheet values.")

SECTIONS = [
    ("1. What was reviewed, and the result", [
        "1. Pin assignments. Every pin of every IC and connector was checked against the datasheet pin table, "
        "including the ESP32 strapping, flash, input-only, ADC and wake pins. All correct; every unconnected pin "
        "is meant to be.",
        "2. Start-up, reset and removal. Followed step by step from plug-in to unplug. Every control line has a "
        "resistor that fixes its level while the ESP32 is in reset, booting or asleep. No load sits on a "
        "strapping pin.",
        "3. Vehicle bus safety. No state was found in which the dongle can hold the bus, other than a firmware "
        "fault, and the transceiver cuts that off after 1.2 to 4 ms. A reset in mid-frame costs one error frame.",
        "4. Supply faults. Reverse battery (-14 / -28 V): blocked by D1. Positive and negative spikes: clamped by "
        "D2. Hot-plug ringing: damped by R3 (about 37 % overshoot). Lost ground: bus pins stay within ratings.",
        "5. Brown-out and cold crank. Under-voltage lockout turns on at 7.5 to 8.2 V and off at 6.2 to 7.0 V "
        "(worst case), always above the 6 V the regulator needs. Slow ramps and repeated dips restart cleanly.",
        "6. Noise and EMI. Input filter gives about 45 dB at the 700 kHz switching frequency. CAN lines have ESD "
        "protection at the connector (4.3 pF per line). Clock edge slowed by a series resistor.",
        "7. Regulator design. 3.30 V out (3.20 to 3.42 V worst case). On-time, inductor ripple, peak current, "
        "feedback ripple and bootstrap capacitor are all inside the LM5163 datasheet limits from 8 V to the "
        "clamp voltage.",
        "8. Voltage ratings and heat. Every part on the battery side is rated above the 93.6 V clamp. U1 runs at "
        "about 0.22 W (junction about 95 to 105 C at 85 C ambient); L1 and R3 run cool.",
        "9. Logic levels. Everything is 3.3 V with threshold margin. No floating inputs. Decoupling follows each "
        "datasheet. LED currents 1.5 to 4.5 mA.",
        "10. Debug and programming. Headers checked against the tools that drive them: reset level, auto-program "
        "timing, and protection against a probe back-feeding the 3.3 V rail.",
        "11. Battery sense and sleep current. ADC input stays in range up to the clamp voltage. Sleep drain is "
        "about 55 to 60 microamps typical, up to about 100.",
        "12. Parts and sourcing. Every part has a manufacturer, part number and supplier number. Prices and "
        "stock were checked at LCSC on the review date.",
    ]),
    ("2. How it was checked", [
        "- After every change: KiCad ERC (now 0 errors and 0 warnings), netlist read back "
        "net by net, drawing inspected, BOM exported.",
        "- Four rounds of independent review against the netlist and the manufacturer datasheets. The input "
        "filter and the oscillator were added afterwards and have had a single check only, not a second review.",
        "- Limits: datasheets were read as extracted text, so graphs (derating, pulse, DC-bias) were not read. "
        "ISO 7637-2 and ISO 16750-2 pulse levels are from memory. No datasheet was read for C9 / C10, D7 or "
        "the resistors.",
    ]),
    ("3. Changes the reviews led to", [
        "- Regulator changed to LM5163 and TVS to 58 V, so one build covers 12 V and 24 V vehicles.",
        "- Under-voltage lockout: hysteresis and a filter added; R5 changed to 249k so turn-off stays above 6 V.",
        "- R10 to 140k (feedback ripple was too small near turn-off). C3 to a soft-termination part. C6 to C0G.",
        "- Transmit lock moved to IO33 and shutdown to IO10. Pull resistors added on SPI, CAN_TX, CAN_RX and "
        "CAN_INT1 so that no input floats.",
        "- Series resistors in the EN, UART, IO0 and JTAG lines; 1k between U3 and EN; VTREF through a diode and "
        "1k, so a debug probe cannot overload U3 or back-feed the rail.",
        "- Input EMI filter added (L2, C2). Crystal replaced by a 40 MHz oscillator that is off by default.",
        "- Bus termination removed. Several wrong notes corrected.",
    ]),
    ("4. Known limits and accepted risks", [
        "- Load dump: built for vehicles with central load-dump suppression (about 35 V on 12 V systems, 58 V on "
        "24 V). An unsuppressed load dump destroys D2.",
        "- TVS margin: D2 clamps at 93.6 V (more when hot) and U1 is rated 100 V, so only a few volts to spare. "
        "D2 is not a name-brand part; Littelfuse 3.0SMCJ58CA is a drop-in alternate.",
        "- Fuse F1: rated to interrupt 50 A at 65 V. If F1 cannot break the current, the vehicle's own "
        "fuse for pin 16 will.",
        "- Current: 0.5 A regulator. Bluetooth plus CAN peaks at about 0.25 to 0.33 A. Wi-Fi does not fit and "
        "must stay off.",
        "- No ride-through: the dongle resets on cold crank and on any supply gap.",
        "- U3 trips at 2.87 to 2.99 V, just under the 3.0 V module minimum. Enable the ESP32 brown-out detector.",
        "- 700 kHz is inside the AM broadcast band. The filter is sized by calculation; needs an EMC pre-scan.",
        "- Temperature: treat as -40 to 85 C. The module is rated 105 C but the chip inside it, Y1 and the LEDs "
        "are 85 C parts, and a sealed dongle runs above ambient.",
        "- Y1 (Abracon ASE-40.000MHZ-L-C-T) is in short supply. A 4 MHz oscillator fits the same pads and "
        "gives the same 40 MHz through the PLL in U4; its standby current is not known.",
        "- Commercial-grade parts (U1, D2, F1, most passives): not AEC-Q qualified.",
        "- A CAN wire shorted to 24 V during a 48 V jump start would make D8 conduct continuously.",
        "- Battery reading is about +/-1 V without calibration.",
    ]),
    ("5. Not verified: check on the first boards", [
        "- Regulator stability, ripple, start-up, lockout thresholds, heat, EMC and transient immunity (ISO 7637-2 "
        "pulses if this is sold).",
        "- Y1 is running within 5 ms after OSC_EN goes high, both hot and cold. U4 power-up with no clock "
        "present.",
        "- OSC_EN idle level at Y1 pin 1: must stay below 1 V against the pull-up inside Y1 (value not published).",
        "- TX_INH high after every kind of reset: power-on, brown-out, watchdog, panic, software restart.",
        "- Capacitance of C3 under DC bias (estimated 2.4 to 2.8 uF at 28 V) and the pulse rating of R3.",
        "- The board is a 50 x 36 mm bench version: J1 is a 5-pin header, not the J1962 plug. It passes the "
        "layout rule check but has not been built. Footprints for U2, L1 and L2 were drawn from the datasheets "
        "and need checking against real parts, as do the Y1 pads.",
        "- Stock: LCSC showed none of the 100 nF 0603 (C14663) or the 10 uF 0805 (C95841). JLCPCB assembly "
        "stock was not confirmed.",
        "- J2 / J3 with the real tools (J3 needs an adapter cable to an ESP-Prog).",
        "- SPI_SCK at U4 on a scope: overshoot and ringing with the chosen drive strength (tracks are 17 to "
        "29 mm, unterminated).",
        "- Board rules: battery-side copper and the CANH / CANL wires keep 0.4 mm from everything else. The "
        "0.4 mm figure was chosen for this design and has not been checked against a named standard (IPC-2221 "
        "or a vehicle maker's rule). CAN path has no vias. D8 has its ground via in the pad.",
        "- Converter grounding follows LM5163 datasheet 7.4.1: input and output capacitors, GND pin and thermal "
        "pad share one top-layer ground island that meets the ground plane only at the eight vias under U1; "
        "feedback, on-time and enable grounds go to the plane on their own vias. Checked by rule, not measured.",
    ]),
    ("6. What firmware must do", [
        "- Keep Wi-Fi off. Enable the brown-out detector at its highest level.",
        "- CAN start-up with TX_INH still high: OSC_EN high, wait 5 ms, wake U4, wait for OSCRDY, abort (ABAT), "
        "request Configuration mode (with a time-out), SPI RESET, configure, STB low, wait 30 us, then TX_INH "
        "low and Normal mode.",
        "- Drive TX_INH high before any deliberate restart. Never apply GPIO hold to IO33 while it is low.",
        "- Burn the flash-voltage eFuse once (espefuse.py set_flash_voltage 3.3V) so IO12 stops being a strap.",
        "- Sleep on bus silence and on low battery. For the lowest drain: U4 in Low Power Mode, OSC_EN low, "
        "internal pulls on IO4 and IO10 off.",
        "- Battery sense: 6 dB ADC attenuation; add the D1 drop.",
        "- SPI: slow until the U4 clock runs, then 10 to 16 MHz with a 20 ns input delay.",
        "- SPI edges: there are no series resistors, so set the drive strength of IO18 (SCK) and IO23 (MOSI) to "
        "the lowest setting that still works (default is 20 mA).",
    ]),
    ("7. Decisions", [
        "Decided: Bluetooth Classic SPP (BLE also available); fuse F1 stays; TVS stays the MDD part; input EMI "
        "filter fitted; 40 MHz oscillator (Abracon ASE) in place of the crystal; 4-layer board with inner ground plane; "
        "no series resistors in the SPI lines (17 MHz, tracks under 30 mm; drive strength set in firmware); SPI pull "
        "resistors stay.",
        "Still open: the J1962 plug; sleep and wake strategy; automotive-grade parts; K-line "
        "support (not fitted).",
    ]),
]
