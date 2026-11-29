# Datasheets

This folder holds the manufacturer datasheets used to design and review the dongle. Each PDF has a plain-text extract (`.txt`) next to it. The extracts let people and AI tools search the datasheets with ordinary text tools.

## Notice

- **The PDFs and their `.txt` extracts are the property of the manufacturers.** This project claims no copyright or other intellectual-property rights in them.
- **They are not covered by this repository's licences** (MIT, CERN-OHL-P v2 and CC BY 4.0). This README itself is under CC BY 4.0.
- They are included **for reference only**, so that readers and AI tools do not need to download them again.
- They may be out of date. **Always check the manufacturer's website for the current revision.**
- If you hold the rights to a file here and want it removed, please open an issue in this repository.

## Files

Files are named `<designator>_<part>` or `<role>_<part>`. The prefix is the designator or role the part had when the file was saved; parts have been renumbered since. The column "Present designators" gives the designators of the current schematic (BOM `hardware/obd2_dongle_bom.csv`, BR-02-78). Datasheets of parts that left the design with the first board (ESP32-MINI-1 module and chip, MCP2518FD, SN74LVC1G32, Abracon oscillator, Bourns SF-1206 fuse, Murata LQH3NPN inductor, BAT54HT1G) were removed (DC-225); all but the BAT54HT1G are in the repository at tag `v1-esp32-mini`.

| File (`.pdf` and `.txt`) | Part | Manufacturer | Present designators |
|---|---|---|---|
| `C2_GCJ21BC72A105KE02` | GCJ21BC72A105KE02L, 1 uF 100 V 0805 capacitor | Murata | C2 |
| `C3_GCJ32DC72A475KE01` | GCJ32DC72A475KE01L, 4.7 uF 100 V 1210 capacitor | Murata | C3 |
| `C4_GCJ188R72A104KA01` | GCJ188R72A104KA01D, 100 nF 100 V 0603 capacitor | Murata | C4 |
| `C12_CL21B106KOQNNNE` | CL21B106KOQNNNE, 10 uF 0805 capacitor | Samsung Electro-Mechanics | C24, C25, C35 |
| `D1_S1M` | S1M rectifier diode | onsemi | D1 |
| `D2_SMDJ58CA_MDD` | SMDJ58CA TVS diode | MDD | D2 |
| `D3_LED_red_LTST-C191KRKT` | LTST-C191KRKT red LED | Lite-On | D3 |
| `D4_LED_yellow_LTST-C191KSKT` | LTST-C191KSKT yellow LED | Lite-On | D4 |
| `D5_LED_blue_APT1608LVBC-D` | APT1608LVBC/D blue LED | Kingbright | D5 |
| `D6_LED_green_LTST-C191KGKT` | LTST-C191KGKT green LED | Lite-On | D6 |
| `D8_PESD2CANFD36UT-Q` | PESD2CANFD36UT-QR CAN ESD protection | Nexperia | D8 |
| `L1_TMPC0402HP-220MG` | TMPC0402HP-220MG-Z02 power inductor, 22 uH | TAI-TECH | L1 |
| `R3_CRCW1206-HP` | CRCW1206-HP pulse-proof resistor series (CRCW12061R00FKEAHP) | Vishay | R3 |
| `U1_LM5163` | LM5163 regulator (for a buck converter) | Texas Instruments | U1 |
| `U3_TLV803S` | TLV803S reset supervisor | Texas Instruments | U3 |
| `U5_TCAN3414` | TCAN3414 CAN FD transceiver | Texas Instruments | U5 |

The files above by full name (source URL, revision and fetch date were not recorded when they were saved, before 2026-11-23): `C2_GCJ21BC72A105KE02.pdf`, `C3_GCJ32DC72A475KE01.pdf`, `C4_GCJ188R72A104KA01.pdf`, `C12_CL21B106KOQNNNE.pdf`, `D1_S1M.pdf`, `D2_SMDJ58CA_MDD.pdf`, `D3_LED_red_LTST-C191KRKT.pdf`, `D4_LED_yellow_LTST-C191KSKT.pdf`, `D5_LED_blue_APT1608LVBC-D.pdf`, `D6_LED_green_LTST-C191KGKT.pdf`, `D8_PESD2CANFD36UT-Q.pdf`, `L1_TMPC0402HP-220MG.pdf`, `R3_CRCW1206-HP.pdf`, `U1_LM5163.pdf`, `U3_TLV803S.pdf`, `U5_TCAN3414.pdf`, each with its `.txt`.

Present designators of the files in the sections below (the sections keep the text written when each file was saved):

| File | Present designators |
|---|---|
| `U2_ESP32-C5*` (datasheet, guidelines, manual, errata, PCN, land pattern, packaging, checklist, module and reference-design files, DevKitC schematic) | U2; the printed antenna AE1 (`U2_ESP32-C5-MINI-1_antenna.txt`) |
| `F1alt_0680L_Bel` | F1 (0680L1000-05) |
| `L2alt_LQH3NPZ4R7MMEL` | L2 |
| `Xtal48_YXC_X322548MSB4SI` | Y1 |
| `Lxtal_TDK_MLG1005S` | L4 |
| `Lrf_Murata_LQG15HS` | L3, L5 |
| `Crf_Murata_GJM1555C1H1R0WB01` | C27 (1.0 pF); the series sheet for C26, C37, C38, C39, C40, C42, C43 |
| `Cbulk_Murata_C02E_GRM-catalog.txt` | C21 (GRM32EC72A106KE05L) |
| `C9_CL32B226KOJVPNE_product-page.txt`, `C9_CL32B226KOJVPNE_DC-bias.txt` | C9, C10, C22 |
| `C_Yageo_CC_X7R-general-purpose` | C28, C29, C32 |
| `C_Yageo_CC_NP0-general-purpose` | C6, C8 |
| `R_Yageo_RC_L-series` | R1, R4, R5, R6, R49 |
| `R_Yageo_AC-series` | R10 |
| `R50_0R_0805W8F0000T5E` | R50; the same UNI-ROYAL series sheet covers the 0402 resistors (part numbers not checked one by one) |
| `D12_PMEG10010ELR` | D12 |
| `ANT-ESD_TPD1E0B04` | D9 (not fitted) |
| `USB-ESD_TPD2E2U06` | D10 (not fitted) |
| `USB-header_Harwin_M52-040023VXX45` | J3, J4 |
| `Hdr8RA_XFCN_PZ254R-11-XX` | J1 |
| `SW1_PTS810` | SW1 |
| `U1_*` application notes, EVM guide, PowerPAD and thermal documents | U1 |
| `U5_CAN-physical-layer-requirements_SLLA270` | U5 |
| `U1alt_*`, `F1alt_0679L_Bel`, `L2alt_LQH3NPZ4R7MJRL`, `L2rej_*`, `Ux_*`, `Osc48_*`, `Cbulk_Nichicon_UCZ`, `Xtal48_Kyocera_CX3225SB` | none: candidates not chosen, kept as the record of the choice |
| `LoadDump_*`, `JLCPCB_*`, `SAE_J1962_*`, `ISO15765-4_2005` (not committed), stock and price files | none: reference |

