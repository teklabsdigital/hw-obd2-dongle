// SPDX-License-Identifier: MIT
#include "can.h"

#include <stdio.h>
#include <string.h>

#include "bench.h"
#include "driver/gpio.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_rom_gpio.h"
#include "esp_rom_sys.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_twai.h"
#include "esp_twai_onchip.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/timers.h"
#include "soc/gpio_struct.h"
#include "hal/twaifd_ll.h"
#include "policy.h"
#include "soc/gpio_sig_map.h"

static twai_node_handle_t node;
static unsigned speed;
static bool listening;

// Shared with the interrupt handlers
static QueueHandle_t received;
static SemaphoreHandle_t send_done;
static volatile bool send_ok, arbitration_lost, tripped, moved, activity;
static volatile uint32_t good, errors, dropped;
static volatile breaker_t breaker;
static volatile uint32_t filter_id, filter_mask;
static volatile bool filter_ext;

// ---- Interrupt handlers (in RAM: a flash write must not delay the breaker) ----

static inline __attribute__((always_inline)) bool wanted(uint32_t id, bool ext)
{
    return ext == filter_ext && ((id ^ filter_id) & filter_mask) == 0;
}

static IRAM_ATTR bool on_received(twai_node_handle_t n, const twai_rx_done_event_data_t *event, void *arg)
{
    BaseType_t woken = pdFALSE;
    can_frame_t f = {0};
    twai_frame_t frame = {.buffer = f.data, .buffer_len = sizeof f.data};
    if (twai_node_receive_from_isr(n, &frame) != ESP_OK) {
        return false;
    }
    good = good + 1;
    breaker_good(&breaker);
    if (listening || bench_deaf() || frame.header.rtr || !wanted(frame.header.id, frame.header.ide)) {
        return false;
    }
    f.id = frame.header.id;
    f.ext = frame.header.ide;
    f.len = frame.header.dlc > 8 ? 8 : frame.header.dlc;
    if (xQueueSendFromISR(received, &f, &woken) != pdTRUE) {
        dropped = dropped + 1;
    }
    return woken;
}

static IRAM_ATTR bool on_error(twai_node_handle_t n, const twai_error_event_data_t *event, void *arg)
{
    // After a lost arbitration the other flags are left over from an earlier error. A CRC error
    // comes with no flag at all, so everything else counts.
    if (event->err_flags.arb_lost) {
        arbitration_lost = true;
        return false;
    }
    errors = errors + 1;
    if (!listening && breaker_error(&breaker)) {
        gpio_set_level(CAN_STB, 1);
        tripped = true;
    }
    return false;
}

static IRAM_ATTR bool on_sent(twai_node_handle_t n, const twai_tx_done_event_data_t *event, void *arg)
{
    BaseType_t woken = pdFALSE;
    send_ok = event->is_tx_success;
    xSemaphoreGiveFromISR(send_done, &woken);
    return woken;
}

// One falling edge, then off until can_activity() or listen() turns it on again: a busy bus has
// hundreds of thousands a second.
static IRAM_ATTR void on_edge(void *arg)
{
    moved = true;
    activity = true;
    gpio_intr_disable(CAN_RX);
}

// ---- Joining and leaving the bus ----

static void pins_idle(void)
{
    gpio_set_level(CAN_STB, 1);
    gpio_set_level(CAN_TX, 1);
    gpio_set_direction(CAN_TX, GPIO_MODE_OUTPUT);
    esp_rom_gpio_connect_out_signal(CAN_TX, SIG_GPIO_OUT_IDX, false, false);
    gpio_set_direction(CAN_RX, GPIO_MODE_INPUT);
}

IRAM_ATTR void can_standby(void)
{
    gpio_set_level(CAN_STB, 1);
    gpio_set_level(CAN_SHDN, 0);
}

// A restart does not reset the pins or the CAN controller: they would stay on the bus until can_init().
// The SDK calls this for every panic, the watchdogs' included (linker option --wrap in CMakeLists.txt).
void __real_esp_panic_handler(void *info);
void __wrap_esp_panic_handler(void *info);
IRAM_ATTR void __wrap_esp_panic_handler(void *info)
{
    can_standby();
    __real_esp_panic_handler(info);
}

