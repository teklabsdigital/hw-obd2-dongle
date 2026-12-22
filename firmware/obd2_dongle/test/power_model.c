// SPDX-License-Identifier: MIT
// policy_power() and policy_button() against a second version of the same rules, written by somebody else
// from DESIGN.md with 64-bit time that never wraps. Long uptimes and wraps are where they could differ.
#include <stdio.h>
#include <stdlib.h>
#include "policy.h"
static uint64_t rng;
static uint32_t rnd(uint32_t n)
{
    rng = rng * 6364136223846793005ull + 1442695040888963407ull;
    return (uint32_t)(rng >> 33) % n;
}
#define MIN 60000ull
#define DAY (24 * 60 * MIN)

// What DESIGN.md says, with times that do not wrap
typedef struct {
    bool quiet, woken;
    uint64_t since;
    unsigned rounds;
} ref_t;
static uint64_t ago(uint64_t then, uint64_t now) { return then > now ? 0 : now - then; }
static power_state_t ref_power(ref_t *r, bool hold, unsigned mv, bool turned, uint64_t turning, uint64_t bus,
                               uint64_t now)
{
    unsigned limit = mv > 18000 ? 26400 : 13200;
    if (hold || (turned && ago(turning, now) < 1000 * (BATTERY_EVERY_MS / 1000)) ||
        (mv >= limit && ago(bus, now) < 30 * MIN)) {
        *r = (ref_t){.since = now};
        return POWER_ON;
    }
    uint64_t passed = ago(r->since, now);
    if (r->woken && passed >= 5000 && ago(bus, now) >= 5000)
        return POWER_SLEEP;
    if (!r->quiet) {
        if (passed < 3 * MIN)
            return POWER_ON;
        r->quiet = true;
        r->since = now;
        return POWER_QUIET;
    }
    if (passed >= 5000 && ago(bus, now) >= 5000)
        return POWER_SLEEP;
    if (passed >= (10000ull << r->rounds)) {
        r->quiet = false;
        r->since = now;
        if (r->rounds < 6)
            r->rounds++;
        return POWER_ON;
    }
    return POWER_QUIET;
}
static unsigned fails;
static void differential(uint64_t seed, bool long_up)
{
    rng = seed;
    rnd(1);
    rnd(1);
    uint64_t now = rnd(2) ? (1ull << 32) - rnd(4000000) : rnd(100000), turning = 0, bus = now;
    bool turned = false;
    power_t p = {.since = (uint32_t)now};
    ref_t r = {.since = now};
    unsigned mv = 12600, bus_p = rnd(4), turn_p = rnd(3), hold_p = rnd(4);
    for (unsigned i = 0; i < 4000; i++) {
        now += rnd(50) ? 20 + rnd(30) : long_up && !rnd(20) ? rnd(2000000000) : rnd(400000);
        if (!rnd(200)) {
            bus_p = rnd(4);
            turn_p = rnd(3);
        }
        if (!rnd(20))
            mv = (unsigned[]){
                0, 11000, 12600, 13199, 13200, 14400, 18000, 18001, 25000, 26399, 26400, 28800}[rnd(12)];
        if (bus_p && !rnd(bus_p * 40))
            bus = now;
        if (turn_p == 1 && !rnd(20)) {
            turning = now + rnd(3);
            turned = true;
        } // other task, a little later
        bool hold = hold_p == 3 && !rnd(500);
        signs_t s = {.hold = hold,
                     .battery_mv = mv,
                     .last_turning = (uint32_t)turning,
                     .turned = turned,
                     .last_bus = (uint32_t)bus};
        power_state_t a = policy_power(&p, &s, (uint32_t)now),
                      b = ref_power(&r, hold, mv, turned, turning, bus, now);
        if (a != b) {
            if (fails++ < 3)
                printf("  DIFFERS seed %llu step %u: policy %d, reference %d; engine %.1f days ago, bus %.1f "
                       "days ago\n",
                       (unsigned long long)seed, i, a, b, (double)ago(turning, now) / DAY,
                       (double)ago(bus, now) / DAY);
            return;
        }
        if (a == POWER_SLEEP) {
            bool w = rnd(2);
            p = (power_t){.since = (uint32_t)now, .woken = w};
            r = (ref_t){.since = now, .woken = w};
            turned = false;
            bus = now;
        }
    }
}
static unsigned button_fails;
static void buttons(uint64_t seed)
{
    rng = seed;
    rnd(1);
    button_t b = {0};
    uint64_t now = (1ull << 32) - rnd(60000);
    bool level = rnd(2), before = false, ready = false, down = false, erased = false;
    uint64_t t0 = 0;
    for (unsigned i = 0; i < 3000; i++) {
        now += rnd(100) ? 20 : rnd(3000);
        if (!rnd(level ? 300 : 20))
            level = !level;
        bool steady = level == before;
        before = level;
        button_event_t want = BUTTON_NONE;
        if (steady && !level) {
            ready = true;
            down = false;
        } else if (steady && ready && !down) {
            down = true;
            erased = false;
            t0 = now;
            want = BUTTON_PRESS;
        } else if (steady && ready && !erased && now - t0 >= 8000) {
            erased = true;
            want = BUTTON_ERASE;
        }
        if (policy_button(&b, level, (uint32_t)now) != want) {
            button_fails++;
            return;
        }
    }
}
int main(void)
{
    for (uint64_t seed = 1; seed <= 1500; seed++) {
        differential(seed, false);
        differential(seed, true);
        buttons(seed);
    }
    printf("power model: %u and %u differences\n", fails, button_fails);
    return fails || button_fails;
}
