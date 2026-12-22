// SPDX-License-Identifier: MIT
// Cars, buses and apps that misbehave, one named case each. Every fault found so far has its case here.
#include "hostile.h"

static unsigned checks, failures;

static void check(bool ok, const char *what)
{
    checks++;
    if (!ok) {
        failures++;
        printf("FAIL  %s\n", what);
    }
}

static void fresh(void)
{
    car = NULL;
    endless = NULL;
    app = NULL;
    send_ok = NULL;
    refuse_open = quiet_gate = on_bus = false;
    qn = n_turning = n_open = 0;
    elm_start(&elm, &port);
    say("ATE0");
    say("ATSP6");
}

static void expect(const char *text, const char *answer, const char *what)
{
    say(text);
    check(strcmp(out, answer) == 0, what);
    if (strcmp(out, answer) != 0) {
        printf("      \"%s\" gave ", text);
        show_text(out, 300);
    }
}

// ---- Cars ----
#define CAR(name, ...)                                                                                       \
    static void name(const can_frame_t *f)                                                                   \
    {                                                                                                        \
        const uint8_t *d = f->data;                                                                          \
        (void)d;                                                                                             \
        __VA_ARGS__                                                                                          \
    }
CAR(
    short_last, if (d[0] == 0x30) { PUT(0x7E8, 5, 0x21, 1, 2); } else {
        PUT(0x7E8, 5, 0x10, 8, 0x49, 2, 1, 0x31, 0x32, 0x33);
    })
CAR(speed_padded, PUT(0x7E8, 5, 4, 0x41, 0x0C, 0x0C, 0x80, 0xAA, 0xAA, 0xAA);)
CAR(speed_short, PUT(0x7E8, 5, 4, 0x41, 0x0C, 0x0C, 0x80);)
CAR(speed_cut, PUT(0x7E8, 5, 2, 0x41, 0x0C, 0xAA, 0xAA, 0xAA, 0xAA, 0xAA);)
CAR(speed_low, PUT(0x7E8, 5, 4, 0x41, 0x0C, 0, 1);)
CAR(speed_zero, PUT(0x7E8, 5, 4, 0x41, 0x0C, 0, 0);)
CAR(speed_high, PUT(0x7E8, 5, 4, 0x41, 0x0C, 1, 0);)
CAR(speed_long, if (d[0] != 0x30) { PUT(0x7E8, 5, 0x10, 8, 0x41, 0x0C, 0x0C, 0x80, 0x0D, 0x32); })
CAR(first_from_123, if (d[0] != 0x30) { PUT(0x123, 5, 0x10, 20, 0x41, 0, 1, 2, 3, 4); })
CAR(one_module, PUT(0x7E8, 5, 3, 0x41, d[2], 0x32);)
CAR(
    two_modules,
    if (d[2] == 0x0D) {
        PUT(0x7E8, 5, 3, 0x41, 0x0D, 0x32);
        PUT(0x7E9, 40, 3, 0x41, 0x0D, 0x33);
    } else { PUT(0x7E8, 5, 3, 0x41, d[2], 1); })
CAR(empty_frames, PUT(0x7E8, 5, 0); put(0x7E8, false, 0, d, 6); PUT(0x7E8, 7, 0x21);
    PUT(0x7E8, 8, 0x30, 0, 0); PUT(0x7E8, 9, 0xF1, 2);)
CAR(orphans, PUT(0x7E8, 5, 0x21, 1, 2, 3, 4, 5, 6, 7); PUT(0x7E8, 6, 0x25, 1, 2, 3, 4, 5, 6, 7);)
CAR(nobody_from_9A, PUT(0x7E9, 5, 3, 0x41, 5, 1); PUT(0x7EA, 6, 3, 0x41, 5, 2); PUT(0x700, 7, 3, 0x41, 5, 3);)
// 20 bytes: 6 in the first frame, 7, 7. The last one comes late but within the time for long answers.
CAR(
    long_and_slow,
    if (d[0] == 0x30) {
        PUT(0x7E8, 5, 0x21, 1, 2, 3, 4, 5, 6, 7);
        PUT(0x7E8, 120, 0x22, 1, 2, 3, 4, 5, 6, 7);
        PUT(0x7E8, 130, 0x23, 9, 9, 9, 9, 9, 9, 9);
    } else { PUT(0x7E8, 5, 0x10, 20, 0x62, 0xF1, 0x90, 1, 2, 3); })
