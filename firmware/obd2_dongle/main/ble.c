// SPDX-License-Identifier: MIT
#include "ble.h"

#include <stdio.h>
#include <string.h>

#include "bench.h"
#include "config.h"
#include "elm.h"
#include "esp_err.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/stream_buffer.h"
#include "host/ble_hs.h"
#include "host/util/util.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "policy.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"

#if CONFIG_OBD_BENCH
#define NAME NAME_BENCH
#else
#define NAME NAME_SHIPPING
#endif

#define NO_LINK BLE_HS_CONN_HANDLE_NONE

// NimBLE security levels: 1 refuses every pairing request, 2 allows pairing without a code
#define PAIRING_REFUSED 1
#define PAIRING_ALLOWED 2

// Room that text never uses, so that the marks below always fit
#define MARKS 8

void ble_store_config_init(void);  // NimBLE's bond store in NVS; it has no header

static volatile uint16_t link = NO_LINK;
static volatile bool subscribed, encrypted, stopping, just_paired;
static volatile uint32_t linked_since;
static uint32_t accepted;  // bytes taken from this link
static uint16_t output_handle;
static volatile unsigned ended, ended_seen;  // links that ended, and how many the interpreter knows of
static StreamBufferHandle_t input;
static window_t window;

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

// ---- The serial service ----

static bool trusted(uint16_t connection)
{
    struct ble_gap_conn_desc d;
    return ble_gap_conn_find(connection, &d) == 0 && d.sec_state.encrypted && d.sec_state.bonded;
}

static int on_access(uint16_t connection, uint16_t handle, struct ble_gatt_access_ctxt *context, void *arg)
{
    static uint8_t data[INPUT_BYTES];
    static bool dropping;  // up to the next line end
    uint16_t length;

    if (context->op != BLE_GATT_ACCESS_OP_WRITE_CHR) {
        return BLE_ATT_ERR_READ_NOT_PERMITTED;
    }
    // The second gate. The first is the ENC flag below: NimBLE should never let us get here.
    if (!trusted(connection) && bench_security() < BENCH_NO_LINK_TEST) {
        printf("Bluetooth: write refused, link not encrypted\n");
        return BLE_ATT_ERR_INSUFFICIENT_AUTHEN;
    }
    if (ble_hs_mbuf_to_flat(context->om, data, sizeof data, &length) != 0) {
        return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    }
    if (accepted == 0) {
        dropping = false;  // that was the last link's line
    }
    accepted += length;
    for (unsigned i = 0; i < length; i++) {
        char c = (char)data[i];
        if (c != '\r' && c < ' ') {
            continue;  // also keeps our own marks out of the app's reach
        }
        size_t room = xStreamBufferSpacesAvailable(input);
        if (dropping && c == '\r' && room > MARKS) {
            const char lost[] = {ELM_LOST, '\r'};
            xStreamBufferSend(input, lost, sizeof lost, 0);
            dropping = false;
        } else if (!dropping && room > MARKS) {
            xStreamBufferSend(input, &c, 1, 0);
        } else if (!dropping) {
            dropping = true;
            printf("Bluetooth: input full, line lost\n");
        }
    }
    return 0;
}

static struct ble_gatt_chr_def characteristics[] = {
    {
        .uuid = BLE_UUID16_DECLARE(0xFFF1),
        .access_cb = on_access,
        .flags = BLE_GATT_CHR_F_NOTIFY | BLE_GATT_CHR_F_NOTIFY_INDICATE_ENC,
        .val_handle = &output_handle,
    },
    {
        .uuid = BLE_UUID16_DECLARE(0xFFF2),
        .access_cb = on_access,
        .flags = BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_NO_RSP | BLE_GATT_CHR_F_WRITE_ENC,
    },
    {0},
};

static const struct ble_gatt_svc_def services[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = BLE_UUID16_DECLARE(0xFFF0),
        .characteristics = characteristics,
    },
    {0},
};

