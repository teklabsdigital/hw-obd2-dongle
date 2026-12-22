# Firmware design: OBD-II dongle

This is the plan the firmware is built from (revision 4: revision 3 plus the engine-off sleep, the robustness fixes and the shorter waits of 2026-12-22, sections 4 and 8). It uses the X2 method (version 1.2.0): checks in the build hold the invariants, a short decision file holds the choices, and code and tests are the disposable part. X2 ships web editions only (.NET and Node), so this file says how each claim that applies is realised in C on a microcontroller.

The hardware duties are in [../README.md](../README.md). The evidence that a build is green is in `EXIT_REPORT.md`, never here.

## 1. What it does

A phone app that already speaks ELM327 connects over Bluetooth LE and reads a car over CAN. In order of use:

1. **Pair.** The owner presses PAIR. For 60 seconds one phone may pair. Nobody else can. Holding PAIR for 8 seconds forgets every phone.
2. **Read the car.** The app sends ELM327 text commands. The dongle finds the car's CAN speed and ID length, asks, and returns the answers.
3. **Never disturb the car.** A wrong speed, a broken wire, a crash or a silent app must not disturb the bus.
4. **Do not flatten the battery.** The dongle sleeps about 3 minutes after the engine stops, even if the app keeps asking, and wakes on bus activity or PAIR.
5. **Show its state.** Green: awake. Red: CAN activity. Yellow: phone linked. Blue: pairing open.

Requirements served: FR-01, FR-02, FR-04, FR-06, FR-07, FR-09, and the classical CAN part of FR-03. FR-11 to FR-15 are only *proposed* in the requirements. This design follows them, except the low-battery half of FR-12 (D-007).

**Waiting for the owner's ruling:** (a) FR-03's CAN FD half is a must-have and this version does not meet it, because ELM327 cannot carry it (D-009). (b) FR-11 to FR-15 are still proposals.

## 2. D-000: decomposition

| Lens | What it says |
|---|---|
| Data flow | radio bytes → line of text → ELM327 meaning → CAN frames → car, and back. One request at a time. |
| Failure domain | Three things fail on their own: the radio link, the interpreter's input, the CAN bus. The bus is the only one that can hurt somebody else, so it must fail safe with no help from the other two. |
| Change frequency | The ELM327 dialect will change most (each app has quirks). Pins and radio change least. |
| Team boundary | One owner. No boundary needed. |
| Trust boundary | One: the radio. Everything a phone sends is untrusted until the link is encrypted with a paired phone. The USB port is physical access and is trusted. |

**Chosen shape: one program, four modules, one seam.**

| File | Holds | Knows about hardware |
|---|---|---|
| `elm.c` | The ELM327 interpreter: text in, CAN requests, text out | No. It sees only the port in `elm.h` |
| `policy.c` | Pure decisions: is this bus safe to talk to, when does the breaker trip, when is pairing open, is the engine off, when to sleep | No |
| `can.c` | The controller, the transceiver, listen-first, the circuit breaker | Yes; the only file that can transmit on CAN |
| `ble.c` | Advertising, the serial service, pairing | Yes |
| `main.c` | Composition root: binds the port, LEDs, button, battery, sleep | Yes |
| `config.h` | Every tunable figure, with its source | No |

