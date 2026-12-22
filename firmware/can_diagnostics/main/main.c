// SPDX-License-Identifier: MIT
// CAN test without Bluetooth: the ELM327 interpreter and the CAN driver of ../obd2_dongle on the USB
// console. ask.py sends the commands. Like the dongle, it sends on CAN only when asked to.
// AT RV always says 0.0V here: board_diagnostics measures the supply.
#include <stdio.h>

#include "can.h"
#include "driver/usb_serial_jtag.h"
#include "elm.h"
#include "esp_err.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static int read_char(unsigned wait_ms)
{
    uint8_t c;
    return usb_serial_jtag_read_bytes(&c, 1, pdMS_TO_TICKS(wait_ms)) == 1 ? c : -1;
}

static bool interrupted(void)
{
    bool any = false;
    while (read_char(0) >= 0) {
        any = true;
    }
    return any;
}

static void print(const char *text, size_t length)
{
    usb_serial_jtag_write_bytes(text, length, pdMS_TO_TICKS(1000));
}

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static unsigned battery_mv(void)
{
    return 0;
}

void app_main(void)
{
    static const elm_port_t port = {
        .open = can_open,
        .close = can_close,
        .is_open = can_is_open,
        .send = can_send,
        .receive = can_receive,
        .filter = can_filter,
        .interrupted = interrupted,
        .print = print,
        .now_ms = now_ms,
        .battery_mv = battery_mv,
    };
    static elm_t elm;
    usb_serial_jtag_driver_config_t usb = {.tx_buffer_size = 1024, .rx_buffer_size = 1024};

    can_init();
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usb));
    elm_start(&elm, &port);
    for (;;) {
        int c = read_char(1000);
        if (c >= 0) {
            elm_input(&elm, (char)c);
        } else {
            elm_idle(&elm);
        }
    }
}