// Called for everything that is registered. Better no dongle than an open one.
static void check_security(struct ble_gatt_register_ctxt *context, void *arg)
{
    if (context->op != BLE_GATT_REGISTER_OP_CHR || bench_security() >= BENCH_NO_FLAGS) {
        return;
    }
    uint16_t service = ble_uuid_u16(context->chr.svc_def->uuid);
    ble_gatt_chr_flags flags = context->chr.chr_def->flags;
    if (service == 0x1800 || service == 0x1801) {
        return;  // the two every device has, for its name and its layout
    }
    bool open = ((flags & BLE_GATT_CHR_F_READ) && !(flags & BLE_GATT_CHR_F_READ_ENC)) ||
                ((flags & (BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_NO_RSP)) &&
                 !(flags & BLE_GATT_CHR_F_WRITE_ENC)) ||
                ((flags & (BLE_GATT_CHR_F_NOTIFY | BLE_GATT_CHR_F_INDICATE)) &&
                 !(flags & BLE_GATT_CHR_F_NOTIFY_INDICATE_ENC));
    if (open) {
        printf("Bluetooth: a characteristic without encryption, stopping\n");
        abort();
    }
}

// A key from a phone is stored only when it pairs. NimBLE's "pairing complete" event will not do: it
// also comes when a known phone returns, and that must not close the window for the new one.
static ble_store_write_fn *store_write;

static int on_store(int type, const union ble_store_value *value)
{
    int rc = store_write(type, value);
    if (type == BLE_STORE_OBJ_TYPE_PEER_SEC) {
        ble_hs_cfg.sm_sec_lvl = PAIRING_REFUSED;  // one phone for each press
        encrypted = just_paired = true;           // the key came over an encrypted link
        printf("Bluetooth: new phone paired, stored with error %d\n", rc);
    }
    return rc;
}

// ---- Links ----

static int on_event(struct ble_gap_event *event, void *arg);

static void advertise(void)
{
    static const ble_uuid16_t service = BLE_UUID16_INIT(0xFFF0);
    const struct ble_hs_adv_fields fields = {
        .flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP,
        .uuids16 = &service,
        .num_uuids16 = 1,
        .uuids16_is_complete = 1,
        .name = (const uint8_t *)NAME,
        .name_len = strlen(NAME),
        .name_is_complete = 1,
    };
    const struct ble_gap_adv_params params = {
        .conn_mode = BLE_GAP_CONN_MODE_UND,
        .disc_mode = BLE_GAP_DISC_MODE_GEN,
        .itvl_min = BLE_GAP_ADV_ITVL_MS(100),
        .itvl_max = BLE_GAP_ADV_ITVL_MS(150),
    };
    uint8_t address_type;
    if (stopping) {
        return;
    }
    int rc = ble_hs_util_ensure_addr(0);
    rc = rc ? rc : ble_hs_id_infer_auto(0, &address_type);
    rc = rc ? rc : ble_gap_adv_set_fields(&fields);
    rc = rc ? rc : ble_gap_adv_start(address_type, NULL, BLE_HS_FOREVER, &params, on_event, NULL);
    if (rc) {
        printf("Bluetooth: cannot advertise, error %d\n", rc);  // ble_tick() restarts us
    }
}

static void end_of_link(void)
{
    const char mark = BLE_NEW_LINK;
    link = NO_LINK;
    subscribed = false;
    ended = ended + 1;
    xStreamBufferSend(input, &mark, 1, 0);
}

