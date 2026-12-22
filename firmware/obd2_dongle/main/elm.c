// SPDX-License-Identifier: MIT
#include "elm.h"

#include <stdio.h>
#include <string.h>

#define VERSION "ELM327 v1.4b"

typedef enum { ANSWERED, NO_ANSWER, BUS_FAILED, STOPPED } result_t;

static const struct {
    unsigned kbps;
    bool ext;
    const char *name;
} protocols[] = {  // 6 to 9, in the order they are tried
    {500, false, "ISO 15765-4 (CAN 11/500)"},
    {500, true, "ISO 15765-4 (CAN 29/500)"},
    {250, false, "ISO 15765-4 (CAN 11/250)"},
    {250, true, "ISO 15765-4 (CAN 29/250)"},
};
#define FIRST_PROTOCOL 6
#define N_PROTOCOLS (sizeof protocols / sizeof *protocols)

// ---- Output ----

static void print(elm_t *e, const char *text)
{
    e->port->print(text, strlen(text));
}

static void end_line(elm_t *e)
{
    print(e, e->linefeed ? "\r\n" : "\r");
}

static void print_line(elm_t *e, const char *text)
{
    print(e, text);
    end_line(e);
}

static void print_bytes(elm_t *e, const uint8_t *data, unsigned length)
{
    char text[4];
    for (unsigned i = 0; i < length; i++) {
        snprintf(text, sizeof text, e->spaces ? "%02X " : "%02X", data[i]);
        print(e, text);
    }
    end_line(e);
}

// ---- Input helpers ----

static int hex_digit(char c)
{
    return c >= '0' && c <= '9' ? c - '0' : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}

// All of text must be hex digits, exactly `digits` of them.
static bool parse_hex(const char *text, unsigned digits, uint32_t *value)
{
    uint32_t v = 0;
    if (strlen(text) != digits) {
        return false;
    }
    for (unsigned i = 0; i < digits; i++) {
        int d = hex_digit(text[i]);
        if (d < 0) {
            return false;
        }
        v = v << 4 | (uint32_t)d;
    }
    *value = v;
    return true;
}

// Whole bytes. Returns how many, or -1.
static int parse_bytes(const char *text, unsigned digits, uint8_t *data, unsigned max)
{
    if (digits % 2 || digits / 2 > max) {
        return -1;
    }
    for (unsigned i = 0; i < digits; i++) {
        int d = hex_digit(text[i]);
        if (d < 0) {
            return -1;
        }
        data[i / 2] = (uint8_t)(data[i / 2] << 4 | d);
    }
    return (int)(digits / 2);
}

static const char *after(const char *text, const char *prefix)
{
    size_t n = strlen(prefix);
    return strncmp(text, prefix, n) == 0 ? text + n : NULL;
}

// ---- Settings ----

static void set_defaults(elm_t *e)
{
    const elm_port_t *port = e->port;
    char last[sizeof e->last];
    memcpy(last, e->last, sizeof last);
    port->close();
    *e = (elm_t){
        .port = port,
        .echo = true,
        .spaces = true,
        .format = true,
        .flow_control = true,
        .responses = true,
        .adaptive = 1,
        .timeout = ELM_ST_DEFAULT,
        .automatic = true,
        .priority = 0x18,
    };
    memcpy(e->last, last, sizeof last);
}

void elm_start(elm_t *e, const elm_port_t *port)
{
    *e = (elm_t){.port = port};
    set_defaults(e);
}

static bool extended(const elm_t *e)
{
    return e->protocol && protocols[e->protocol - FIRST_PROTOCOL].ext;
}

static void leave_bus(elm_t *e)
{
    e->port->close();
    e->learned = false;
    e->slowest_ms = 0;
    memset(e->answers, 0, sizeof e->answers);
}

static uint32_t request_id(const elm_t *e, bool standard)
{
    if (extended(e)) {
        return standard || !e->header_set ? 0x18DB33F1
                                          : (uint32_t)(e->priority & 0x1F) << 24 | e->header;
    }
    return standard || !e->header_set ? 0x7DF : e->header & 0x7FF;
}