CAR(other_pid, PUT(0x7E8, 5, 3, 0x49, 0x04, 1);)
CAR(refused, PUT(0x7E8, 5, 3, 0x7F, 0x22, 0x31);)
CAR(slow_80, PUT(0x7E8, 80, 2, d[1] + 0x40, 0);)
CAR(first_of_4095, if (d[0] != 0x30) { PUT(0x7E8, 5, 0x1F, 0xFF, 0x41, 0, 1, 2, 3, 4); })
CAR(first_of_0, if (d[0] != 0x30) { PUT(0x7E8, 5, 0x10, 0, 0x41, 0, 1, 2, 3, 4); })
static void twelve_long(const can_frame_t *f) // more long answers at once than there is room for
{
    for (unsigned i = 0; f->data[0] != 0x30 && i < 12; i++) {
        put(0x18DAF100 + i, true, 8, (const uint8_t[]){0x10, 13, 0x41, 0, 1, 2, 3, 4}, 5);
        put(0x18DAF100 + i, true, 8, (const uint8_t[]){0x21, 1, 2, 3, 4, 5, 6, 7}, 20 + i);
    }
}

// ---- Cars that never stop ----
static uint32_t period, next_at;
static uint8_t what_comes[8];
static bool never_stops(can_frame_t *f)
{
    if ((int32_t)(next_at - now) > 0) {
        now += 10;
        return false;
    }
    next_at = now + period;
    *f = (can_frame_t){.id = 0x7E8, .len = 8};
    memcpy(f->data, what_comes, 8);
    return true;
}
static uint32_t hours_later;
static bool give_up(void) { return (int32_t)(now - hours_later) >= 0; }

static void test_endless(void)
{
    static const struct {
        const char *what, *setting, *request;
        uint32_t period;
        uint8_t frame[8];
    } cases[] = {
        {"\"response pending\" for ever", "ATSP6", "0100", 4000, {3, 0x7F, 1, 0x78}},
        {"the same, with a count", "ATSP6", "01001", 4000, {3, 0x7F, 1, 0x78}},
        {"the same, while searching", "ATSP0", "0100", 4000, {3, 0x7F, 1, 0x78}},
        {"answers without end", "ATSP6", "0100", 100, {6, 0x41, 0}},
        {"first frames without end", "ATSP6", "0100", 100, {0x10, 20, 0x41, 0}},
        {"raw mode on a busy bus", "ATCAF0", "0100", 1, {1, 2, 3}},
    };
    for (size_t i = 0; i < sizeof cases / sizeof *cases; i++) {
        fresh();
        say(cases[i].setting);
        endless = never_stops;
        app = give_up;
        period = cases[i].period;
        memcpy(what_comes, cases[i].frame, 8);
        next_at = now;
        hours_later = now + 3600000;
        wdt_worst = 0;
        uint32_t start = now;
        say(cases[i].request);
        check(now - start <= 2 * ELM_REQUEST_MS + 2000 && out[out_n - 1] == 62, cases[i].what);
        check(wdt_worst < 1000, "the watchdog is fed");
        check(n_sent <= 2 + 2 * ELM_REQUEST_MS / 100, "a limit to the frames sent for one request");
    }
}

