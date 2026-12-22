// SPDX-License-Identifier: MIT
// Runs on the computer that builds the firmware. The interpreter and the decisions are the real
// ones; the car and the clock are simulated. Usage: host_test dialogues.txt
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "elm.h"
#include "policy.h"
#include "sim.h"

static unsigned checks, failures;

static void check(bool ok, const char *what)
{
    checks++;
    if (!ok) {
        failures++;
        printf("FAIL  %s\n", what);
    }
}

// ---- The port: a simulated bus and clock ----
static uint32_t now = 0xFFFFF000;  // the counter wraps during the run
static uint32_t interrupt_at;
static bool interrupt_set, open_now, fail_next_receive, engine_stands;
static unsigned kbps_now, sent, opened;
static uint32_t filter_id, filter_mask;
static bool filter_ext;
static can_frame_t last_sent;
static char out[8192];
static size_t out_length;

// The evidence can.c would collect, taken from the simulated traffic.
static bool port_open(unsigned kbps)
{
    heard_t heard = {0};
    sim_traffic_t kind;
    unsigned traffic = sim_traffic_kbps(&kind);
    opened++;
    now += CAN_LISTEN_MS;
    if (traffic) {
        heard.moved = true;
        heard.good = traffic == kbps && kind != TRAFFIC_FD ? 100 : 0;
        heard.fd_seen = traffic == kbps && kind != TRAFFIC_CLASSICAL;
        heard.errors = traffic == kbps ? 0 : 100;
    }
    verdict_t v = policy_verdict(&heard);
    open_now = v == BUS_SILENT || v == BUS_PROVEN;
    kbps_now = kbps;
    return open_now;
}
static void port_close(void) { open_now = false; sim_reset(); }
static bool port_is_open(void) { return open_now; }
static bool port_send(const can_frame_t *f)
{
    check(open_now, "sends only on an open bus");
    last_sent = *f;
    sent++;
    if (!sim_sent(f, kbps_now, now)) {
        port_close();
        return false;
    }
    return true;
}
static int port_receive(can_frame_t *f, unsigned wait_ms)
{
    if (fail_next_receive && wait_ms) {
        fail_next_receive = false;
        port_close();
        return -1;
    }
    for (unsigned i = 0;; i++) {
        while (sim_answer(f, now)) {
            if (engine_stands && f->data[1] == 0x41 && f->data[2] == 0x0C) {
                f->data[3] = f->data[4] = 0;
            }
            if (f->ext == filter_ext && ((f->id ^ filter_id) & filter_mask & 0x1FFFFFFF) == 0) {
                return 1;
            }
        }
        if (i == wait_ms) {
            return 0;
        }
        now++;
    }
}
static void port_filter(uint32_t id, uint32_t mask, bool ext)
{
    filter_id = id;
    filter_mask = mask;
    filter_ext = ext;
}
static bool port_interrupted(void)
{
    if (interrupt_set && (int32_t)(now - interrupt_at) >= 0) {
        interrupt_set = false;
        return true;
    }
    return false;
}
static void port_print(const char *text, size_t n)
{
    if (out_length + n < sizeof out) {
        memcpy(out + out_length, text, n);
        out_length += n;
        out[out_length] = 0;
    }
}
static uint32_t port_now(void) { return now; }
static unsigned port_battery(void) { return 12340; }
static unsigned turning;
static void port_turning(void) { turning++; }

static elm_port_t port = {
    .open = port_open, .close = port_close, .is_open = port_is_open, .send = port_send,
    .receive = port_receive, .filter = port_filter, .interrupted = port_interrupted,
    .print = port_print, .now_ms = port_now, .battery_mv = port_battery, .engine_turning = port_turning, .bench = sim_command,
};
static elm_t elm;

static const char *say(const char *text)
{
    out_length = 0;
    out[0] = 0;
    while (*text) {
        elm_input(&elm, *text++);
    }
    elm_input(&elm, '\r');
    return out;
}

static void expect(const char *text, const char *answer)
{
    char what[256];
    say(text);
    snprintf(what, sizeof what, "\"%s\" gave \"%s\"", text, out);
    check(strcmp(out, answer) == 0, what);
}

// ---- The dialogue file ----
static void unescape(char *s)
{
    char *to = s;
    for (; *s; s++) {
        if (s[0] == '\\' && (s[1] == 'r' || s[1] == 'n')) {
            *to++ = *++s == 'r' ? '\r' : '\n';
        } else {
            *to++ = *s;
        }
    }
    *to = 0;
}