void can_init(void)
{
    if ((GPIO.enable.val & ~GPIO.out.val) & BIT(CAN_STB)) {
        printf("CAN: the restart left the transceiver on the bus\n");
    }
    can_standby();
    ESP_ERROR_CHECK(esp_register_shutdown_handler(can_standby));  // the same for esp_restart()
    pins_idle();
    ESP_ERROR_CHECK(gpio_set_direction(CAN_STB, GPIO_MODE_OUTPUT));
    ESP_ERROR_CHECK(gpio_set_direction(CAN_SHDN, GPIO_MODE_OUTPUT));

    static StaticQueue_t queue;
    static uint8_t storage[CAN_RX_FRAMES * sizeof(can_frame_t)];
    static StaticSemaphore_t semaphore;
    received = xQueueCreateStatic(CAN_RX_FRAMES, sizeof(can_frame_t), storage, &queue);
    send_done = xSemaphoreCreateBinaryStatic(&semaphore);

    ESP_ERROR_CHECK(gpio_set_intr_type(CAN_RX, GPIO_INTR_NEGEDGE));
    ESP_ERROR_CHECK(gpio_install_isr_service(ESP_INTR_FLAG_IRAM));
    ESP_ERROR_CHECK(gpio_isr_handler_add(CAN_RX, on_edge, NULL));
}

static void reached(void *arg, uint32_t unused)
{
    xSemaphoreGive(arg);
}

// After a frame, the driver's interrupt handler leaves work for the timer task that uses the node's
// memory. Deleting the node first corrupts the heap, so let everything waiting there run out.
void can_delete(struct twai_node_base *n)
{
    static StaticSemaphore_t storage;
    SemaphoreHandle_t done = xSemaphoreCreateBinaryStatic(&storage);
    twai_node_disable(n);  // no more interrupts; fails if the controller has already gone bus-off
    if (xTimerPendFunctionCall(reached, done, 0, pdMS_TO_TICKS(100)) != pdPASS ||
        xSemaphoreTake(done, pdMS_TO_TICKS(1000)) != pdTRUE) {
        printf("CAN: timer task is stuck, restarting\n");
        esp_restart();
    }
    ESP_ERROR_CHECK(twai_node_delete(n));
}

static bool join(unsigned kbps, bool listen)
{
    const twai_onchip_node_config_t config = {
        // Listening has no transmit pin at all, whatever the controller does
        .io_cfg = {.tx = listen ? -1 : CAN_TX, .rx = CAN_RX, .quanta_clk_out = -1, .bus_off_indicator = -1},
        .clk_src = TWAI_CLK_SRC_PLL_F80M,
        .bit_timing = {.bitrate = kbps * 1000, .sp_permill = CAN_SAMPLE_POINT},
        .fail_retry_cnt = 0,
        .tx_queue_depth = 1,
        .flags = {.enable_listen_only = listen, .enable_self_test = !listen && bench_self_test()},
    };
    const twai_event_callbacks_t callbacks = {
        .on_rx_done = on_received, .on_tx_done = on_sent, .on_error = on_error};
    esp_err_t err = twai_new_node_onchip(&config, &node);
    if (err != ESP_OK) {
        printf("CAN: no controller, error %s\n", esp_err_to_name(err));
        node = NULL;
        pins_idle();
        return false;
    }
    // CAN FD tolerant (chip manual 38.3.7.6): wait out CAN FD frames instead of flagging an error.
    // The driver has no option for it. Only one controller is in use here, so it is number 0.
    TWAI0.mode_settings.fde = 0;
    TWAI0.mode_settings.pex = 1;
    ESP_ERROR_CHECK(twai_node_register_event_callbacks(node, &callbacks, NULL));

    listening = listen;
    tripped = false;
    good = errors = 0;
    gpio_set_level(CAN_SHDN, 0);
    gpio_set_level(CAN_STB, 0);
    esp_rom_delay_us(CAN_SETTLE_US);
    if (listen) {
        bench_traffic_start();
    }

    // Enabling waits for 11 recessive bits with no time limit, so a bus that is stuck stops here
    int64_t limit = esp_timer_get_time() + CAN_RECESSIVE_MS * 1000;
    while (gpio_get_level(CAN_RX) == 0) {
        if (esp_timer_get_time() > limit) {
            printf("CAN: bus stuck dominant\n");
            can_close();
            return false;
        }
    }
    err = twai_node_enable(node);
    if (err != ESP_OK) {
        printf("CAN: cannot start, error %s\n", esp_err_to_name(err));
        can_close();
        return false;
    }
    return true;
}

