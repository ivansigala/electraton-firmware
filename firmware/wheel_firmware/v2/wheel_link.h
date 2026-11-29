/*
 * Telemetry from the i.MX93 over Wi-Fi: the motor controller values that
 * wheel_link/can2wheel broadcasts as pmac_telem_t in UDP datagrams.
 */
#pragma once

#ifdef __cplusplus
extern "C" {
#endif

/** Start the dashboard refresh timer. Call from the LVGL task, after
 *  dashboard_create(). */
void wheel_link_ui_start(void);

/** Bring up Wi-Fi (station or access point, per Kconfig) and start listening
 *  for telemetry, in tasks of its own. Call once; returns at once. */
void wheel_link_start(void);

#ifdef __cplusplus
}
#endif
