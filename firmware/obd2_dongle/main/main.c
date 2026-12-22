// SPDX-License-Identifier: MIT
// OBD-II dongle: ties the interpreter to the car and the phone, and looks after lamps, button,
// battery and sleep. DESIGN.md has the reasons.
#include <stdio.h>

#include "bench.h"
#include "ble.h"
#include "can.h"
#include "config.h"
#include "driver/gpio.h"
#include "driver/rtc_io.h"
#include "driver/usb_serial_jtag.h"
#include "elm.h"
#include "esp_app_desc.h"
#include "esp_attr.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_err.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "policy.h"
#include "soc/lp_gpio_struct.h"

// Lamps light when low
#define LED_AWAKE GPIO_NUM_9
#define LED_CAN GPIO_NUM_10
#define LED_LINK GPIO_NUM_23
#define LED_PAIR GPIO_NUM_24
#define BUTTON GPIO_NUM_6             // low when pressed
#define BATTERY_CHANNEL ADC_CHANNEL_0  // GPIO1, 1M / 33k divider

static adc_oneshot_unit_handle_t adc;
static adc_cali_handle_t calibration;
static volatile unsigned battery;        // millivolts
static volatile uint32_t last_turning;   // the car reported a turning engine
static volatile bool turned;
static volatile bool quiet;              // the engine is off: ask the car nothing
static volatile bool ask_engine;         // for the interpreter: it alone uses the bus
static volatile bool stop, stopped;

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

// ---- The interpreter's side ----

static bool new_link;  // the link this command came from has ended

// Throws away all that has come. A command may come in pieces, so once something has, wait for its
// line end (or a pause): the tail of a command must never run as a command of its own.
static bool interrupted(void)
{
    bool any = false, line_open = false;
    esp_task_wdt_reset();
    while (!new_link) {
        esp_task_wdt_reset();  // a phone that never stops talking is not a hang
        int c = ble_read(line_open ? REST_OF_LINE_MS : 0);
        if (c < 0) {
            break;
        }
        line_open = c == '\r' ? false : line_open || c != ' ';
        if (c == BLE_NEW_LINK) {
            new_link = true;
        } else if (c != ' ') {
            any = true;
        }
    }
    return any || new_link || stop || quiet;
}

static int receive(can_frame_t *frame, unsigned wait_ms)
{
    static uint32_t rested;
    if (wait_ms) {
        ble_flush();
        if (now_ms() - rested >= REST_EVERY_MS) {  // a flood of frames must not starve the other tasks
            vTaskDelay(1);
            rested = now_ms();
        }
    }
    return can_receive(frame, wait_ms);
}

static void print(const char *text, size_t length)
{
    ble_print(text, length);
    if (length && text[length - 1] == '>') {
        ble_flush();
    }
}

static bool open_bus(unsigned kbps)
{
    return !quiet && can_open(kbps);
}

static void engine_turning(void)
{
    last_turning = now_ms();
    turned = true;
}

static unsigned battery_mv(void)
{
    return battery;
}

static unsigned measure_battery(void)  // the last good reading if this one fails: 0 V would mean "parked"
{
    int sum = 0;
    for (unsigned i = 0; i < 16; i++) {
        int mv = 0;
        if (adc_oneshot_get_calibrated_result(adc, calibration, BATTERY_CHANNEL, &mv) != ESP_OK) {
            return battery;
        }
        sum += mv;
    }
    return (unsigned)(sum / 16) * 1033 / 33 + BATTERY_DIODE_MV;
}

static void interpreter_task(void *arg)
{
    static const elm_port_t port = {
        .open = open_bus,
        .close = can_close,
        .is_open = can_is_open,
        .send = can_send,
        .receive = receive,
        .filter = can_filter,
        .interrupted = interrupted,
        .print = print,
        .now_ms = now_ms,
        .battery_mv = battery_mv,
        .engine_turning = engine_turning,
        .bench = BENCH_COMMAND,
    };
    static elm_t elm;
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));
    elm_start(&elm, &port);
    while (!stop) {
        esp_task_wdt_reset();
        int c = new_link ? BLE_NEW_LINK : ble_read(1000);
        if (quiet) {
            can_close();
        }
        if (c == BLE_NEW_LINK) {
            new_link = false;
            elm_start(&elm, &port);  // leaves the bus too
        } else if (c >= 0) {
            elm_input(&elm, (char)c);
        }
        elm_idle(&elm);
        if (ask_engine && !quiet) {
            ask_engine = false;
            elm_ask_engine(&elm);
        }
    }
    can_close();
    esp_task_wdt_delete(NULL);
    stopped = true;
    vTaskSuspend(NULL);
}

