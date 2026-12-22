// SPDX-License-Identifier: MIT
#include "sim.h"

#include <string.h>

static struct {
    unsigned kbps;     // the car's speed; 0: no car
    bool ext, mute;    // 29-bit IDs; receives but never answers
    bool standing;     // ignition on, engine off
    unsigned traffic_kbps;
    sim_traffic_t traffic;
} car = {.kbps = 500};

static struct {
    can_frame_t frame;
    uint32_t due;
} queue[16];
static unsigned queued;
static bool vin_waits;  // for flow control

static const uint8_t vin[] = {0x49, 0x02, 0x01, '1', 'D', '4', 'G', 'P', '0', '0', 'R',
                              '5',  '5',  'B',  '1', '2', '3', '4', '5', '6'};

bool sim_command(const char *c)
{
    static const struct {
        const char *name;
        unsigned kbps;
        bool ext, mute;
    } cars[] = {{"OBD", 500, false, false},   {"OBD29", 500, true, false}, {"OBD250", 250, false, false},
                {"OBD29250", 250, true, false}, {"MUTE", 500, false, true},  {"NOCAR", 0, false, false}};
    static const struct {
        const char *name;
        unsigned kbps;
        sim_traffic_t kind;
    } traffic[] = {{"T0", 0, TRAFFIC_NONE},       {"T500", 500, TRAFFIC_CLASSICAL},
                   {"T250", 250, TRAFFIC_CLASSICAL}, {"TFD", 500, TRAFFIC_FD},
                   {"TMIX", 500, TRAFFIC_MIXED},  {"T125", 125, TRAFFIC_CLASSICAL}};
    if (strcmp(c, "STAND") == 0 || strcmp(c, "TURN") == 0) {
        car.standing = c[0] == 'S';
        return true;
    }
    for (size_t i = 0; i < sizeof cars / sizeof *cars; i++) {
        if (strcmp(c, cars[i].name) == 0) {
            car.kbps = cars[i].kbps;
            car.ext = cars[i].ext;
            car.mute = cars[i].mute;
            car.traffic_kbps = 0;
            sim_reset();
            return true;
        }
    }
    for (size_t i = 0; i < sizeof traffic / sizeof *traffic; i++) {
        if (strcmp(c, traffic[i].name) == 0) {
            car.traffic_kbps = traffic[i].kbps;
            car.traffic = traffic[i].kind;
            return true;
        }
    }
    return false;
}

unsigned sim_traffic_kbps(sim_traffic_t *kind)
{
    *kind = car.traffic;
    return car.traffic_kbps;
}

void sim_reset(void)
{
    queued = 0;
    vin_waits = false;
}

static void answer(uint32_t id, uint32_t due, const uint8_t *data, unsigned length)
{
    if (queued < sizeof queue / sizeof *queue) {
        can_frame_t f = {.id = id, .ext = car.ext, .len = 8};
        memcpy(f.data, data, length);
        queue[queued].frame = f;
        queue[queued++].due = due;
    }
}

#define ANSWER(id, after, ...) \
    answer(id, now + (after), (const uint8_t[]){__VA_ARGS__}, sizeof((const uint8_t[]){__VA_ARGS__}))

bool sim_sent(const can_frame_t *f, unsigned kbps, uint32_t now)
{
    if (car.kbps == 0 || kbps != car.kbps) {
        return false;
    }
    if (car.mute || f->ext != car.ext || f->len != 8) {
        return true;
    }
    uint32_t engine = car.ext ? 0x18DAF110 : 0x7E8, gearbox = car.ext ? 0x18DAF118 : 0x7E9;
    bool everyone = f->id == (car.ext ? 0x18DB33F1 : 0x7DF);
    bool to_engine = everyone || f->id == (car.ext ? 0x18DA10F1 : 0x7E0);
    const uint8_t *d = f->data;

    if (f->id == 0x7C0 && d[0] == 2 && d[1] == 0x21) {  // a module outside OBD, with its own ID
        ANSWER(0x7C8, 10, 0x03, 0x61, d[2], 0x02);
    }
    if (!to_engine) {
        return true;
    }
    if ((d[0] & 0xF0) == 0x30 && !everyone && vin_waits) {
        vin_waits = false;
        uint8_t next[8];
        for (unsigned i = 0; i < 2; i++) {
            next[0] = (uint8_t)(0x21 + i);
            memcpy(&next[1], &vin[6 + 7 * i], 7);
            answer(engine, now + 5 + 5 * i, next, 8);
        }
    } else if (d[0] == 2 && d[1] == 0x01 && d[2] == 0x00) {
        ANSWER(engine, 8, 0x06, 0x41, 0x00, 0xBE, 0x3E, 0xB8, 0x11);
        if (everyone) {
            ANSWER(gearbox, 35, 0x06, 0x41, 0x00, 0x80, 0x10, 0x80, 0x00);
        }
    } else if (d[0] == 2 && d[1] == 0x01 && d[2] == 0x05) {
        ANSWER(engine, 10, 0x03, 0x41, 0x05, 0x7B);
    } else if (d[0] == 2 && d[1] == 0x01 && d[2] == 0x0C) {
        if (car.standing) {
            ANSWER(engine, 10, 0x04, 0x41, 0x0C, 0x00, 0x00);
        } else {
            ANSWER(engine, 10, 0x04, 0x41, 0x0C, 0x1A, 0xF8);
        }
    } else if (d[0] == 2 && d[1] == 0x01 && d[2] == 0x0D) {  // answers after the tester gave up
        ANSWER(engine, 215, 0x03, 0x41, 0x0D, 0x32);
    } else if (d[0] == 1 && d[1] == 0x03) {
        ANSWER(engine, 10, 0x04, 0x43, 0x01, 0x01, 0x33);
    } else if (d[0] == 1 && d[1] == 0x04) {  // "response pending", then the answer
        ANSWER(engine, 10, 0x03, 0x7F, 0x04, 0x78);
        ANSWER(engine, 600, 0x01, 0x44);
    } else if (d[0] == 2 && d[1] == 0x09 && d[2] == 0x02) {
        uint8_t first[8] = {0x10, sizeof vin};
        memcpy(&first[2], vin, 6);
        answer(engine, now + 10, first, 8);
        vin_waits = true;
    } else if (d[0] == 3 && d[1] == 0x22) {
        ANSWER(engine, 10, 0x03, 0x7F, 0x22, 0x31);
    }
    return true;
}

bool sim_answer(can_frame_t *f, uint32_t now)
{
    unsigned first = 0;
    for (unsigned i = 1; i < queued; i++) {
        if ((int32_t)(queue[i].due - queue[first].due) < 0) {
            first = i;
        }
    }
    if (queued == 0 || (int32_t)(now - queue[first].due) < 0) {
        return false;
    }
    *f = queue[first].frame;
    for (unsigned i = first + 1; i < queued; i++) {
        queue[i - 1] = queue[i];
    }
    queued--;
    return true;
}