`sim.c` (a simulated car, no hardware) and `bench.c` (drives the board's second CAN controller) exist only in the test profile.

**The seam** is `elm_port_t` in `elm.h`: open, close, send, receive, print, clock, battery, "was I interrupted". The interpreter is therefore the same object code logic on a Mac, against a simulated car, and on the board.

**Rejected shapes**

- *Everything in one file.* The interpreter could not then be tested without a car.
- *Interpreter as an event-driven state machine.* ELM327 is a strict one-question-one-answer dialect. A blocking loop with deadlines says the same in a third of the code.
- *A task per module.* Two loops are enough: one runs the interpreter, one ticks LEDs, button and power every 20 ms.
- *Raw CAN over the radio first.* No existing app speaks it. It comes when there is an app of our own (D-009).

**Persistent data** (the only thing a new build must not break): the Bluetooth bonds, in NVS, in NimBLE's own format. Nothing else is stored.

**Published contract:** the service UUIDs and the ELM327 dialect in section 5. A change to either breaks phones already in use, so it needs the owner's approval (X2 HUM-1).

**Slice one** is the whole list in section 1. Pairing plus reading would be a smaller piece, but it could not be left plugged into a car.

## 3. Invariants and what enforces them

An invariant with no check that can fail is a wish, so each row names its check. *Proven*: the check exists and has been seen to fail on a planted fault. *Patterned*: built the right way, no check. *Owed*: cannot be checked yet, with what will trigger it. The state of each row at the last build is in `EXIT_REPORT.md`.

| ID | X2 claim | Invariant | Check |
|---|---|---|---|
| FW-1 | SEC-1 | No byte from the radio reaches the interpreter unless the link is encrypted and bonded. Two independent gates: the characteristic flags, and a test of the link in the write handler. | At start-up the program walks the characteristics it registered and halts if the write or the subscribe flag lacks encryption. `ble_replay` connects unpaired to the shipping build: it must be refused, and the console must report a link that was never encrypted and 0 bytes accepted. Planted faults on the board: without the flags the program must halt; without flags and halt, the test in the write handler must refuse. |
| FW-2 | SEC-8 | A phone can pair only within 60 s of a PAIR press, one phone per press. | Host tests on `policy.c`. Board: pairing refused with the window closed. Pairing with a phone: owed, needs a person. |
| FW-3 | RES-1 | The dongle transmits on CAN only to serve a request (one exception: the engine-speed question below, FW-18), only after listening, and never at a speed the bus contradicts. | The verdict is in `policy.c` with host tests. A transmit call may appear only in `can.c` (source check). Board test with real frames at the wrong speed. |
| FW-4 | RES-1 | A bus that keeps failing is let go of in the interrupt handler, by putting U5 in standby. | The count is in `policy.c` with host tests, including good frames mixed with bad. Board test: the second controller sends at the wrong speed while the first is in normal mode, on an unproven and on a proven bus. |
| FW-5 | RES-1 | Every wait has a deadline. | One request ends after 30 s whatever the car goes on sending, and at once when the dongle goes quiet. Host tests with cars that never stop. Source check: no `portMAX_DELAY`, no `-1` timeout, no endless `while`, and no `for (;;)` beyond the three that were looked at. It cannot see a loop on a flag, nor waits inside the SDK (`twai_node_enable()` has one); there FW-10 is the deadline. |
| FW-6 | RES-2 | Every queue has a size and a named policy when full. | Table in section 4. Host test for a line that is too long. |
| FW-7 | DATA-10 | Opening and closing the bus leaks nothing, and our own code never allocates. | Source check: no `malloc` family in `main/`. A controller may be deleted in one place only (below). Board soak: 200 times open, send, get no answer, leave; the heap must be sound and as large as before. |
| FW-8 | CON-2 | One file of recorded dialogues defines the dialect. The same file runs against the interpreter on the Mac and over Bluetooth against the board. | `test/dialogues.txt`, byte for byte, both sides. |
| FW-9 | TEST-2, TEST-4 | The test profile cannot ship by accident, and cannot work in a car. | Its own build folder and Bluetooth name. It halts at start-up without a computer on the USB port. The symbol table of the shipping program must hold none of the test functions; that of the test build must hold them all. |
| FW-10 | RES-4 | A hung loop restarts the chip. A radio that neither advertises nor holds a link for 10 s restarts it too. | Task watchdog set to panic, both loops subscribed. Stack guards and assertions are on (settings check); an assertion may only test what our own code guarantees, never what a phone or a car sent. Every panic and every software restart first puts U5 in standby, because a restart resets neither the pins nor the CAN controller. After 5 restarts in a row the dongle sleeps, or a fault would empty the car's battery. Board test: a planted hang while on the bus; five planted restarts. |
| FW-11 | RES-3 | Going to sleep is orderly: link closed, U5 in standby, LEDs off, wake sources armed. | Board test: sleep, wake on a timer, connect again. The CAN wake: owed. |
| FW-12 | SEC-6, OBS-1, OBS-2 | Each refusal and each bus event is logged on the USB console, with no vehicle data, no phone address and no key. | Board test: the console log of the full dialogue run must hold neither the VIN nor a Bluetooth address. NimBLE logs warnings only. |
| FW-13 | CFG-1, DATA-5 | An impossible setting from an app is refused with `?`, never guessed. Tunable figures live in `config.h` (patterned). | Host dialogues for refusals. |
| FW-14 | HUM-1 | The program never burns an eFuse, never enables secure boot or flash encryption, never uses Wi-Fi and never reconfigures the USB pins. | Source check and settings check. |
| FW-15 | DEP-1 | Toolchain pinned by digest, at least 30 days old. No component downloads. | `fw.sh`; source check: no `idf_component.yml`. |
| FW-16 | TEST-3 | The checks cannot be forgotten. | `fw.sh build` runs the host tests and source checks first and stops on a failure. |
| FW-17 | DATA-7 | The owner can remove every phone. | Host test of the 8 s press. On the board: owed, needs a finger. |
| FW-18 | RES-1 | An app cannot keep a parked car awake. With no sign of a running engine the dongle stops asking, and sleeps once the bus is silent. | Host tests of `policy_power()` against simulated parked cars, second by second. Source check: the interpreter can open the bus only through the quiet gate, leaves it when quiet, and ends a request in progress. On the board, with a key that makes it ignore USB: asleep while an app keeps asking. In a car: owed. |

SEC-10 (strong sign-in) is **not** met and is not claimed: the board has no display, so pairing is "Just Works". Someone recording the radio at the moment of pairing, with special equipment, could sit in the middle. The PAIR press limits when.

Claims that do not apply: tenancy, database, UI, AI, realtime hub, cache, time zone and web-serving claims (there is no server, no store, no screen). TEST-3 has no hosted CI here; the build script stands in for it.

## 4. How it behaves

### CAN (`can.c`)

The controller always runs as a **CAN FD tolerant** node: it reads classical frames, and when a CAN FD frame starts it waits quietly for the end instead of flagging an error. The data speed of the FD frames then does not matter. The driver has no option for this, so two mode bits (`fde` = 0, `pex` = 1) are written after creating the node and before enabling it. The chip manual (38.3.7.6) calls this mode one for evaluation, because a node that *can* speak FD is not supposed to act as if it could not. This dongle never speaks FD, so for the bus it is simply a tolerant node.

Joining the bus, always in this order: node created with U5 in standby → SHDN low → STB low → 300 µs → CAN_RX seen high (deadline 10 ms) → node enabled. Enabling earlier would let the controller mistake the tail of a frame for a new one and flag an error.

Opening the bus at a speed:

1. Join in **listen-only**, with no TX pin connected at all. GPIO8 stays driven high.
2. Listen for 100 ms. Count good frames, errors, FD frames seen, and whether CAN_RX moved.
3. Verdict:

| Heard | Verdict | Then |
|---|---|---|
| Nothing moved | silent | May ask, *unproven*. Many cars are silent on the OBD port until asked |
| No error, and a good or FD frame | proven | May ask |
| Errors and good frames | not clean | Listen again, up to 3 times, then refuse |
| Errors only, or movement that makes no frame | wrong speed | Refuse |

4. Leave, and join again in normal mode.

Sending: hardware retry off, one frame at a time, result taken from the driver's transmit-done event. A lost arbitration is normal and is retried until 200 ms have passed. Any other failure closes the bus at once if unproven, or after three in a row if proven. A frame that cannot be sent in time closes the bus, because the driver has no way to take it back.

**Circuit breaker**, in the interrupt handler. While unproven, the first error trips it (ISO 15765-4 asks a tester to let go on any error during initialisation). Once proven, each error adds 8 and each good frame takes 1 away; it trips at 64. Tripping drives STB high, and in standby U5 ignores TX, so the bus is free whatever the software does next. The interpreter then answers `CAN ERROR`. Lost arbitrations do not count. The interrupt handler runs from RAM, so a flash write (saving a bond) does not delay it. This sets the missing threshold of the duty "stop transmitting on repeated bus errors".

Leaving, always in this order: STB high → node disabled → **wait until FreeRTOS's timer task has run dry** → node deleted → GPIO8 returned to a plain high output. The wait is needed because the driver's interrupt handler hands its "idle" flag to the timer task, and deleting the node first makes that task write into freed memory. This crashed the first build.

Reception: the interrupt handler drops frames that do not match the filter. The bus is left after 30 s without a request and when the phone leaves. GPIO0 is still watched in standby, where U5 pulses it on bus traffic; that drives the red LED and holds off sleep.

### ELM327 (`elm.c`)

One line in, one answer out, ending in `>`. Rules follow the ELM327 v1.4b data sheet (ELM327DSH); section 5 lists every difference.

- **Finding the protocol** (automatic): 500 kbit/s first, then 250. At each speed: open, then ask `01 00` with 11-bit IDs, then with 29-bit IDs. A speed judged wrong or not acknowledged is skipped. A fixed protocol sends the app's own request and header at once, as the data sheet says.
- **Waiting for answers:** the first answer has the `ST` time (200 ms). The wait then restarts after every answer: the full `ST` time on the first request of a connection, later twice the slowest gap seen, at least 50 ms. **The wait is cut short when nothing more is expected:** a request to one module has one answer; for a request in service 01 to all modules the dongle remembers the most answers it ever got, and stops there. One such request in 16 still waits in full, to find a module that joined later. Any changed setting, a filter of the app or `AT0` switches this off. A half-received long answer has at least 150 ms for each next frame. "Response pending" (7F xx 78) extends the wait to 5 s.
- **A late answer is not taken for the next one.** Waiting frames are thrown away before a request is sent. With formatting on, only an answer to *this* service (service + 40, or 7F and the service) is shown; for a two-byte request in services 01 and 09 the PID must match too.
- **Flow control** is sent as soon as the first frame arrives, before anything is printed, only while a request is open, only to the module that answered, never to all of them (7DF).
- **An interrupted command** stops at the next 10 ms slice, answers `STOPPED`, and throws away whatever else is waiting in the input, so half a command can never become a request to the car. Once a character has come, it waits for the line end or 100 ms of silence, because a command may arrive in pieces.

### Bluetooth (`ble.c`)

- Name `OBDII`. Service `FFF0`, advertised; `FFF1` notifies; `FFF2` takes writes, with and without response. This is the profile OBDLink documents for its CX, which also encrypts.
- Pairing is "Just Works" with bonding, Secure Connections only (legacy pairing compiled out). The phone's own system asks its user to pair when the app first subscribes. Outside the window NimBLE's security level is 1, which refuses a pairing request before any key exists. A phone already bonded is not affected: restoring a key does not pass through that check.
- Settings NimBLE does not have by default, and the reason: bonds saved in flash; encryption *and identity* keys exchanged both ways, or a phone is lost when it changes its private address; 3 bonds and 9 subscription records, so subscriptions never push a bond out (the radio can recognise at most 5 changing addresses, one of which NimBLE uses itself, and a phone it does not recognise is locked out); when a fourth phone pairs, the oldest goes; a phone that forgot us and pairs again inside the window replaces its old bond.
- The window closes when a phone has paired, or after 60 s. The sign is a new key being stored, not NimBLE's "pairing complete" event, which also comes when a known phone returns. The hook for it is set at each PAIR press: NimBLE replaces an earlier one when its host starts. A press also drops the present link, and a known phone that comes back while the window is open is dropped again, so a new phone can get in.
- After encryption the dongle asks for a radio turn every 15 ms, the shortest Apple is said to allow (from memory); the Mac grants it. An app waits about two turns for each answer.
- Text for a link that has ended is thrown away, never shown to the next app.
- One connection at a time: while one app is linked, others do not see the dongle. A connection that is not encrypted 30 s after connecting (60 s inside the window) is dropped. A stranger who keeps reconnecting can still be a nuisance; accepted, because the fix (advertise only to known phones) could lock the owner out.
- If the dongle has forgotten a phone, the phone must "forget" the dongle too, then PAIR is pressed.
- The PAIR press that wakes the dongle only wakes it. The button must be released and pressed again to pair.

### Power (`policy.c`, `main.c`)

- **Signs of a running engine:** the battery at 13.2 V or more (26.4 V in a 24 V vehicle), measured once a second, or an engine speed above zero in an answer (`01 0C`, alone or first in its request).
- **The dongle asks once itself.** In the last 5 seconds before it would go quiet, it asks `01 0C` once a second until the car reports a turning engine (owner, 2026-12-22). Only while an app is using the bus, only between two commands, for 200 ms at most. The app sees nothing of it and loses no command.
- **3 minutes** after the last sign it goes *quiet*: it leaves the bus and refuses the app's requests, so nothing it does keeps the car's modules awake. The Bluetooth link stays. Then it listens:
  - The bus is silent for 5 s: sleep.
  - The bus is still busy after 10 s: the car is awake by itself, as with the ignition on. Serve the app for another 3 minutes, then go quiet again, for twice as long each time (at most 640 s), because some modules take minutes to settle.
- **Woken by the bus, or restarted by a fault:** nobody may be there, so 5 s of silence are enough to sleep again. An app is served at once meanwhile.
- Pressing PAIR, or a computer on USB, starts the 3 minutes again. PAIR held for over 30 s no longer counts, and does not wake: something leans on it.
- A failed voltage reading keeps the last good one.
- Some batteries (lithium) rest above 13.2 V. After 30 minutes with nothing on the bus the voltage alone is no longer believed.
- **Starting the engine** pulls the supply so low that the board restarts (there is no ride-through), so it comes up awake. A sleeping dongle is therefore also woken by a start that dips far enough. Nothing relies on that.
- **Known limits.** (a) A car that hides its traffic from the plug behind a gateway looks parked with the ignition on and the engine off: the dongle sleeps after 3 minutes, and PAIR or an engine start with a deep enough dip wakes it. (b) A car whose voltage stays below 13.2 V while driving *and* that does not answer the standard engine-speed question is taken for parked: the app is refused for 10 s after 3 minutes, then for longer each time, up to 640 s; if the traffic is hidden too, the dongle sleeps. (c) A battery resting above 13.2 V stays awake if an app never stops asking, or if the car sends something at least every half hour. (d) A parked car that sends a frame every few seconds keeps the dongle awake. (e) Engine speed is not recognised as a later part of a combined request (`01 0D 0C`) or with `CAF0`. (f) 13.2 V is from memory, and the dongle's voltage reading has not been compared with a meter.
- Times written by another task can be a millisecond later than the clock just read. `policy_since()` calls that "no time ago"; plain subtraction calls it 49 days, and put the dongle to sleep in use.
- Never sleep while a computer is on the USB port. The port dies in deep sleep.
- Deep sleep. Wake on CAN_RX falling edge (latched) and on PAIR low. The edge latch is cleared last, after U5 is in standby, or an old edge would wake the chip at once. The SDK holds the wake pins during sleep, so they are released first thing after a wake.
- **The wake on CAN is half proven** (DC-124). On this board a 20 µs low pulse on CAN_RX, latched just before sleep, woke the chip after 83 ms; with the latch cleared it slept on until its timer. A pulse from another CAN device while it sleeps is still owed. Until then assume a sleeping dongle needs PAIR.

### Limits

| Queue or buffer | Size | When full |
|---|---|---|
| Text from the phone | 512 bytes | The rest is dropped up to the next line end, and that line answers `?` |
| One command line | 64 characters | Line ignored, answer `?` |
| CAN frames received | 64 | Newest dropped and counted; the count is logged |
| CAN frames to send | 1 | Not queued: the interpreter waits for each |
| Text to the phone | one notification | Waits up to 2 s for the radio, then drops the link |
| Bonds | 3 | Oldest replaced |

### Test profile (`CONFIG_OBD_BENCH`)

There is no second CAN device and nobody to press PAIR. The test profile re-binds the button and the car, and nothing else:

- **The button:** a key on the USB console opens the pairing window. Encryption, bonding and both gates stay on.
- **The car:** `sim.c` answers what the controller has sent. Requests go out on the real bus (120 ohm fitted at J1) in self-test mode, which needs no acknowledge. The answers are placed in the receive queue; they do not cross the bus.
- **Traffic:** `bench.c` can send real frames from the chip's **second** controller through U5, while the firmware listens, at 500 or 250 kbit/s, classical or CAN FD.
- `AT!REAL` uses a real car simulator on J1 instead of `sim.c`; otherwise real frames are ignored, so both can be wired at once. The key `b` makes the dongle ignore USB, to test the engine-off sleep.
- `AT!...` commands choose the situation. The shipping build answers `?`.
- The keys 1 to 3 restart the program once with one, two or all three layers of the Bluetooth protection left out, to show that each layer works alone. The next start is normal again.

What this cannot show, so it is owed until a second CAN device is here: acknowledging a frame, staying on a busy bus in normal mode (the two controllers cannot share the transmit pin), losing arbitration, joining a bus in mid-frame, the real path of an answer (interrupt, filter, flow-control timing), and the CAN wake.

## 5. The dialect: differences from ELM327 v1.4b

**Supported:** `Z WS D I @1`, `E L H S M R` 0/1, `SP TP` (0, 6 to 9, with `A`), `DP DPN PC`, `RV`, `ST AT0-2`, `AL NL`, `CAF0/1 CFC0/1 D0/1`, `SH` (3 or 6 digits), `CP`, `CRA CF CM AR`, `FC SH/SD/SM`, empty line repeats, response-count digit.

**Accepted, no effect** (they tune buses this board does not have, or a memory it does not need): `M0/1 AL NL BI SS FE CSM1 IB KW0/1 SW IIA WM`, and `CEA` and `V0` without a value.

**Refused with `?`:** everything else, including protocols 1 to 5 and A to C, programmable parameters, `LP`, `CSM0`, `CEA hh`, `MA/MR/MT`, `RTR`, `PB`, and requests over 7 bytes (8 with `CAF0`).

| Difference | Reason |
|---|---|
| A line feed or space does not interrupt a command | Some apps end lines with CR LF |
| An interruption discards all waiting input, not one character | Half a command must not reach the car |
| The response-count digit counts whole answers, not frames | The safe reading: a long answer is never cut |
| "Response pending" extends the wait and does not count | The real answer follows |
| Without `CRA/CF/CM`, a request to a non-OBD module (say 7C0) also accepts its ID + 8 | v1.4b needs `CRA` for this; common apps leave it out |
| `FC SM 2` sends to the normal flow-control ID | The data sheet's words would transmit with the module's own ID |
| An answer to another service or PID is not shown (formatting on) | It is a late answer to an earlier request |
| An unfinished line is not aborted after 20 s | The link has its own time-outs |
| `AT2` behaves like `AT1` | One adaptive timing is enough |
| `SP` is not stored | The search is quick and the next car may differ |
| In automatic mode, a first request after a pause that gets no answer leads to a search and is then sent once more | The car may have changed. It applies to `04` (clear codes) too |
| Protocol search tries CAN only | The board has no other bus |

## 6. Decisions

| ID | Decision | Serves | What would overturn it |
|---|---|---|---|
| D-001 | Speak ELM327 so existing apps work at once | FR-01, FR-02 | An app of our own |
| D-002 | Report as `ELM327 v1.4b`: the command set whose data sheet we followed | FR-01 | An app that needs a newer version string |
| D-003 | FFF0/FFF1/FFF2 profile, name `OBDII` | FR-01 | An app that finds only another profile |
| D-004 | Encryption and PAIR required for every byte; hold PAIR 8 s to forget all phones | FR-15 | An app that cannot pair |
| D-005 | Listen before every opening; FD-tolerant controller mode; breaker in the interrupt handler | FR-11 | Tests on a real bus |
| D-006 | The dongle does not judge what a paired phone asks (it will send a "clear codes" if told to) | FR-02 | The owner wants a read-only mode |
| D-007 | Replaced by D-010 (was: sleep after 5 minutes without bus activity or a command) | | |
| D-008 | Transmit power +9 dBm, as in the range test (25 m) | DC-113 | Poor range in a car |
| D-010 | Sleep 3 minutes after the last sign of a running engine, whatever the app does (owner, 2026-12-22). No separate low-battery sleep: a weak battery is not charging, so the same rule covers it | part of FR-12 | Measured sleep current; a car that is misjudged (limits in section 4) |
| D-011 | The dongle may ask for the engine speed itself before it goes quiet (owner, 2026-12-22) | FR-12, D-010 | A car that takes the question badly; none known |
| D-009 | Not built: CAN FD requests and raw CAN link, over-the-air update, bus monitoring (`MA`), protocol memory | none | An app that uses CAN FD (FR-03's FD half stays unmet until then) |

## 7. Build order

1. `elm.c`, `policy.c`, `sim.c` and `dialogues.txt`, tests first, on the Mac.
2. `can.c`, `bench.c`, `ble.c`, `main.c`; both profiles compile without warnings.
3. Test profile on the board: dialogues over Bluetooth, real wrong-speed traffic, no-acknowledge, soak, hang, sleep.
4. Shipping build on the board: refused when unpaired, no test code inside. It stays on the board.
5. Independent code review, fixes, all tests again, exit report. A reviewer who did not build it audits the report.

## 8. Review record

Revision 1 was reviewed by two reviewers in separate contexts on 2026-12-21, one for CAN and ELM327, one for X2, security and scope. They found six blockers. All are fixed above: the breaker reset by good frames; CAN FD at an unknown data speed; the order of joining the bus; whether listen-only reports errors at all; bonds not saved or lost with NimBLE's defaults; a test profile that switched off encryption. Dropped as not needed yet: bus monitoring, low-battery sleep. Not taken: advertising only to known phones.

**Experiment, 2026-12-21, on this board.** The chip's second controller sent real frames through U5 for 100 ms while the first listened:

| Listener at 500 kbit/s | Good | Errors |
|---|---|---|
| Classical 500 | 222 of 222 | 0 |
| Classical 250 (wrong speed) | 0 | 149 |
| Classical mixed with FD 5 Mbit/s, normal FD mode | 119 of 119 | 118: one for every FD frame |
| The same, FD tolerant mode | 119 of 119 | 0 |
| FD 5 Mbit/s only, FD tolerant mode | 0 | 0 |

**Code review, 2026-12-21**, by a reviewer who did not write the code. One blocker and nine lesser points, all taken except the repeated request, which section 5 records:

| Found | Evidence | Now |
|---|---|---|
| Could fall asleep in use when a command came between reading the clock and using it. USB hid it | Reproduced with the real `policy.c` | `policy_since()`, host tests, planted fault |
| U5 stayed on the bus through a watchdog restart | Seen on the board before, gone after | Panic wrapper and shutdown handler |
| Eight bonds, but the radio recognises five addresses at most | SDK source | Three bonds |
| A known phone could take the only link during the window | Reading | Dropped while the window is open |
| Forgetting could race with a pairing; endless input tripped the watchdog; restarts without end kept the dongle awake | Reading | Fixed |

**Found on the board:** heap damage from deleting the CAN driver too early (the soak failed before the fix and passes after it); the pairing window not closing for a new phone (found by the owner: the blue LED kept blinking).

**Attack, 2026-12-22.** Three agents that did not write the code attacked it, compared it with NASA's coding rules, and collected how such devices fail in practice. No crash and no overrun in about 335 million commands on the Mac. Found and fixed: a request without end; `quiet` not ending a request in progress; bytes shown that a short frame never held; 3 minutes awake for every single frame of a parked car; "25 days ago" taken for "now"; flow control to all modules; engine speed missed in unpadded answers; the bus held by commands that do not use it. Each has a case in `test/hostile.c` or `test/host_test.c`; `test/fuzz.c` and `test/power_model.c` run before every build.

Taken from NASA's rules: a limit for every loop, static analysis and no compiler warnings, measured stacks, stack guards pinned. Not taken, as out of proportion for a tool like this: a set number of assertions in each function, no function pointers (the host tests need them), hard limits on function length. `exchange()` is too long by that measure; split it when bus monitoring is added.
