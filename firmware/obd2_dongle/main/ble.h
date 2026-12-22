// SPDX-License-Identifier: MIT
// Bluetooth LE: a serial port in the shape phone apps know, for paired phones only.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define BLE_NEW_LINK '\x02'  // in the input: everything before this came over a link that has ended

void ble_init(void);

// For the task that runs the interpreter
int ble_read(unsigned wait_ms);  // next character, or -1
void ble_print(const char *text, size_t length);
void ble_flush(void);

// For the main loop
void ble_tick(uint32_t now);
void ble_pair(uint32_t now);  // PAIR pressed: let one new phone in
void ble_forget(void);        // PAIR held: no phone is known any more
bool ble_linked(void);
bool ble_pairing(void);
void ble_stop(void);          // before sleep
