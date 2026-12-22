// SPDX-License-Identifier: MIT
// Board diagnostics. The LEDs light one at a time; hold PAIR to light all four, release it to run
// the tests. Results go to the console; then green = all passed, red = a failure, for 3 s.
//
// The CAN tests TRANSMIT. Run them on the bench, never on a vehicle. The CAN frame tests need a
// 120 ohm resistor from J1 pin 7 (CANH) to pin 8 (CANL).
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_chip_info.h"
#include "esp_flash.h"
#include "esp_rom_gpio.h"
#include "esp_rom_sys.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_twai.h"
#include "esp_twai_onchip.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "soc/gpio_sig_map.h"

#define CAN_RX GPIO_NUM_0
#define VBAT_CHANNEL ADC_CHANNEL_0  // GPIO1
#define CAN_SHDN GPIO_NUM_5         // high = transceiver off
#define BUTTON GPIO_NUM_6           // low when pressed; pull-up and 10 ms RC filter on the board
#define CAN_TX GPIO_NUM_8
#define UART_TX GPIO_NUM_11
#define UART_RX GPIO_NUM_12
#define CAN_STB GPIO_NUM_27  // high = transceiver in standby

#define POLL_MS 20
#define STEP_MS 1000
#define CAN_FRAMES 100

// All LEDs light when the pin is low.
enum { GREEN, RED, YELLOW, BLUE, N_LEDS };
static const gpio_num_t leds[N_LEDS] = {GPIO_NUM_9, GPIO_NUM_10, GPIO_NUM_23, GPIO_NUM_24};
static const char *const led_names[N_LEDS] = {"D6 power (green)", "D3 CAN (red)",
                                              "D4 link (yellow)", "D5 pairing (blue)"};

static unsigned passed, failed, skipped;

static void report(const char *result, unsigned *count, const char *name, const char *fmt, va_list ap)
{
    ++*count;
    printf("%-4s  %-18s ", result, name);
    vprintf(fmt, ap);
    printf("\n");
}

static void check(bool ok, const char *name, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    report(ok ? "PASS" : "FAIL", ok ? &passed : &failed, name, fmt, ap);
    va_end(ap);
}

static void skip(const char *name, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    report("SKIP", &skipped, name, fmt, ap);
    va_end(ap);
}

static void show_leds(unsigned mask)
{
    for (int i = 0; i < N_LEDS; i++) {
        gpio_set_level(leds[i], !(mask & 1u << i));
    }
}

static void make_input(gpio_num_t pin, gpio_pull_mode_t pull)
{
    ESP_ERROR_CHECK(gpio_set_direction(pin, GPIO_MODE_INPUT));
    ESP_ERROR_CHECK(gpio_set_pull_mode(pin, pull));
}

static void make_output(gpio_num_t pin, int level)
{
    ESP_ERROR_CHECK(gpio_set_level(pin, level));
    ESP_ERROR_CHECK(gpio_set_direction(pin, GPIO_MODE_OUTPUT));
}

static void test_chip(void)
{
    esp_chip_info_t chip;
    uint32_t flash = 0;
    esp_chip_info(&chip);
    ESP_ERROR_CHECK(esp_flash_get_size(NULL, &flash));
    check(chip.model == CHIP_ESP32C5 && flash == 4 * 1024 * 1024, "chip",
          "ESP32-C5 v%d.%d, %lu MB flash", chip.revision / 100, chip.revision % 100,
          (unsigned long)(flash >> 20));
    check(esp_reset_reason() != ESP_RST_BROWNOUT, "3.3 V supply",
          "last reset was %sa brown-out", esp_reset_reason() == ESP_RST_BROWNOUT ? "" : "not ");
}