// ---- Start and sleep ----

static void set_up_pins(void)
{
    static const gpio_num_t lamps[] = {LED_AWAKE, LED_CAN, LED_LINK, LED_PAIR};
    static const gpio_num_t unused[] = {GPIO_NUM_2, GPIO_NUM_3, GPIO_NUM_4, GPIO_NUM_15, GPIO_NUM_25, GPIO_NUM_26};
    // Sleep holds the wake pins as they were
    rtc_gpio_hold_dis(CAN_RX);
    rtc_gpio_hold_dis(BUTTON);
    can_init();
    for (unsigned i = 0; i < sizeof lamps / sizeof *lamps; i++) {
        gpio_set_level(lamps[i], 1);
        ESP_ERROR_CHECK(gpio_set_direction(lamps[i], GPIO_MODE_OUTPUT));
    }
    for (unsigned i = 0; i < sizeof unused / sizeof *unused; i++) {
        ESP_ERROR_CHECK(gpio_set_direction(unused[i], GPIO_MODE_INPUT));
        ESP_ERROR_CHECK(gpio_set_pull_mode(unused[i], GPIO_PULLUP_ONLY));
    }
    ESP_ERROR_CHECK(gpio_set_direction(BUTTON, GPIO_MODE_INPUT));
}

static void set_up_battery(void)
{
    const adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    const adc_oneshot_chan_cfg_t channel = {.atten = ADC_ATTEN_DB_6, .bitwidth = ADC_BITWIDTH_DEFAULT};
    const adc_cali_curve_fitting_config_t curve = {
        .unit_id = ADC_UNIT_1, .chan = BATTERY_CHANNEL, .atten = ADC_ATTEN_DB_6, .bitwidth = ADC_BITWIDTH_DEFAULT};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &adc));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, BATTERY_CHANNEL, &channel));
    ESP_ERROR_CHECK(adc_cali_create_scheme_curve_fitting(&curve, &calibration));
}

static void deep_sleep(unsigned seconds);

static void go_to_sleep(unsigned seconds)  // 0: until the bus or PAIR wakes us
{
    printf("Sleeping\n");
    stop = true;
    ble_stop();
    for (unsigned i = 0; i < 150 && !stopped; i++) {
        esp_task_wdt_reset();
        vTaskDelay(pdMS_TO_TICKS(20));
    }
    can_standby();  // whatever became of the interpreter
    deep_sleep(seconds);
}

static void deep_sleep(unsigned seconds)
{
    gpio_set_level(LED_AWAKE, 1);
    gpio_set_level(LED_CAN, 1);
    gpio_set_level(LED_LINK, 1);
    gpio_set_level(LED_PAIR, 1);

    // A button that is stuck down would wake us at once, for ever
    uint64_t wake = BIT64(CAN_RX) | (gpio_get_level(BUTTON) ? BIT64(BUTTON) : 0);
    ESP_ERROR_CHECK(esp_deep_sleep_enable_gpio_wakeup(wake, ESP_GPIO_WAKEUP_GPIO_LOW));
    // In standby U5 only pulses CAN_RX, so wake on a falling edge, which the chip remembers
    ESP_ERROR_CHECK(rtc_gpio_wakeup_enable(CAN_RX, GPIO_INTR_NEGEDGE));
    if (seconds) {
        ESP_ERROR_CHECK(esp_sleep_enable_timer_wakeup(seconds * 1000000ULL));
    }
    LP_GPIO.pinn[CAN_RX].pinn_edge_wakeup_clr = 1;  // last: forget the edges of the time before
    esp_deep_sleep_start();
}

