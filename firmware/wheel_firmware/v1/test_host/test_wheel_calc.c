/*
 * Host test for main/wheel_calc.c and the pmac_telem_t wire format.
 *
 *   make -C test_host
 *
 * Expected values come from Python, not from the code under test:
 *   k = 14/41 * pi * (11 * 0.0254) * 60/1000 = 0.017983396 km/h per motor rpm
 * and the reference packet is struct.pack('<HBBIIHH9f', ...), the layout
 * can2wheel sends and tools/wheel_sim.py builds.
 */
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include "wheel_calc.h"

static int fails, checks;

static void check(int ok, const char *what)
{
    checks++;
    if (!ok) {
        fails++;
        printf("FAIL  %s\n", what);
    }
}

static void near(double got, double want, double tol, const char *what)
{
    char line[160];
    snprintf(line, sizeof line, "%s: got %.6f want %.6f", what, got, want);
    check(fabs(got - want) <= tol, line);
}

static int hex2bin(const char *hex, unsigned char *out, size_t max)
{
    size_t n = 0;
    while (hex[0] && hex[1] && n < max) {
        unsigned v;
        sscanf(hex, "%2x", &v);
        out[n++] = (unsigned char)v;
        hex += 2;
    }
    return (int)n;
}

int main(void)
{
    const wheel_geom_t g = { .motor_teeth = 14, .axle_teeth = 41, .tire_diameter_m = 11 * 0.0254f };

    /* --- speed: 14 -> 41 sprockets, 11 in wheel ---------------------------- */
    near(wheel_speed_kmh(1000.0f, &g), 17.983396, 1e-3, "1000 rpm");
    near(wheel_speed_kmh(5000.0f, &g), 89.916979, 5e-3, "5000 rpm");
    near(wheel_speed_kmh(3000.0f, &g), 53.950188, 3e-3, "3000 rpm");
    near(wheel_speed_kmh(-500.0f, &g), -8.991698, 1e-3, "-500 rpm (reverse is negative)");
    near(wheel_speed_kmh(3336.4110f, &g), 60.0, 3e-3, "3336 rpm is 60 km/h");
    near(wheel_speed_kmh(0.0f, &g), 0.0, 0.0, "standstill");

    /* --- wire format ------------------------------------------------------- */
    check(sizeof(pmac_telem_t) == 52, "pmac_telem_t is 52 bytes");
    check(offsetof(pmac_telem_t, v) == 16, "v[] starts at byte 16");

    unsigned char pkt[64];
    int n = hex2bin("504d010507000000ff0100000000000000803b450000803e00002042000052420000"
                    "744200000c420000f0420000a0c000005c42", pkt, sizeof pkt);
    check(n == 52, "reference packet is 52 bytes");
    check(wheel_telem_ok(pkt, (size_t)n), "reference packet accepted");
    pmac_telem_t m;
    memcpy(&m, pkt, sizeof m);
    check(m.nmt == 5 && m.seq == 7 && m.valid == 0x1FF && m.fault_id == 0, "header fields");
    near(m.v[PMAC_TV_SPEED_RPM], 3000.0, 0, "v[SPEED_RPM]");
    near(m.v[PMAC_TV_CAP_V], 52.5, 0, "v[CAP_V]");
    near(m.v[PMAC_TV_MOTOR_C], 61.0, 0, "v[MOTOR_C]");
    near(m.v[PMAC_TV_ID_A], -5.0, 0, "v[ID_A]");
    near(m.v[PMAC_TV_MOD_PCT], 55.0, 0, "v[MOD_PCT]");

    check(!wheel_telem_ok(pkt, 51), "short datagram rejected");
    check(!wheel_telem_ok(pkt, 53), "long datagram rejected");
    pkt[0] ^= 1;
    check(!wheel_telem_ok(pkt, 52), "bad magic rejected");
    pkt[0] ^= 1;
    pkt[2] = 2;
    check(!wheel_telem_ok(pkt, 52), "other version rejected");

    /* --- consumption ------------------------------------------------------- */
    wheel_cons_t c = {0};
    float kwh100 = 0.0f;
    check(!wheel_cons_get(&c, &kwh100), "no figure before any distance");

    /* 2 kW at a steady 50 km/h = 40 Wh/km = 4.0 kWh/100 km, whatever tau is */
    for (int i = 0; i < 600; i++) {
        wheel_cons_add(&c, 2000.0f, 50.0f, 0.1f, 10.0f);
    }
    check(wheel_cons_get(&c, &kwh100), "figure at 50 km/h");
    near(kwh100, 4.0, 1e-3, "2 kW at 50 km/h");

    /* regen: power negative, figure negative */
    wheel_cons_t r = {0};
    for (int i = 0; i < 600; i++) {
        wheel_cons_add(&r, -1000.0f, -30.0f, 0.1f, 10.0f);
    }
    check(wheel_cons_get(&r, &kwh100), "figure while regenerating in reverse");
    near(kwh100, -1000.0 / 30.0 * 0.1, 1e-3, "-1 kW at 30 km/h");

    /* parked after driving: the distance decays away and the figure goes */
    for (int i = 0; i < 600; i++) {
        wheel_cons_add(&c, 300.0f, 0.0f, 0.1f, 10.0f);
    }
    check(!wheel_cons_get(&c, &kwh100), "no figure after 60 s parked");

    /* creeping at 1 km/h is below the 5 m threshold: no silly figure */
    wheel_cons_t s = {0};
    for (int i = 0; i < 600; i++) {
        wheel_cons_add(&s, 500.0f, 1.0f, 0.1f, 10.0f);
    }
    check(!wheel_cons_get(&s, &kwh100), "no figure at walking pace");

    /* --- battery % --------------------------------------------------------- */
    check(wheel_batt_pct(50.0f, 0.0f, 0.0f) == -1, "no range configured");
    check(wheel_batt_pct(50.0f, 54.0f, 42.0f) == -1, "inverted range ignored");
    check(wheel_batt_pct(48.0f, 42.0f, 54.0f) == 50, "midpoint");
    check(wheel_batt_pct(60.0f, 42.0f, 54.0f) == 100, "clamped high");
    check(wheel_batt_pct(30.0f, 42.0f, 54.0f) == 0, "clamped low");

    /* --- battery estimate: 46.0 V = 0 %, 54.6 V = 100 % -------------------- */
    const wheel_batt_cfg_t bc = { .v_empty = 46.0f, .v_full = 54.6f, .rest_a = 3.0f,
                                  .settle_s = 3.0f, .tau_s = 5.0f };
    check(wheel_batt_pct(46.0f, bc.v_empty, bc.v_full) == 0, "46.0 V is 0 %");
    check(wheel_batt_pct(54.6f, bc.v_empty, bc.v_full) == 100, "54.6 V is 100 %");
    check(wheel_batt_pct(50.3f, bc.v_empty, bc.v_full) == 50, "50.3 V is 50 %");
    check(wheel_batt_pct(53.69f, bc.v_empty, bc.v_full) == 89, "53.69 V (the bench reading) is 89 %");

    wheel_batt_t b = WHEEL_BATT_INIT;
    wheel_batt_update(&b, &bc, 48.0f, 50.0f, 0.1f);
    check(wheel_batt_est_pct(&b, &bc, 48.0f) == 23, "before any rest: the voltage now");

    for (int i = 0; i < 29; i++) {            /* 2.9 s at rest: not settled yet */
        wheel_batt_update(&b, &bc, 52.0f, 1.0f, 0.1f);
    }
    check(isnan(b.v_rest), "rest shorter than settle_s is not trusted");
    for (int i = 0; i < 2; i++) {
        wheel_batt_update(&b, &bc, 52.0f, 1.0f, 0.1f);
    }
    check(wheel_batt_est_pct(&b, &bc, 52.0f) == 70, "settled at 52.0 V: 70 %");

    for (int i = 0; i < 100; i++) {           /* 10 s supplying 80 A, sagging to 47 V */
        wheel_batt_update(&b, &bc, 47.0f, 80.0f, 0.1f);
    }
    check(wheel_batt_est_pct(&b, &bc, 47.0f) == 70, "holds while supplying energy (sag ignored)");
    for (int i = 0; i < 100; i++) {           /* 10 s of regen, pushed up to 55 V */
        wheel_batt_update(&b, &bc, 55.0f, -40.0f, 0.1f);
    }
    check(wheel_batt_est_pct(&b, &bc, 55.0f) == 70, "holds while taking energy (regen ignored)");
    for (int i = 0; i < 50; i++) {            /* current unknown: no update either */
        wheel_batt_update(&b, &bc, 47.0f, NAN, 0.1f);
    }
    check(wheel_batt_est_pct(&b, &bc, 47.0f) == 70, "holds while the current is unknown");

    for (int i = 0; i < 330; i++) {           /* 33 s at rest at 51.5 V */
        wheel_batt_update(&b, &bc, 51.5f, 0.5f, 0.1f);
    }
    near(b.v_rest, 51.5, 0.01, "resting voltage follows a new rest");
    check(wheel_batt_est_pct(&b, &bc, 51.5f) == 64, "51.5 V at rest: 64 %");

    check(wheel_batt_flow(50.0f, 3.0f) == 1, "50 A out: supplying");
    check(wheel_batt_flow(-20.0f, 3.0f) == -1, "20 A in: taking energy");
    check(wheel_batt_flow(2.0f, 3.0f) == 0, "2 A: at rest");
    check(wheel_batt_flow(-2.0f, 3.0f) == 0, "-2 A: at rest");
    check(wheel_batt_flow(NAN, 3.0f) == 0, "unknown current: no direction");

    check(!wheel_batt_critical(false, 11, 10), "11 %: no alarm");
    check(wheel_batt_critical(false, 10, 10), "10 %: alarm");
    check(wheel_batt_critical(true, 12, 10), "12 % after alarm: stays on (hysteresis)");
    check(!wheel_batt_critical(true, 13, 10), "13 %: clears");
    check(!wheel_batt_critical(true, -1, 10), "no estimate: no alarm");

    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
