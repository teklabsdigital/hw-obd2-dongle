// SPDX-License-Identifier: MIT
// A simulated car, for the host tests and the test profile. No hardware. Never in a shipping build.
#pragma once
#include "elm.h"

typedef enum { TRAFFIC_NONE, TRAFFIC_CLASSICAL, TRAFFIC_FD, TRAFFIC_MIXED } sim_traffic_t;

bool sim_command(const char *command);  // the part after "AT!"; false: unknown
unsigned sim_traffic_kbps(sim_traffic_t *kind);  // what other modules are sending; 0: nothing
void sim_reset(void);                            // forget answers still to come
bool sim_sent(const can_frame_t *frame, unsigned kbps, uint32_t now);  // false: nobody acknowledged
bool sim_answer(can_frame_t *frame, uint32_t now);                     // true: an answer is due
