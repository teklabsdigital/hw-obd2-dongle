// SPDX-License-Identifier: MIT
// Decisions with no hardware in them, so they can be tested on any computer.
// Times are milliseconds in a counter that wraps, so only differences are used.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "config.h"

// ---- Is this bus safe to talk to? ----
typedef struct {
    uint32_t good, errors;
    bool fd_seen;  // a CAN FD frame started: its first part was read, so the speed is right
    bool moved;    // CAN_RX went low at least once
} heard_t;

typedef enum {
    BUS_SILENT,   // nothing: may ask once
    BUS_PROVEN,   // traffic at this speed
    BUS_UNCLEAR,  // good frames and errors: listen again
    BUS_WRONG,    // traffic, but not at this speed
} verdict_t;

verdict_t policy_verdict(const heard_t *heard);

// ---- When must we let go of the bus? Used in the interrupt handler, so inline. ----
typedef struct {
    bool proven;
    int score;
} breaker_t;

static inline __attribute__((always_inline)) void breaker_good(volatile breaker_t *b)
{
    b->proven = true;
    if (b->score > 0) {
        b->score = b->score - 1;
    }
}

// True: let go now.
static inline __attribute__((always_inline)) bool breaker_error(volatile breaker_t *b)
{
    b->score = b->score + BREAKER_ERROR;
    return !b->proven || b->score >= BREAKER_TRIP;
}

// ---- PAIR button and the pairing window ----
typedef enum { BUTTON_NONE, BUTTON_PRESS, BUTTON_ERASE } button_event_t;

typedef struct {
    bool ready;  // seen released since start-up: the press that woke us does not count
    bool last, down, erased;
    uint32_t since;
} button_t;

button_event_t policy_button(button_t *b, bool pressed, uint32_t now);

typedef struct {
    bool open;
    uint32_t since;
} window_t;

bool policy_window(window_t *w, uint32_t now);  // closes it when its time is up

// ---- Links and sleep ----
// Another task may write a time after we read the clock, so it can be a little later than `now`. That is
// no time ago, not 49 days ago.
uint32_t policy_since(uint32_t then, uint32_t now);

bool policy_drop_stranger(uint32_t linked_at, uint32_t now, bool window_open);

// An app that keeps asking can keep a parked car awake, so the app has no say in this. With no sign of a
// running engine the dongle stops asking and listens. Silent bus: sleep. Traffic: the car is awake by
// itself (ignition on), so serve the app again for a while, and listen longer the next time.
typedef struct {
    bool hold;              // a computer on USB, or PAIR held
    unsigned battery_mv;
    uint32_t last_turning;  // when the car last reported an engine speed above zero...
    bool turned;            // ...if it ever did
    uint32_t last_bus;      // when anything last moved on the bus, our own frames included
} signs_t;

typedef enum { POWER_ON, POWER_QUIET, POWER_SLEEP } power_state_t;

typedef struct {
    bool woken;        // by the bus or a fault, not by a person: no traffic, no staying up
    bool quiet;
    uint32_t since;    // the last sign of life, or the start of the quiet time
    unsigned rounds;   // quiet times that found traffic
} power_t;

bool policy_charging(unsigned battery_mv);
power_state_t policy_power(power_t *p, const signs_t *signs, uint32_t now);  // start with .since = now, and .woken
bool policy_ask_engine(const power_t *p, uint32_t now);  // soon quiet: time to ask the car itself

// Restarts one after the other must not empty the car's battery. `restarts` counts those that were no
// ordinary start; true: give up and sleep until the bus or PAIR wakes us.
bool policy_give_up(uint32_t restarts);