static void test_car(void)
{
    fresh();
    car = short_last;
    poison = 0xA5;
    expect("0902", "008 \r0: 49 02 01 31 32 33 \r1: 01 02 \r\r>", "a short last frame shows only what came");
    fresh();
    car = empty_frames;
    expect("0100", "NO DATA\r\r>", "frames without content");
    car = orphans;
    expect("0100", "NO DATA\r\r>", "next frames without a first one");
    car = first_of_4095;
    expect("0100", "FFF \r0: 41 00 01 02 03 04 \r\r>", "4095 bytes promised, 6 sent");
    check(on_bus, "and the bus is still good");
    car = first_of_0;
    expect("0100", "000 \r0: 41 00 01 02 03 04 \r\r>", "a long answer of 0 bytes");
    say("ATSP7");
    car = twelve_long;
    say("0100");
    unsigned lines = 0;
    for (const char *s = out; *s; s++) {
        lines += *s == 13;
    }
    check(lines == 12 * 2 + 8 + 1, "twelve long answers at once: the first eight whole, the others begun");

    fresh();
    car = long_and_slow;
    say("ATST0A"); // 40 ms, but the frames of one answer get more
    expect("22F190", "014 \r0: 62 F1 90 01 02 03 \r1: 01 02 03 04 05 06 07 \r2: 01 02 03 04 05 06 07 \r\r>",
           "a long answer with a pause, then nothing more");

    fresh();
    car = first_from_123;
    say("ATCRA123");
    say("0100");
    check(n_sent == 1, "no flow control to everybody");
    say("ATFCSH7E0");
    say("ATFCSD300005");
    say("ATFCSM1");
    say("0100");
    check(n_sent == 2 && sent_last.id == 0x7E0 && sent_last.data[0] == 0x30 && sent_last.data[2] == 5,
          "unless the app says to whom");
    say("ATFCSM0");
    say("ATCFC0");
    say("0100");
    check(n_sent == 1, "CFC0: none at all");
}

static void test_engine_speed(void)
{
    static const struct {
        void (*car)(const can_frame_t *);
        unsigned seen;
        const char *what;
    } cases[] = {
        {speed_padded, 1, "a padded answer"},      {speed_short, 1, "an answer without padding"},
        {speed_long, 1, "first in a long answer"}, {speed_cut, 0, "padding is not a speed"},
        {speed_low, 1, "the low byte alone"},      {speed_high, 1, "the high byte alone"},
    };
    for (size_t i = 0; i < sizeof cases / sizeof *cases; i++) {
        fresh();
        car = cases[i].car;
        say("010C");
        check(n_turning == cases[i].seen, cases[i].what);
    }
}

// ---- The dongle asks for itself, before it takes the car for parked ----
static unsigned looked;
static bool look(void)
{
    looked++;
    return true;
}

static void ask_engine(void)
{
    out_n = n_sent = n_turning = 0;
    out[0] = 0;
    elm_ask_engine(&elm);
}

static void test_own_question(void)
{
    fresh();
    car = speed_short;
    ask_engine();
    check(n_sent == 0 && n_open == 0, "nothing is asked while no app uses the bus");
    say("0105");
    say("ATSH7E1");
    say("ATCRA7E9");
    app = look;
    looked = 0;
    ask_engine();
    check(n_turning == 1 && n_sent == 1 && sent_last.id == 0x7DF && sent_last.data[0] == 2 &&
              sent_last.data[1] == 1 && sent_last.data[2] == 0x0C,
          "one standard question, whatever the app has set");
    check(out_n == 0 && looked == 0, "the app sees nothing of it and loses nothing");
    app = NULL;
    say("0105");
    check(sent_last.id == 0x7E1 && flt_id == 0x7E9, "the settings of the app are as before");
    car = speed_zero;
    ask_engine();
    check(n_turning == 0, "a standing engine");
    car = NULL;
    uint32_t start = now;
    ask_engine();
    check(n_turning == 0 && now - start <= ASK_WAIT_MS + ELM_SLICE_MS && on_bus, "no answer: a short wait");
    endless = never_stops;
    period = 1;
    memcpy(what_comes, (const uint8_t[]){3, 0x7F, 1, 0x78}, 4);
    next_at = start = now;
    ask_engine();
    check(now - start <= ASK_WAIT_MS + 2 * ELM_SLICE_MS, "nor does a car that never stops hold it up");
    endless = NULL;
    send_ok = give_up;
    hours_later = now + 3600000;
    ask_engine();
    check(!on_bus && out_n == 0, "a failed question leaves the bus");
}