static void set_filter(const elm_t *e, uint32_t request, bool standard)
{
    bool ext = extended(e);
    uint32_t id, mask;
    if (ext) {
        id = 0x18DAF100;  // to the tester, from anybody
        mask = 0x1FFFFF00;
    } else if (request == 0x7DF || (request & 0x7F8) == 0x7E0) {
        id = 0x7E8;
        mask = 0x7F8;
    } else {
        id = (request + 8) & 0x7FF;
        mask = 0x7FF;
    }
    if (!standard && e->filter_set) {
        id = e->filter_id;
    }
    if (!standard && e->mask_set) {
        mask = e->filter_mask;
    }
    e->port->filter(id, mask, ext);
}

// ---- One request and its answers ----

typedef struct {
    uint32_t id;
    unsigned left;  // bytes still to come; 0: not in use
} long_answer_t;

static bool send_flow_control(elm_t *e, uint32_t from, uint32_t request)
{
    can_frame_t f = {.ext = extended(e), .len = 8, .data = {0x30}};
    if (f.ext) {  // swap source and target
        f.id = (from & 0x1FFF0000) | (from & 0xFF) << 8 | (from >> 8 & 0xFF);
    } else {
        f.id = (from & 0x7F8) == 0x7E8 ? from - 8 : request;
    }
    if (e->fc_mode) {
        memcpy(f.data, e->fc_data, sizeof e->fc_data);
    }
    if (e->fc_mode == 1) {
        f.id = e->fc_header & (f.ext ? 0x1FFFFFFF : 0x7FF);
    } else if (f.id == 0x7DF) {
        return true;  // whom to tell is not known, and it must not go to every module
    }
    return e->port->send(&f);
}

static void show(elm_t *e, const can_frame_t *f)
{
    char text[16];
    const uint8_t *d = f->data;
    if (e->headers) {
        if (f->ext) {
            const uint8_t id[] = {f->id >> 24, f->id >> 16 & 0xFF, f->id >> 8 & 0xFF, f->id & 0xFF};
            snprintf(text, sizeof text, e->spaces ? "%02X %02X %02X %02X " : "%02X%02X%02X%02X",
                     id[0], id[1], id[2], id[3]);
        } else {
            snprintf(text, sizeof text, e->spaces ? "%03X " : "%03X", (unsigned)(f->id & 0x7FF));
        }
        print(e, text);
        if (e->show_dlc) {
            snprintf(text, sizeof text, e->spaces ? "%X " : "%X", f->len & 0xF);
            print(e, text);
        }
    }
    if (e->headers || !e->format) {
        print_bytes(e, d, f->len);
    } else if (d[0] >> 4 == 0) {
        print_bytes(e, &d[1], d[0]);
    } else if (d[0] >> 4 == 1) {
        snprintf(text, sizeof text, e->spaces ? "%03X " : "%03X", (d[0] & 0xF) << 8 | d[1]);
        print_line(e, text);
        print(e, e->spaces ? "0: " : "0:");
        print_bytes(e, &d[2], 6);
    } else {
        snprintf(text, sizeof text, e->spaces ? "%X: " : "%X:", d[0] & 0xF);
        print(e, text);
        print_bytes(e, &d[1], f->len - 1u);  // the last frame may be short
    }
}

// Is this the start of an answer to the request? `answer` is what follows the length.
static bool belongs(const uint8_t *request, unsigned length, const uint8_t *answer, unsigned n)
{
    if (n >= 2 && answer[0] == 0x7F) {
        return answer[1] == request[0];
    }
    if (n < 1 || answer[0] != (uint8_t)(request[0] + 0x40)) {
        return false;
    }
    bool one_pid = length == 2 && (request[0] == 0x01 || request[0] == 0x09);
    return !one_pid || (n >= 2 && answer[1] == request[1]);
}

// An engine speed above zero (41 0C), alone or first in a longer answer
static bool engine_turning(const can_frame_t *f)
{
    const uint8_t *d = f->data;
    bool single = d[0] >= 4 && d[0] < f->len, first = f->len == 8 && d[0] >> 4 == 1;
    const uint8_t *a = &d[first ? 2 : 1];
    return (single || first) && a[0] == 0x41 && a[1] == 0x0C && (a[2] || a[3]);
}

// How many answers end the wait early; 0: wait for all that may come. A request to one module has one
// answer. For one to all modules, the most that ever came: found by waiting in full now and then.
static unsigned enough(elm_t *e, const uint8_t *data, unsigned length, uint32_t request)
{
    if (!e->adaptive || !e->format || e->filter_set) {
        return 0;
    }
    if (request != 0x7DF && request != 0x18DB33F1) {
        return 1;
    }
    if (length != 2 || data[0] != 0x01 || !e->answers[data[1]]) {
        return 0;
    }
    e->quick = (uint8_t)((e->quick + 1) % ELM_RECHECK);
    return e->quick ? e->answers[data[1]] : 0;
}