## Files added for the chip change (BR-02-01, fetched 2026-11-27)

Each PDF has a `.txt` extract beside it made with `tools/pdftext.swift`. Pages and characters are the script's counts. Designators in this section are those of the first board's schematic; the present ones are in the table at the top.

- `U2_ESP32-C5.pdf`: ESP32-C5 Series Datasheet, for ESP32-C5HF4 (MPN ESP32-C5HF4-V1.2, chip revision v1.2). Espressif. Version v1.5, 2026-09-03; no newer version known. Source: maker. URL https://documentation.espressif.com/esp32-c5_datasheet_en.pdf. Fetched 2026-11-27. 96 pages, 146575 characters. Same bytes as the copy BR-01-03 used.
- `U2_ESP32-C5_hardware-design-guidelines.pdf`: ESP32-C5 Hardware Design Guidelines (schematic checklist, PCB layout, download guidelines). Espressif. Version v1.4, 2025-12-09 (document built as release "master"). Source: maker. URL https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c5/esp-hardware-design-guidelines-en-master-esp32c5.pdf. Fetched 2026-11-27. 32 pages, 54171 characters. Delegated by the datasheet ("Related Documentation"). Many pages are figures (reference schematic, layouts, stack-up): read them from renders.
- `U2_ESP32-C5_technical-reference-manual.pdf`: ESP32-C5 Technical Reference Manual, whole file (chapter 9 Reset and Clock from printed page 383; chapter 38 CAN FD from printed page 1380). Espressif. Version 1.1, 2026-04-24. Source: maker. URL https://www.espressif.com/sites/default/files/documentation/esp32-c5_technical_reference_manual_en.pdf (redirects to documentation.espressif.com). Fetched 2026-11-27. 1746 pages, 2560907 characters, 14.6 MB.
- `U2_ESP32-C5_errata.pdf`: ESP32-C5 Series SoC Errata. Espressif. Version v1.2, 2026-06-12. Source: maker. URL https://docs.espressif.com/projects/esp-chip-errata/en/latest/esp32c5/esp-chip-errata-en-master-esp32c5.pdf. Fetched 2026-11-27. 13 pages, 13569 characters.
- `U2_ESP32-C5_PCN20251201.pdf`: PCN20251201 "Upgrade of ESP32-C5 Series Products" (chip revision v1.0 to v1.2; new ESP32-C5HF4 pin layout). Espressif, form ESP-07-2-007-03/V1.5, issued 2026-02-27, change date 2026-04-30. Chinese and English in one file; all pages extracted. Source: maker. URL https://www.espressif.com/sites/default/files/pcn_downloads/PCN20251201_Upgrade_of_ESP32-C5_Series_Products.pdf. Fetched 2026-11-27. 12 pages, 17070 characters. The PCN list (https://www.espressif.com/en/support/documents/pcns?keys=ESP32-C5, read 2026-11-27) shows one other ESP32-C5 notice, PCN20260203 (ESP32-C5-WROOM-1U BOM): referenced, not fetched.
- `U2_ESP32-C5-MINI-1_module-datasheet.pdf`: ESP32-C5-MINI-1 & MINI-1U module datasheet (the maker's module with the ESP32-C5HF4 and a PCB antenna; used as a reference for the bare-chip design). Espressif. Version v1.4, 2026-09-14. Source: maker. URL https://documentation.espressif.com/esp32-c5-mini-1_mini-1u_datasheet_en.pdf. Fetched 2026-11-27. 64 pages, 96509 characters. Referenced by the design guidelines, section 1.6.1.
- `U2_ESP32-C5-MINI-1_ref-schematic.pdf` and `U2_ESP32-C5-MINI-1_ref-pcb.pdf`: the two PDFs from the module reference design zip (SCH_ESP32-C5-MINI-1-N4_V1.3_20251203, PCB_ESP32-C5-MINI-1_V1.3_20251201). Espressif. V1.3, 2025-12-03 and 2025-12-01. Source: maker. URL https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c5/_downloads/e383ae27c25c157749dfbec1eb776e2b/esp32-c5-mini-1-n4_reference_design.zip. Fetched 2026-11-27. Schematic 2 pages, 2620 characters; PCB 7 pages, 7256 characters (labels only: read both from renders). The zip's OrCAD, PADS, Gerber and BOM files were not kept by BR-02-01; BR-02-11 keeps the whole zip (below). The schematic shows pins 26 to 32 of the ESP32-C5HF4 as NC, the v1.2 pin layout.
- `U2_ESP32-C5-DevKitC-1_schematic.pdf`: ESP32-C5-DevKitC-1 schematic, V1.2, 2025-02-11 (a module board; for power, reset and boot circuits). Espressif. Source: maker. URL https://dl.espressif.com/dl/schematics/SCH_ESP32-C5-DevkitC-1_V1.2_20250211.pdf. Fetched 2026-11-27. 2 pages, 3874 characters. Its PCB and dimension PDFs are referenced, not fetched.
- `ISO15765-4_2005.pdf`: not committed (DC-165), and nor is its extract `ISO15765-4_2005.txt`; both are in `.gitignore`. On another computer, fetch the PDF again from the URL below and make the extract with `swift tools/pdftext.swift`. ISO 15765-4:2005, first edition 2005-01-15, Road vehicles, Diagnostics on CAN, Part 4. ISO. Not the current edition (ISO 15765-4:2021 exists, paywalled). Source: another legitimate host, the public copy incorporated by reference in US law and marked "Edict of government". URL https://law.resource.org/pub/us/cfr/ibr/inc/iso/iso.15765-4.2005.pdf. Fetched 2026-11-27 (same bytes as BR-01-03's copy of 2026-11-26). 28 pages, 54926 characters. Figure 9 and Table 14 (a.c. termination) are on PDF page 25; Figure 9 is a drawing, read it from a render.
- `R_Yageo_RC_L-series.pdf`: Yageo RC_L series thick-film chip resistors (RC0603, RC1206), product specification V.12, 2022-08-02. Source: distributor, LCSC's datasheet link for C98220; not confirmed latest. URL https://datasheet.lcsc.com/datasheet/pdf/b426be3ce22c6de3e0c3a2248e49159e.pdf?productCode=C98220. Fetched 2026-11-27. 11 pages, 19605 characters. Designators of the first board: R1 to R42 except R3 and R10.
- `R_Yageo_AC-series.pdf`: Yageo AC series automotive thick-film chip resistors (AC1206), product specification V.11, 2023-11-17. Source: distributor, LCSC link for C229316; not confirmed latest. URL https://datasheet.lcsc.com/datasheet/pdf/3511efb0564cb1711d9237ab09d6e97b.pdf?productCode=C229316. Fetched 2026-11-27. 13 pages, 20002 characters. Designator R10 (first board and present).
- `C_Yageo_CC_X7R-general-purpose.pdf`: Yageo CC series general purpose and high capacitance X7R MLCC, product specification V.26, 2024-11-19. Source: distributor, LCSC link for C14663; not confirmed latest. URL https://datasheet.lcsc.com/datasheet/pdf/23ccee80ee542e7cf156a772bb589942.pdf?productCode=C14663. Fetched 2026-11-27. 29 pages, 39740 characters. Designators of the first board: C1, C5, C7, C11, C13 to C20.
- `C_Yageo_CC_NP0-general-purpose.pdf`: Yageo CC series general purpose NP0 MLCC, product specification V.21 (cover 2025-03-14, page footers May 14, 2025). Source: distributor, LCSC link for C107043; not confirmed latest. URL https://datasheet.lcsc.com/datasheet/pdf/4eca2bb4b507f1633db47e922d632b95.pdf?productCode=C107043. Fetched 2026-11-27. 23 pages, 38237 characters. Designators of the first board: C6, C8.
- `C9_CL32B226KOJVPNE_product-page.txt`: text of the maker's product page for CL32B226KOJVPNE (22 uF, X7R, 16 V, 1210). Samsung Electro-Mechanics. Source: maker. URL https://product.samsungsem.com/mlcc/CL32B226KOJVPN.do. Fetched 2026-11-27. The page makes its PDF only through a script, so no PDF; LCSC's link for C472858 gave a 2015 general catalogue that does not name the part, which was not kept. Designators of the first board: C9, C10.
- JLCPCB pages, saved as text (each file starts with its URL and fetch date; HTML tags removed). Source: maker. Fetched 2026-11-27. Read for the board's fab limits.
  - `JLCPCB_pcb-capabilities.txt`: https://jlcpcb.com/capabilities/pcb-capabilities
  - `JLCPCB_impedance-stackups.txt`: https://jlcpcb.com/impedance (holds only the 1.6 mm 4- and 6-layer stack-ups; the 1.0 mm tables are loaded by the page's script and are not in it)
  - `JLCPCB_pcba-capabilities.txt`: https://jlcpcb.com/capabilities/pcb-assembly-capabilities (the Layer column of the Economic PCBA table is not in the served page)
  - `JLCPCB_laminated-structures.txt`: https://jlcpcb.com/help/article/multi-layer-pcb-standard-laminated-structures (page last updated 2026-11-16; its stack-up illustrations are images, not kept)
- `JLCPCB_controlled-impedance-stackup.pdf`: JLCPCB "Multilayer high precision PCB's with impedance control" page, printed to PDF in a browser with the 4-layer table set to 1.0mm, 1oz outer, 0.5oz inner and the 6-layer table at 1.6mm, 1oz, 0.5oz. JLCPCB. No version or date on the page. Source: saved from jlcpcb.com/impedance by the user, 2026-11-27 (DC-075; renamed from the browser's file name by BR-02-06). 2 pages, 18915 characters (`tools/pdftext.swift`); page 1 is one tall page holding all tables. The extract keeps the values but drops the table columns and turns "7628*1" into "76281" and the hyphen in the names into a special character: read the tables from a render. Read for the board's fab limits (the 1.0 mm 4-layer rows).

## Files added by BR-02-11 (fetched 2026-11-27, DC-087 and DC-088)

- `U2_ESP32-C5_land-pattern.asc`: the ESP32-C5 recommended land pattern, the "source file (asc)" that ESP32-C5 Series Datasheet v1.5 section 7 (PDF page 88) links to. Espressif. PADS PowerPCB V9.3 ASCII text, one decal QFN48_0P4_6_E4P7; no version or date in the file. Source: maker. URL https://www.espressif.com/sites/default/files/chips-dxf/ESP32-C5.asc. Fetched 2026-11-27. 196108 bytes, sha256 d1e386f6...0b4 (full hash in the `.txt`). The datasheet suggests Autodesk Viewer to view it; no viewer is installed here. Its `.txt` is not a copy: it is the decal printed in mm by a script, with the worker's reading of each piece above the line.
- `U2_ESP32-C5_chip-packaging-information.pdf`: ESP32-C5 Series Packaging Information ("Espressif Product Packaging Information": chip marking, tape and reel, dry packing, MSL 3, floor life 168 h, bake; module packaging in chapter 2). Espressif. Release "master", no version number or date on the pages; PDF created 2026-11-26. Source: maker. URL https://docs.espressif.com/projects/esp-packaging/en/latest/esp32c5/esp-packaging-en-master-esp32c5.pdf, the PDF link of https://docs.espressif.com/projects/esp-packaging/en/latest/esp32c5/index.html. The link printed in the datasheet, https://docs.espressif.com/projects/esp-packaging/en/latest/esp32c5/00-index/index_chip.html, gave HTTP 404 on 2026-11-27. Fetched 2026-11-27. 19 pages, 17709 characters. Holds no reflow profile and no stencil guidance. Pages not rendered.
- `U2_ESP32-C5-MINI-1_reference-design/`: folder holding `esp32-c5-mini-1-n4_reference_design.zip` as fetched, the ESP32-C5-MINI-1 reference design. Espressif, PCB V1.3 2025-12-01, schematic V1.3 2025-12-03. Source: maker. URL https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c5/_downloads/e383ae27c25c157749dfbec1eb776e2b/esp32-c5-mini-1-n4_reference_design.zip. Fetched 2026-11-27, 1417402 bytes, the same bytes as BR-02-01's copy of the same day. Members: OrCAD schematic (.DSN, binary), PADS board (.pcb binary and .asc text), Gerber and drill files (RS-274-X text, also as an inner zip), BOM (.xlsx), and the PDFs already saved above as `U2_ESP32-C5-MINI-1_ref-schematic.pdf` and `U2_ESP32-C5-MINI-1_ref-pcb.pdf`. The zip has no text extract; the antenna is extracted below.
- `U2_ESP32-C5-MINI-1_antenna.txt`: the printed antenna (decal DB-MINI-ANT-TYPEA2, reference ANT1) from the zip's PADS .asc board file, printed in mm by a script, with the copper edge checked against the zip's top-layer Gerber. How it was made is at the top of the file.
- `JLCPCB_calculator_JLC04101H-7628_50ohm.png`: screenshot of jlcpcb.com/pcb-impedance-calculator given by the user, 2026-11-27 (DC-094). Stack-up JLC04101H-7628, 50 ohm single-ended (non coplanar) on L1 over L2. Its `.txt` holds every value read from it. An earlier run, superseded by `JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm` (2026-11-29).
- `JLCPCB_order-form_stackup-dialog_1.0mm.png`: screenshot of the JLCPCB order form's "Layer Stackup" dialog (4 layers, 1.0 mm, 1 oz outer, 0.5 oz inner, JLC04101H-7628 selected) given by the user, 2026-11-27 (DC-094). Its `.txt` holds every value read from it and the comparison of its thirteen names with the saved page and the calculator. Read for the board's fab limits.

## Files added by BR-02-14 (fetched 2026-11-27, DC-089 to DC-091)

Each PDF has a `.txt` extract beside it made with `tools/pdftext.swift`; pages and characters are the script's counts. Literature numbers were taken from the link targets inside `U1_LM5163.pdf` (SNVSBB3A), not from memory. All TI files: source maker, fetched with curl (no browser identity). "Newer revision": none known on 2026-11-27 (each link resolved to the revision named).

Possible replacements for U1 (`U1alt_`), not chosen:

- `U1alt_LM5164.pdf`: LM5164 100V Input, 1A Synchronous Buck DC/DC Converter With Ultra-low IQ, SNVSAU4D, revised February 2026. Texas Instruments. URL https://www.ti.com/lit/ds/symlink/lm5164.pdf. 38 pages, 75862 characters.
- `U1alt_LM5164-Q1.pdf`: LM5164-Q1 (AEC-Q100 grade 1), SNVSB51C, revised December 2025. Texas Instruments. URL https://www.ti.com/lit/ds/symlink/lm5164-q1.pdf. 41 pages, 74943 characters.
- `U1alt_LM5012.pdf`: LM5012 100-V Input, 2.5-A Non-Synchronous Buck DC/DC Converter With Ultra-low IQ, SNVSCA9, October 2022. Texas Instruments. URL https://www.ti.com/lit/ds/symlink/lm5012.pdf. 39 pages, 75177 characters. Holds a device comparison table of the LM5163-Q1, LM5164-Q1, LM5012(-Q1) and LM5013(-Q1) (p3).
- `U1alt_LM5013.pdf`: LM5013 100-V Input, 3.5-A Non-Synchronous Buck DC/DC Converter with Ultra-Low IQ, SNVSCB3, October 2022. Texas Instruments. URL https://www.ti.com/lit/ds/symlink/lm5013.pdf. 38 pages, 74649 characters.
- Product pages saved as text (HTML tags removed by a script; each file starts with its URL and fetch date): `U1_LM5163_product-page.txt` (https://www.ti.com/product/LM5163), `U1alt_LM5164_product-page.txt`, `U1alt_LM5164-Q1_product-page.txt`, `U1alt_LM5163-Q1_product-page.txt`, `U1alt_LM5012_product-page.txt`, `U1alt_LM5013_product-page.txt` (https://www.ti.com/product/<part>). They hold the status (all ACTIVE) and TI's "Similar products" lines (pin-for-pin claims).

Documents the LM5163 datasheet delegates to (designator U1):

- `U1_LM5164-Q1EVM-041_users-guide_SNVU620A.pdf`: LM5164-Q1 EVM User Guide, SNVU620A, revised April 2019 (datasheet 7.1, 7.2.1, 8.2.1). URL https://www.ti.com/lit/pdf/SNVU620. 19 pages, 32429 characters. Layout figures on p11 and p12 are images: read them from renders.
- `U1_AN-1481_COT-ripple_SNVA166A.pdf`: AN-1481 Controlling Output Ripple and Achieving ESR Independence in Constant On-Time (COT) Regulator Designs, SNVA166A, revised April 2013 (datasheet 6.3.3). URL https://www.ti.com/lit/pdf/SNVA166. 10 pages, 25230 characters.
- `U1_AN-2162_conducted-EMI_SNVA489C.pdf`: AN-2162 Simple Success With Conducted EMI From DC-DC Converters, SNVA489C, revised April 2013. The datasheet cites it twice, as "Simple Success with Conducted EMI for DC-DC Converters Application Report" (7.3) and as "AN-2162" (8.2.1); both links go to SNVA489, so it is one document. URL https://www.ti.com/lit/pdf/SNVA489. 13 pages, 32141 characters.
- `U1_thermal-metrics_SPRA953D.pdf`: Semiconductor and IC Package Thermal Metrics, SPRA953D, revised March 2024 (datasheet 5.4 note 1). URL https://www.ti.com/lit/pdf/SPRA953. 15 pages, 41998 characters (PDFKit logged a graphics error; text complete as far as checked).
- `U1_PowerPAD_SLMA002H.pdf`: PowerPAD Thermally Enhanced Package, SLMA002H, revised July 2018 (datasheet package drawing notes, p34 and p35). URL https://www.ti.com/lit/pdf/slma002. 31 pages, 70999 characters (PDFKit logged a graphics error).
- `U1_PowerPAD-made-easy_SLMA004B.pdf`: PowerPAD Made Easy, application brief SLMA004B, no date on the pages (same datasheet notes). URL https://www.ti.com/lit/pdf/slma004. 3 pages, 7954 characters.

Capacitor DC-bias data:

- `C9_CL32B226KOJVPNE_DC-bias.txt`: the DC-bias series (101 points, 0 to 16 V, 25 C) that Samsung's product page https://product.samsungsem.com/mlcc/CL32B226KOJVPN.do embeds in its script, printed in full by a script with the capacitance at 3.3, 3.42, 3.6, 5, 12 and 16 V by linear interpolation. Samsung Electro-Mechanics. Source: maker. Fetched 2026-11-27. Designators C9, C10. The page's own PDF download works only through its script and was not saved.
- C3 (GCJ32DC72A475KE01L): no DC-bias data saved. Murata's product page (https://www.murata.com/en-us/products/productdetail?partno=GCJ32DC72A475KE01%23, redirects to pim.murata.com) draws the curve with its script only; the per-part specification PDF (https://pim.murata.com/asset/pim4/ceramicCapacitorSMD/GCJ32DC72A475KE01-01A-EN_PDF_CERAMICCAPACITORSMD, fetched 2026-11-27, not kept) shows only a generic example curve, not this part's.

JLCPCB pages, saved as text (each file starts with its URL and fetch date; HTML tags removed by a script). Source: maker. Fetched 2026-11-27. Read for the board's fab limits.

- `JLCPCB_via-in-pad-POFV-news.txt`: https://jlcpcb.com/news/free-via-in-pad-6-20-layer-pcbs-pofv (dated Nov 02, 2022): POFV free on 6 to 20 layers, charged on 4 layers; hole and diameter table.
- `JLCPCB_via-in-pad-POFV-guide.txt`: https://jlcpcb.com/help/article/via-in-pad-pofv-guide (last updated Oct 16, 2026): via-in-pad drill and pad sizes.
- `JLCPCB_impedance-calculator-guide.txt`: https://jlcpcb.com/help/article/user-guide-to-the-jlcpcb-impedance-calculator (last updated Nov 10, 2026): the calculator's assumptions.

Referenced, not fetched (BR-02-01): ESP32-C5-WROOM-1 module datasheet and its reference design; the ESP32-C5 advisories list; ESP Product Firmware Download Instructions; Espressif KiCad library; ESP-IDF guides; PCN20260203. LM5163 (U1): TI product page https://www.ti.com/product/LM5163 read 2026-11-27 lists no errata; the datasheet in this folder, SNVSBB3A, is the revision the page links. Simulation models: none looked for in this unit.

## Files added by BR-02-21 (fetched 2026-11-27)

Document the TCAN3414 datasheet delegates to (designator U5). The datasheet (SLLSFS8A, 8.2.2.1, p25) names it "the application report SLLA270: Controller Area Network Physical layer requirements"; the URL is the link target inside `U5_TCAN3414.pdf`.

- `U5_CAN-physical-layer-requirements_SLLA270.pdf`: Controller Area Network Physical Layer Requirements, application report SLLA270, January 2008 (no revision letter). Texas Instruments. Source: maker, fetched with curl (no browser identity). URL https://www.ti.com/lit/an/slla270/slla270.pdf. Fetched 2026-11-27: HTTP 200, application/pdf, 417948 bytes, SHA-256 10c315a683fa60954ba005d3392097a2e30cddcbf1eef10119a70d592b54ca81. Newer revision: none known on 2026-11-27 (https://www.ti.com/lit/an/slla270a/slla270a.pdf redirects to the same file, same size). 15 pages, 42054 characters (PDFKit logged a graphics error; text complete as far as checked against renders of p7, p9 and p13). Covers classical CAN up to 1 Mbit/s only; nothing on CAN FD.
- Documents SLLA270 names in turn, referenced, not fetched (none bears on the node's own board tracks): ISO 11898:1993 (paid standard); CiA DR 303-1 V1-3 (connector pinouts); ISO721 isolator datasheet SLLS629; Belden 3105A cable; TDK choke ZJYS81RS-2PL51(T)-G01.

## Files added by BR-02-23 (fetched 2026-11-27)

Candidate parts for a wake latch on the TCAN3414 RXD line (DC-121). None is chosen; designator `Ux` until one is. All four from the maker (Texas Instruments), fetched with curl (no browser identity), HTTP 200, application/pdf. Page counts are PDFKit's; PDFKit logged a graphics error on each, text checked against renders of the timing pages.

- `Ux_SN74LVC1G175.pdf`: SN74LVC1G175 Single D-Type Flip-Flop With Asynchronous Clear, SCES560H, March 2004, revised November 2026. URL https://www.ti.com/lit/ds/symlink/sn74lvc1g175.pdf. 2574896 bytes, 41 pages, SHA-256 460020f64fba5c3e69221476e8293d8ad0f279dea8e220e34ed6b1cdf5951877. The maker's current revision on 2026-11-27 (symlink URL).
- `Ux_SN74LVC1G74.pdf`: SN74LVC1G74 Single Positive-Edge-Triggered D-Type Flip-Flop With Clear and Preset, SCES794G, October 2009, revised September 2021. URL https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf. 1427201 bytes, 31 pages, SHA-256 e46a5a867fec742290000dca5ed3b291535f3c4418ef2ae267acc4ab51b26d8a. The maker's current revision on 2026-11-27 (symlink URL).
- `Ux_SN74LVC1G08.pdf`: SN74LVC1G08 Single 2-Input Positive-AND Gate, SCES217AA, April 1999, revised August 2026. URL https://www.ti.com/lit/ds/symlink/sn74lvc1g08.pdf. 2838569 bytes, 50 pages, SHA-256 ee55a40d4814fbc31dd28fe22e762465c70387553448af5223cd4e8c43abbfe9. The maker's current revision on 2026-11-27 (symlink URL).
- `Ux_SN74AUP1G74.pdf`: SN74AUP1G74 Low-Power Single Positive-Edge-Triggered D-Type Flip-Flop With Clear and Preset, SCES644D, March 2006, revised December 2015. URL https://www.ti.com/lit/ds/symlink/sn74aup1g74.pdf. 1056532 bytes, 38 pages, SHA-256 5506a216652e25b36590905a048c6dd8bd776d670103ac7708e72840fce5b7d0. The maker's current revision on 2026-11-27 (symlink URL).
- Documents these datasheets name, referenced, not fetched: SCBA004 Implications of Slow or Floating CMOS Inputs; CMOS Power Consumption and Cpd Calculation; Understanding Schmitt Triggers; Thermal Characteristics of SLL Packages.

## Files added by BR-02-33 (fetched 2026-11-27, DC-144)

Public pages on the fuse that feeds the OBD battery pin (pin 16), for the fault current against F1's interrupting rating. The excerpts of third-party web pages that BR-02-33 saved (two owner's-manual fuse tables, an owners' forum thread and a Wikipedia wire table) were removed for their licences (DC-225); the pages are referenced, not kept:

- Mazda CX-30 owner's manual, Fuse Panel Description: https://owners-manual.mazda.com/gen/en/cx-30/cx-30_8jr4eo20f/contents/07031602.html
- Toyota 2012 Camry owner's manual, page 380, on a third-party host: https://www.manualsdir.com/manuals/746425/toyota-2012-camry.html?page=380
- Owners' forum thread (not a maker source): https://www.corvetteforum.com/forums/c5-tech/4001427-no-power-to-the-obd2-port.html
- Wikipedia, American wire gauge (copper resistance per length): https://en.wikipedia.org/wiki/American_wire_gauge

Kept, saved with curl (no browser identity), HTTP 200, HTML tags removed by a script and only the lines with the named keywords kept; the file starts with its URL, fetch date and keywords:

- `SAE_J1962_201607_catalogue-page.txt`: SAE Mobilus catalogue page of SAE J1962_201607 Diagnostic Connector (revised 2016-07-01; "technically equivalent to ISO/DIS 15031-3: December 14, 2001"): scope only. The standard's text is not on the public page; no pin 16 current or fuse figure is quoted. URL https://saemobilus.sae.org/standards/j1962_201607-diagnostic-connector.
- Refused: https://www.iso.org/standard/84210.html (ISO 15031-3:2023 catalogue page), HTTP 403 to the fetch tool, 2026-11-27; not retried by other means. A public preview at standards.iteh.ai returned only the site header.

## Files added by BR-02-36 (fetched 2026-11-27)

Candidates for F1 and L2 fit for vehicle use, and JLCPCB's pages on castellated edge pads (DC-153, DC-154). None is chosen. Each PDF has a `.txt` extract made with `tools/pdftext.swift`; pages and characters are the script's counts. Lines as given in report BR-02-36 section 1, merged by BR-02-38.

- `F1alt_0679L_Bel.pdf`: Type 0679L, square ceramic SMD quick-acting fuse, 2410, 250 mA to 20 A (candidate for F1). Bel Fuse. Rev. 0679L Feb2025; newer revision not known. Source: distributor, DigiKey's hosted copy; the maker's copy (https://www.belfuse.com/media/datasheets/products/circuit-protection/ds-cp-0679l-series.pdf) refused, HTTP 403; not confirmed latest. URL https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7179/ds_cp_0679l_series-3244307.pdf. Fetched 2026-11-27. 4 pages, 7120 characters. The copy has no added cover page; the pages are numbered 1 to 4 of 4.
- `F1alt_0680L_Bel.pdf`: Type 0680L, square ceramic SMD slow-blow fuse, 2410, 375 mA to 12 A (candidate for F1). Bel Fuse. Rev. 0680L Apr2023; newer revision not known. Source: distributor, LCSC's datasheet link for C3156416; the maker's copy (https://www.belfuse.com/media/datasheets/products/circuit-protection/ds-cp-0680l-series.pdf) refused, HTTP 403; not confirmed latest. URL https://datasheet.lcsc.com/datasheet/pdf/956ea579ca18a4b9d5aad0ca57e559ab.pdf. Fetched 2026-11-27. 4 pages, 7616 characters, pages 1 to 4 of 4.
- `F1alt_stock-prices_LCSC-JLCPCB.txt`: LCSC and JLCPCB stock and price ladders for SF-1206S200W-2 and the Bel 0679L and 0680L candidates, read 2026-11-27 from https://www.lcsc.com/product-detail/<C>.html and https://jlcpcb.com/partdetail/<C>.
- `L2alt_LQH3NPZ4R7MJRL.pdf`: Murata reference specification JELF243A_9131H-01, LQH3NPZ_JR series, AEC-Q200, "for Automotive infotainment/comfort equipment" (candidate for L2). Murata. Revision H; LCSC's link for C7510675 serves the older 9131G-01. Source: maker. URL https://pim.murata.com/asset/pim4/inductor/JELF243A-9131_PDF_INDUCTOR. Fetched 2026-11-27. 10 pages, 23478 characters.
- `L2alt_LQH3NPZ4R7MMEL.pdf`: Murata reference specification JELF243A_9140J-01, LQH3NPZ_ME series, AEC-Q200, "for Automotive infotainment/comfort equipment" (candidate for L2). Murata. Revision J. Source: maker. URL https://pim.murata.com/asset/pim4/inductor/JELF243A-9140_PDF_INDUCTOR. Fetched 2026-11-27. 10 pages, 23630 characters.
- `L2rej_VLS3012HBX-4R7M_TDK.pdf`: TDK catalogue, VLS-HBX series, VLS3012HBX type, 20190116 (rejected L2 candidate: commercial grade, cautions against "Transportation equipment (cars ...)"). TDK. Source: distributor, LCSC's link for C404496; the maker's product page (https://product.tdk.com/en/search/inductor/inductor/smd/info?part_no=VLS3012HBX-4R7M) refused, HTTP 403; not confirmed latest. URL https://datasheet.lcsc.com/datasheet/pdf/93f58d2a2eb418a9bef0aca50f86785b.pdf. Fetched 2026-11-27. 4 pages, 8267 characters.
- `L2alt_stock-prices_LCSC-JLCPCB.txt`: LCSC and JLCPCB stock and price ladders for LQH3NPN4R7MJRL and the candidates, read 2026-11-27.
- JLCPCB pages saved as text (each file starts with its URL and fetch date; HTML tags removed). Source: maker. Fetched 2026-11-27.
  - `JLCPCB_castellated-holes_help.txt`: https://jlcpcb.com/help/article/what-is-castellated-holes (page last updated Nov 16, 2026)
  - `JLCPCB_castellated-PCBs_design-requirements.txt`: https://jlcpcb.com/blog/castellated-pcbs-introduction-and-design-requirements (its figures are images and were not kept)
  - `JLCPCB_extra-charges_help.txt`: https://jlcpcb.com/help/article/in-what-cases-will-there-be-charged-extra (lists no castellation charge)

## Files added by BR-02-37 (fetched 2026-11-27)

Candidate parts for the roles the ESP32-C5HF4 change adds. None is chosen; the name starts with the role until a designator is given. Fetched with curl (no browser identity), HTTP 200, application/pdf. "LCSC copy" means the copy LCSC hosts at datasheet.lcsc.com for the C-number named (a distributor copy, not the maker's: marked "not confirmed latest"). Page counts are PDFKit's.

- `Xtal48_YXC_X322548MSB4SI.pdf`: YXC crystal unit series sheet YSX321SL (3225), one page, no document number or date on the page. LCSC copy for C70579 (X322548MSB4SI, 48 MHz). URL https://datasheet.lcsc.com/datasheet/pdf/a84bd8d530dd46e4b0f6d0ee59d8a89c.pdf?productCode=C70579. 507889 bytes, SHA-256 7bc18549e407d8e381075b0f5fc696e48cf0fa060aeee67971925f43cfdfbb8b. No text layer: the `.txt` is a hand transcription of the render. Not confirmed latest.
- `Xtal48_Kyocera_CX3225SB.pdf`: Kyocera crystal units CX3225SB, "As of October 2026", one page, from the maker. URL https://ele.kyocera.com/assets/products/crystal-device/cx3225sb_e.pdf. 568164 bytes, SHA-256 86c6ce342405246a7eba706aa96ad45e8708f0f49c984eca7278a0368ad88f0c. For CX3225SB48000D0FPJC1 (DigiKey).
- `Lxtal_TDK_MLG1005S.pdf`: TDK MLG1005S type multilayer inductors (automotive, high frequency), dated 20230306 on each page, 13 pages. LCSC copy for C404641 (MLG1005S24NHTD25, 24 nH). URL https://datasheet.lcsc.com/datasheet/pdf/fe4699cfe0567e4501e6fca39e0f92ff.pdf?productCode=C404641. 409277 bytes, SHA-256 1fd0bb91b09d723fc87bc60712f90d4eed5845fa7d8f6b7516b1f9d52032453b. Not confirmed latest.
- `Lrf_Murata_LQG15HS.pdf`: Murata reference specification LQG15HS_02 series, Spec No. JELF243B-0010Q-01, 11 pages. LCSC copy for C18216 (LQG15HS2N0S02D) and C97997 (LQG15HS2N4S02D). URL https://datasheet.lcsc.com/datasheet/pdf/52fb61a662ed3bd63684ceaa82fb12d6.pdf?productCode=C18216. 275317 bytes, SHA-256 a391eca19d62956c560480936748f95d2b037e43c24895abbdee17db390fdd75. The rating table (p1) is read from the render. Not confirmed latest.
- `Crf_Murata_GJM1555C1H1R0WB01.pdf`: Murata product specification GJM1555C1H1R0WB01_ (0402, C0G, 1 pF, 50 Vdc), "as of Jan.25,2013", 25 pages. LCSC copy for C72134. URL https://datasheet.lcsc.com/datasheet/pdf/aba4e6f92d1148e0b2788b941d8437af.pdf?productCode=C72134. 636348 bytes, SHA-256 2a54e99bde5e2694319fb0d49eb0ac1789e2935e5a65b9491abe87b59aa5545e. Stands for the GJM1555C1H series values named in report BR-02-37; the other values' own sheets were not saved (LCSC links them to a 186-page Murata catalogue, not kept). Not confirmed latest.
- `USB-ESD_TPD2E2U06.pdf`: TI TPD2E2U06, SLLSEG9C, June 2013, revised December 2019, 23 pages, from the maker. URL https://www.ti.com/lit/gpn/tpd2e2u06. 785929 bytes, SHA-256 a133b86ea3d3c3d34667339b92d3b5e98d541d10e9775d63e7cdfa153794f4ed. TI product page 2026-11-27: "ACTIVE".
- `ANT-ESD_TPD1E0B04.pdf`: TI TPD1E0B04, SLVSDG9C, March 2016, revised June 2025, 28 pages, from the maker. URL https://www.ti.com/lit/gpn/tpd1e0b04. 1620935 bytes, SHA-256 e7edd221a3ed8928f1f3d0846433e631622c64e545224dd8064b9ec896f74e55. TI product page 2026-11-27: "ACTIVE".
- `USB-header_Harwin_M52-040023VXX45.pdf`: Harwin drawing M52-040023VXX45 (1.27 mm single-row vertical header, 3 to 25 ways), one page, from the maker (content.harwin.com, linked from the M52-040023V2045 product page). URL https://content.harwin.com/asset/03a036f5-e4d5-4954-a504-0960ce458718/DRG-00694-Technical-Drawing-Datasheet-M52-040023VXX45-pdf.pdf. 65455 bytes, SHA-256 23adda22c67e15d00c0cd017094f799123ffe6322cf061acb6dd4f557bfa8eaf. No text layer: the `.txt` is a hand transcription. Also covers J3 (M52-040023V0545).
- `Hdr8RA_XFCN_PZ254R-11-XX.pdf`: XFCN drawing PZ254R-11-XX, 2.54 mm right-angle pin header, rev A1, 2024.06.17, one page. LCSC copy for C492416 (PZ254R-11-08P). URL https://datasheet.lcsc.com/datasheet/pdf/418fb7dbe1bfff0e78d149a4b979b328.pdf?productCode=C492416. 144048 bytes, SHA-256 e73b28ac2c540f1ac3a6cbb7af32f6a68a52dd70d56fd71754f55682fad207a4. Not confirmed latest.
- `Cbulk_Nichicon_UCZ.pdf`: Nichicon aluminium electrolytic capacitors UCZ series catalogue pages, 3 pages, no date on the pages, from the maker. URL https://www.nichicon.co.jp/english/series_items/catalog_pdf/e-ucz.pdf. 697294 bytes, SHA-256 7ecc96085b98e8b9255541bac789a21f19f67a1ce5f45bbc5ac1aa41117c3055. The rating table (p3) is read from the render.
- `SW1_PTS810.pdf`: C&K PTS 810 Series, catalogue pages B-31 and B-32, 2 pages, no date. LCSC copy for C221895 (PTS810SJG250SMTRLFS). URL https://datasheet.lcsc.com/datasheet/pdf/9ac992ed606e32e1a05ee92be38006dd.pdf?productCode=C221895. 164881 bytes, SHA-256 886eeb830bce6e22c19b3a0b861243c705ed13e5d5e4b3ba15e30293c9fa0d03. The maker's copy (https://ckswitches.com/media/1476/pts810.pdf) refused with HTTP 403 on 2026-11-27. Not confirmed latest.
- `U2_ESP32-C5-MINI-1_reference-BOM.txt`: the cell text of the BOM spreadsheet inside the reference-design zip already in this folder (no new fetch). Its Y1 line is the only crystal figure Espressif publishes for this chip.
- Refused: https://ckswitches.com/media/1476/pts810.pdf (HTTP 403); the JLCPCB part pages https://jlcpcb.com/partdetail/<C-number> began to answer "Access Denied" part-way through the run (2026-11-27) and were not fetched again.

## Files added by BR-02-39 (fetched 2026-11-27)

Oscillators checked against the 48 MHz crystal, and a low-profile bulk input capacitor (DC-162, DC-168). None is chosen; the name starts with the role. Lines as given in report BR-02-39 section 1, merged by BR-02-42.

- `Osc48_YXC_YSO510TP.pdf`: YXC Temperature Compensated Crystal Oscillator YSO510TP (TCXO) series sheet, 4 pages, no document number, revision or date. LCSC copy linked for C48888237, C48888236 and C45986585. URL https://datasheet.lcsc.com/datasheet/pdf/59950255efca2f8b573029002ac76a55.pdf, fetched 2026-11-27. 315811 bytes, SHA-256 51fd169c901eb310906fa112cafb9d45d98832826c8ead38e57f49450f4dd892. No text layer: the `.txt` is a hand transcription of renders at scale 2.5. Not confirmed latest; no maker copy found.
- `Osc48_YXC_OW2EL89CEIUE2UYLC-10M_sibling.pdf`: YXC part specification OW2EL89CEIUE2UYLC-10M (YSO510TP, TCXO-3225-10MHZ-3.3V-+/-1PPM), V.0 2024/07/21, 5 pages. LCSC-hosted URL https://atta.szlcsc.com/upload/public/pdf/source/20260416/14FECA31CC1192EDA7E16E927B8461B6.pdf, fetched 2026-11-27. 2101532 bytes, SHA-256 47bc257cd991e622e64d4027d7d73a7e4b77ef2dd43646c4583e4d240cc5c840. Not a candidate. Kept for its pad table (pad 1 = GND).
- `U2_ESP32-C5_schematic-checklist_web.txt`: Espressif ESP Hardware Design Guidelines, ESP32-C5, Schematic Checklist, web page "latest". URL https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c5/schematic-checklist.html, fetched 2026-11-27 with plain curl, HTML tags stripped.
- `Osc48_Espressif_ESP32-S2_schematic-checklist_web.txt`: same for the ESP32-S2. URL https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s2/schematic-checklist.html, fetched 2026-11-27. Another chip: context only.
- `Osc48_Cbulk_stock-prices_LCSC-JLCPCB-DigiKey.txt`: stock, prices and listing attributes read 2026-11-27 (LCSC, JLCPCB and DigiKey public pages) for the oscillator and bulk-capacitor candidates.
- `Cbulk_Murata_C02E_GRM-catalog.txt`: text extract of Murata Chip Monolithic Ceramic Capacitors catalogue C02E, Mar.13,2020, 154 pages. LCSC copy for C576517 (GRM32EC72A106KE05L). URL https://datasheet.lcsc.com/datasheet/pdf/a5661d5fbdf2b41a50853cb83d84d655.pdf, fetched 2026-11-27. 15159986 bytes, SHA-256 e39162811139f81a8130055d0fdeaa33740e63d8113e29601d58af1b7f5602c4. PDF not committed (size; it was not saved in this folder, DC-168 choice 1): fetch it again from the URL to read the figures. Part row on PDF page 57, read from the render.

## Files added by BR-02-46 (fetched 2026-11-27)

Load-dump sources for the input-stage simulation and F1's breaking capacity (DC-177, DC-179). Lines as given in report BR-02-46 section 9, added by BR-02-48.

- `LoadDump_Diotec_AN-load-dump-protection_V10.pdf` / `.txt`: Diotec Semiconductor, Application Note Automotive Load Dump Protection, V10, 8 pages. URL https://p7f.vogel.de/companies/6a/4e/6a4e52d6c1b9a/app-note-load-dump-protection-v10.pdf (a press host's copy of the maker's note), fetched 2026-11-27, 850083 bytes, SHA-256 5b5659e7750bccac3608935d0e76cd12eb955368e00d2353691156d40d7d2f27. Table 1 p3 read from the render. Text extract by tools/pdftext.swift.
- `LoadDump_TI_SNOAAA1.pdf` / `.txt`: Texas Instruments SNOAAA1, Protection against Unsuppressed Load Dump in Automotive Systems using LM74930-Q1, November 2023, 4 pages. URL https://www.ti.com/lit/pdf/snoaaa1, fetched 2026-11-27, 678394 bytes, SHA-256 d2a977a4cdca7bae2152d4b6931c625ea353223755fd068b8f7ea6885194543a.

## Files added by BR-02-48 (fetched 2026-11-27)

- `D12_PMEG10010ELR.pdf` / `.txt`: Nexperia PMEG10010ELR, 100 V 1 A low leakage current Schottky barrier rectifier, CFP3 (SOD123W), product data sheet 1 January 2023, 14 pages. The maker's URL (https://assets.nexperia.com/documents/data-sheet/PMEG10010ELR.pdf) refused plain curl (HTTP 403), so the LCSC copy for C179426 was used: https://datasheet.lcsc.com/datasheet/pdf/e63a0832f1d97fbfe3f26c0993165bdf.pdf?productCode=C179426. 291987 bytes, SHA-256 2c78d2fa1430e8728a5ccf2d3e4f174b4cc6693a814e665ad0c7e8235ab69899. Same title, date and page count as the maker's sheet named on it; not compared with the maker's copy. Table 7 p5 and Fig. 4 and 5 p6 read from renders. The VIN reverse clamp (DC-179).
- `Dclamp_Xtal48_R_stock-prices_LCSC.txt`: stock, prices and listing attributes read 2026-11-27 (LCSC public pages) for the clamp-diode candidates, R2 33k, R22 10k, L3 2.4 nH and 48 MHz crystals rated over temperature.
- `Xtal48_YXC_X322548MSB4SI.pdf` (BR-02-37) is still the only maker document for Y1: the LCSC datasheet link for C70579 fetched again on 2026-11-27 gives the same file (SHA-256 7bc18549e407d8e381075b0f5fc696e48cf0fa060aeee67971925f43cfdfbb8b). The maker's site (yxc.hk) gives no sheet for the ordering code.

## Files added by BR-02-51 (fetched 2026-11-27)

- `R50_0R_0805W8F0000T5E.pdf` / `.txt`: UNI-ROYAL (Uniroyal Electronics), Thick Film Chip Resistors data sheet, 01005 to 2512 series, V.3, Feb. 12, 2019, 9 pages. The LCSC datasheet link of C17477 (0805W8F0000T5E): https://datasheet.lcsc.com/datasheet/pdf/0a975aaa49b7c97f38a963127be4a823.pdf. 467557 bytes, SHA-256 11cd644d5d8a34a6d12775afb80bf58d8fc11f0c3b700dbd0f7a59942ceaa5ef. A distributor's copy; the maker's site (uniohm.com) was not tried; the series sheet names the part-number system that 0805W8F0000T5E follows (p2 to p3). Section 7 Ratings p5 read from the render: 0805 jumper resistance below 50 mohm, rated current of jumper 2 A, maximum overload current of jumper 5 A. The +3V3 test link R50 (DC-181 (1), TS-14).

## How the text extracts were made

The PDFs were downloaded from the manufacturer's website. Where a manufacturer refused automated downloads, they came from the datasheet link on the LCSC part page.

The text was extracted on macOS with `tools/pdftext.swift`, a short script that uses Apple's PDFKit:

```sh
swift tools/pdftext.swift datasheets/U1_LM5163.pdf datasheets/U1_LM5163.txt
```

Each page starts with a line such as `===== page 3 =====`. The extracts have limits:

- Tables come out as loose text. Check important numbers against the PDF.
- Graphs, drawings and land-pattern figures are lost. For those, render the page as an image: `swift tools/pdfpage.swift <input PDF> <page> <out.png> [scale]`.
- Derating, pulse-rating and DC-bias curves were not read during the design. The QC report (page 3 of the schematic) lists this as a limit.

## Files added by BR-02-59 and later (2026-11-28)

- `JLCPCB_pcb-capabilities_2026-11-28.txt`: https://jlcpcb.com/capabilities/pcb-capabilities, fetched again 2026-11-28 with curl for BR-02-59 (4-layer limits against the board rules); same figures as `JLCPCB_pcb-capabilities.txt`.
- `JLCPCB_calculator_JLC04101H-7628_50ohm-120ohm.png`: screenshot of jlcpcb.com/pcb-impedance-calculator given by the user, 2026-11-29: the stack-up and impedance figures in force (docs/STACKUP.md). Stack-up JLC04101H-7628 (Standard/Finished thickness 1.02mm±10%): 50 ohm coplanar single ended 13.73 mil at 20.0 mil to copper; 120 ohm differential pair (non coplanar) 7.75 mil width, 15.7 mil spacing; full stack-up table. Its `.txt` holds every value read from it. The earlier JLC04101H-3313A runs (2026-11-27 and 2026-11-28) were removed from the tree on 2026-11-29; git history keeps them.

## Current parts with no datasheet here

No datasheet in this folder was used for these parts. Their BOM links point to the manufacturer or to the supplier's part page.

| Designators | Part | Manufacturer |
|---|---|---|
| C1, C11, C14, C15, C16, C19, C31, C33, C34, C36 | CL05B104KO5NNNC, 100 nF 0402 | Samsung Electro-Mechanics |
| C5, C7 | CL05B102KB5NNNC, 1 nF 0402 | Samsung Electro-Mechanics |
| C30 | CL05B103KB5NNNC, 10 nF 0402 | Samsung Electro-Mechanics |
| C26, C37, C38, C39, C40, C42, C43 | GJM1555C1H series values other than 1.0 pF (only the 1.0 pF sheet is here, see above) | Murata |
| C9, C10, C22 | CL32B226KOJVPNE, 22 uF 1210 (only the product page text is here, see above) | Samsung Electro-Mechanics |
| R9 | ERJ2RKF5762X, 57.6k 0402 | Panasonic |
| C44, C45, C46, C47 | not chosen yet (placeholder fields) | none |
| D2 alternate | 3.0SMCJ58CA TVS (named in the QC report as a drop-in alternate) | Littelfuse |
