# Datasheets

This folder holds the manufacturer datasheets used to design and review the dongle. Each PDF has a plain-text extract (`.txt`) next to it. The extracts let people and AI tools search the datasheets with ordinary text tools.

## Notice

- **The PDFs and their `.txt` extracts are the property of the manufacturers.** This project claims no copyright or other intellectual-property rights in them.
- **They are not covered by this repository's licences** (MIT, CERN-OHL-P v2 and CC BY 4.0). This README itself is under CC BY 4.0.
- They are included **for reference only**, so that readers and AI tools do not need to download them again.
- They may be out of date. **Always check the manufacturer's website for the current revision.**
- If you hold the rights to a file here and want it removed, please open an issue in this repository.

## Files

Files are named `<designator>_<part>`. Designators are those of the current schematic.

| File (`.pdf` and `.txt`) | Part | Manufacturer | Used for |
|---|---|---|---|
| `C2_GCJ21BC72A105KE02` | GCJ21BC72A105KE02L, 1 uF 100 V 0805 capacitor | Murata | C2 |
| `C3_GCJ32DC72A475KE01` | GCJ32DC72A475KE01L, 4.7 uF 100 V 1210 capacitor | Murata | C3 |
| `C4_GCJ188R72A104KA01` | GCJ188R72A104KA01D, 100 nF 100 V 0603 capacitor | Murata | C4 |
| `C12_CL21B106KOQNNNE` | CL21B106KOQNNNE, 10 uF 0805 capacitor | Samsung Electro-Mechanics | C12 |
| `D1_S1M` | S1M rectifier diode | onsemi | D1 |
| `D2_SMDJ58CA_MDD` | SMDJ58CA TVS diode | MDD | D2 |
| `D3_LED_red_LTST-C191KRKT` | LTST-C191KRKT red LED | Lite-On | D3 |
| `D4_LED_yellow_LTST-C191KSKT` | LTST-C191KSKT yellow LED | Lite-On | D4 |
| `D5_LED_blue_APT1608LVBC-D` | APT1608LVBC/D blue LED | Kingbright | D5 |
| `D6_LED_green_LTST-C191KGKT` | LTST-C191KGKT green LED | Lite-On | D6 |
| `D8_PESD2CANFD36UT-Q` | PESD2CANFD36UT-QR CAN ESD protection | Nexperia | D8 |
| `F1_SF-1206S200W-2` | SF-1206S200W-2 fuse, 2 A | Bourns | F1 |
| `L1_TMPC0402HP-220MG` | TMPC0402HP-220MG-Z02 power inductor, 22 uH | TAI-TECH | L1 |
| `L2_LQH3NPN4R7MJRL` | LQH3NPN4R7MJRL inductor, 4.7 uH | Murata | L2 |
| `R3_CRCW1206-HP` | CRCW1206-HP pulse-proof resistor series (CRCW12061R00FKEAHP) | Vishay | R3 |
| `U1_LM5163` | LM5163 regulator (for a buck converter) | Texas Instruments | U1 |
| `U2_ESP32-MINI-1` | ESP32-MINI-1 module | Espressif | U2 |
| `U2_ESP32_chip` | ESP32 chip, the processor inside the module | Espressif | U2 |
| `U3_TLV803S` | TLV803S reset supervisor | Texas Instruments | U3 |
| `U4_MCP2518FD` | MCP2518FD CAN FD controller | Microchip | U4 |
| `U5_TCAN3414` | TCAN3414 CAN FD transceiver | Texas Instruments | U5 |
| `U6_SN74LVC1G32` | SN74LVC1G32 OR gate | Texas Instruments | U6 |
| `Y1_Abracon_ASE` | ASE series 3.3 V oscillator (ASE-40.000MHZ-L-C-T) | Abracon | Y1 |

## How the text extracts were made

The PDFs were downloaded from the manufacturer's website. Where a manufacturer refused automated downloads, they came from the datasheet link on the LCSC part page.

The text was extracted on macOS with `tools/pdftext.swift`, a short script that uses Apple's PDFKit:

```sh
swift tools/pdftext.swift datasheets/U1_LM5163.pdf datasheets/U1_LM5163.txt
```

Each page starts with a line such as `===== page 3 =====`. The extracts have limits:

- Tables come out as loose text. Check important numbers against the PDF.
- Graphs, drawings and land-pattern figures are lost. For those, render the page as an image: `swift tools/pdfpage.swift <file.pdf> <page> <out.png> [scale]`.
- Derating, pulse-rating and DC-bias curves were not read during the design. The QC report (page 3 of the schematic) lists this as a limit.

## Current parts with no datasheet here

No datasheet in this folder was used for these parts. Their BOM links point to the manufacturer or to the supplier's part page.

| Designators | Part | Manufacturer |
|---|---|---|
| C1, C11, C13 to C20 | CC0603KRX7R9BB104, 100 nF 0603 | Yageo |
| C5, C7 | CC0603KRX7R9BB102, 1 nF 0603 | Yageo |
| C6 | CC0603JRNPO9BN222, 2.2 nF C0G 0603 | Yageo |
| C8 | CC0603JRNPO9BN221, 220 pF C0G 0603 | Yageo |
| C9, C10 | CL32B226KOJVPNE, 22 uF 1210 | Samsung Electro-Mechanics |
| D7 | BAT54HT1G Schottky diode | onsemi |
| R1 to R42 except R3 | RC0603 / RC1206 / AC1206 thick-film resistors | Yageo |
| J1 | 09911 OBD-II connector (listed; the bench board fits a 5-pin header instead) | SparkFun |
| J2 | FTSH-105-01-L-D-K, 10-pin 1.27 mm header | Samtec |
| J3 | M52-040023V0545, 5-pin 1.27 mm header | Harwin |
| SW1 | PTS810SJG250SMTRLFS push button | C&K |
| D2 alternate | 3.0SMCJ58CA TVS (named in the QC report as a drop-in alternate) | Littelfuse |
