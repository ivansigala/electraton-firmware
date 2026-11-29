#include <math.h>
#include <string.h>
#include "wheel_calc.h"

/* Recent distance below which there is no meaningful consumption figure:
 * 5 m, which with a 10 s window means under about 2 km/h. */
#define CONS_MIN_KM 0.005f

float wheel_speed_kmh(float motor_rpm, const wheel_geom_t *g)
{
    const float pi = 3.14159265f;
    float wheel_rpm = motor_rpm * g->motor_teeth / g->axle_teeth;

    /* one turn of the wheel covers pi * D metres; rpm -> per hour, m -> km */
    return wheel_rpm * pi * g->tire_diameter_m * (60.0f / 1000.0f);
}

bool wheel_telem_ok(const void *buf, size_t len)
{
    pmac_telem_t m;

    if (len != sizeof m) {
        return false;
    }
    memcpy(&m, buf, sizeof m);
    return m.magic == PMAC_TELEM_MAGIC && m.version == PMAC_TELEM_VERSION;
}

void wheel_cons_add(wheel_cons_t *c, float power_w, float speed_kmh, float dt_s, float tau_s)
{
    float decay = expf(-dt_s / tau_s);

    c->e_wh = c->e_wh * decay + power_w * dt_s / 3600.0f;
    c->d_km = c->d_km * decay + fabsf(speed_kmh) * dt_s / 3600.0f;
}

bool wheel_cons_get(const wheel_cons_t *c, float *kwh_per_100km)
{
    if (c->d_km < CONS_MIN_KM) {
        return false;
    }
    /* Wh/km -> kWh/100 km is x100 / 1000 */
    *kwh_per_100km = c->e_wh / c->d_km * 0.1f;
    return true;
}

int wheel_batt_pct(float volts, float v_empty, float v_full)
{
    if (!(v_full > v_empty)) {
        return -1;
    }
    float pct = (volts - v_empty) / (v_full - v_empty) * 100.0f;
    if (pct < 0.0f) {
        pct = 0.0f;
    } else if (pct > 100.0f) {
        pct = 100.0f;
    }
    return (int)lroundf(pct);
}

void wheel_batt_update(wheel_batt_t *b, const wheel_batt_cfg_t *c, float volts, float amps, float dt_s)
{
    if (isnan(amps) || fabsf(amps) >= c->rest_a) {
        b->rest_s = 0.0f;           /* supplying or taking energy: voltage is off */
        return;
    }
    b->rest_s += dt_s;
    if (b->rest_s < c->settle_s) {
        return;                     /* still recovering from the last load */
    }
    if (isnan(b->v_rest)) {
        b->v_rest = volts;
    } else {
        b->v_rest += (volts - b->v_rest) * (1.0f - expf(-dt_s / c->tau_s));
    }
}

int wheel_batt_est_pct(const wheel_batt_t *b, const wheel_batt_cfg_t *c, float volts_now)
{
    return wheel_batt_pct(isnan(b->v_rest) ? volts_now : b->v_rest, c->v_empty, c->v_full);
}

int wheel_batt_flow(float amps, float rest_a)
{
    if (isnan(amps) || fabsf(amps) < rest_a) {
        return 0;
    }
    return amps > 0.0f ? 1 : -1;
}

bool wheel_batt_critical(bool was_critical, int pct, int crit_pct)
{
    if (pct < 0) {
        return false;               /* no estimate, no alarm */
    }
    return was_critical ? pct < crit_pct + 3 : pct <= crit_pct;
}