// Pins with a resistor on the board, read before anything drives them.
static void test_idle_levels(void)
{
    static const struct {
        gpio_num_t pin;
        int level;
        const char *name;
    } pins[] = {
        {CAN_RX, 1, "CAN_RX"},      {CAN_SHDN, 0, "CAN_SHDN"}, {BUTTON, 1, "PAIR_BTN"},
        {GPIO_NUM_7, 1, "GPIO7"},   {CAN_TX, 1, "CAN_TX"},     {CAN_STB, 1, "CAN_STB"},
        {GPIO_NUM_28, 1, "BOOT (J3 4-5 link still fitted?)"},
    };
    bool ok = true;
    for (size_t i = 0; i < sizeof pins / sizeof pins[0]; i++) {
        make_input(pins[i].pin, GPIO_FLOATING);
        vTaskDelay(1);
        if (gpio_get_level(pins[i].pin) != pins[i].level) {
            ok = false;
            printf("      %s reads %d, expected %d\n", pins[i].name, !pins[i].level, pins[i].level);
        }
    }
    check(ok, "idle pin levels", "7 pins with board resistors");
}

// Unconnected pins must follow the chip's own pulls; if not, there is a solder bridge. They are
// left pulled up.
static void test_unused_pins(void)
{
    static const gpio_num_t pins[] = {GPIO_NUM_2,  GPIO_NUM_3,  GPIO_NUM_4,
                                      GPIO_NUM_15, GPIO_NUM_25, GPIO_NUM_26};
    bool ok = true;
    for (size_t i = 0; i < sizeof pins / sizeof pins[0]; i++) {
        make_input(pins[i], GPIO_PULLDOWN_ONLY);
        vTaskDelay(1);
        int down = gpio_get_level(pins[i]);
        make_input(pins[i], GPIO_PULLUP_ONLY);
        vTaskDelay(1);
        int up = gpio_get_level(pins[i]);
        if (down != 0 || up != 1) {
            ok = false;
            printf("      GPIO%d reads %d pulled down, %d pulled up\n", pins[i], down, up);
        }
    }
    check(ok, "unused pins", "6 pins, no shorts to a supply or ground");
}

static void test_battery(void)
{
    adc_oneshot_unit_handle_t adc;
    adc_cali_handle_t cali;
    const adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    const adc_oneshot_chan_cfg_t chan = {.atten = ADC_ATTEN_DB_6, .bitwidth = ADC_BITWIDTH_DEFAULT};
    const adc_cali_curve_fitting_config_t curve = {.unit_id = ADC_UNIT_1,
                                                   .chan = VBAT_CHANNEL,
                                                   .atten = ADC_ATTEN_DB_6,
                                                   .bitwidth = ADC_BITWIDTH_DEFAULT};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &adc));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, VBAT_CHANNEL, &chan));
    if (adc_cali_create_scheme_curve_fitting(&curve, &cali) != ESP_OK) {
        check(false, "battery voltage", "chip has no ADC calibration");
    } else {
        int sum = 0;
        for (int i = 0; i < 64; i++) {
            int mv;
            ESP_ERROR_CHECK(adc_oneshot_get_calibrated_result(adc, cali, VBAT_CHANNEL, &mv));
            sum += mv;
        }
        int pin = sum / 64;
        int vbat = pin * 1033 / 33 + 700;  // 1M / 33k divider, plus about 0.7 V across D1
        check(vbat > 7000 && vbat < 32000, "battery voltage",
              "%d.%02d V at J1 (pin %d mV): compare with a meter", vbat / 1000, vbat % 1000 / 10, pin);
        ESP_ERROR_CHECK(adc_cali_delete_scheme_curve_fitting(cali));
    }
    ESP_ERROR_CHECK(adc_oneshot_del_unit(adc));
}

static void test_uart_header(void)
{
    make_input(UART_RX, GPIO_PULLUP_ONLY);
    make_output(UART_TX, 0);
    esp_rom_delay_us(100);
    int low = gpio_get_level(UART_RX);
    make_output(UART_TX, 1);
    make_input(UART_RX, GPIO_PULLDOWN_ONLY);
    esp_rom_delay_us(100);
    int high = gpio_get_level(UART_RX);
    if (low == 0 && high == 1) {
        check(true, "UART header J3", "TX reaches RX");
    } else {
        skip("UART header J3", "link J3 pin 1 to pin 2 to test it");
    }
    make_input(UART_RX, GPIO_PULLUP_ONLY);
}

