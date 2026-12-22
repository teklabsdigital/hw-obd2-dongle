# Exit report: OBD-II dongle firmware

Evidence for the build of 2026-12-22 against [DESIGN.md](DESIGN.md) revision 4. Lines without a date are from 2026-12-21, before the engine-off sleep and the robustness fixes; section 2a has what was run on the board since. **Not green yet:** the items marked *owed* need a person, a car or a busy bus.

*Proven*: a check exists and has been seen to fail on a planted or real fault. *Shown*: seen to work, no fault planted. *Patterned*: built the right way, no check. *Owed*: not checked.

## 1. Tests run

| Tier | How to repeat | Result |
|---|---|---|
| Host tests, with memory checks, 2026-12-22 | `test/check` | Four programs: dialogues and rules (176 answers), misbehaving cars (120 checks), 180,000 made-up commands, a second version of the sleep rules. 0 failed. Static analysis: nothing found |
| Planted faults, 2026-12-22, in the source, the finished program and its settings | `test/check --plant` | 76 of 76 caught, each by the check meant for it |
| Build, both profiles | `../fw.sh build obd2_dongle`, `build-bench` | No warnings, which are errors now. Program 0.73 MB in a 1 MB partition |
| Dialogues over an encrypted Bluetooth link, Mac to board, simulated car | `test/ble_replay.swift`, test build | 176 of 176 right, 16 separate links, middle answer time 60 ms |
| Second CAN device: an OBD-II simulator, over real CAN | `../can_diagnostics`: this firmware's `can.c`, `elm.c` and `policy.c`, with USB in place of Bluetooth | See section 3 |
| Board tests below | keys and `AT!` commands of `main/bench.c` | See section 2 |

## 2. Invariants

| ID | State | Evidence |
|---|---|---|
| FW-1 Encrypted and paired only | Proven, except one layer | Unpaired Mac refused, 0 bytes accepted (test build, full protection). A phone the dongle has forgotten: refused by the shipping build. Without the encryption flags the program stopped itself at start-up. **Owed:** the second gate alone, in the write handler; the Mac was already paired, so its link was rightly accepted |
| FW-2 Pairing window | Host rules proven. Board: Mac and phone paired inside the window; nobody outside it | After the fix, the console shows the window closing 10 ms after a new phone was stored. **Owed:** the blue lamp going out, by eye |
| FW-3 Listens first, never at a wrong speed | Proven | Real frames at 250 kbit/s heard while listening at 500: 0 good, 99 errors, not joined; then 250: 99 good, joined |
| FW-4 Breaker in the interrupt handler | Proven | Real wrong-speed frames in normal mode: off the bus within 2 ms, with 6 errors counted on an unproven bus and 11 on a proven one (the rules are 1 and 8, host tests; the rest arrived while leaving). Handlers confirmed in RAM by address. **Owed:** staying on a healthy busy bus |
| FW-5 Deadlines | Proven for our waits | Source check. Loops on a flag and waits inside the SDK rest on FW-10 |
| FW-6 Limited queues | Shown | 1360 characters sent into a full input: one line lost, answered `?`, next command right |
| FW-7 No leak, no allocation | Proven | 200 rounds of open, send, no answer, leave: heap sound, 210872 bytes free before and after. The same test crashed before the driver fix |
| FW-8 One dialect file | Proven | The same 176 answers on the Mac and over Bluetooth |
| FW-9 Test build cannot ship | Proven | Symbol table; test build judged by shipping rules fails. The halt without USB: patterned |
| FW-10 Watchdog | Proven | Planted hang: restart after 5 s. Five restarts in a row: sleeps. A dead radio: patterned |
| FW-11 Sleep | Shown | Slept 10 s, woke, known Mac linked again. A 20 µs pulse on CAN_RX latched before sleep woke the chip after 83 ms, a cleared one did not (separate experiment). **Owed:** 5 minutes without USB, waking by PAIR, waking by a real bus, sleep current |
| FW-12 Quiet log | Shown | No VIN and no phone address in the log of the whole dialogue run |
| FW-13 Refuse the impossible | Proven | Host dialogues and planted fault |
| FW-14 No eFuse, Wi-Fi, USB pins | Proven | Source, settings and symbol table |
| FW-15 Pinned toolchain | Proven | Image by digest, released 2026-10-16; no component downloads |
| FW-16 Checks cannot be skipped | Shown | A build whose settings check failed could not be flashed |
| FW-17 Forget every phone | Host rule proven. Shown | From the console, and by holding PAIR for 8 s |
| FW-18 An app cannot keep a parked car awake | Host rule and source check proven | Shown on the board, section 2a. **Owed:** in a car, and the sleep current |

U5 through a restart: before the fix the console reported the transceiver still on the bus after a watchdog restart, after the fix not.

## 2a. On the board, 2026-12-22

The owner's OBD-II simulator was on J1 throughout. Voltage 12.0 V. The Mac was the phone.