// Send `data` and take the answers. `standard`: ignore the app's header and filter, show nothing.
static result_t exchange(elm_t *e, const uint8_t *data, unsigned length, unsigned count, bool standard)
{
    const elm_port_t *port = e->port;
    bool format = standard || e->format;
    can_frame_t f = {.id = request_id(e, standard), .ext = extended(e), .len = 8};
    const uint32_t request = f.id;
    long_answer_t longs[8] = {0};
    unsigned done = 0;
    bool any = false;

    if (format) {
        f.data[0] = (uint8_t)length;
    }
    memcpy(&f.data[format], data, length);

    set_filter(e, request, standard);
    for (can_frame_t old; port->receive(&old, 0) == 1;) {
    }
    if (!port->send(&f)) {
        return BUS_FAILED;
    }
    if (!e->responses && !standard) {
        return ANSWERED;
    }

    const uint32_t longest = e->timeout * 4u;
    const uint32_t next_frame = longest > ELM_LONG_MIN_MS ? longest : ELM_LONG_MIN_MS;
    const uint32_t start = port->now_ms();
    uint32_t last = start, wait = longest;
    bool learn = true;
    if (!count && !standard) {
        count = enough(e, data, length, request);
    }
    const bool all = !count;
    for (;;) {
        uint32_t clock = port->now_ms(), waited = clock - last;
        if (waited >= wait || clock - start >= ELM_REQUEST_MS) {
            break;
        }
        if (port->interrupted()) {
            return STOPPED;
        }
        uint32_t left = wait - waited;
        int got = port->receive(&f, left < ELM_SLICE_MS ? left : ELM_SLICE_MS);
        if (got < 0) {
            return BUS_FAILED;
        }
        if (got == 0) {
            continue;
        }

        const uint8_t *d = f.data;
        unsigned type = f.len ? d[0] >> 4 : 15;
        long_answer_t *in = NULL;
        for (unsigned i = 0; i < sizeof longs / sizeof *longs; i++) {
            if (longs[i].left && longs[i].id == f.id) {
                in = &longs[i];
            }
        }
        bool pending = false, complete = false;
        if (type == 1 && f.len == 8 && (!format || belongs(data, length, &d[2], 6))) {
            unsigned total = (d[0] & 0xFu) << 8 | d[1];
            for (unsigned i = 0; !in && i < sizeof longs / sizeof *longs; i++) {
                in = longs[i].left ? NULL : &longs[i];
            }
            if ((standard || e->flow_control) && !send_flow_control(e, f.id, request)) {
                return BUS_FAILED;
            }
            if (in) {
                *in = (long_answer_t){.id = f.id, .left = total > 6 ? total - 6 : 0};
            }
        } else if (type == 2 && in) {
            in->left = in->left > 7 ? in->left - 7 : 0;
            complete = in->left == 0;
        } else if (type == 0 && d[0] >= 1 && d[0] < f.len &&
                   (!format || belongs(data, length, &d[1], d[0]))) {
            pending = d[0] == 3 && d[1] == 0x7F && d[3] == 0x78;
            complete = !pending;
        } else if (format) {
            continue;  // not ours, or not ISO 15765
        } else {
            complete = true;
        }

        any = true;
        if (data[0] == 0x01 && port->engine_turning && engine_turning(&f)) {
            port->engine_turning();
        }
        if (!standard) {
            show(e, &f);
        }
        uint32_t now = port->now_ms();
        if (learn && now - last > e->slowest_ms) {
            e->slowest_ms = now - last;
        }
        learn = !pending;
        last = now;
        done += complete;
        if (count && done >= count) {
            break;
        }
        bool more = false;
        for (unsigned i = 0; i < sizeof longs / sizeof *longs; i++) {
            more = more || longs[i].left;
        }
        if (pending) {
            wait = ELM_PENDING_MS;
        } else if (more) {
            wait = next_frame;
        } else if (e->adaptive && e->learned && !standard) {
            wait = 2 * e->slowest_ms;
            wait = wait < ELM_GAP_MIN_MS ? ELM_GAP_MIN_MS : wait;
            wait = wait > longest ? longest : wait;
        } else {
            wait = longest;
        }
    }
    e->learned = e->learned || (any && !standard);
    if (all && !standard && length == 2 && data[0] == 0x01 && done > e->answers[data[1]]) {
        e->answers[data[1]] = done < UINT8_MAX ? (uint8_t)done : UINT8_MAX;
    }
    return any ? ANSWERED : NO_ANSWER;
}

