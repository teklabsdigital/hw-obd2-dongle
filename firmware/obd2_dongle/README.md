# OBD-II dongle firmware

This makes the dongle an ELM327-style adapter over Bluetooth LE: a phone app that knows ELM327 can read a car's CAN bus through it. Current version: 0.1.0.

> **Early firmware.** It works on the bench and on a real vehicle, and is still being tested. What was tested, how, and what was not is in [EXIT_REPORT.md](EXIT_REPORT.md). Use it at your own risk, and do not operate it while you drive.

## What it does

- Finds the car's bus by itself: CAN with 11-bit or 29-bit IDs, at 500 or 250 kbit/s. It listens before it sends, and never sends at a speed the bus contradicts.
- Answers the ELM327 v1.4b commands that apps use. The differences are listed in [DESIGN.md](DESIGN.md), section 5.
- Accepts only phones that were paired with the PAIR button. The link is encrypted.
- Gives an app about 30 readings a second (measured with a Mac and one module answering).
- Sleeps within about 3 minutes of the engine stopping, even if the app keeps asking.
- Lets go of the CAN bus and restarts if the program hangs.

It does not do CAN FD requests (it stays quiet while other modules use CAN FD), bus logging, or the older K-line cars. Apps that only know Bluetooth Classic cannot connect.

## Install a release

You need the dongle on a 12 V supply, a USB cable with bare wires on J4, and Espressif's `esptool` (5.6.0 was used).

| J4 pin | USB signal |
|---|---|
| 1 | D- |
| 2 | D+ |
| 3 | GND |

USB does not power the board. Leave the cable's 5 V wire unconnected. In a car, use a laptop that runs on its battery.

1. Download `obd2_dongle-<version>-full.bin` and `SHA256SUMS.txt` from the repository's Releases page, and compare the checksum.
2. A **new chip** has no program yet: link J3 pin 4 to pin 5 (GND) while you switch the supply on, and remove the link after step 3.
3. Write it, with your own port name:

   ```sh
   esptool --chip esp32c5 --port /dev/cu.usbmodemXXXX write-flash 0x0 obd2_dongle-<version>-full.bin
   ```

4. Switch the supply off and on. The green LED lights.

To update a dongle and keep its paired phones, write the smaller file instead: `write-flash 0x10000 obd2_dongle-<version>-update.bin`.

## Use it

1. Press **PAIR**. The blue LED flashes for up to 60 seconds, and one phone may pair in that time.
2. In the app, choose a Bluetooth LE ELM327 adapter named `OBDII`. The phone asks to pair; accept.
3. Turn the ignition on and connect. A known phone needs no PAIR press the next time.

| LED | Meaning |
|---|---|
| Green | Awake |
| Red | Traffic on the CAN bus |
| Yellow | A phone is linked |
| Blue, flashing | Pairing is open |

- **One app at a time.** While one phone is linked, others do not see the dongle.
- **Hold PAIR for 8 seconds** to forget every phone. Each phone must then forget the dongle in its Bluetooth settings too.
- **It restarts when you start the engine**, because the supply dips. The app has to connect again.
- **It sleeps** 3 minutes after the last sign of a running engine: a battery at 13.2 V or more, or an engine speed above zero. Just before that the dongle asks the car for its engine speed itself, but only if an app is using the bus. Traffic on the bus or a PAIR press should wake it. Waking by a real car's traffic and the current it draws asleep have not been measured yet, so do not leave it plugged in for days.

## Build and test it

The build needs Docker and Python 3, and has only been used on macOS. `../fw.sh` uses Espressif's ESP-IDF 5.5.6 image, pinned by its digest.

```sh
cd firmware
./fw.sh setup                 # once: esptool, exact versions
./fw.sh build obd2_dongle     # runs the tests first
./fw.sh flash obd2_dongle
./fw.sh release obd2_dongle   # the files of a release, in obd2_dongle/build/release-<version>
```

| Path | What it is |
|---|---|
| `main/elm.c`, `main/policy.c` | The ELM327 interpreter and the decisions. They know no hardware, so they are tested on the computer |
| `main/can.c`, `main/ble.c`, `main/main.c` | The CAN bus, Bluetooth, and what ties them together |
| `main/bench.c`, `main/sim.c` | The test build with its simulated car. Never plug that build into a car |
| `test/check` | All tests that need no board: dialogues, misbehaving cars, made-up commands, sleep rules, static analysis. `--plant` breaks copies of the code and its settings in 76 ways, and expects every one to be caught |
| `test/ble_replay.swift`, `test/ble_attack.swift` | The same dialogues, and an attack, over Bluetooth from a Mac to the test build |

Two more programs help with a new board: `../board_diagnostics` (LEDs, button, supply, CAN controller) and `../can_diagnostics` (this interpreter over USB instead of Bluetooth).
