/*
 * LVGL steering-wheel dashboard for the UNIT Electronics "Pulsar" ESP32-C6
 * driving a 4.0" ST7796S SPI module (LCDwiki MSP4030/MSP4031, 320x480).
 * Touch (FT6336U) is not used.
 *
 * Wiring (display module -> Pulsar C6):
 *
 *   VCC      -> 3V3            SCK  -> D13 / GPIO6  (FSPI CLK)
 *   GND      -> GND            SDI  -> D11 / GPIO7  (FSPI MOSI)
 *   LCD_CS   -> D10 / GPIO18   LED  -> D5  / GPIO19 (backlight)
 *   LCD_RST  -> D7  / GPIO21   SDO  -> not connected
 *   LCD_RS   -> D6  / GPIO20   CTP_* / SD_CS -> not connected
 *
 * SPDX-License-Identifier: CC0-1.0
 */

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_check.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lvgl_port.h"
#include "sdkconfig.h"
#include "lcd_st7796.h"
#include "dashboard_ui.h"
#include "wheel_link.h"

static const char *TAG = "dashboard";

/* ---- Pins (Pulsar C6) ---------------------------------------------------- */
#define LCD_HOST            SPI2_HOST
#define LCD_PIN_SCLK        GPIO_NUM_6
#define LCD_PIN_MOSI        GPIO_NUM_7
#define LCD_PIN_CS          GPIO_NUM_18
#define LCD_PIN_DC          GPIO_NUM_20
#define LCD_PIN_RST         GPIO_NUM_21
#define LCD_PIN_BL          GPIO_NUM_19     /* GPIO_NUM_NC if LED is tied to 3V3 */
#define LCD_BL_ON_LEVEL     1

/* ---- Panel --------------------------------------------------------------- */
#define LCD_PIXEL_CLOCK_HZ  (40 * 1000 * 1000)  /* drop to 20-26 MHz with long jumper wires */
#define LCD_H_RES           480                 /* landscape */
#define LCD_V_RES           320
#define LCD_BGR_ORDER       1                   /* MSP4030/4031 panels are BGR */
#define LCD_INVERT_COLOR    0                   /* set to 1 if colours look negative (IPS variants) */
#define LCD_MIRROR_X        0                   /* set both to 1 to rotate 180 degrees */
#define LCD_MIRROR_Y        0

/* LVGL draw buffer: 40 lines, double buffered, in DMA-capable internal RAM */
#define LCD_DRAW_BUF_LINES  40

static esp_err_t display_init(esp_lcd_panel_io_handle_t *out_io, esp_lcd_panel_handle_t *out_panel)
{
    if (LCD_PIN_BL != GPIO_NUM_NC) {
        gpio_config_t bl_cfg = {
            .mode = GPIO_MODE_OUTPUT,
            .pin_bit_mask = 1ULL << LCD_PIN_BL,
        };
        ESP_RETURN_ON_ERROR(gpio_config(&bl_cfg), TAG, "backlight GPIO config failed");
        gpio_set_level(LCD_PIN_BL, !LCD_BL_ON_LEVEL);
    }

    const spi_bus_config_t bus_cfg = {
        .sclk_io_num = LCD_PIN_SCLK,
        .mosi_io_num = LCD_PIN_MOSI,
        .miso_io_num = GPIO_NUM_NC,
        .quadwp_io_num = GPIO_NUM_NC,
        .quadhd_io_num = GPIO_NUM_NC,
        .max_transfer_sz = LCD_H_RES * LCD_DRAW_BUF_LINES * sizeof(uint16_t),
    };
    ESP_RETURN_ON_ERROR(spi_bus_initialize(LCD_HOST, &bus_cfg, SPI_DMA_CH_AUTO), TAG, "SPI bus init failed");

    const esp_lcd_panel_io_spi_config_t io_cfg = {
        .cs_gpio_num = LCD_PIN_CS,
        .dc_gpio_num = LCD_PIN_DC,
        .spi_mode = 0,
        .pclk_hz = LCD_PIXEL_CLOCK_HZ,
        .trans_queue_depth = 10,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
    };
    ESP_RETURN_ON_ERROR(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)LCD_HOST, &io_cfg, out_io),
                        TAG, "panel IO init failed");

    const esp_lcd_panel_dev_config_t panel_cfg = {
        .reset_gpio_num = LCD_PIN_RST,
        .rgb_ele_order = LCD_BGR_ORDER ? LCD_RGB_ELEMENT_ORDER_BGR : LCD_RGB_ELEMENT_ORDER_RGB,
        .bits_per_pixel = 16,
    };
    ESP_RETURN_ON_ERROR(esp_lcd_new_panel_st7796(*out_io, &panel_cfg, out_panel), TAG, "panel create failed");

    esp_lcd_panel_handle_t panel = *out_panel;
    ESP_RETURN_ON_ERROR(esp_lcd_panel_reset(panel), TAG, "panel reset failed");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_init(panel), TAG, "panel init failed");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_invert_color(panel, LCD_INVERT_COLOR), TAG, "invert failed");
    /* Native orientation is 320x480 portrait; swap axes for 480x320 landscape */
    ESP_RETURN_ON_ERROR(esp_lcd_panel_swap_xy(panel, true), TAG, "swap_xy failed");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_mirror(panel, LCD_MIRROR_X, LCD_MIRROR_Y), TAG, "mirror failed");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_disp_on_off(panel, true), TAG, "display on failed");
    return ESP_OK;
}

void app_main(void)
{
    esp_lcd_panel_io_handle_t io = NULL;
    esp_lcd_panel_handle_t panel = NULL;
    ESP_ERROR_CHECK(display_init(&io, &panel));

    const lvgl_port_cfg_t lvgl_cfg = ESP_LVGL_PORT_INIT_CONFIG();
    ESP_ERROR_CHECK(lvgl_port_init(&lvgl_cfg));

    const lvgl_port_display_cfg_t disp_cfg = {
        .io_handle = io,
        .panel_handle = panel,
        .buffer_size = LCD_H_RES * LCD_DRAW_BUF_LINES,
        .double_buffer = true,
        .hres = LCD_H_RES,
        .vres = LCD_V_RES,
        .monochrome = false,
        .color_format = LV_COLOR_FORMAT_RGB565,
        .rotation = {
            .swap_xy = true,
            .mirror_x = LCD_MIRROR_X,
            .mirror_y = LCD_MIRROR_Y,
        },
        .flags = {
            .buff_dma = true,
            .swap_bytes = true,     /* ST7796 expects big-endian RGB565 */
        },
    };
    lv_display_t *disp = lvgl_port_add_disp(&disp_cfg);
    if (disp == NULL) {
        ESP_LOGE(TAG, "lvgl_port_add_disp failed");
        return;
    }

    if (lvgl_port_lock(0)) {
        dashboard_create(lv_display_get_screen_active(disp));
#if CONFIG_WHEEL_DEMO
        dashboard_start_demo();
#else
        wheel_link_ui_start();
#endif
        lvgl_port_unlock();
    }

    /* Turn the backlight on only after the first frame is ready */
    vTaskDelay(pdMS_TO_TICKS(100));
    if (LCD_PIN_BL != GPIO_NUM_NC) {
        gpio_set_level(LCD_PIN_BL, LCD_BL_ON_LEVEL);
    }
    ESP_LOGI(TAG, "Dashboard running");

#if !CONFIG_WHEEL_DEMO
    /* After the first frame, so the screen is up while Wi-Fi associates */
    wheel_link_start();
#endif
}