static void escape(const char *s, char *to)
{
    for (; *s; s++) {
        if (*s == '\r' || *s == '\n') {
            *to++ = '\\';
            *to++ = *s == '\r' ? 'r' : 'n';
        } else {
            *to++ = *s;
        }
    }
    *to = 0;
}

static void run_dialogues(const char *path)
{
    char line[1024], shown[2048], name[256] = "";
    unsigned number = 0, dialogues = 0, lines = 0;
    FILE *f = fopen(path, "r");
    if (!f) {
        printf("cannot open %s\n", path);
        exit(1);
    }
    while (fgets(line, sizeof line, f)) {
        number++;
        line[strcspn(line, "\n")] = 0;
        if (line[0] == '[') {
            snprintf(name, sizeof name, "%s", line);
            elm_start(&elm, &port);
            dialogues++;
        } else if (line[0] == '>') {
            say(line[1] ? &line[2] : "");
            now += 50;  // the radio takes about this long between an answer and the next command
        } else if (line[0] == '<') {
            unescape(line);
            lines++;
            checks++;
            if (strcmp(out, &line[2]) != 0) {
                failures++;
                escape(out, shown);
                printf("FAIL  %s line %u: got  %s\n", name, number, shown);
                escape(&line[2], shown);
                printf("      expected %s\n", shown);
            }
        } else if (line[0] && line[0] != '#') {
            printf("line %u is in an unknown form\n", number);
            exit(1);
        }
    }
    fclose(f);
    printf("%u dialogues, %u answers\n", dialogues, lines);
}

// ---- What a dialogue cannot say ----
static void test_interpreter(void)
{
    elm_start(&elm, &port);
    say("ATE0");
    say("AT!OBD");
    expect("ATRV", "12.3V\r\r>");

    // An empty line on a new link has nothing to repeat
    elm_start(&elm, &port);
    expect("", "\r\r>");

    // Interrupted in a search and in a request
    say("ATE0");
    say("AT!MUTE");
    interrupt_at = now + 150;
    interrupt_set = true;
    expect("0100", "SEARCHING...\rSTOPPED\r\r>");
    check(!open_now, "a stopped search leaves the bus");
    say("ATSP6");
    interrupt_at = now + CAN_LISTEN_MS + 20;
    interrupt_set = true;
    uint32_t start = now;
    expect("0100", "STOPPED\r\r>");
    check(now - start <= CAN_LISTEN_MS + 20 + ELM_SLICE_MS, "stops within one slice");

    // Nothing is ever sent at a speed the bus contradicts
    say("AT!OBD");
    say("AT!T250");
    say("ATSP6");
    sent = 0;
    expect("0100", "CAN ERROR\r\r>");
    check(sent == 0, "no frame at the wrong speed");

    // Settings never touch the bus
    say("AT!OBD");
    opened = sent = 0;
    say("ATSP0"); say("ATSH7E0"); say("ATST32"); say("ATRV"); say("ATDPN"); say("ATCRA7E8"); say("ATZ");
    check(opened == 0 && sent == 0, "AT commands do not open or use the bus");

    // Frames on the wire: padding, flow control
    elm_start(&elm, &port);
    say("ATE0");
    say("ATSP6");
    say("0902");
    check(last_sent.id == 0x7E0 && last_sent.data[0] == 0x30 && last_sent.data[1] == 0 &&
              last_sent.data[2] == 0 && last_sent.len == 8, "flow control goes to 7E0: 30 00 00");
    say("0105");
    check(last_sent.id == 0x7DF && last_sent.data[0] == 2 && last_sent.data[1] == 1 &&
              last_sent.data[2] == 5 && last_sent.data[3] == 0 && last_sent.len == 8, "request frame");
    say("ATSP7");
    say("AT!OBD29");
    say("0902");
    check(last_sent.ext && last_sent.id == 0x18DA10F1, "29-bit flow control swaps the addresses");

    // Faster once it has learned how quick the car is; the count digit is faster still
    say("AT!OBD");
    say("ATSP6");
    say("010C");
    start = now;
    say("010C");
    check(now - start <= 10 + ELM_GAP_MIN_MS, "adaptive timing");
    start = now;
    say("010C1");
    check(now - start == 10, "the count digit ends the wait");
    say("ATAT0");
    start = now;
    say("010C");
    check(now - start == 10 + 200, "AT0 waits the full time");
    say("ATST0A");
    start = now;
    say("010C");
    check(now - start == 10 + 40, "ST sets the wait");
    expect("0902", "014 \r0: 49 02 01 31 44 34 \r1: 47 50 30 30 52 35 35 \r2: 42 31 32 33 34 35 36 \r\r>");

    // The bus fails while waiting: say so, then recover by itself
    say("ATST32");
    fail_next_receive = true;
    expect("0105", "CAN ERROR\r\r>");
    expect("0105", "41 05 7B \r\r>");

    // The bus is left when nobody asks
    elm_idle(&elm);
    check(open_now, "stays on the bus between requests");
    now += ELM_IDLE_MS;
    elm_idle(&elm);
    check(!open_now, "leaves the bus after a while");
    expect("0105", "41 05 7B \r\r>");

    // A new link starts with a clean slate and an unused bus
    elm_start(&elm, &port);
    check(!open_now && elm.echo && !elm.headers && elm.automatic, "a new link starts clean");

    // An answer that comes 15 ms after we gave up must not be taken for the next one
    say("ATE0");
    say("ATSP6");
    expect("010D", "NO DATA\r\r>");
    expect("03", "43 01 01 33 \r\r>");
    say("ATPC");
    expect("010D", "NO DATA\r\r>");
    expect("010C", "41 0C 1A F8 \r\r>");
    elm_start(&elm, &port);

    // Lost input poisons only its own line, even if what is left looks right
    say("ATE0");
    out_length = 0;
    elm_input(&elm, 'A');
    elm_input(&elm, 'T');
    elm_input(&elm, 'I');
    elm_input(&elm, ELM_LOST);
    elm_input(&elm, '\r');
    check(strcmp(out, "?\r\r>") == 0, "a line with a hole is refused");
    expect("ATI\n", "ELM327 v1.4b\r\r>");

    // Shipping: no test commands
    port.bench = NULL;
    expect("AT!OBD", "?\r\r>");
    port.bench = sim_command;

    // Rubbish must not crash it or reach the bus open-ended
    srand(1);
    for (unsigned i = 0; i < 200000; i++) {
        static const char likely[] = "ATSPHCRFDMZ0123456789ABCDEF \r\r\r\n";
        char c = rand() % 8 ? likely[(unsigned)rand() % (sizeof likely - 1)] : (char)(rand() % 256);
        out_length = 0;
        elm_input(&elm, c);
    }
    elm_start(&elm, &port);
    check(true, "survives rubbish");
}