// ---- How long the app waits ----
static uint32_t took(const char *text)
{
    uint32_t start = now;
    say(text);
    return now - start;
}

static void test_delay(void)
{
    // With a count, a long answer ends the wait with its last byte, not before and not after
    fresh();
    car = long_and_slow;
    say("22F190");
    check(took("22F1901") == 5 + 120, "a long answer is complete with byte 20 of 20");
    car = other_pid;
    expect("0902", "NO DATA\r\r>", "the answer to another question about the vehicle");
    car = refused;
    expect("22F190", "7F 22 31 \r\r>", "a refusal is an answer");

    // Requests that nothing is known about wait for twice the slowest answer so far
    fresh();
    car = slow_80;
    say("03");
    check(took("03") == 80 + 160, "twice the slowest answer so far");
    say("ATPC");
    say("03");
    check(took("07") == 80 + 160, "learned again after leaving the bus");

    fresh();
    car = two_modules;
    say("0105");
    check(took("0105") == 5, "one module answers: done with its answer");
    say("010D");
    expect("010D", "41 0D 32 \r41 0D 33 \r\r>", "two modules answer: both are shown");
    check(took("010D") == 40, "done with the second");

    // A module that joins in later is missed at first, and found at the next wait in full
    fresh();
    car = one_module;
    say("010D");
    car = two_modules;
    unsigned tries = 1;
    while (say("010D"), !strstr(out, "33") && tries < 100) {
        tries++;
    }
    check(tries <= ELM_RECHECK, "a module that joins in later is found");

    fresh();
    car = two_modules;
    say("0105");
    unsigned fast = 0;
    for (unsigned i = 0; i < 4 * ELM_RECHECK; i++) {
        fast += took("0105") == 5;
    }
    check(fast == 4 * ELM_RECHECK - 4, "one in 16 waits in full");

    say("ATH1");
    check(took("0105") > 5, "a changed setting starts again");
    say("ATAT0");
    say("0105");
    check(took("0105") == 5 + 4 * ELM_ST_DEFAULT, "AT0: always the full time");
    fresh();
    car = two_modules;
    say("ATSH7E0");
    say("0105");
    check(took("0105") == 5, "asked by name, one module answers: no wait at all");
    say("ATCRA7E8");
    check(took("0105") > 5, "but not with the app\x27s own filter");
}

