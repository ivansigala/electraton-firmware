/*
 * Vehicle maths for the dashboard: road speed from motor speed, consumption,
 * battery charge. No ESP-IDF or LVGL here, so it also builds on the host
 * (test_host/).
 */
#pragma once

#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include "pmac_telem.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    float motor_teeth;      /* sprocket on the motor shaft */
    float axle_teeth;       /* sprocket on the wheel axle */
    float tire_diameter_m;  /* driven wheel, outside diameter */
} wheel_geom_t;

/** Road speed for a motor speed, km/h. Signed: negative when reversing. */
float wheel_speed_kmh(float motor_rpm, const wheel_geom_t *g);

/** True if buf holds a pmac_telem_t this firmware understands. */
bool wheel_telem_ok(const void *buf, size_t len);

/*
 * Consumption as energy over distance, both decayed with time constant tau,
 * so the figure follows roughly the last tau seconds of driving rather than
 * jumping with every throttle change.
 */
typedef struct {
    float e_wh;   /* recent energy out of the battery, Wh (negative: regen) */
    float d_km;   /* recent distance, km */
} wheel_cons_t;

void wheel_cons_add(wheel_cons_t *c, float power_w, float speed_kmh, float dt_s, float tau_s);
/** kWh/100 km. False while too little recent distance to give a figure. */
bool wheel_cons_get(const wheel_cons_t *c, float *kwh_per_100km);

/** Charge 0..100 from the pack voltage, or -1 when the range is not set
 *  (v_full <= v_empty). Linear in voltage: an estimate. */
int wheel_batt_pct(float volts, float v_empty, float v_full);

/*
 * Battery charge estimate that uses the current to know when to believe the
 * voltage. Under load the pack voltage sags, under regen it rises, so only a
 * pack at rest (|current| below rest_a for settle_s) updates the estimate; it
 * holds while the battery is supplying or taking energy. Until the first rest
 * it falls back to the instantaneous voltage.
 */
typedef struct {
    float v_empty;    /* resting voltage at 0 %, V */
    float v_full;     /* resting voltage at 100 %, V */
    float rest_a;     /* below this |current| the pack is at rest, A */
    float settle_s;   /* rest must last this long before the voltage counts */
    float tau_s;      /* smoothing of the resting voltage */
} wheel_batt_cfg_t;

typedef struct {
    float v_rest;     /* filtered resting voltage, NAN until the first rest */
    float rest_s;     /* how long the pack has been at rest */
} wheel_batt_t;

#define WHEEL_BATT_INIT { .v_rest = NAN, .rest_s = 0.0f }

/** One sample. amps NAN (unknown) counts as not at rest. */
void wheel_batt_update(wheel_batt_t *b, const wheel_batt_cfg_t *c, float volts, float amps, float dt_s);
/** 0..100, or -1 when the range is not set. volts_now is used only before
 *  the first rest. */
int wheel_batt_est_pct(const wheel_batt_t *b, const wheel_batt_cfg_t *c, float volts_now);

/** +1 the battery is supplying energy, -1 it is taking energy (regen or
 *  charging), 0 at rest. Battery current is positive when discharging. */
int wheel_batt_flow(float amps, float rest_a);

/** Critical-charge alarm with hysteresis: on at or below crit_pct, off again
 *  only at crit_pct + 3 or more, so it does not flicker on the threshold. */
bool wheel_batt_critical(bool was_critical, int pct, int crit_pct);

#ifdef __cplusplus
}
#endif