static int on_event(struct ble_gap_event *event, void *arg)
{
    struct ble_gap_conn_desc d;

    switch (event->type) {
    case BLE_GAP_EVENT_CONNECT:
        if (event->connect.status != 0) {
            advertise();
            break;
        }
        subscribed = encrypted = false;
        accepted = 0;
        linked_since = now_ms();
        link = event->connect.conn_handle;
        printf("Bluetooth: connected\n");
        break;

    case BLE_GAP_EVENT_DISCONNECT:
        printf("Bluetooth: disconnected, reason 0x%x, %s, %lu bytes accepted\n",
               event->disconnect.reason, encrypted ? "was encrypted" : "never encrypted",
               (unsigned long)accepted);
        end_of_link();
        advertise();
        break;

    case BLE_GAP_EVENT_ENC_CHANGE: {
        encrypted = event->enc_change.status == 0 && trusted(event->enc_change.conn_handle);
        printf("Bluetooth: %s\n", encrypted ? "encrypted, phone known" : "encryption failed");
        if (encrypted && window.open && !just_paired) {
            printf("Bluetooth: a known phone, but PAIR is for a new one\n");
            ble_gap_terminate(event->enc_change.conn_handle, BLE_ERR_REM_USER_CONN_TERM);
        } else if (encrypted) {  // 15 ms, the fastest that Apple allows: an app waits two turns for an answer
            const struct ble_gap_upd_params faster = {
                .itvl_min = 12, .itvl_max = 12, .latency = 0, .supervision_timeout = 400};
            ble_gap_update_params(event->enc_change.conn_handle, &faster);
        }
        break;
    }

    case BLE_GAP_EVENT_REPEAT_PAIRING:
        // The phone has forgotten us, and PAIR was pressed (or we would not get here)
        if (ble_gap_conn_find(event->repeat_pairing.conn_handle, &d) != 0 ||
            ble_store_util_delete_peer(&d.peer_id_addr) != 0) {
            return BLE_GAP_REPEAT_PAIRING_IGNORE;
        }
        return BLE_GAP_REPEAT_PAIRING_RETRY;

    case BLE_GAP_EVENT_CONN_UPDATE:
        if (ble_gap_conn_find(event->conn_update.conn_handle, &d) == 0) {
            printf("Bluetooth: a turn every %u.%02u ms, error %d\n", d.conn_itvl * 5 / 4,
                   d.conn_itvl * 125 % 100, event->conn_update.status);
        }
        break;

    case BLE_GAP_EVENT_SUBSCRIBE:
        if (event->subscribe.attr_handle == output_handle) {
            subscribed = event->subscribe.cur_notify;
            printf("Bluetooth: the app %s\n", subscribed ? "listens" : "stopped listening");
        }
        break;
    }
    return 0;
}

static void host_task(void *arg)
{
    nimble_port_run();
}

void ble_init(void)
{
    static StaticStreamBuffer_t buffer;
    static uint8_t storage[INPUT_BYTES + MARKS + 1];
    input = xStreamBufferCreateStatic(sizeof storage, 1, storage, &buffer);

    if (bench_security() >= BENCH_PLANT_FLAGS) {
        characteristics[0].flags &= ~BLE_GATT_CHR_F_NOTIFY_INDICATE_ENC;
        characteristics[1].flags &= ~BLE_GATT_CHR_F_WRITE_ENC;
    }

    ESP_ERROR_CHECK(nimble_port_init());
    ble_hs_cfg.sync_cb = advertise;
    ble_hs_cfg.gatts_register_cb = check_security;
    ble_hs_cfg.store_status_cb = ble_store_util_status_rr;  // full: the oldest phone goes
    ble_hs_cfg.sm_sec_lvl = PAIRING_REFUSED;
    ble_hs_cfg.sm_io_cap = BLE_HS_IO_NO_INPUT_OUTPUT;
    ble_hs_cfg.sm_bonding = 1;
    ble_hs_cfg.sm_mitm = 0;  // needs a display or keys
    ble_hs_cfg.sm_sc = 1;
    ble_hs_cfg.sm_our_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.sm_their_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;

    ble_svc_gap_init();
    ble_svc_gatt_init();
    ESP_ERROR_CHECK(ble_gatts_count_cfg(services));
    ESP_ERROR_CHECK(ble_gatts_add_svcs(services));
    ESP_ERROR_CHECK(ble_svc_gap_device_name_set(NAME));
    ble_store_config_init();
    nimble_port_freertos_init(host_task);
}

// ---- For the interpreter's task ----

int ble_read(unsigned wait_ms)
{
    uint8_t c;
    if (xStreamBufferReceive(input, &c, 1, pdMS_TO_TICKS(wait_ms)) != 1) {
        return -1;
    }
    if (c == BLE_NEW_LINK) {
        ended_seen = ended;
    }
    return c;
}