// Drive TXD low for 10 us and return what RXD reads.
static int can_pulse(void)
{
    gpio_set_level(CAN_TX, 0);
    esp_rom_delay_us(10);
    int rx = gpio_get_level(CAN_RX);
    gpio_set_level(CAN_TX, 1);
    esp_rom_delay_us(20);
    return rx;
}

static void test_can_transceiver(void)
{
    esp_rom_delay_us(300);
    check(can_pulse() == 1, "CAN standby", "transmitter off");

    gpio_set_level(CAN_STB, 0);
    esp_rom_delay_us(300);
    int dominant = can_pulse();
    int recessive = gpio_get_level(CAN_RX);
    check(dominant == 0 && recessive == 1, "CAN normal mode", "sent 0 1, received %d %d", dominant,
          recessive);

    // The transceiver must free the bus by itself after 1.2 to 4.0 ms (datasheet tTXD_DTO).
    int64_t start = esp_timer_get_time();
    int64_t us = 0;
    gpio_set_level(CAN_TX, 0);
    esp_rom_delay_us(10);
    while (gpio_get_level(CAN_RX) == 0 && us < 10000) {
        us = esp_timer_get_time() - start;
    }
    gpio_set_level(CAN_TX, 1);
    check(us >= 1200 && us <= 4000, "CAN stuck-low guard", "bus freed after %d us (1200 to 4000)",
          (int)us);

    gpio_set_level(CAN_SHDN, 1);
    esp_rom_delay_us(300);
    check(can_pulse() == 1, "CAN shutdown", "transmitter off");
    gpio_set_level(CAN_SHDN, 0);
    esp_rom_delay_us(300);
    gpio_set_level(CAN_STB, 1);
}

static volatile unsigned frames_ok;

static bool on_frame(twai_node_handle_t node, const twai_rx_done_event_data_t *event, void *arg)
{
    static uint8_t data[TWAIFD_FRAME_MAX_LEN];
    const twai_frame_t *sent = arg;
    twai_frame_t got = {.buffer = data, .buffer_len = sizeof data};
    if (twai_node_receive_from_isr(node, &got) == ESP_OK && got.header.id == sent->header.id &&
        twaifd_dlc2len(got.header.dlc) == sent->buffer_len &&
        memcmp(data, sent->buffer, sent->buffer_len) == 0) {
        frames_ok++;
    }
    return false;
}