// ---- What a setting must do ----
static void test_settings(void)
{
    fresh();
    say("ATSP9");
    check(elm.protocol == 9 && !elm.automatic, "protocol 9 can be chosen");
    say("ATCRA18DAF110");
    car = NULL;
    say("0105");
    check(flt_ext && flt_id == 0x18DAF110 && flt_mask == 0x1FFFFFFF, "CRA with a 29-bit ID");
    fresh();
    car = nobody_from_9A;
    expect("0105", "41 05 01 \r41 05 02 \r\r>", "the standard filter: 7E8 to 7EF");
    say("ATCRA7EA");
    expect("0105", "41 05 02 \r\r>", "CRA");
    say("ATAR");
    say("ATCF700");
    say("ATCM7FF");
    expect("0105", "41 05 03 \r\r>", "CF and CM");
    say("ATCRA");
    expect("0105", "41 05 01 \r41 05 02 \r\r>", "CRA alone: back to the standard");
    say("ATSH7C0");
    say("0105");
    check(sent_first.id == 0x7C0 && flt_id == 0x7C8 && flt_mask == 0x7FF, "SH: to 7C0, from 7C8");
    say("ATSP7");
    say("ATCP15");
    say("ATSHDA10F1");
    say("0105");
    check(sent_first.ext && sent_first.id == 0x15DA10F1, "CP and a 29-bit header");
    check(flt_ext && flt_id == 0x18DAF100 && flt_mask == 0x1FFFFF00, "29-bit filter");

    fresh();
    car = speed_short;
    say("ATH1");
    say("010C");
    check(on_bus, "on the bus");
    say("ATPC");
    check(!on_bus, "PC leaves it");
    say("010C");
    say("ATZ");
    check(!on_bus && elm.echo && !elm.headers && elm.automatic, "Z: everything as at the start");
    fresh();
    say("010C");
    send_ok = give_up;
    hours_later = now + 3600000;
    say("010C");
    check(!on_bus && !strncmp(out, "CAN ERROR", 9), "CAN ERROR: off the bus");

    // The bus is left when no request has come for a while, even if other commands do
    fresh();
    car = speed_short;
    say("010C");
    uint32_t start = now;
    while (on_bus && now - start < 100000) {
        say("ATRV");
        now += 900;
        elm_idle(&elm);
    }
    check(now - start >= ELM_IDLE_MS && now - start < ELM_IDLE_MS + 2000,
          "other commands do not hold the bus");
}

// ---- Lines ----
static void test_lines(void)
{
    char line[600];
    fresh();
    for (unsigned n = ELM_LINE - 2; n < sizeof line; n += n < ELM_LINE + 3 ? 1 : 97) {
        memset(line, 32, n);
        memcpy(line, "ATI", 3);
        line[n] = 0;
        say(line);
        check((out[0] == 63) == (n > ELM_LINE), "a line that is too long is refused, not cut");
    }
    // A refused line changes nothing and sends nothing
    static const char *const bad[] = {"ATSP",
                                      "ATSP5",
                                      "ATSPB",
                                      "ATSP66",
                                      "ATST1",
                                      "ATST123",
                                      "ATSTGG",
                                      "ATSH1",
                                      "ATSH12345G",
                                      "ATSH1234567",
                                      "ATCRA7",
                                      "ATCRA123456789",
                                      "ATCF",
                                      "ATCM1",
                                      "ATCP1",
                                      "ATCP1FF",
                                      "ATFCSD",
                                      "ATFCSD1",
                                      "ATFCSD112233445566",
                                      "ATFCSM1",
                                      "ATFCSM2",
                                      "ATFCSM3",
                                      "ATFCSH1",
                                      "ATAT3",
                                      "ATAT",
                                      "ATE",
                                      "ATE2",
                                      "ATH11",
                                      "ATCAF",
                                      "ATCAF2",
                                      "ATCFC9",
                                      "ATMA",
                                      "AT",
                                      "ATX",
                                      "AT\x80I",
                                      "\x80",
                                      "G",
                                      "0G",
                                      "010G",
                                      "01 0C 1 2 3 4 5 6 7 8 9 A B C D",
                                      "0102030405060708",
                                      "1",
                                      "ATATZ",
                                      "%n%s",
                                      "ATWM",
                                      "ATIIA1"};
    say("010C");
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) {
        elm_t before = elm;
        say(bad[i]);
        elm_t after = elm;
        // What may differ: the line buffer, the last command and what was learned
        memcpy(after.line, before.line, sizeof after.line);
        memcpy(after.last, before.last, sizeof after.last);
        memcpy(after.answers, before.answers, sizeof after.answers);
        snprintf(line, sizeof line, "refused, without effect: \"%s\"", bad[i]);
        check(!strcmp(out, "?\r\r>") && !n_sent && !memcmp(&before, &after, sizeof before), line);
    }
}

int main(void)
{
    now = 0xFFFFF000;
    test_endless();
    test_car();
    test_engine_speed();
    test_own_question();
    test_delay();
    test_settings();
    test_lines();
    printf("hostile: %u checks, %u failed\n", checks, failures);
    return failures != 0;
}