static char output[240];
static size_t waiting;

void ble_flush(void)
{
    const uint32_t start = now_ms();
    size_t sent = 0;
    int rc = 0;
    while (sent < waiting) {
        uint16_t to = link;
        if (to == NO_LINK || !subscribed || ended != ended_seen) {
            break;  // nobody listens, or not the one who asked
        }
        size_t chunk = ble_att_mtu(to);
        chunk = chunk > 3 ? chunk - 3 : 20;
        chunk = chunk < waiting - sent ? chunk : waiting - sent;
        struct os_mbuf *om = ble_hs_mbuf_from_flat(&output[sent], (uint16_t)chunk);
        rc = om ? ble_gatts_notify_custom(to, output_handle, om) : BLE_HS_ENOMEM;
        if (rc == 0) {
            sent += chunk;
        } else if (now_ms() - start >= PRINT_TIMEOUT_MS) {
            printf("Bluetooth: phone does not take our answer (error %d), dropping the link\n", rc);
            ble_gap_terminate(to, BLE_ERR_REM_USER_CONN_TERM);
            break;
        } else {
            vTaskDelay(pdMS_TO_TICKS(5));  // no buffer free
        }
        esp_task_wdt_reset();
    }
    waiting = 0;
}

void ble_print(const char *text, size_t length)
{
    for (size_t i = 0; i < length; i++) {
        if (waiting == sizeof output) {
            ble_flush();
        }
        output[waiting++] = text[i];
    }
}

// ---- For the main loop ----

void ble_pair(uint32_t now)
{
    // Not in ble_init(): NimBLE sets its own function again when its host starts
    if (ble_hs_cfg.store_write_cb != on_store) {
        store_write = ble_hs_cfg.store_write_cb;
        ble_hs_cfg.store_write_cb = on_store;
    }
    just_paired = false;
    window = (window_t){.open = true, .since = now};
    ble_hs_cfg.sm_sec_lvl = PAIRING_ALLOWED;
    printf("Bluetooth: pairing open\n");
    if (link != NO_LINK) {
        ble_gap_terminate(link, BLE_ERR_REM_USER_CONN_TERM);  // make room for the new phone
    }
}

void ble_forget(void)
{
    window.open = false;
    ble_hs_cfg.sm_sec_lvl = PAIRING_REFUSED;
    ble_stop();  // first, or a phone that is pairing right now could store its key after the clearing
    int rc = ble_store_clear();
    printf("Bluetooth: all phones forgotten, error %d\n", rc);
    stopping = false;
    advertise();
}

void ble_tick(uint32_t now)
{
    static uint32_t alive;
    alive = alive ? alive : now;
    bool was_open = window.open;
    if (just_paired) {
        window.open = false;
    }
    if (was_open && !policy_window(&window, now)) {
        ble_hs_cfg.sm_sec_lvl = PAIRING_REFUSED;
        printf("Bluetooth: pairing closed\n");
    }

    uint16_t linked = link;
    if (linked != NO_LINK && !encrypted && bench_security() < BENCH_NO_FLAGS &&
        policy_drop_stranger(linked_since, now, window.open)) {
        printf("Bluetooth: dropping a link that never encrypted\n");
        linked_since = now;  // ask once, not every tick
        ble_gap_terminate(linked, BLE_ERR_REM_USER_CONN_TERM);
    }

    if (linked != NO_LINK || ble_gap_adv_active() || stopping) {
        alive = now;
    } else if (now - alive >= RADIO_DEAD_MS) {
        printf("Bluetooth: radio is dead, restarting\n");
        esp_restart();
    }
}

bool ble_linked(void)
{
    return link != NO_LINK;
}

bool ble_pairing(void)
{
    return window.open;
}

void ble_stop(void)
{
    stopping = true;
    ble_gap_adv_stop();
    if (link != NO_LINK) {
        ble_gap_terminate(link, BLE_ERR_REM_USER_CONN_TERM);
    }
    for (unsigned i = 0; i < 50 && link != NO_LINK; i++) {
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
