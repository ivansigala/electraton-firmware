/*
 * Steering-wheel dashboard on the FRDM-RW612 with the LCD-PAR-S035 panel
 * (3.5" ST7796S, 480x320, on PMOD J7, SW1 = 111). Port of
 * wheel_firmware/v1 (ESP32-C6): same screen, same telemetry from the i.MX93
 * over Wi-Fi. Touch (GT911) is not used.
 *
 * Tasks:
 *   lvgl       lv_timer_handler() loop; builds the dashboard, and every
 *              widget update runs here (LVGL timers)
 *   wheel_net  Wi-Fi bring-up, then keeps the station joined (wheel_link.c)
 *   wheel_udp  receives the telemetry datagrams (wheel_link.c)
 *
 * Also runs on the IRT steering wheel board (CONFIG_WHEEL_BOARD_IRT, see
 * wheel_board.h and readme.md section 8).
 *
 * Panel, pins and LCD clock: frdmrw612/frdmrw612/display_support.h and
 * frdmrw612_lvgl_examples/hardware_init.c, both from the SDK.
 *
 * Copyright 2020, 2024, 2026 NXP (lvgl_guider.c, which this replaces)
 * SPDX-License-Identifier: BSD-3-Clause
 */

#include "FreeRTOS.h"
#include "task.h"

#include "fsl_debug_console.h"
#include "lvgl_support.h"
#include "board.h"
#include "app.h"
#include "lvgl.h"
#include "lvgl_demo_utils.h"
#include "dashboard_ui.h"
#include "wheel_link.h"
#include "wheel_board.h"

/* LVGL's clock. Not lv_tick_inc() from vApplicationTickHook as in the SDK
 * example: the Wi-Fi driver's OS layer owns that hook. */
static uint32_t lvgl_tick_ms(void)
{
    return (uint32_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
}

#if LV_USE_LOG
static void print_cb(lv_log_level_t level, const char *buf)
{
    LV_UNUSED(level);
    PRINTF("\r%s\n", buf);
}
#endif

static void lvgl_task(void *param)
{
    (void)param;
    lv_init();
    lv_tick_set_cb(lvgl_tick_ms);
    lv_port_disp_init();
    wheel_board_panel_setup(); /* IRT wheel board: its own panel settings */
#if LV_USE_LOG
    lv_log_register_print_cb(print_cb);
#endif

    dashboard_create(lv_screen_active());
#if CONFIG_WHEEL_DEMO
    dashboard_start_demo();
    PRINTF("Dashboard running (demo, Wi-Fi off)\r\n");
#else
    wheel_link_ui_start();
    PRINTF("Dashboard running\r\n");
    /* In its own task: the screen is up while Wi-Fi starts and associates */
    wheel_link_start();
#endif

    bool lit = false;
    for (;;) {
        uint32_t wait = lv_timer_handler();
        if (!lit) {
            /* IRT wheel board: backlight on once the first frame is drawn */
            wheel_board_backlight(true);
            lit = true;
        }
        vTaskDelay(wait);
    }
}

int main(void)
{
    BOARD_InitHardware();
    DEMO_InitUsTimer();

    if (xTaskCreate(lvgl_task, "lvgl", 0x800, NULL, tskIDLE_PRIORITY + 2, NULL) != pdPASS) {
        PRINTF("Failed to create lvgl task\r\n");
        for (;;) {
        }
    }

    vTaskStartScheduler();
    for (;;) {
    }
}

void vApplicationMallocFailedHook(void)
{
    PRINTF("Malloc failed. Increase the heap size.\r\n");
    for (;;) {
    }
}

void vApplicationStackOverflowHook(TaskHandle_t xTask, char *pcTaskName)
{
    (void)xTask;
    PRINTF("Stack overflow in task %s\r\n", pcTaskName);
    for (;;) {
    }
}