// Try each protocol with a standard request, starting with the chosen one.
static result_t search(elm_t *e)
{
    static const uint8_t supported_pids[] = {0x01, 0x00};
    const unsigned first = e->protocol ? e->protocol - FIRST_PROTOCOL : 0;
    const uint8_t chosen = e->protocol;
    unsigned dead_kbps[2] = {0}, dead = 0;
    result_t result = NO_ANSWER;

    print(e, "SEARCHING...");
    for (unsigned i = 0; i < N_PROTOCOLS && result == NO_ANSWER; i++) {
        unsigned p = i == 0 ? first : i <= first ? i - 1 : i;
        unsigned kbps = protocols[p].kbps;
        if (kbps == dead_kbps[0] || kbps == dead_kbps[1]) {
            continue;
        }
        if (e->port->interrupted()) {
            result = STOPPED;
            break;
        }
        e->protocol = (uint8_t)(FIRST_PROTOCOL + p);
        bool ready = e->port->open(kbps);
        if (ready) {
            result = exchange(e, supported_pids, sizeof supported_pids, 0, true);
            result = result == BUS_FAILED ? NO_ANSWER : result;
            ready = e->port->is_open();
        }
        if (!ready) {
            dead_kbps[dead++ % 2] = kbps;
        }
    }
    end_line(e);
    if (result != ANSWERED) {
        leave_bus(e);
        e->protocol = chosen;
    }
    return result;
}

static void request(elm_t *e, const char *text)
{
    uint8_t data[8] = {0};
    unsigned digits = (unsigned)strlen(text), count = 0;
    if (digits % 2) {  // the last digit says how many answers to wait for
        int d = hex_digit(text[--digits]);
        if (d < 0) {
            print_line(e, "?");
            return;
        }
        count = (unsigned)d;
    }
    int length = parse_bytes(text, digits, data, e->format ? 7 : 8);
    if (length <= 0) {
        print_line(e, "?");
        return;
    }

    result_t result;
    bool fresh = !e->port->is_open();  // not on the bus yet
    if (fresh) {
        e->learned = false;
        e->slowest_ms = 0;
    }
    if (e->protocol &&
        (!fresh || e->port->open(protocols[e->protocol - FIRST_PROTOCOL].kbps))) {
        result = exchange(e, data, (unsigned)length, count, false);
    } else {
        result = e->protocol ? BUS_FAILED : NO_ANSWER;
    }
    if (fresh && e->automatic && (result == NO_ANSWER || result == BUS_FAILED)) {
        result = search(e);
        if (result == NO_ANSWER) {
            print_line(e, "UNABLE TO CONNECT");
            return;
        }
        if (result == ANSWERED) {
            result = exchange(e, data, (unsigned)length, count, false);
        }
    }
    e->last_used = e->port->now_ms();
    if (result == NO_ANSWER) {
        print_line(e, "NO DATA");
    } else if (result == STOPPED) {
        print_line(e, "STOPPED");
    } else if (result == BUS_FAILED) {
        leave_bus(e);
        print_line(e, "CAN ERROR");
    }
}

// ---- AT commands ----

// 3 digits for an 11-bit ID, 8 for a 29-bit one.
static bool parse_id(const char *text, uint32_t *id)
{
    if (parse_hex(text, 3, id)) {
        *id &= 0x7FF;
        return true;
    }
    if (parse_hex(text, 8, id)) {
        *id &= 0x1FFFFFFF;
        return true;
    }
    return false;
}

static bool set_protocol(elm_t *e, const char *text)
{
    bool automatic = false;
    char digit;
    if (text[0] == 'A' && text[1]) {
        automatic = true;
        text++;
    }
    digit = text[0];
    if (digit == '0' && (text[1] == 0 || strcmp(text, "00") == 0 || strcmp(text, "0A") == 0)) {
        automatic = true;
    } else if (digit >= '6' && digit <= '9' && (text[1] == 0 || strcmp(&text[1], "A") == 0)) {
        automatic = automatic || text[1];
    } else {
        return false;
    }
    leave_bus(e);
    e->protocol = digit == '0' ? 0 : (uint8_t)(digit - '0');
    e->automatic = automatic;
    return true;
}

