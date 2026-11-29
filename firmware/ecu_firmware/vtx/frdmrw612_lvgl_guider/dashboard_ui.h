/*
 * Steering-wheel dashboard GUI (LVGL 9, 480x320 landscape).
 *
 * All functions must be called from the LVGL task (main.c), i.e. from an
 * LVGL timer or before the lv_timer_handler() loop starts.
 *
 * Same file as wheel_firmware/v1/main/dashboard_ui.h (ESP32-C6) apart from
 * this comment; keep the two in step.
 */
#pragma once

#include <limits.h>
#include "lvgl.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Pass to a numeric setter to show "--": no data. */
#define DASH_UNKNOWN INT_MIN

typedef enum {
    DASH_GEAR_P = 0,
    DASH_GEAR_D,
    DASH_GEAR_R,
    DASH_GEAR_COUNT,
} dash_gear_t;
#define DASH_GEAR_NONE DASH_GEAR_COUNT  /**< no gear lit */

typedef enum {
    DASH_MODE_ECO = 0,
    DASH_MODE_SPORT,
    DASH_MODE_SPORT_PLUS,
    DASH_MODE_COUNT,
} dash_mode_t;
#define DASH_MODE_NONE DASH_MODE_COUNT  /**< no mode lit */

/** Build the dashboard on the given screen (e.g. lv_screen_active()). */
void dashboard_create(lv_obj_t *scr);

void dashboard_set_speed(int kmh);
/** Bar and "81%" label. Same as dashboard_set_battery(pct, DASH_UNKNOWN). */
void dashboard_set_battery_pct(int pct);
/** Bar from pct (hidden if DASH_UNKNOWN); label "81%  53.7 V", or whichever
 *  of the two is known. Voltage in tenths of a volt. */
void dashboard_set_battery(int pct, int volts_x10);
void dashboard_set_gear(dash_gear_t gear);
void dashboard_set_mode(dash_mode_t mode);
void dashboard_set_motor_temp(int celsius);
void dashboard_set_battery_temp(int celsius);
/** Consumption in tenths of kWh/100km (179 -> "17.9", -12 -> "-1.2"). */
void dashboard_set_consumption(int kwh_per_100km_x10);
/** Bar and label red (critically low); otherwise green, amber at <= 30 %. */
void dashboard_set_battery_critical(bool critical);
/** Right of the bar: dir > 0 the battery supplies energy (amber, down
 *  arrow), dir < 0 it takes energy (green, lightning), 0 or DASH_UNKNOWN
 *  hides it. amps is the magnitude. */
void dashboard_set_battery_current(int amps, int dir);
/** Alert line above the cards, e.g. "SIN DATOS". NULL hides it. */
void dashboard_set_status(const char *text);
/** Blink the alert line (for warnings that need the driver's eye). */
void dashboard_set_status_blink(bool on);

/** Start an LVGL timer that animates the dashboard with simulated data. */
void dashboard_start_demo(void);

#ifdef __cplusplus
}
#endif
