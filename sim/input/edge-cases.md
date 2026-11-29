# Edge cases: input stage (J1 pin 1 VBAT to U1 VIN)

Written by BR-02-46. Each case names its scenario rows in `scenarios.csv`, or says why it is not simulated.

## 1 What people do by mistake
- Plugging into a live OBD socket (hot plug-in from zero) at 12, 24, 28.8 V and at 58 V: S02.
- A half-made contact that breaks and makes again during the first ringing: S02 bounce row (off at 11 us, on at 16 us, 28.8 V).
- Plugging into a reversed supply (bench supply leads swapped), -28.8 V: S06 (steady state with three D1 leakage corners, and the transient).
- Unplugging under full load: S01 (hold-up time to UVLO off).
- Plugging into a 24 V vehicle a board set up for 12 V: no setting exists; covered by the 24 and 28.8 V rows.
- Not simulated: a bench supply with current limit or slow ramp (gentler than S02); a jump start at about 24 V on a 12 V vehicle (covered in level by the 24 and 28.8 V rows, not in duration).

## 2 Heat and cold
- Not simulated: the models carry no temperature terms that matter here (no maker models; stand-ins at 27 C). Only D1's hot leakage is carried, as an S06 corner (50 uA, the 125 C maximum). Capacitance at -40 and 85 C, F1's cold resistance at -40 C and L2's DCR when hot are listed under Not validated in the report.

## 3 Vibration and loose contacts
- One break and make during plug-in: S02 bounce row.
- Not simulated: repeated chatter over many cycles (F1 I2t would add per event: each plug-in adds at most the S02 figure).

## 4 Harmonics or ringing
- Harness inductance with C2 (ringing at the battery side of L2): S02 with source A and B (C2 node peak).
- The L2 / C3 / C21 filter against the regulator's negative input resistance: S03 (load step), S04 and `zout.py` (output impedance, nominal and derated, with none, one and two C21).
- Suppressed load dump (ms rise, hundreds of ms long): S05.
- Not simulated: ISO 7637-2 fast pulses (1, 2a, 3a, 3b) and the unsuppressed load dump (Test A); the converter's own 700 kHz switching current into the filter (U1 is a constant-power stand-in); L2 self-resonance (40 MHz).
