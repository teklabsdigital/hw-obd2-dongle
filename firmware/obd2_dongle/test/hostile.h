// SPDX-License-Identifier: MIT
// A hostile car, bus and app for the real elm.c: virtual clock, a queue like can.c (64 frames, newest
// dropped), a model of the task watchdog (reset where main.c resets it), short frames filled up with poison
// like the stack bytes of an interrupt handler.
#pragma once
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "elm.h"
#include "policy.h"

static uint64_t rng;
static uint32_t rnd(uint32_t n)
{
    rng = rng * 6364136223846793005ull + 1442695040888963407ull;
    return (uint32_t)(rng >> 33) % n;
}

static uint32_t now, wdt, wdt_worst;
static uint8_t poison;
static bool on_bus, refuse_open, quiet_gate;
static unsigned n_sent, n_open, bad_send, n_turning, n_first_frames, n_fc;
static uint32_t flt_id, flt_mask;
static bool flt_ext;
static can_frame_t sent_last, sent_first;
static char out[1 << 20];
static size_t out_n;
static struct {
    can_frame_t f;
    uint32_t due;
} q[64];
static unsigned qn;
static void (*car)(const can_frame_t *f); // reaction to a frame we send
static bool (*endless)(can_frame_t *f);   // frame that is always there, or none
static bool (*app)(void);                 // did the app send something?
static bool (*send_ok)(void);

static void feed(void)
{
    if (now - wdt > wdt_worst)
        wdt_worst = now - wdt;
    wdt = now;
}
static void put(uint32_t id, bool ext, unsigned len, const uint8_t *d, uint32_t after)
{
    if (qn == 64)
        return;
    can_frame_t f;
    memset(&f, poison, sizeof f);
    f.id = id;
    f.ext = ext;
    f.len = (uint8_t)len;
    memcpy(f.data, d, len);
    unsigned i = qn++;
    for (; i && (int32_t)(q[i - 1].due - (now + after)) > 0; i--)
        q[i] = q[i - 1];
    q[i].f = f;
    q[i].due = now + after;
}
#define PUT(id, after, ...) put(id, false, sizeof((uint8_t[]){__VA_ARGS__}), (uint8_t[]){__VA_ARGS__}, after)
static bool p_open(unsigned k)
{
    (void)k;
    n_open++;
    if (quiet_gate)
        return false;
    now += 100;
    qn = 0;
    return on_bus = !refuse_open;
}
static void p_close(void)
{
    on_bus = false;
    qn = 0;
}
static bool p_is_open(void) { return on_bus; }
static bool p_send(const can_frame_t *f)
{
    if (!on_bus || f->len != 8 || f->id > (f->ext ? 0x1FFFFFFFu : 0x7FFu))
        bad_send++;
    if (!n_sent++)
        sent_first = *f;
    sent_last = *f;
    if (send_ok && !send_ok()) {
        now += rnd(200);
        p_close();
        return false;
    }
    if (car)
        car(f);
    return true;
}
static bool wanted(const can_frame_t *f)
{
    return f->ext == flt_ext && ((f->id ^ flt_id) & flt_mask & (flt_ext ? 0x1FFFFFFF : 0x7FF)) == 0;
}
static int p_receive(can_frame_t *f, unsigned wait)
{
    uint32_t end = now + wait;
    if (!on_bus)
        return -1;
    if (wait && endless && endless(f))
        return 1;
    while (qn && (int32_t)(q[0].due - end) <= 0) {
        *f = q[0].f;
        if ((int32_t)(q[0].due - now) > 0)
            now = q[0].due;
        memmove(q, q + 1, --qn * sizeof *q);
        if (wanted(f)) {
            if (f->len == 8 && f->data[0] >> 4 == 1)
                n_first_frames++;
            return 1;
        }
    }
    now = end;
    return 0;
}
static void p_filter(uint32_t i, uint32_t m, bool e)
{
    flt_id = i;
    flt_mask = m;
    flt_ext = e;
}
static bool p_interrupted(void)
{
    feed();
    return app && app();
}
static void p_print(const char *t, size_t n)
{
    if (out_n + n < sizeof out) {
        memcpy(out + out_n, t, n);
        out_n += n;
        out[out_n] = 0;
    }
}
static uint32_t p_now(void) { return now; }
static unsigned p_battery(void) { return 12600; }
static void p_turning(void) { n_turning++; }
static const elm_port_t port = {.open = p_open,
                                .close = p_close,
                                .is_open = p_is_open,
                                .send = p_send,
                                .receive = p_receive,
                                .filter = p_filter,
                                .interrupted = p_interrupted,
                                .print = p_print,
                                .now_ms = p_now,
                                .battery_mv = p_battery,
                                .engine_turning = p_turning};
static elm_t elm;
static inline const char *say(const char *t)
{
    out_n = 0;
    out[0] = 0;
    n_sent = n_first_frames = 0;
    feed();
    while (*t)
        elm_input(&elm, *t++);
    elm_input(&elm, 13);
    feed();
    return out;
}
static void show_text(const char *s, size_t n)
{
    for (size_t i = 0; i < n && s[i]; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c < 32 || c > 126)
            printf("\\x%02x", c);
        else
            putchar(c);
    }
    putchar(10);
}
