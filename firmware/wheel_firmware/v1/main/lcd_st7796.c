/*
 * Minimal esp_lcd panel driver for the Sitronix ST7796S (SPI, 320x480).
 *
 * The init sequence is the one LCDwiki ships for the 4.0" MSP4030/MSP4031
 * module (TFT_eSPI ST7796_Init.h), minus MADCTL/COLMOD which are set from the
 * panel configuration.
 */
#include <stdlib.h>
#include <sys/cdefs.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_check.h"
#include "esp_log.h"
#include "esp_lcd_panel_commands.h"
#include "esp_lcd_panel_interface.h"
#include "esp_lcd_panel_io.h"
#include "lcd_st7796.h"

static const char *TAG = "st7796";

typedef struct {
    esp_lcd_panel_t base;
    esp_lcd_panel_io_handle_t io;
    int reset_gpio_num;
    bool reset_level;
    int x_gap;
    int y_gap;
    uint8_t fb_bits_per_pixel;
    uint8_t madctl_val;
    uint8_t colmod_val;
} st7796_panel_t;

typedef struct {
    uint8_t cmd;
    uint8_t data[14];
    uint8_t data_len;
    uint16_t delay_ms;
} st7796_init_cmd_t;

static const st7796_init_cmd_t s_init_cmds[] = {
    {0xF0, {0xC3}, 1, 0},                   // Command set control: enable extension part I
    {0xF0, {0x96}, 1, 0},                   // Command set control: enable extension part II
    {0xB4, {0x01}, 1, 0},                   // Display inversion control: 1-dot
    {0xB6, {0x80, 0x02, 0x3B}, 3, 0},       // Display function control
    {0xE8, {0x40, 0x8A, 0x00, 0x00, 0x29, 0x19, 0xA5, 0x33}, 8, 0}, // Display output ctrl adjust
    {0xC1, {0x06}, 1, 0},                   // Power control 2
    {0xC2, {0xA7}, 1, 0},                   // Power control 3
    {0xC5, {0x18}, 1, 120},                 // VCOM control
    {0xE0, {0xF0, 0x09, 0x0B, 0x06, 0x04, 0x15, 0x2F, 0x54, 0x42, 0x3C, 0x17, 0x14, 0x18, 0x1B}, 14, 0}, // Gamma +
    {0xE1, {0xE0, 0x09, 0x0B, 0x06, 0x04, 0x03, 0x2B, 0x43, 0x42, 0x3B, 0x16, 0x14, 0x17, 0x1B}, 14, 120}, // Gamma -
    {0xF0, {0x3C}, 1, 0},                   // Disable extension part I
    {0xF0, {0x69}, 1, 0},                   // Disable extension part II
};

static esp_err_t tx_param(st7796_panel_t *st, int cmd, const void *data, size_t len)
{
    return esp_lcd_panel_io_tx_param(st->io, cmd, data, len);
}

static esp_err_t panel_st7796_del(esp_lcd_panel_t *panel)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    if (st->reset_gpio_num >= 0) {
        gpio_reset_pin(st->reset_gpio_num);
    }
    free(st);
    return ESP_OK;
}

static esp_err_t panel_st7796_reset(esp_lcd_panel_t *panel)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    if (st->reset_gpio_num >= 0) {
        gpio_set_level(st->reset_gpio_num, st->reset_level);
        vTaskDelay(pdMS_TO_TICKS(10));
        gpio_set_level(st->reset_gpio_num, !st->reset_level);
        vTaskDelay(pdMS_TO_TICKS(120));
    } else {
        ESP_RETURN_ON_ERROR(tx_param(st, LCD_CMD_SWRESET, NULL, 0), TAG, "SWRESET failed");
        vTaskDelay(pdMS_TO_TICKS(120));
    }
    return ESP_OK;
}

static esp_err_t panel_st7796_init(esp_lcd_panel_t *panel)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);

    ESP_RETURN_ON_ERROR(tx_param(st, LCD_CMD_SLPOUT, NULL, 0), TAG, "SLPOUT failed");
    vTaskDelay(pdMS_TO_TICKS(120));
    ESP_RETURN_ON_ERROR(tx_param(st, LCD_CMD_MADCTL, &st->madctl_val, 1), TAG, "MADCTL failed");
    ESP_RETURN_ON_ERROR(tx_param(st, LCD_CMD_COLMOD, &st->colmod_val, 1), TAG, "COLMOD failed");

    for (size_t i = 0; i < sizeof(s_init_cmds) / sizeof(s_init_cmds[0]); i++) {
        const st7796_init_cmd_t *c = &s_init_cmds[i];
        ESP_RETURN_ON_ERROR(tx_param(st, c->cmd, c->data, c->data_len), TAG, "init cmd 0x%02X failed", c->cmd);
        if (c->delay_ms) {
            vTaskDelay(pdMS_TO_TICKS(c->delay_ms));
        }
    }
    return ESP_OK;
}