static void test_policy(void)
{
    static const struct {
        heard_t heard;
        verdict_t verdict;
        const char *what;
    } cases[] = {
        {{0, 0, false, false}, BUS_SILENT, "nothing heard: silent"},
        {{1, 0, false, true}, BUS_PROVEN, "one good frame: proven"},
        {{0, 0, true, true}, BUS_PROVEN, "CAN FD only: proven"},
        {{0, 1, false, true}, BUS_WRONG, "errors only: wrong speed"},
        {{0, 0, false, true}, BUS_WRONG, "movement but no frame: wrong speed"},
        {{0, 9, true, true}, BUS_WRONG, "errors and something like CAN FD: wrong speed"},
        {{99, 1, false, true}, BUS_UNCLEAR, "good frames and an error: unclear"},
    };
    for (size_t i = 0; i < sizeof cases / sizeof *cases; i++) {
        check(policy_verdict(&cases[i].heard) == cases[i].verdict, cases[i].what);
    }

    volatile breaker_t b = {0};
    check(breaker_error(&b), "unproven: the first error trips");
    b = (breaker_t){.proven = true};
    unsigned errors = 0;
    do {
        errors++;
    } while (!breaker_error(&b));
    check(errors == 8, "proven: the eighth error in a row trips");
    b = (breaker_t){.proven = true};
    for (errors = 0; errors < 1000; errors++) {  // one good frame for every bad one
        breaker_good(&b);
        if (breaker_error(&b)) {
            break;
        }
    }
    check(errors < 12, "good frames in between do not hide a bad bus");
    b = (breaker_t){.proven = true};
    bool tripped = false;
    for (unsigned i = 0; i < 10000; i++) {  // one error in 20 frames is not a bad bus
        breaker_good(&b);
        tripped = tripped || (i % 20 == 0 && breaker_error(&b));
    }
    check(!tripped, "a rare error does not trip");

    button_t k = {0};
    uint32_t t = 0xFFFFFF00;
    unsigned presses = 0, erases = 0;
#define HOLD(down, ms)                                                      \
    for (uint32_t end = t + (ms); t != end; t += TICK_MS) {                 \
        button_event_t event = policy_button(&k, (down), t);                \
        presses += event == BUTTON_PRESS;                                   \
        erases += event == BUTTON_ERASE;                                    \
    }
    HOLD(true, 400);
    check(presses == 0, "the press that woke the dongle does not count");
    HOLD(false, 100);
    HOLD(true, 200);
    check(presses == 1 && erases == 0, "a press");
    HOLD(false, 100);
    policy_button(&k, true, t);
    policy_button(&k, false, t + TICK_MS);
    check(presses == 1, "a single spike is not a press");
    HOLD(false, 100);
    HOLD(true, 7900);
    check(presses == 2 && erases == 0, "7.9 s does not erase");
    HOLD(true, 5000);
    check(presses == 2 && erases == 1, "8 s erases, once");

    window_t w = {.open = true, .since = t};
    check(policy_window(&w, t + PAIR_WINDOW_MS - 1), "window open for 60 s");
    check(!policy_window(&w, t + PAIR_WINDOW_MS), "then closed");
    check(!policy_window(&w, t), "and it stays closed");

    check(!policy_drop_stranger(t, t + 29999, false) && policy_drop_stranger(t, t + 30000, false), "stranger, 30 s");
    check(!policy_drop_stranger(t, t + 59999, true) && policy_drop_stranger(t, t + 60000, true), "stranger, window open");
    check(policy_since(t, t + 30u * 24 * 3600 * 1000) == 30u * 24 * 3600 * 1000, "30 days ago is not now");
    check(!policy_drop_stranger(t + 1, t, false), "a link made after we read the clock is new, not old");

    check(!policy_give_up(RESTARTS_MAX - 1) && policy_give_up(RESTARTS_MAX), "gives up after 5 restarts");
}