void can_close(void)
{
    if (!node) {
        return;
    }
    gpio_set_level(CAN_STB, 1);  // off the bus before the controller lets go of the pin
    bench_traffic_stop();
    can_delete(node);
    node = NULL;
    pins_idle();
    if (dropped) {
        printf("CAN: %lu frames dropped, queue full\n", (unsigned long)dropped);
        dropped = 0;
    }
}

bool can_open(unsigned kbps)
{
    static const char *const words[] = {"silent", "traffic at this speed", "errors among good frames",
                                        "wrong speed"};
    heard_t heard = {0};
    verdict_t verdict = BUS_UNCLEAR;

    can_close();
    for (unsigned i = 0; i < CAN_LISTEN_TRIES && verdict == BUS_UNCLEAR; i++) {
        if (!join(kbps, true)) {
            return false;
        }
        moved = false;
        gpio_intr_enable(CAN_RX);
        vTaskDelay(pdMS_TO_TICKS(CAN_LISTEN_MS));
        heard = (heard_t){.good = good, .errors = errors, .fd_seen = TWAI0.status.pexs, .moved = moved};
        verdict = policy_verdict(&heard);
        can_close();
    }
    printf("CAN %u kbit/s: %s (%lu good, %lu errors%s)\n", kbps, words[verdict],
           (unsigned long)heard.good, (unsigned long)heard.errors, heard.fd_seen ? ", CAN FD" : "");
    if (verdict == BUS_WRONG || verdict == BUS_UNCLEAR) {
        return false;
    }
    breaker = (breaker_t){.proven = verdict == BUS_PROVEN};
    speed = kbps;
    return join(kbps, false);
}

bool can_is_open(void)
{
    if (node && tripped) {
        printf("CAN: too many bus errors (%lu), left the bus\n", (unsigned long)errors);
        can_close();
    }
    return node != NULL;
}

void can_filter(uint32_t id, uint32_t mask, bool ext)
{
    portDISABLE_INTERRUPTS();
    filter_id = id;
    filter_mask = mask & (ext ? TWAI_EXT_ID_MASK : TWAI_STD_ID_MASK);
    filter_ext = ext;
    portENABLE_INTERRUPTS();
}

bool can_send(const can_frame_t *f)
{
    // The driver keeps pointers to these until the frame is gone
    static twai_frame_t frame;
    static uint8_t data[8];
    const int64_t limit = esp_timer_get_time() + CAN_SEND_MS * 1000;
    unsigned failures = 0;

    if (!can_is_open()) {
        return false;
    }
    memcpy(data, f->data, sizeof data);
    frame = (twai_frame_t){
        .header = {.id = f->id, .ide = f->ext, .dlc = f->len}, .buffer = data, .buffer_len = f->len};
    for (;;) {
        int64_t left_ms = (limit - esp_timer_get_time()) / 1000;
        arbitration_lost = false;
        xSemaphoreTake(send_done, 0);
        if (left_ms <= 0 || twai_node_transmit(node, &frame, 0) != ESP_OK ||
            xSemaphoreTake(send_done, pdMS_TO_TICKS(left_ms)) != pdTRUE) {
            printf("CAN: could not send in time\n");
            break;
        }
        if (send_ok) {
            breaker.proven = true;
            if (bench_sent(f, speed)) {
                return true;
            }
            printf("CAN: nobody acknowledged (simulated)\n");
            break;
        }
        if (arbitration_lost) {
            continue;  // another module goes first: normal
        }
        if (tripped || !breaker.proven || ++failures >= CAN_SEND_FAILURES) {
            printf("CAN: frame not accepted, left the bus\n");
            break;
        }
    }
    can_close();  // the driver cannot take a frame back, so end it here
    return false;
}

int can_receive(can_frame_t *f, unsigned wait_ms)
{
    if (!can_is_open()) {
        return -1;
    }
    for (can_frame_t answer; bench_answer(&answer);) {
        if (wanted(answer.id, answer.ext)) {
            xQueueSend(received, &answer, 0);
        }
    }
    return xQueueReceive(received, f, pdMS_TO_TICKS(wait_ms)) == pdTRUE;
}

bool can_activity(void)
{
    bool seen = activity;
    activity = false;
    gpio_intr_enable(CAN_RX);
    return seen;
}
