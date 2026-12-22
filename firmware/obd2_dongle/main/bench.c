// SPDX-License-Identifier: MIT
// Never in a shipping build, and never for a car: it sends CAN frames nobody asked for.
//
// Console:  p open pairing   e forget all phones   s sleep 10 s   b as if USB were not there (parked)
//           0..3 restart with less protection
// Over the link, besides the commands of sim.c:
//   AT!SOAK500   the same at one speed only, for a bus with a real module on it
//   AT!SOAK   200 times: open the bus, send, be ignored, leave. The heap must not change
//   AT!BREAK  normal mode, then traffic at the wrong speed: must leave the bus
//   AT!NOACK / AT!ACK   real missing acknowledge, or self-test mode (normal here)
//   AT!REAL   a real car simulator on J1 instead of our own; any other car command ends it
//   AT!STACK  the least free stack each task ever had, on the console
//   AT!HANG   hang while on the bus: the watchdog must restart the chip, and must let go of the bus
#include "bench.h"

#include <stdio.h>
#include <string.h>

#include "can.h"
#include "driver/usb_serial_jtag.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "esp_twai.h"
#include "esp_twai_onchip.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sim.h"

#define MARK 0x0BD20000u
static RTC_NOINIT_ATTR uint32_t next_security;
static int security;
static bool real_acknowledge;
static volatile bool real_car;
static bool parked;

static twai_node_handle_t other;  // the second controller
static esp_timer_handle_t timer;
static sim_traffic_t kind;

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static void send_traffic(void *arg)
{
    static uint8_t data[64] = {1, 2, 3, 4, 5, 6, 7, 8};
    static twai_frame_t frame;
    static unsigned n;
    bool fd = kind == TRAFFIC_FD || (kind == TRAFFIC_MIXED && n++ % 2);
    if (twai_node_transmit_wait_all_done(other, 0) == ESP_OK) {
        frame = (twai_frame_t){.header = {.id = 0x123, .fdf = fd, .brs = fd},
                               .buffer = data, .buffer_len = fd ? 64 : 8};
        twai_node_transmit(other, &frame, 0);
    }
}

static void traffic(unsigned kbps)
{
    const twai_onchip_node_config_t config = {
        .io_cfg = {.tx = CAN_TX, .rx = CAN_RX, .quanta_clk_out = -1, .bus_off_indicator = -1},
        .clk_src = TWAI_CLK_SRC_PLL_F80M,
        .bit_timing = {.bitrate = kbps * 1000, .sp_permill = CAN_SAMPLE_POINT},
        .data_timing.bitrate = 5000000,
        .tx_queue_depth = 1,
        .flags.enable_self_test = true,
    };
    ESP_ERROR_CHECK(twai_new_node_onchip(&config, &other));
    ESP_ERROR_CHECK(twai_node_enable(other));
    ESP_ERROR_CHECK(esp_timer_start_periodic(timer, 1000));
}

void bench_traffic_start(void)
{
    unsigned kbps = sim_traffic_kbps(&kind);
    if (kbps) {
        traffic(kbps);
    }
}

void bench_traffic_stop(void)
{
    if (other) {
        esp_timer_stop(timer);  // its task has a higher priority than ours: it is not half-way
        can_delete(other);
        other = NULL;
    }
}

bool bench_sent(const can_frame_t *frame, unsigned kbps)
{
    return real_car || sim_sent(frame, kbps, now_ms());
}

bool bench_answer(can_frame_t *frame)
{
    return !real_car && sim_answer(frame, now_ms());
}

IRAM_ATTR bool bench_deaf(void)
{
    return !real_car;
}

bool bench_self_test(void)
{
    return !real_acknowledge;
}

int bench_security(void)
{
    return security;
}

static bool soak(unsigned other_kbps)
{
    const can_frame_t question = {.id = 0x7DF, .len = 8, .data = {2, 1, 0}};
    size_t before = 0;
    can_close();
    sim_command("NOCAR");
    for (unsigned i = 0; i <= 200; i++) {
        if (i == 1) {  // the first one may set things up
            before = heap_caps_get_free_size(MALLOC_CAP_8BIT);
        }
        // Nobody answers, so can_send() leaves the bus the moment the frame is out
        if (!can_open(i % 2 ? 500 : other_kbps) || can_send(&question) || can_is_open()) {
            return false;
        }
        esp_task_wdt_reset();
        if (!heap_caps_check_integrity_all(true)) {
            printf("BENCH soak: memory damaged after %u rounds\n", i + 1);
            return false;
        }
    }
    size_t after = heap_caps_get_free_size(MALLOC_CAP_8BIT);
    printf("BENCH soak: free heap %u before, %u after\n", (unsigned)before, (unsigned)after);
    return before == after;
}

