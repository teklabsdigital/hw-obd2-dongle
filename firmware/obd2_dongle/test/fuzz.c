// SPDX-License-Identifier: MIT
// Seeded fuzzer for the real elm.c: made-up commands against a hostile car.
//   fuzz <first seed> <seeds>     fuzz <seed> loud   shows that one
// Every seed runs twice with different poison in the unused bytes of short frames: a different answer means
// that stale memory was read.
#include "hostile.h"

static unsigned budget;
static bool loud;
static unsigned bad;
static const char *const words[] = {"ATZ",
                                    "ATD",
                                    "ATWS",
                                    "ATI",
                                    "AT@1",
                                    "ATE0",
                                    "ATE1",
                                    "ATL0",
                                    "ATL1",
                                    "ATH0",
                                    "ATH1",
                                    "ATS0",
                                    "ATS1",
                                    "ATD0",
                                    "ATD1",
                                    "ATCAF0",
                                    "ATCAF1",
                                    "ATCFC0",
                                    "ATCFC1",
                                    "ATR0",
                                    "ATR1",
                                    "ATSP0",
                                    "ATSP6",
                                    "ATSP7",
                                    "ATSP8",
                                    "ATSP9",
                                    "ATSPA6",
                                    "ATSPA9",
                                    "ATTP7A",
                                    "ATSP00",
                                    "ATPC",
                                    "ATRV",
                                    "ATDP",
                                    "ATDPN",
                                    "ATST00",
                                    "ATST01",
                                    "ATSTFF",
                                    "ATAT0",
                                    "ATAT1",
                                    "ATAT2",
                                    "ATSH7E0",
                                    "ATSH7DF",
                                    "ATSHDA10F1",
                                    "ATSHFFFFFF",
                                    "ATCP00",
                                    "ATCPFF",
                                    "ATCRA",
                                    "ATCRA7E8",
                                    "ATCRA18DAF110",
                                    "ATCF000",
                                    "ATCM000",
                                    "ATCM00000000",
                                    "ATCFFFFFFFFF",
                                    "ATAR",
                                    "ATFCSH7E0",
                                    "ATFCSHFFFFFFFF",
                                    "ATFCSD30",
                                    "ATFCSD3000000000",
                                    "ATFCSM0",
                                    "ATFCSM1",
                                    "ATFCSM2",
                                    "AT!OBD",
                                    "ATWM112233445566",
                                    "ATCEA",
                                    "AT",
                                    "A",
                                    "",
                                    " ",
                                    "0100",
                                    "010C",
                                    "010C1",
                                    "01000",
                                    "010D",
                                    "0902",
                                    "03",
                                    "04",
                                    "22F190",
                                    "0201050000000000",
                                    "01020304050607",
                                    "010203040506070",
                                    "0102030405060708",
                                    "3E00",
                                    "00",
                                    "FF",
                                    "7F0178"};
static void bytes(uint8_t *d)
{
    for (int i = 0; i < 8; i++)
        d[i] = (uint8_t)rnd(256);
}
static void react(const can_frame_t *req)
{
    unsigned n = rnd(8) ? rnd(6) : rnd(60), senders = rnd(12) + 1;
    uint8_t sid = req->data[1], pid = req->data[2];
    for (unsigned i = 0; i < n && budget; i++, budget--) {
        uint8_t d[8];
        bytes(d);
        unsigned len = rnd(4) ? 8 : rnd(9);
        switch (rnd(9)) {
        case 0:
            break;
        case 1:
            d[0] = (uint8_t)(0x10 | rnd(16));
            d[1] = (uint8_t)(rnd(2) ? rnd(256) : rnd(9));
            d[2] = sid + 0x40;
            d[3] = pid;
            break;
        case 2:
        case 3:
            d[0] = (uint8_t)(0x20 | rnd(16));
            break;
        case 4:
            d[0] = 3;
            d[1] = 0x7F;
            d[2] = sid;
            d[3] = 0x78;
            break;
        case 5:
            d[0] = 3;
            d[1] = 0x7F;
            d[2] = sid;
            break;
        case 6:
            d[0] = (uint8_t)rnd(16);
            d[1] = sid + 0x40;
            d[2] = pid;
            if (rnd(3) == 0)
                d[3] = d[4] = 0;
            break;
        default:
            d[0] = (uint8_t)(rnd(7) + 2);
            d[1] = sid + 0x40;
            d[2] = pid;
            break;
        }
        uint32_t id = req->ext ? 0x18DAF100 | rnd(senders) : rnd(10) ? 0x7E8 + rnd(senders) : rnd(0x800);
        put(id, rnd(30) ? req->ext : !req->ext, len, d, rnd(3) ? rnd(60) : rnd(4) ? rnd(300) : rnd(5200));
    }
}
static bool sometimes(void) { return !rnd(400); }
static bool mostly(void) { return rnd(30); }
static void fail(const char *why, const char *cmd, uint32_t seed)
{
    bad++;
    if (bad < 15) {
        printf("FAIL seed %u: %s; command ", seed, why);
        show_text(cmd, 200);
        printf("   out ");
        show_text(out, 300);
    }
}