static esp_err_t panel_st7796_draw_bitmap(esp_lcd_panel_t *panel, int x_start, int y_start,
                                          int x_end, int y_end, const void *color_data)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    x_start += st->x_gap;
    x_end += st->x_gap;
    y_start += st->y_gap;
    y_end += st->y_gap;

    ESP_RETURN_ON_ERROR(tx_param(st, LCD_CMD_CASET, (uint8_t[]) {
        (x_start >> 8) & 0xFF, x_start & 0xFF, ((x_end - 1) >> 8) & 0xFF, (x_end - 1) & 0xFF,
    }, 4), TAG, "CASET failed");
    ESP_RETURN_ON_ERROR(tx_param(st, LCD_CMD_RASET, (uint8_t[]) {
        (y_start >> 8) & 0xFF, y_start & 0xFF, ((y_end - 1) >> 8) & 0xFF, (y_end - 1) & 0xFF,
    }, 4), TAG, "RASET failed");

    size_t len = (size_t)(x_end - x_start) * (y_end - y_start) * st->fb_bits_per_pixel / 8;
    return esp_lcd_panel_io_tx_color(st->io, LCD_CMD_RAMWR, color_data, len);
}

static esp_err_t panel_st7796_invert_color(esp_lcd_panel_t *panel, bool invert)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    return tx_param(st, invert ? LCD_CMD_INVON : LCD_CMD_INVOFF, NULL, 0);
}

static esp_err_t panel_st7796_mirror(esp_lcd_panel_t *panel, bool mirror_x, bool mirror_y)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    st->madctl_val &= ~(LCD_CMD_MX_BIT | LCD_CMD_MY_BIT);
    st->madctl_val |= (mirror_x ? LCD_CMD_MX_BIT : 0) | (mirror_y ? LCD_CMD_MY_BIT : 0);
    return tx_param(st, LCD_CMD_MADCTL, &st->madctl_val, 1);
}

static esp_err_t panel_st7796_swap_xy(esp_lcd_panel_t *panel, bool swap_axes)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    if (swap_axes) {
        st->madctl_val |= LCD_CMD_MV_BIT;
    } else {
        st->madctl_val &= ~LCD_CMD_MV_BIT;
    }
    return tx_param(st, LCD_CMD_MADCTL, &st->madctl_val, 1);
}

static esp_err_t panel_st7796_set_gap(esp_lcd_panel_t *panel, int x_gap, int y_gap)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    st->x_gap = x_gap;
    st->y_gap = y_gap;
    return ESP_OK;
}

static esp_err_t panel_st7796_disp_on_off(esp_lcd_panel_t *panel, bool on)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    return tx_param(st, on ? LCD_CMD_DISPON : LCD_CMD_DISPOFF, NULL, 0);
}

static esp_err_t panel_st7796_sleep(esp_lcd_panel_t *panel, bool sleep)
{
    st7796_panel_t *st = __containerof(panel, st7796_panel_t, base);
    ESP_RETURN_ON_ERROR(tx_param(st, sleep ? LCD_CMD_SLPIN : LCD_CMD_SLPOUT, NULL, 0), TAG, "sleep failed");
    vTaskDelay(pdMS_TO_TICKS(120));
    return ESP_OK;
}

esp_err_t esp_lcd_new_panel_st7796(const esp_lcd_panel_io_handle_t io,
                                   const esp_lcd_panel_dev_config_t *panel_dev_config,
                                   esp_lcd_panel_handle_t *ret_panel)
{
    ESP_RETURN_ON_FALSE(io && panel_dev_config && ret_panel, ESP_ERR_INVALID_ARG, TAG, "invalid argument");

    uint8_t colmod, fb_bpp;
    switch (panel_dev_config->bits_per_pixel) {
    case 16:
        colmod = 0x55;
        fb_bpp = 16;
        break;
    case 18:
        colmod = 0x66;
        fb_bpp = 24;
        break;
    default:
        ESP_RETURN_ON_FALSE(false, ESP_ERR_NOT_SUPPORTED, TAG, "unsupported pixel width");
    }

    st7796_panel_t *st = calloc(1, sizeof(st7796_panel_t));
    ESP_RETURN_ON_FALSE(st, ESP_ERR_NO_MEM, TAG, "no mem for st7796 panel");

    if (panel_dev_config->reset_gpio_num >= 0) {
        gpio_config_t io_conf = {
            .mode = GPIO_MODE_OUTPUT,
            .pin_bit_mask = 1ULL << panel_dev_config->reset_gpio_num,
        };
        esp_err_t ret = gpio_config(&io_conf);
        if (ret != ESP_OK) {
            free(st);
            ESP_LOGE(TAG, "configure GPIO for RST line failed");
            return ret;
        }
    }

    st->io = io;
    st->reset_gpio_num = panel_dev_config->reset_gpio_num;
    st->reset_level = panel_dev_config->flags.reset_active_high;
    st->fb_bits_per_pixel = fb_bpp;
    st->colmod_val = colmod;
    st->madctl_val = (panel_dev_config->rgb_ele_order == LCD_RGB_ELEMENT_ORDER_BGR) ? LCD_CMD_BGR_BIT : 0;

    st->base.del = panel_st7796_del;
    st->base.reset = panel_st7796_reset;
    st->base.init = panel_st7796_init;
    st->base.draw_bitmap = panel_st7796_draw_bitmap;
    st->base.invert_color = panel_st7796_invert_color;
    st->base.set_gap = panel_st7796_set_gap;
    st->base.mirror = panel_st7796_mirror;
    st->base.swap_xy = panel_st7796_swap_xy;
    st->base.disp_on_off = panel_st7796_disp_on_off;
    st->base.disp_sleep = panel_st7796_sleep;
    *ret_panel = &st->base;
    return ESP_OK;
}