// In normal mode, let the other controller send at the wrong speed. Its traffic takes the transmit pin
// from us, so nothing we do reaches the bus.
static bool breaks(bool proven)
{
    sim_command("OBD");
    sim_command(proven ? "T500" : "T0");  // heard while listening, so the speed counts as proven
    if (!can_open(500)) {
        return false;
    }
    kind = TRAFFIC_CLASSICAL;
    int64_t start = esp_timer_get_time();
    traffic(250);
    bool open = true;
    while (open && esp_timer_get_time() - start < 1000000) {
        vTaskDelay(1);
        open = can_is_open();
    }
    printf("BENCH wrong traffic on %s bus: %s after %d ms\n", proven ? "a proven" : "an unproven",
           open ? "still there" : "left", (int)((esp_timer_get_time() - start) / 1000));
    can_close();
    return !open;
}

bool bench_command(const char *c)
{
    if (strcmp(c, "SOAK") == 0 || strcmp(c, "SOAK500") == 0) {
        return soak(c[4] ? 500 : 250);
    }
    if (strcmp(c, "BREAK") == 0) {
        return breaks(false) && breaks(true);
    }
    if (strcmp(c, "NOACK") == 0 || strcmp(c, "ACK") == 0) {
        real_acknowledge = c[0] == 'N';
        return true;
    }
    if (strcmp(c, "REAL") == 0) {
        sim_command("OBD");  // no traffic of our own
        real_car = real_acknowledge = true;
        can_close();
        return true;
    }
    if (strcmp(c, "STACK") == 0) {
        static const char *const tasks[] = {"interpreter", "main", "nimble_host", "esp_timer", "Tmr Svc", "IDLE"};
        for (size_t i = 0; i < sizeof tasks / sizeof *tasks; i++) {
            TaskHandle_t t = xTaskGetHandle(tasks[i]);
            printf("BENCH stack: %s %d bytes never used\n", tasks[i], t ? (int)uxTaskGetStackHighWaterMark(t) : -1);
        }
        printf("BENCH heap: %u bytes free, %u at the least\n", (unsigned)heap_caps_get_free_size(MALLOC_CAP_8BIT),
               (unsigned)heap_caps_get_minimum_free_size(MALLOC_CAP_8BIT));
        return true;
    }
    if (strcmp(c, "HANG") == 0) {
        sim_command("OBD");
        can_open(500);
        for (;;) {
            vTaskDelay(100);
        }
    }
    if (!sim_command(c)) {
        return false;
    }
    if (real_car && c[0] != 'T') {
        real_car = real_acknowledge = false;
        can_close();
    }
    return true;
}

int bench_key(void)
{
    char c;
    if (!usb_serial_jtag_is_connected() || fread(&c, 1, 1, stdin) != 1) {
        clearerr(stdin);
        return 0;
    }
    if (c >= '0' && c <= '3') {
        next_security = MARK | (uint32_t)(c - '0');
        esp_restart();
    }
    if (c == 'b') {
        parked = true;
        printf("BENCH as if parked, without USB\n");
    }
    return c;
}

bool bench_parked(void)
{
    return parked;
}

void bench_start(void)
{
    const esp_timer_create_args_t args = {.callback = send_traffic, .name = "traffic"};
    ESP_ERROR_CHECK(esp_timer_create(&args, &timer));
    setvbuf(stdin, NULL, _IONBF, 0);

    if ((next_security & ~3u) == MARK) {
        security = (int)(next_security & 3);
    }
    next_security = 0;  // for one start only
    vTaskDelay(pdMS_TO_TICKS(500));
    printf("\n*** TEST BUILD: simulated car, security level %d. Never plug this into a car. ***\n", security);
    while (!usb_serial_jtag_is_connected()) {
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}