static bool set_switch(elm_t *e, const char *c)
{
    const struct {
        const char *name;
        bool *value;
    } switches[] = {
        {"E", &e->echo},     {"L", &e->linefeed},     {"H", &e->headers},   {"S", &e->spaces},
        {"D", &e->show_dlc}, {"CFC", &e->flow_control}, {"CAF", &e->format}, {"R", &e->responses},
    };
    for (size_t i = 0; i < sizeof switches / sizeof *switches; i++) {
        const char *v = after(c, switches[i].name);
        if (v && (strcmp(v, "0") == 0 || strcmp(v, "1") == 0)) {
            *switches[i].value = v[0] == '1';
            return true;
        }
    }
    return false;
}

// Settings for buses and a memory this board does not have: accepted, no effect.
static bool harmless(const char *c)
{
    static const char *const words[] = {"M0",   "M1",  "AL",  "NL",   "BI",   "SS",   "FE",  "CSM1",
                                        "KW0",  "KW1", "CEA", "V0",   "IB10", "IB48", "IB96"};
    for (size_t i = 0; i < sizeof words / sizeof *words; i++) {
        if (strcmp(c, words[i]) == 0) {
            return true;
        }
    }
    uint32_t v;
    uint8_t message[6];
    const char *arg;
    return ((arg = after(c, "SW")) && parse_hex(arg, 2, &v)) ||
           ((arg = after(c, "IIA")) && parse_hex(arg, 2, &v)) ||
           ((arg = after(c, "WM")) && parse_bytes(arg, (unsigned)strlen(arg), message, 6) > 0);
}

// Commands that only change a setting. False: not one of them, or a bad value.
static bool set(elm_t *e, const char *c)
{
    const char *arg;
    uint32_t v;
    if (set_switch(e, c) || harmless(c)) {
        return true;
    }
    if (strcmp(c, "D") == 0) {
        set_defaults(e);
        return true;
    }
    if (strcmp(c, "PC") == 0) {
        leave_bus(e);
        return true;
    }
    if (strcmp(c, "AR") == 0 || strcmp(c, "CRA") == 0) {
        e->filter_set = e->mask_set = false;
        return true;
    }
    if ((arg = after(c, "SP")) || (arg = after(c, "TP"))) {
        return set_protocol(e, arg);
    }
    if ((arg = after(c, "ST")) && parse_hex(arg, 2, &v)) {
        e->timeout = v ? (uint8_t)v : ELM_ST_DEFAULT;
        return true;
    }
    if ((arg = after(c, "AT")) && parse_hex(arg, 1, &v) && v <= 2) {
        e->adaptive = (uint8_t)v;
        return true;
    }
    if ((arg = after(c, "SH")) && (parse_hex(arg, 3, &v) || parse_hex(arg, 6, &v))) {
        e->header = v;
        e->header_set = true;
        return true;
    }
    if ((arg = after(c, "CP")) && parse_hex(arg, 2, &v)) {
        e->priority = (uint8_t)(v & 0x1F);
        return true;
    }
    if ((arg = after(c, "CRA")) && parse_id(arg, &v)) {
        e->filter_id = v;
        e->filter_mask = 0x1FFFFFFF;
        e->filter_set = e->mask_set = true;
        return true;
    }
    if ((arg = after(c, "CF")) && parse_id(arg, &v)) {
        e->filter_id = v;
        e->filter_set = true;
        return true;
    }
    if ((arg = after(c, "CM")) && parse_id(arg, &v)) {
        e->filter_mask = v;
        e->mask_set = true;
        return true;
    }
    if ((arg = after(c, "FCSH")) && parse_id(arg, &v)) {
        e->fc_header = v;
        e->fc_header_set = true;
        return true;
    }
    if ((arg = after(c, "FCSD"))) {
        uint8_t data[sizeof e->fc_data] = {0};
        int n = parse_bytes(arg, (unsigned)strlen(arg), data, sizeof data);
        if (n > 0) {
            memcpy(e->fc_data, data, sizeof data);
            e->fc_length = (uint8_t)n;
            return true;
        }
        return false;
    }
    if ((arg = after(c, "FCSM")) && parse_hex(arg, 1, &v)) {
        if (v == 0 || (v == 1 && e->fc_header_set && e->fc_length) || (v == 2 && e->fc_length)) {
            e->fc_mode = (uint8_t)v;
            return true;
        }
    }
    return false;
}

