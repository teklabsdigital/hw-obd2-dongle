"""Text of the overview sheet (page 2 of the schematic): what the parts do and start-up timing.

gen_obd.py imports this and writes overview.kicad_sch from it.  Same format as qc_report.py:
each section is (heading, [paragraphs]).  Do not use double quotes in the text.

Designators are those of the generated schematic; check them against the BOM after any
change that adds or removes parts.
"""

TITLE = "Overview: how the Bluetooth OBD-II dongle works"
SUBTITLE = ("A plain-English guide to the schematic on page 1. Timings are datasheet values, not measurements: "
            "nothing here has been simulated or bench-tested. Page 3 is the quality-control report.")

SECTIONS = [
    ("1. What it is", [
        "A small dongle that plugs into the OBD-II (J1962) socket of a car or truck and links the vehicle CAN bus "
        "to a phone app over Bluetooth. It appears to the app as a Bluetooth serial port (Classic SPP); BLE is "
        "also available in firmware.",
        "Vehicle side: CAN and CAN FD only (ISO 15765-4, the standard on cars since 2008). The older K-line "
        "protocols (ISO 9141-2, ISO 14230-4) are not fitted.",
        "Power comes from pin 16 of the socket, which is live even with the ignition off, on 12 V and 24 V "
        "vehicles. The dongle must therefore sleep when the bus is quiet.",
    ]),
    ("2. Signal path in one line", [
        "Power: J1 pin 16 > fuse F1 > TVS D2 > diode D1 > filter L2 / C2 / R3 > regulator U1 > +3V3.",
        "Data: J1 pins 6 / 14 > ESD diode D8 > transceiver U5 > CAN controller U4 > SPI > ESP32 U2 > Bluetooth.",
    ]),
    ("3. Key components", [
        "J1: OBD-II connection. On this bench board it is a 5-pin 2.54 mm header carrying J1962 pins 16, 4, 5, "
        "14 and 6. Pin 16 battery, pins 4 and 5 ground, pin 6 CAN-H, pin 14 CAN-L.",
        "F1: 2 A one-time fuse. Disconnects the dongle if something inside it shorts.",
        "D2: 58 V TVS diode. Clamps voltage spikes in both directions, ahead of everything else.",
        "D1: series diode. Blocks reverse battery; nothing behind it ever sees a negative voltage.",
        "L2, C2, R3: input filter. Keeps the 700 kHz regulator noise off the vehicle wiring. R3 (1 ohm) also "
        "limits the inrush current at plug-in and damps ringing.",
        "U1 (LM5163) with L1: step-down regulator, 6 to 100 V in, 3.3 V out at up to 0.5 A. R4 / R5 / R6 set the "
        "under-voltage lockout: on above about 7.8 V, off below about 6.6 V.",
        "R1 / R2: divider that lets the ESP32 measure battery voltage.",
        "U3 (TLV803S): reset supervisor. Holds the ESP32 in reset until +3V3 is good, and again if it sags.",
        "U2 (ESP32-MINI-1-H4): the microcontroller and Bluetooth radio, with a built-in antenna. Runs the "
        "firmware that translates between the app and the CAN bus.",
        "U4 (MCP2518FD): CAN FD controller. Builds and checks CAN frames; the ESP32 talks to it over SPI.",
        "Y1: 40 MHz clock for U4. A packaged oscillator with a standby pin, in place of a bare crystal. It is off "
        "until firmware drives OSC_EN high.",
        "U5 (TCAN3414): CAN transceiver. Converts logic levels to and from the two-wire bus; its bus pins survive "
        "shorts to +/-58 V. In standby it only listens, and flags bus traffic so the ESP32 can wake up.",
        "U6 (OR gate): transmit lock. While TX_INH is high, nothing can reach the transmit pin of U5, so the "
        "dongle cannot disturb the vehicle bus. TX_INH is pulled high by a resistor.",
        "D8: ESD protection on CAN-H and CAN-L, right at the connector.",
        "D3 to D6: status LEDs. PAIR button: Bluetooth pairing. There are no reset or boot buttons: a programmer "
        "on J2 / J3 drives EN and IO0 for reset and firmware download.",
        "J2 / J3: JTAG and serial headers for programming and debugging (1.27 mm through-hole).",
    ]),
    ("4. Why the vehicle bus is safe", [
        "Every control pin of U4, U5 and U6 has a pull-up or pull-down resistor, so their state is fixed before "
        "the ESP32 runs: U6 output high (bus idle), U5 in standby with its driver off, U4 in Configuration mode "
        "(off the bus) with its clock stopped.",
        "The dongle can only transmit after firmware deliberately pulls TX_INH low. If firmware ever held the "
        "transmit line active by mistake, U5 cuts the driver off by itself after 1.2 to 4 ms.",
        "There is no 120 ohm termination: the dongle is a short stub on a bus that is already terminated.",
    ]),
    ("5. Start-up timing, from plug-in", [
        "0 ms: plug in. The input capacitors charge through R3 in well under a millisecond.",
        "VIN above about 7.8 V: U1 starts and ramps +3V3 up over about 3 ms (1.75 to 4.75 ms).",
        "+3V3 above about 2.5 V: U4 and U5 come out of their own power-on resets, into Configuration mode and "
        "standby. The bus pins are high-impedance below that.",
        "+3V3 above 2.93 V: U3 starts its delay and releases the ESP32 reset 200 ms later (120 to 280 ms).",
        "About 0.2 s: the ESP32 boot ROM reads the strapping pins (IO0 high, IO2 low, IO12 low, IO15 high, IO5 "
        "high) and loads the firmware. This takes a few hundred milliseconds and depends on the firmware build.",
        "Firmware CAN start-up, TX_INH still high: OSC_EN high, wait 5 ms for Y1, up to 3 ms for U4 to accept "
        "the clock, reset and configure U4 over SPI, CAN_STB low, wait 30 microseconds, then TX_INH low.",
        "Roughly 0.5 to 1 s after plug-in: on the bus and visible over Bluetooth. This total is an estimate.",
    ]),
    ("6. Sleep, wake and unplug", [
        "Sleep: when the bus goes quiet or the battery is low, firmware stops the clock, puts U5 in standby and "
        "the ESP32 in deep sleep. Estimated drain is about 60 microamps (up to about 100).",
        "Wake: bus traffic makes U5 pull CAN_RX low, which wakes the ESP32 (pin I37). The PAIR button wakes it "
        "too. The ESP32 then boots as above, without the 200 ms supervisor delay.",
        "Cold crank or a supply dip: below about 6.6 V at VIN the regulator stops and the dongle restarts when "
        "the voltage returns. There is no ride-through.",
        "Unplug: +3V3 falls, U3 resets the ESP32 at about 2.93 V, TX_INH goes high and U5 releases the bus.",
    ]),
    ("7. What firmware must do", [
        "Keep Wi-Fi off (the regulator is sized for Bluetooth only). Enable the ESP32 brown-out detector.",
        "Follow the CAN start-up order in section 5, and drive TX_INH high before any deliberate restart.",
        "Sleep on bus silence and on low battery, so a parked vehicle is not drained.",
        "The full list is in section 6 of the quality-control report (page 3).",
    ]),
]