// Send frames through the transceiver and check that the controller hears each one back.
// data_rate 0 sends classical CAN.
static void test_can_frames(const char *name, uint32_t data_rate)
{
    static uint8_t data[TWAIFD_FRAME_MAX_LEN];
    for (size_t i = 0; i < sizeof data; i++) {
        data[i] = i * 37;
    }
    twai_frame_t frame = {
        .header = {.id = 0x7DF, .fdf = data_rate != 0, .brs = data_rate != 0},
        .buffer = data,
        .buffer_len = data_rate ? TWAIFD_FRAME_MAX_LEN : TWAI_FRAME_MAX_LEN,
    };
    twai_onchip_node_config_t config = {
        .io_cfg = {.tx = CAN_TX, .rx = CAN_RX, .quanta_clk_out = -1, .bus_off_indicator = -1},
        .clk_src = TWAI_CLK_SRC_PLL_F80M,
        .bit_timing.bitrate = 500000,
        .tx_queue_depth = 1,
        .flags = {.enable_self_test = true, .enable_loopback = true},
    };
    if (data_rate) {
        config.data_timing.bitrate = data_rate;
        config.data_timing.ssp_permill = 750;  // the transceiver's delay is about one 5 Mbit/s bit
    }
    const twai_event_callbacks_t callbacks = {.on_rx_done = on_frame};
    twai_node_handle_t node;
    twai_node_record_t record = {0};

    frames_ok = 0;
    ESP_ERROR_CHECK(twai_new_node_onchip(&config, &node));
    ESP_ERROR_CHECK(twai_node_register_event_callbacks(node, &callbacks, &frame));
    ESP_ERROR_CHECK(twai_node_enable(node));
    gpio_set_level(CAN_STB, 0);
    esp_rom_delay_us(300);
    for (unsigned i = 0; i < CAN_FRAMES && frames_ok == i; i++) {
        if (twai_node_transmit(node, &frame, 0) != ESP_OK ||
            twai_node_transmit_wait_all_done(node, 100) != ESP_OK) {
            break;
        }
    }
    gpio_set_level(CAN_STB, 1);  // off the bus before the controller lets go of the pin
    esp_rom_delay_us(300);
    twai_node_get_info(node, NULL, &record);
    ESP_ERROR_CHECK(twai_node_disable(node));
    ESP_ERROR_CHECK(twai_node_delete(node));
    gpio_set_level(CAN_TX, 1);
    esp_rom_gpio_connect_out_signal(CAN_TX, SIG_GPIO_OUT_IDX, false, false);

    bool ok = frames_ok == CAN_FRAMES && record.bus_err_num == 0;
    check(ok, name, "%u of %d frames, %lu bus errors%s", frames_ok, CAN_FRAMES,
          (unsigned long)record.bus_err_num,
          ok ? "" : " (120 ohm fitted from J1 pin 7 to pin 8?)");
}

static void test_can(void)
{
    make_input(CAN_RX, GPIO_PULLUP_ONLY);
    make_output(CAN_TX, 1);
    make_output(CAN_SHDN, 0);
    make_output(CAN_STB, 0);  // listen: TX is high, so this does not disturb the bus
    esp_rom_delay_us(300);
    bool busy = false;
    for (int64_t end = esp_timer_get_time() + 200000; esp_timer_get_time() < end && !busy;) {
        busy = gpio_get_level(CAN_RX) == 0;
    }
    gpio_set_level(CAN_STB, 1);
    if (busy) {
        skip("CAN", "traffic on the bus, or it is stuck low: nothing was sent");
        return;
    }
    test_can_transceiver();
    test_can_frames("CAN 500k", 0);
    test_can_frames("CAN FD 500k/2M", 2000000);
    test_can_frames("CAN FD 500k/5M", 5000000);
}

static void run_tests(void)
{
    passed = failed = skipped = 0;
    show_leds(0);
    printf("\n--- board diagnostics ---\n");
    test_chip();
    test_idle_levels();
    test_unused_pins();
    test_battery();
    test_uart_header();
    test_can();
    printf("--- %u passed, %u failed, %u skipped ---\n\n", passed, failed, skipped);
    show_leds(failed ? 1u << RED : 1u << GREEN);
    vTaskDelay(pdMS_TO_TICKS(3000));
}

void app_main(void)
{
    for (int i = 0; i < N_LEDS; i++) {
        make_output(leds[i], 1);
    }
    make_input(BUTTON, GPIO_FLOATING);
    printf("Board diagnostics. Press and release PAIR to run the tests.\n"
           "They transmit on CAN: use a bench supply, never a vehicle.\n");

    bool was_pressed = false;
    int last = -1;
    for (unsigned ms = 0;; ms += POLL_MS) {
        bool pressed = gpio_get_level(BUTTON) == 0;
        int lit = ms / STEP_MS % N_LEDS;

        if (pressed && !was_pressed) {
            printf("PAIR pressed\n");
        } else if (!pressed && was_pressed) {
            run_tests();
        }
        was_pressed = pressed;
        if (lit != last) {
            last = lit;
            printf("LED %s\n", led_names[lit]);
        }
        show_leds(pressed ? (1u << N_LEDS) - 1 : 1u << lit);
        vTaskDelay(pdMS_TO_TICKS(POLL_MS));
    }
}