// ---- A parked car, second by second ----
typedef struct {
    unsigned rest_mv;
    bool app;                // asks all the time
    uint32_t car_quiet_ms;   // the car's own traffic stops this long after we stop asking
    bool hidden;             // that traffic does not reach the plug
    uint32_t turning_ms, charging_ms, hold_ms;  // from the start until then
    bool woken;              // by the bus, not by a person
    uint32_t frame_every_ms; // a frame now and then, without our doing
} parked_t;

// How long until it sleeps; `limit` if it does not. `*quiet_ms`: how long the app was refused.
static uint32_t until_sleep(const parked_t *c, uint32_t limit, uint32_t *quiet_ms)
{
    uint32_t t0 = 0xFFFF0000, asked = t0;  // the counter wraps soon after the start
    signs_t s = {.last_bus = t0};
    power_t p = {.since = t0, .woken = c->woken};
    power_state_t state = POWER_ON;
    *quiet_ms = 0;
    for (uint32_t ms = 0; ms < limit; ms += TICK_MS) {
        uint32_t at = t0 + ms;
        bool ask = c->app && state == POWER_ON;
        asked = ask ? at : asked;
        if (c->frame_every_ms && ms % c->frame_every_ms == 0) {
            s.last_bus = at;
        }
        if (ask || (!c->hidden && at - asked < c->car_quiet_ms)) {
            s.last_bus = at;
        }
        if (ms < c->turning_ms) {
            s.turned = true;
            s.last_turning = at + 1;  // another task writes it, after we read the clock
        }
        s.battery_mv = ms < c->charging_ms ? 14100 : c->rest_mv;
        s.hold = ms < c->hold_ms;
        state = policy_power(&p, &s, at);
        *quiet_ms += state == POWER_QUIET ? TICK_MS : 0;
        if (state == POWER_SLEEP) {
            return ms;
        }
    }
    return limit;
}

