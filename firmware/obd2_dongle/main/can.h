// SPDX-License-Identifier: MIT
// The CAN controller and the transceiver U5. The only file that can put a frame on the bus.
#pragma once
#include "elm.h"

#define CAN_RX GPIO_NUM_0
#define CAN_SHDN GPIO_NUM_5  // high = transceiver off
#define CAN_TX GPIO_NUM_8
#define CAN_STB GPIO_NUM_27  // high = transceiver in standby, deaf to CAN_TX

void can_init(void);
bool can_open(unsigned kbps);  // listens first; false: refused
void can_close(void);
bool can_is_open(void);
bool can_send(const can_frame_t *frame);
int can_receive(can_frame_t *frame, unsigned wait_ms);
void can_filter(uint32_t id, uint32_t mask, bool ext);
void can_standby(void);   // deaf to CAN_TX at once, whatever the rest is doing; still wakes on the bus
bool can_activity(void);  // anything on the bus since the last call? Works in standby too.

struct twai_node_base;
void can_delete(struct twai_node_base *node);  // the one safe way to delete a controller
