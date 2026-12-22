// SPDX-License-Identifier: MIT
// ELM327 interpreter: text from an app in, CAN requests out, text back. It knows no hardware; the
// functions in elm_port_t are all it can do. "DSH page n" is the ELM327 v1.4b data sheet, ELM327DSH.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "config.h"

#define ELM_LOST '\x01'  // put before a line end when some of that line was lost

typedef struct {
    uint32_t id;
    bool ext;  // 29-bit ID
    uint8_t len;
    uint8_t data[8];
} can_frame_t;

typedef struct {
    bool (*open)(unsigned kbps);  // listens first; false: this bus must not be talked to
    void (*close)(void);
    bool (*is_open)(void);        // false again after a bus failure
    bool (*send)(const can_frame_t *frame);
    int (*receive)(can_frame_t *frame, unsigned wait_ms);  // 1 frame, 0 none, -1 the bus failed
    void (*filter)(uint32_t id, uint32_t mask, bool ext);  // which frames receive() gives
    bool (*interrupted)(void);    // the app sent something, or left; discards what it sent
    void (*print)(const char *text, size_t length);
    uint32_t (*now_ms)(void);
    unsigned (*battery_mv)(void);
    void (*engine_turning)(void);  // the car reported an engine speed above zero; may be NULL
    bool (*bench)(const char *command);  // test profile only, else NULL
} elm_port_t;

typedef struct {
    const elm_port_t *port;

    char line[ELM_LINE + 1];  // as typed, for the echo
    char last[ELM_LINE + 1];  // the last command, for an empty line
    unsigned length;
    bool bad_line;

    // Settings (AT commands)
    bool echo, linefeed, headers, spaces, show_dlc, format, flow_control, responses;
    uint8_t adaptive, timeout;
    uint8_t protocol;  // 6 to 9; 0: not known yet
    bool automatic;
    bool header_set, filter_set, mask_set;
    uint32_t header, filter_id, filter_mask;
    uint8_t priority;
    uint8_t fc_mode, fc_length, fc_data[5];
    bool fc_header_set;
    uint32_t fc_header;

    // This connection
    bool learned;
    uint32_t slowest_ms, last_used;
    uint8_t answers[256];  // how many answers each request 01 xx got at most; 0: not known
    uint8_t quick;         // requests since the last wait in full
} elm_t;

void elm_start(elm_t *e, const elm_port_t *port);  // also for every new link
void elm_input(elm_t *e, char c);
void elm_idle(elm_t *e);  // call now and then while no input comes
void elm_ask_engine(elm_t *e);  // does the engine turn? Only if the bus is in use; between two commands
