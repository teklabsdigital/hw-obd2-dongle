// SPDX-License-Identifier: MIT
// Test profile only (CONFIG_OBD_BENCH): a simulated car, real traffic from the chip's second CAN
// controller, and one-letter commands on the USB console. In a shipping build all of it is nothing.
#pragma once
#include "elm.h"
#include "sdkconfig.h"

// How much of the Bluetooth protection the next start leaves out (console commands 1 to 3)
enum {
    BENCH_SECURE,
    BENCH_PLANT_FLAGS,   // no ENC flags: the start-up check must stop the program
    BENCH_NO_FLAGS,      // nor the start-up check: the test in the write handler must refuse
    BENCH_NO_LINK_TEST,  // nor that test: anybody can write
};

#if CONFIG_OBD_BENCH
void bench_start(void);  // stops here without a computer on USB
int bench_key(void);     // a console command for the main loop, or 0
int bench_security(void);
bool bench_parked(void);     // USB does not keep it awake
bool bench_self_test(void);  // no other module here to acknowledge our frames
void bench_traffic_start(void);
void bench_traffic_stop(void);
bool bench_sent(const can_frame_t *frame, unsigned kbps);
bool bench_answer(can_frame_t *frame);
bool bench_deaf(void);  // the simulated car talks: ignore a real one on the same wires
bool bench_command(const char *command);  // the part after AT!
#define BENCH_COMMAND bench_command
#define BENCH_WAKE_S BENCH_SLEEP_S  // nobody here to press PAIR
#else
static inline void bench_start(void) {}
static inline int bench_key(void) { return 0; }
static inline int bench_security(void) { return BENCH_SECURE; }
static inline bool bench_parked(void) { return false; }
static inline bool bench_self_test(void) { return false; }
static inline void bench_traffic_start(void) {}
static inline void bench_traffic_stop(void) {}
static inline bool bench_sent(const can_frame_t *frame, unsigned kbps) { return true; }
static inline bool bench_answer(can_frame_t *frame) { return false; }
#define bench_deaf() false  // used in an interrupt handler
#define BENCH_COMMAND NULL
#define BENCH_WAKE_S 0
#endif
