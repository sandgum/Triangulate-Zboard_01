#include "buttons.h"

enum { DEBOUNCE = 25, DOUBLE = 320, HOLD = 1200, BOTH = 3000 };

static bool released(key_t *k, uint32_t now, bool down)
{
    if (down != k->raw) {
        k->changed = now;
        k->raw = down;
    }
    if (down == k->down || now - k->changed < DEBOUNCE) return false;
    k->down = down;
    if (!down) return !k->held;
    k->since = now;
    k->held = false;
    return false;
}

action_t buttons_sample(buttons_t *b, uint32_t now, bool plus, bool minus)
{
    key_t *p = &b->plus, *m = &b->minus;
    bool up = released(p, now, plus), down = released(m, now, minus);
    if (p->down && m->down && !b->chord && !p->held && !m->held) {
        b->waiting = false;
        b->chord = true;
        b->together = now;
    }
    if (b->chord) {
        if (!p->down && !m->down) b->chord = b->armed = false;
        else if (!p->down || !m->down) b->armed = true; // interrupted, wait for both up
        else if (!b->armed && now - b->together >= BOTH) {
            b->armed = true;
            return ARM_UPDATE;
        }
        return NONE;
    }
    if (p->down && !p->held && now - p->since >= HOLD) {
        p->held = true;
        b->waiting = false;
        return POWER;
    }
    if (m->down && !m->held && now - m->since >= HOLD) {
        m->held = true;
        return INPUT;
    }
    if (up) {
        if (b->waiting) {
            b->waiting = false;
            return TOGGLE;
        }
        b->waiting = true;
        b->released = now;
    }
    if (down) return QUIETER;
    if (b->waiting && !p->down && now - b->released >= DOUBLE) {
        b->waiting = false;
        return LOUDER;
    }
    return NONE;
}