static void at_command(elm_t *e, const char *c)
{
    char text[48];
    if (c[0] == '!') {
        print_line(e, e->port->bench && e->port->bench(c + 1) ? "OK" : "?");
    } else if (strcmp(c, "Z") == 0 || strcmp(c, "WS") == 0) {
        elm_start(e, e->port);
        end_line(e);
        end_line(e);
        print_line(e, VERSION);
    } else if (strcmp(c, "I") == 0) {
        print_line(e, VERSION);
    } else if (strcmp(c, "@1") == 0) {
        print_line(e, "OBDII to RS232 Interpreter");
    } else if (strcmp(c, "RV") == 0) {
        unsigned tenths = (e->port->battery_mv() + 50) / 100;
        snprintf(text, sizeof text, "%u.%uV", tenths / 10, tenths % 10);
        print_line(e, text);
    } else if (strcmp(c, "DP") == 0) {
        snprintf(text, sizeof text, "%s%s%s", e->automatic ? "AUTO" : "",
                 e->automatic && e->protocol ? ", " : "",
                 e->protocol ? protocols[e->protocol - FIRST_PROTOCOL].name : "");
        print_line(e, text);
    } else if (strcmp(c, "DPN") == 0) {
        snprintf(text, sizeof text, "%s%u", e->automatic ? "A" : "", e->protocol);
        print_line(e, text);
    } else {
        memset(e->answers, 0, sizeof e->answers);  // other settings may bring other answers
        print_line(e, set(e, c) ? "OK" : "?");
    }
}

// ---- Lines ----

static void run_line(elm_t *e)
{
    char c[sizeof e->line] = "";
    unsigned n = 0;
    e->line[e->length] = 0;
    if (e->echo) {
        print_line(e, e->line);
    }
    for (unsigned i = 0; i < e->length; i++) {
        char ch = e->line[i];
        if (ch > ' ') {
            c[n++] = ch >= 'a' && ch <= 'z' ? (char)(ch - 'a' + 'A') : ch;
        }
    }
    c[n] = 0;
    if (e->bad_line) {
        print_line(e, "?");
    } else {
        if (n == 0) {  // an empty line repeats the last command (DSH page 8)
            memcpy(c, e->last, sizeof c);
        } else {
            memcpy(e->last, c, sizeof c);
        }
        if (c[0] == 'A' && c[1] == 'T') {
            at_command(e, &c[2]);
        } else if (c[0]) {
            request(e, c);
        }
    }
    e->length = 0;
    e->bad_line = false;
    end_line(e);
    print(e, ">");
}

void elm_input(elm_t *e, char c)
{
    if (c == '\r') {
        run_line(e);
    } else if (c == ELM_LOST) {
        e->bad_line = true;
    } else if (c == '\n' || c == 0) {
        // ignored
    } else if (e->length < ELM_LINE) {
        e->line[e->length++] = c;
    } else {
        e->bad_line = true;
    }
}

void elm_idle(elm_t *e)
{
    if (e->port->is_open() && e->port->now_ms() - e->last_used >= ELM_IDLE_MS) {
        leave_bus(e);
    }
}

// The answer goes to port->engine_turning(), the app sees nothing of it. It does not look at the input,
// so a command that comes meanwhile waits and is not lost.
void elm_ask_engine(elm_t *e)
{
    const elm_port_t *port = e->port;
    can_frame_t f = {.id = request_id(e, true), .ext = extended(e), .len = 8, .data = {2, 0x01, 0x0C}};
    if (!port->engine_turning || !port->is_open()) {
        return;
    }
    set_filter(e, f.id, true);
    if (!port->send(&f)) {
        leave_bus(e);
        return;
    }
    const uint32_t start = port->now_ms();
    while (port->now_ms() - start < ASK_WAIT_MS) {
        int got = port->receive(&f, ELM_SLICE_MS);
        if (got < 0) {
            leave_bus(e);
            return;
        }
        if (got && engine_turning(&f)) {
            port->engine_turning();
            return;
        }
    }
}