static uint64_t run(uint32_t seed, uint8_t fill, uint64_t *hash, unsigned max)
{
    unsigned cmds = 0;
    char cmd[200];
    rng = seed * 0x9E3779B97F4A7C15ull;
    poison = fill;
    now = rnd(3) ? 0xFFFFFFFFu - rnd(20000) : rnd(1u << 31);
    wdt = now;
    qn = 0;
    on_bus = false;
    car = react;
    app = rnd(2) ? sometimes : NULL;
    send_ok = rnd(3) ? NULL : mostly;
    elm_start(&elm, &port);
    for (; cmds < max; cmds++) {
        unsigned n = 0;
        const char *w = words[rnd(sizeof words / sizeof *words)];
        switch (rnd(8)) {
        case 0:
            n = rnd(sizeof cmd - 1);
            for (unsigned i = 0; i < n; i++) {
                cmd[i] = (char)rnd(256);
                if (cmd[i] == 13)
                    cmd[i] = 65;
            }
            break;
        case 1:
            n = rnd(90);
            for (unsigned i = 0; i < n; i++)
                cmd[i] = "0123456789ABCDEFabcdef ATSHCRFM"[rnd(31)];
            break;
        case 2:
            n = (unsigned)strlen(w);
            memcpy(cmd, w, n);
            if (n)
                cmd[rnd(n)] = (char)(rnd(94) + 33);
            break;
        case 3:
            n = (unsigned)strlen(w);
            memcpy(cmd, w, n);
            while (n < 80 && rnd(4))
                cmd[n++] = "0123456789ABCDEF"[rnd(16)];
            break;
        default:
            n = (unsigned)strlen(w);
            memcpy(cmd, w, n);
        }
        cmd[n] = 0;
        for (unsigned i = 0; i < n; i++)
            if (!cmd[i])
                cmd[i] = 1;
        wdt = now;
        refuse_open = !rnd(10);
        budget = 80;
        bad_send = 0;
        n_turning = 0;
        wdt_worst = 0;
        bool echo = elm.echo;
        uint32_t t = now;
        out_n = 0;
        out[0] = 0;
        n_sent = n_first_frames = 0;
        feed();
        for (unsigned i = 0; i < n; i++)
            elm_input(&elm, cmd[i]);
        if (out_n)
            fail("output before the line end", cmd, seed);
        elm_input(&elm, 13);
        feed();
        if (loud) {
            printf("%u ms > ", now - t);
            show_text(cmd, 200);
            printf("   ");
            show_text(out, 2000);
        }
        // one prompt, at the end, after an empty line
        const char *body = out;
        if (echo) {
            body = strchr(out, 13);
            body = body ? body : out;
        }
        const char *p = strchr(body, 62);
        if (out_n < 2 || !p || p[1] || p[-1] != (elm.linefeed ? 10 : 13))
            fail("no single final prompt", cmd, seed);
        for (const char *s = body; *s; s++)
            if ((*s < 32 && *s != 13 && *s != 10) || *s > 126) {
                fail("byte outside the dialect", cmd, seed);
                break;
            }
        if (bad_send)
            fail("a send that must not be", cmd, seed);
        if (n_sent > 6 + 80)
            fail("too many frames sent", cmd, seed);
        if (cmd[0] == 65 && (cmd[1] == 84) && n_sent)
            fail("AT command used the bus", cmd, seed);
        if (wdt_worst >= 4000)
            fail("watchdog close", cmd, seed);
        if (now - t > 3 * ELM_REQUEST_MS)
            fail("too long without a prompt", cmd, seed);
        if (elm.length || elm.bad_line || !elm.timeout || elm.priority > 31 ||
            (elm.protocol && (elm.protocol < 6 || elm.protocol > 9)) || elm.fc_mode > 2 || elm.fc_length > 5)
            fail("bad state", cmd, seed);
        uint64_t h = 1469598103934665603ull;
        for (size_t i = 0; i < out_n; i++)
            h = (h ^ (uint8_t)out[i]) * 1099511628211ull;
        h = (h ^ n_turning * 7919u ^ (now - t)) * 1099511628211ull;
        hash[cmds] = h;
        now += rnd(5) ? rnd(100) : rnd(40000);
        elm_idle(&elm);
    }
    return cmds;
}
int main(int argc, char **argv)
{
    static uint64_t a[300], b[300];
    uint64_t total = 0;
    unsigned stale = 0;
    uint32_t seed = argc > 1 ? (uint32_t)atoi(argv[1]) : 1, seeds = argc > 2 ? (uint32_t)atoi(argv[2]) : 1000;
    if (argc > 2 && !strcmp(argv[2], "loud")) {
        loud = true;
        run(seed, 0xA5, a, 60);
        return 0;
    }
    for (uint32_t s = seed; s < seed + seeds; s++) {
        total += run(s, 0xA5, a, 60);
        total += run(s, 0x3C, b, 60);
        for (unsigned i = 0; i < 60; i++) {
            if (a[i] != b[i]) {
                printf("FAIL seed %u command %u: shows bytes that the car never sent\n", s, i);
                stale++;
                break;
            }
        }
    }
    printf("fuzz: %llu commands from seed %u, %u failures\n", (unsigned long long)total, seed, bad + stale);
    return bad || stale;
}
