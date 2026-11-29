/*
 * Telemetry from the i.MX93 over Wi-Fi: the motor controller values that
 * wheel_link/can2wheel broadcasts as pmac_telem_t in UDP datagrams.
 */
#pragma once

#ifdef __cplusplus
extern "C" {
#endif

/** Start the dashboard refresh timer. Call with the LVGL lock held, after
 *  dashboard_create(). */
void wheel_link_ui_start(void);

/** Bring up Wi-Fi (station or access point, per menuconfig) and start
 *  listening for telemetry. Call once, without the LVGL lock. */
void wheel_link_start(void);

#ifdef __cplusplus
}
#endif