static void test_power(void)
{
    const uint32_t min = 60000, day = 24 * 60 * min, soon = ENGINE_OFF_MS + QUIET_SILENT_MS + 1000;
    uint32_t q, t;
    check(!policy_charging(12900) && policy_charging(13800), "12 V: resting and charging");
    check(!policy_charging(25600) && policy_charging(27600), "24 V: resting and charging");

    t = until_sleep(&(parked_t){.rest_mv = 12600}, day, &q);
    check(t >= ENGINE_OFF_MS + QUIET_SILENT_MS && t < soon, "nobody asks, silent car: sleeps after 3 minutes");
    t = until_sleep(&(parked_t){.rest_mv = 12600, .app = true}, day, &q);
    check(t >= ENGINE_OFF_MS && t < soon, "an app that keeps asking does not prevent sleep");
    t = until_sleep(&(parked_t){.rest_mv = 12600, .app = true, .charging_ms = 60 * min}, day, &q);
    check(t >= 63 * min && t < 60 * min + soon, "3 minutes after the voltage falls");
    t = until_sleep(&(parked_t){.rest_mv = 12600, .app = true, .turning_ms = 60 * min}, day, &q);
    check(t >= 63 * min && t < 60 * min + soon, "low voltage, but the engine turns: stays awake");
    t = until_sleep(&(parked_t){.rest_mv = 12600, .hold_ms = 60 * min}, day, &q);
    check(t >= 63 * min && t < 60 * min + soon, "USB or PAIR held: stays awake");

    // Modules that our questions keep awake take a while to go quiet
    t = until_sleep(&(parked_t){.rest_mv = 12600, .app = true, .car_quiet_ms = 60000}, day, &q);
    check(t < 20 * min, "a car that goes quiet after 1 minute: sleeps within 20");
    t = until_sleep(&(parked_t){.rest_mv = 12600, .app = true, .car_quiet_ms = 5 * min}, day, &q);
    check(t < 45 * min, "a car that goes quiet after 5 minutes: sleeps within 45");

    // Woken by a frame now and then in a parked car: seconds, not minutes
    t = until_sleep(&(parked_t){.rest_mv = 12600, .woken = true, .frame_every_ms = 60000}, day, &q);
    check(t < QUIET_SILENT_MS + 1000, "woken by one frame: sleeps after 5 s of silence");
    t = until_sleep(&(parked_t){.rest_mv = 12600, .woken = true, .car_quiet_ms = day, .app = true}, min, &q);
    check(t == min && q == 0, "woken by the ignition: serves the app at once");
    t = until_sleep(&(parked_t){.rest_mv = 12600, .woken = true, .turning_ms = 60 * min}, day, &q);
    check(t >= 63 * min, "woken, then the engine runs: like any drive");

    // Asked in time, more than once, and not when there is no need
    power_t p = {.since = 0xFFFFF000};
    check(!policy_ask_engine(&p, 0xFFFFF000 + ENGINE_OFF_MS - ASK_BEFORE_MS - 1), "not asked before the time");
    check(policy_ask_engine(&p, 0xFFFFF000 + ENGINE_OFF_MS - ASK_BEFORE_MS), "asked before going quiet");
    p.quiet = true;
    check(!policy_ask_engine(&p, 0xFFFFF000 + 2 * ENGINE_OFF_MS), "never asked while quiet");

    // Ignition on, engine off, somebody reads codes
    t = until_sleep(&(parked_t){.rest_mv = 12300, .app = true, .car_quiet_ms = day}, 10 * min, &q);
    check(t == 10 * min && q >= QUIET_FIRST_MS && q < 80000, "ignition on: awake, with short pauses");
    t = until_sleep(&(parked_t){.rest_mv = 12300, .app = true, .car_quiet_ms = day, .hidden = true}, day, &q);
    check(t < soon, "ignition on behind a gateway: sleeps (a known limit)");

    // A battery that rests at a charging voltage
    t = until_sleep(&(parked_t){.rest_mv = 13400}, day, &q);
    check(t >= CHARGING_ALONE_MS && t < 35 * min, "high resting voltage, silent car: sleeps after half an hour");

    // An app reads the engine speed
    elm_start(&elm, &port);
    say("ATE0");
    say("AT!OBD");
    turning = 0;
    say("0105");
    say("03");
    check(turning == 0, "other answers do not say that the engine turns");
    say("010C");
    check(turning == 1, "an engine speed above zero does");
    engine_stands = true;
    expect("010C", "41 0C 00 00 \r\r>");
    check(turning == 1, "an engine speed of zero does not");
    engine_stands = false;
    say("ATH1");
    say("ATCAF0");
    say("02010C");
    check(turning == 1, "raw requests are not looked at");
}

int main(int argc, char **argv)
{
    if (argc != 2) {
        printf("usage: host_test dialogues.txt\n");
        return 1;
    }
    run_dialogues(argv[1]);
    test_interpreter();
    test_policy();
    test_power();
    printf("host tests: %u checks, %u failed\n", checks, failures);
    return failures != 0;
}
