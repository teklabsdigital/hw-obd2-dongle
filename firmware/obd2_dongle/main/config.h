// SPDX-License-Identifier: MIT
// Every figure that may be tuned, in one place. DESIGN.md says why each one was chosen.
#pragma once

// Bluetooth
#define NAME_SHIPPING "OBDII"
#define NAME_BENCH "OBD BENCH"
#define PAIR_WINDOW_MS 60000      // a phone may pair for this long after a PAIR press
#define PAIR_ERASE_MS 8000        // holding PAIR this long forgets every phone
#define STRANGER_MS 30000         // an unencrypted link is dropped after this
#define PRINT_TIMEOUT_MS 2000     // the phone must take a notification within this
#define RADIO_DEAD_MS 10000       // neither advertising nor linked: restart
#define INPUT_BYTES 512
#define REST_OF_LINE_MS 100       // longer than the gap between two pieces of one command

// CAN
#define CAN_LISTEN_MS 100
#define CAN_LISTEN_TRIES 3
#define CAN_SEND_MS 200           // covers lost arbitrations on a busy bus
#define CAN_SEND_FAILURES 3       // in a row, at a proven speed
#define CAN_RX_FRAMES 64
#define CAN_SETTLE_US 300         // SHDN low to normal mode: 200 us max (TCAN3414 datasheet 5.9)
#define CAN_RECESSIVE_MS 10
#define CAN_SAMPLE_POINT 800      // per mille; from memory, not verified against SAE J2284
#define BREAKER_ERROR 8           // each bus error adds this, each good frame takes 1 away
#define BREAKER_TRIP 64

// ELM327
#define ELM_LINE 64
#define ELM_ST_DEFAULT 50         // x 4 ms = 200 ms (ELM327DSH page 25)
#define ELM_GAP_MIN_MS 50
#define ELM_LONG_MIN_MS 150       // wait for the next frame of a long answer
#define ELM_PENDING_MS 5000       // after "response pending"
#define ELM_REQUEST_MS 30000      // one request ends after this, whatever the car goes on sending
#define ELM_RECHECK 16            // every so many quick answers, wait in full for a module not seen before
#define ELM_IDLE_MS 30000         // leave the bus after this long without a request
#define ELM_SLICE_MS 10
#define REST_EVERY_MS 50

// Power
#define ENGINE_OFF_MS (3 * 60 * 1000)      // no sign of a running engine for this long: stop asking
#define ASK_BEFORE_MS 5000                // before that, ask the car for its engine speed ourselves
#define ASK_WAIT_MS 200                   // an app may be waiting: no longer than this
#define QUIET_SILENT_MS 5000              // then sleep, once the bus has been silent for this long
#define QUIET_FIRST_MS 10000              // the bus is not silent: ask again after this, twice as long each time
#define QUIET_DOUBLINGS 6                 // at most, so 640 s
#define CHARGING_12V_MV 13200             // a resting lead-acid battery is below this. From memory, tune in cars
#define CHARGING_24V_MV (2 * CHARGING_12V_MV)
#define SYSTEM_24V_MV 18000               // above this it is a 24 V vehicle
#define CHARGING_ALONE_MS (30 * 60 * 1000)  // voltage with no bus traffic is believed for this long
#define BATTERY_EVERY_MS 1000
#define HOLD_MAX_MS 30000                 // PAIR pressed for longer: something leans on it
#define BENCH_SLEEP_S 10
#define BATTERY_DIODE_MV 700      // D1 forward drop, typical
#define TICK_MS 20
#define RESTARTS_MAX 5            // then sleep. The count starts again after:
#define HEALTHY_MS 60000
