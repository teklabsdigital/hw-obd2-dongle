// SPDX-License-Identifier: MIT
// Bluetooth diagnostics: advertise as "OBD2 dongle" and accept one connection. The yellow LINK LED
// lights while connected, and the console shows the received signal strength once a second.
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "esp_err.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "host/ble_hs.h"
#include "host/util/util.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "nvs_flash.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"

#define NAME "OBD2 dongle"
#define LED_LINK GPIO_NUM_23  // lights when low

static volatile uint16_t connection = BLE_HS_CONN_HANDLE_NONE;

static int on_gap_event(struct ble_gap_event *event, void *arg);

static void advertise(void)
{
    uint8_t address_type;
    const struct ble_hs_adv_fields fields = {
        .flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP,
        .name = (const uint8_t *)NAME,
        .name_len = strlen(NAME),
        .name_is_complete = 1,
    };
    const struct ble_gap_adv_params params = {
        .conn_mode = BLE_GAP_CONN_MODE_UND,
        .disc_mode = BLE_GAP_DISC_MODE_GEN,
    };
    int rc = ble_hs_util_ensure_addr(0);
    if (rc == 0) {
        rc = ble_hs_id_infer_auto(0, &address_type);
    }
    if (rc == 0) {
        rc = ble_gap_adv_set_fields(&fields);
    }
    if (rc == 0) {
        rc = ble_gap_adv_start(address_type, NULL, BLE_HS_FOREVER, &params, on_gap_event, NULL);
    }
    if (rc == 0) {
        printf("Advertising as \"%s\"\n", NAME);
    } else {
        printf("FAIL  advertising, error %d\n", rc);
    }
}

static int on_gap_event(struct ble_gap_event *event, void *arg)
{
    switch (event->type) {
    case BLE_GAP_EVENT_CONNECT:
        if (event->connect.status == 0) {
            connection = event->connect.conn_handle;
            gpio_set_level(LED_LINK, 0);
            printf("Connected\n");
        } else {
            printf("Connection failed, error %d\n", event->connect.status);
            advertise();
        }
        break;
    case BLE_GAP_EVENT_DISCONNECT:
        connection = BLE_HS_CONN_HANDLE_NONE;
        gpio_set_level(LED_LINK, 1);
        printf("Disconnected, reason 0x%x\n", event->disconnect.reason);
        advertise();
        break;
    }
    return 0;
}

static void host_task(void *arg)
{
    nimble_port_run();
}

void app_main(void)
{
    ESP_ERROR_CHECK(gpio_set_level(LED_LINK, 1));
    ESP_ERROR_CHECK(gpio_set_direction(LED_LINK, GPIO_MODE_OUTPUT));

    printf("Bluetooth diagnostics (last reset %s a brown-out)\n",
           esp_reset_reason() == ESP_RST_BROWNOUT ? "WAS" : "was not");

    ESP_ERROR_CHECK(nvs_flash_init());  // the radio keeps its calibration here
    ESP_ERROR_CHECK(nimble_port_init());
    ble_svc_gap_init();
    ble_svc_gatt_init();
    ESP_ERROR_CHECK(ble_svc_gap_device_name_set(NAME));
    ble_hs_cfg.sync_cb = advertise;
    nimble_port_freertos_init(host_task);

    for (;;) {
        int8_t rssi;
        uint16_t handle = connection;
        if (handle != BLE_HS_CONN_HANDLE_NONE && ble_gap_conn_rssi(handle, &rssi) == 0) {
            printf("Signal %d dBm\n", rssi);
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