| Test | Result |
|---|---|
| Bluetooth attack, `test/ble_attack.swift` | Seeds 1 to 3, 5 to 7 and 11 passed, 1 and 2 on builds made earlier that day, 11 on the test build of version 0.1.0: random bytes, over-long lines, floods, unsubscribing in mid-answer, 150 made-up commands each, 20 links ended in mid-request each. No restart, a prompt for every command, nothing of one link seen on the next (this last from seed 5) |
| Dialogues | 174 of 176 right. The other two play a car at 250 kbit/s, which the real simulator on the same wires, at 500, rejects |
| Engine-off sleep, USB ignored, an app asking all the time | Went quiet, then slept, and woke by the test timer |
| The same, with the app first reading a turning engine for 4 minutes at 12.0 V | Awake all the time; asleep 3 minutes and 6 s after the last engine speed |
| The same, the app reading only a temperature, so only the dongle's own question (D-011) shows the engine | Awake all through 4 minutes 40 s of a turning engine at 12.0 V. Asleep 75 s after it stopped: the last sign was the dongle's own question, about 3 minutes before |
| The same with a bus that never falls silent | Quiet after 3 minutes for 10 s, then served the app again, as designed |
| Hang while on the bus | Restarted after the watchdog, the Mac linked again |
| Real wrong-speed traffic in normal mode | Left the bus within 2 ms |
| Open and close the bus, 200 rounds, several times | 209788 bytes free before and after. In one run, begun just after linking, the two differed; the cause was not looked for |
| Least free stack after the attack | Interpreter 4132 of 6144 bytes, Bluetooth host 1140 of 4096, main 1964 of 3584 |
| Time an app waits for one reading, real simulator | 30 ms, 30 a second. Before: 90 ms, 11 a second. Of the old 90, 50 was waiting for more modules, the rest radio turns of 30 ms, now 15 |
| Endurance: 40,000 requests in 22 minutes over Bluetooth and real CAN | 0 wrong, 0 links lost, 30 ms each. Free memory 209896 bytes before, 209904 after |
| 40 links, one after the other | All worked. Free memory went to and fro between about 209980 and 210120 bytes, with no trend |

Seed 4 did not run: the owner's phone held the only link. While the Mac slept, the USB console stopped sending. The firmware went on working; the text is dropped after 50 ms.

**The files of release 0.1.0.** The full file was written as the [README](README.md) says and started. With the paired phones put back, it linked, answered '?' to two test commands, found the simulator by itself, read engine speed and a three-part answer, and then gave 300 readings with 0 wrong, 30 ms each. Pairing a phone was not repeated on this build. The update file holds the same program.

## 3. With a second CAN device

An OBD-II simulator on J1, 2026-12-21. It keeps silent until asked, answers functional requests only, and has seven protocol settings. The dongle was left on automatic (`AT SP 0`) and searched from the start each time.

| Simulator setting | Found | First answer after | Then |
|---|---|---|---|
| CAN 11-bit, 500 kbit/s | Yes, A6 | 0.5 s | 22 different requests answered: readings, fault codes (none stored), three-part answers |
| CAN 29-bit, 500 kbit/s | Yes, A7 | 0.8 s | 2000 requests, 400 of them with three-part answers: 2000 right, 0 lost, 50 ms each |
| CAN 11-bit, 250 kbit/s | Yes, A8 | 0.6 s | Engine speed, three-part answer |
| CAN 29-bit, 250 kbit/s | Yes, A9 | 0.9 s | Engine speed, three-part answer |
| ISO 9141-2, KWP2000 5-baud, KWP2000 fast | No: `UNABLE TO CONNECT`, as it should be | | Kept working. The board has no K-line |

- **Acknowledge:** at a speed the simulator does not use, one frame went out unacknowledged and the dongle left the bus.
- **Flow control:** with it off (`AT CFC0`) only the first part of a long answer came, with it on all three.
- **Idle:** after 35 s without a request the dongle listened again before it asked, and got its answer.
- **Whole chain:** the owner reports the MaxOBD phone app working through Bluetooth and the dongle with the simulator. The owner compared the readings in the app with the simulator and they matched.
- A first load run on 11-bit, 500 kbit/s gave 413 right answers of 2000, then no answers though every frame was acknowledged. The simulator behaves like that on its K-line settings, so a changed setting is the likely cause. It is not confirmed.

## 4. Not tested at all

- In a car, only what the owner reported on 2026-12-22: on a real vehicle it "works, no problems at all", with the MaxOBD app and the engine started and stopped a few times. The 120 ohm at J1 was still fitted, which loads the bus more than intended. The dongle restarts when the engine is started. The readings, the protocol found and how long it ran are not recorded.
- A bus with traffic of its own, checked by measurement: losing arbitration, joining in mid-frame, staying on it in normal mode. 24 V.
- Stored fault codes and clearing them. Requests to one module (7E0): the simulator ignores them.
- Phone apps other than MaxOBD.
- The radio's limit on changing phone addresses was read in the SDK, not tried with three phones.
- Power dips as when cranking, short circuits and broken wires on the bus, a real module sending without end, hours of use: only simulated, or not at all.
- The shorter wait with a car in which several modules answer: host tests only. With a phone: not measured.
- An error of an SDK call made to happen on purpose.
- Two open points in Espressif's radio library, read about, not seen here: a random assert reported on this chip (fixed in ESP-IDF 5.5.7, which the 30-day rule allows from 2027-01-15), and CVE-2025-52435, for which no fix is visible in the library.
- The CAN sample point (80 %) is from memory, not checked against SAE J2284.

## 5. Decisions made without the owner

All of section 6 of DESIGN.md (D-001 to D-010), and from the build: three phones at most; a known phone is turned away while the pairing window is open; after five restarts in a row the dongle sleeps until the bus or PAIR wakes it.

## 6. Rulings owed by the owner

1. FR-03 asks for CAN FD as a must. This version coexists with CAN FD traffic and cannot send it, because ELM327 has no way to ask for it.
2. FR-11 to FR-15 are followed (except low-battery sleep) but still stand as proposals in the requirements.
