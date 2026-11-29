/*
 * Minimal esp_lcd panel driver for the Sitronix ST7796S (SPI, 320x480).
 *
 * Espressif's `esp_lcd_st7796` component does not list the ESP32-C6 as a
 * supported target, so this project carries its own small driver instead.
 */
#pragma once

#include "esp_err.h"
#include "esp_lcd_panel_dev.h"
#include "esp_lcd_types.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Create an ST7796 panel on top of an already created panel IO.
 *
 * Supported: 16 bpp (RGB565) and 18 bpp (RGB666), RGB/BGR element order,
 * hardware or software reset.
 */
esp_err_t esp_lcd_new_panel_st7796(const esp_lcd_panel_io_handle_t io,
                                   const esp_lcd_panel_dev_config_t *panel_dev_config,
                                   esp_lcd_panel_handle_t *ret_panel);

#ifdef __cplusplus
}
#endif