// Counts restarts that nobody asked for. Not zeroed by a restart, only by losing power.
static RTC_NOINIT_ATTR uint32_t restarts;
#define RESTARTS_MARK 0xD0D00000u

static bool broken_start(void)
{
    esp_reset_reason_t why = esp_reset_reason();
    return why == ESP_RST_PANIC || why == ESP_RST_INT_WDT || why == ESP_RST_TASK_WDT ||
           why == ESP_RST_WDT || why == ESP_RST_SW || why == ESP_RST_CPU_LOCKUP;
}

static void give_up_if_broken(void)
{
    const bool broken = broken_start();
    if (!broken || (restarts & 0xFFFF0000u) != RESTARTS_MARK) {
        restarts = RESTARTS_MARK;
    }
    restarts += broken;
    if (policy_give_up(restarts - RESTARTS_MARK)) {
        printf("Restarted %d times in a row, sleeping\n", RESTARTS_MAX);
        restarts = RESTARTS_MARK;
        deep_sleep(BENCH_WAKE_S);
    }
}

static void show(uint32_t now, bool bus)
{
    gpio_set_level(LED_AWAKE, 0);
    gpio_set_level(LED_CAN, !bus);
    gpio_set_level(LED_LINK, !ble_linked());
    gpio_set_level(LED_PAIR, !(ble_pairing() && now / 250 % 2));
}

void app_main(void)
{
    static StaticTask_t task;
    static StackType_t stack[6144];
    static button_t button;

    set_up_pins();
    printf("\nOBD-II dongle %s, reset reason %d, wake-up cause %d, pins 0x%llx\n",
           esp_app_get_description()->version, esp_reset_reason(),
           esp_sleep_get_wakeup_cause(), (unsigned long long)esp_sleep_get_gpio_wakeup_status());
    give_up_if_broken();
    bench_start();
    set_up_battery();
    battery = measure_battery();

    esp_err_t err = nvs_flash_init();  // phones' keys and the radio's calibration
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        printf("Storage unreadable, all phones forgotten\n");
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    ble_init();
    xTaskCreateStatic(interpreter_task, "interpreter", sizeof stack, NULL, 5, stack, &task);

    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));
    uint32_t last_bus = now_ms(), measured = last_bus, released = last_bus;
    bool by_bus = esp_sleep_get_wakeup_cause() == ESP_SLEEP_WAKEUP_GPIO &&
                  !(esp_sleep_get_gpio_wakeup_status() & BIT64(BUTTON));
    power_t power = {.since = last_bus, .woken = by_bus || broken_start()};
    for (;;) {
        esp_task_wdt_reset();
        uint32_t now = now_ms();
        bool pressed = gpio_get_level(BUTTON) == 0;
        released = pressed ? released : now;
        button_event_t event = policy_button(&button, pressed, now);
        int key = bench_key();
        if (event == BUTTON_PRESS || key == 'p') {
            ble_pair(now);
        } else if (event == BUTTON_ERASE || key == 'e') {
            ble_forget();
        } else if (key == 's') {
            go_to_sleep(BENCH_SLEEP_S);
        }
        ble_tick(now);

        bool bus = can_activity();
        show(now, bus);
        if (bus) {
            last_bus = now;
        }
        if (now - measured >= BATTERY_EVERY_MS) {
            measured = now;
            battery = measure_battery();
            ask_engine = policy_ask_engine(&power, now);  // each second until the car says that it turns
        }
        if (now >= HEALTHY_MS) {
            restarts = RESTARTS_MARK;
        }
        bool usb = usb_serial_jtag_is_connected() && !bench_parked();
        bool person = pressed && now - released < HOLD_MAX_MS;
        const signs_t signs = {.hold = usb || person, .battery_mv = battery, .last_turning = last_turning,
                               .turned = turned, .last_bus = last_bus};
        power_state_t state = policy_power(&power, &signs, now);
        if (state == POWER_SLEEP) {
            go_to_sleep(BENCH_WAKE_S);
        }
        quiet = state == POWER_QUIET;
        vTaskDelay(pdMS_TO_TICKS(TICK_MS));
    }
}
