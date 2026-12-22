// SPDX-License-Identifier: MIT
#include "policy.h"

// Figures in config.h that only work together
_Static_assert(QUIET_FIRST_MS > QUIET_SILENT_MS, "a silent bus must be noticed before the app is served again");
_Static_assert(((uint64_t)QUIET_FIRST_MS << QUIET_DOUBLINGS) < INT32_MAX, "the longest quiet time must fit");
_Static_assert(CHARGING_ALONE_MS > ENGINE_OFF_MS, "a charging voltage must count for longer than no sign at all");
_Static_assert(ASK_BEFORE_MS > 2 * BATTERY_EVERY_MS && ASK_BEFORE_MS < ENGINE_OFF_MS, "room for more than one try");
_Static_assert(HOLD_MAX_MS > PAIR_ERASE_MS, "PAIR must keep the dongle awake until it has erased");
_Static_assert(CHARGING_12V_MV < SYSTEM_24V_MV && SYSTEM_24V_MV < CHARGING_24V_MV, "12 V and 24 V must not overlap");

verdict_t policy_verdict(const heard_t *heard)
{
    if (heard->errors == 0) {
        if (heard->good > 0 || heard->fd_seen) {
            return BUS_PROVEN;
        }
        return heard->moved ? BUS_WRONG : BUS_SILENT;
    }
    return heard->good > 0 ? BUS_UNCLEAR : BUS_WRONG;
}

button_event_t policy_button(button_t *b, bool pressed, uint32_t now)
{
    bool steady = pressed == b->last;  // two looks in a row must agree
    b->last = pressed;
    if (!steady) {
        return BUTTON_NONE;
    }
    if (!pressed) {
        b->ready = true;
        b->down = false;
        return BUTTON_NONE;
    }
    if (!b->ready) {
        return BUTTON_NONE;
    }
    if (!b->down) {
        b->down = true;
        b->erased = false;
        b->since = now;
        return BUTTON_PRESS;
    }
    if (!b->erased && now - b->since >= PAIR_ERASE_MS) {
        b->erased = true;
        return BUTTON_ERASE;
    }
    return BUTTON_NONE;
}

bool policy_window(window_t *w, uint32_t now)
{
    if (w->open && now - w->since >= PAIR_WINDOW_MS) {
        w->open = false;
    }
    return w->open;
}

uint32_t policy_since(uint32_t then, uint32_t now)
{
    uint32_t ago = now - then;
    return ago > UINT32_MAX - 1000 ? 0 : ago;
}

bool policy_drop_stranger(uint32_t linked_at, uint32_t now, bool window_open)
{
    return policy_since(linked_at, now) >= (window_open ? PAIR_WINDOW_MS : STRANGER_MS);
}

bool policy_charging(unsigned battery_mv)
{
    return battery_mv >= (battery_mv > SYSTEM_24V_MV ? CHARGING_24V_MV : CHARGING_12V_MV);
}

power_state_t policy_power(power_t *p, const signs_t *s, uint32_t now)
{
    bool turning = s->turned && policy_since(s->last_turning, now) < BATTERY_EVERY_MS;
    // Some batteries rest at a charging voltage. Without a sound from the car, do not believe it for ever
    bool charging = policy_charging(s->battery_mv) && policy_since(s->last_bus, now) < CHARGING_ALONE_MS;
    if (s->hold || turning || charging) {
        *p = (power_t){.since = now};
        return POWER_ON;
    }
    uint32_t passed = policy_since(p->since, now);
    if (p->woken && passed >= QUIET_SILENT_MS && policy_since(s->last_bus, now) >= QUIET_SILENT_MS) {
        return POWER_SLEEP;
    }
    if (!p->quiet) {
        if (passed < ENGINE_OFF_MS) {
            return POWER_ON;
        }
        p->quiet = true;
        p->since = now;
        return POWER_QUIET;
    }
    if (passed >= QUIET_SILENT_MS && policy_since(s->last_bus, now) >= QUIET_SILENT_MS) {
        return POWER_SLEEP;
    }
    if (passed >= (uint32_t)QUIET_FIRST_MS << p->rounds) {
        p->quiet = false;
        p->since = now;
        p->rounds += p->rounds < QUIET_DOUBLINGS;
        return POWER_ON;
    }
    return POWER_QUIET;
}

bool policy_ask_engine(const power_t *p, uint32_t now)
{
    return !p->quiet && policy_since(p->since, now) >= ENGINE_OFF_MS - ASK_BEFORE_MS;
}

bool policy_give_up(uint32_t restarts)
{
    return restarts >= RESTARTS_MAX;
}
