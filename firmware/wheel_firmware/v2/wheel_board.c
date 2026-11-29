/*
 * wheel_board.c - power latch, display supply, backlight and panel settings
 * of the IRT steering wheel board. See wheel_board.h.
 *
 * Not run on hardware yet: the board has not been built.
 */
#include "wheel_board.h"

#if CONFIG_WHEEL_BOARD_IRT

#include "FreeRTOS.h"
#include "task.h"

#include "fsl_common.h"
#include "fsl_gpio.h"
#include "fsl_io_mux.h"
#include "fsl_dbi.h"
#include "fsl_dc_fb_dbi.h"
#include "display_support.h"

/* RW612 GPIO numbers; port = number / 32, pin = number % 32 */
#define PIN_LCD_BL   1U
#define PIN_BOOST_EN 58U
#define PIN_PWR_HOLD 59U

/* The 5 V boost (TPS61023) and the panel's own regulator, with margin */
#define LCD_POWER_UP_US 50000U

/* ST7796S commands */
#define CMD_INVOFF 0x20U
#define CMD_MADCTL 0x36U

/* Landscape, BGR: what wheel_firmware/v1 ends up with on this panel
 * (swap_xy on, no mirror). The second value is the same picture turned 180
 * degrees, for a panel mounted the other way up. */
#define MADCTL_LANDSCAPE     0x28U /* MV | BGR */
#define MADCTL_LANDSCAPE_180 0xE8U /* MY | MX | MV | BGR */

typedef struct {
    uint8_t cmd;
    uint8_t data[14];
    uint8_t len;
    uint8_t delay_ms;
} panel_cmd_t;

/* The MSP4030/4031 settings of wheel_firmware/v1/main/lcd_st7796.c. The SDK's
 * preset is tuned for another ST7796S module, so these registers are written
 * again with the values known to work on this one. */
static const panel_cmd_t s_panel_cmds[] = {
    {0xF0, {0xC3}, 1, 0},             /* command set control: enable extension part I */
    {0xF0, {0x96}, 1, 0},             /* enable extension part II */
    {0xB4, {0x01}, 1, 0},             /* display inversion control: 1-dot */
    {0xB6, {0x80, 0x02, 0x3B}, 3, 0}, /* display function control */
    {0xE8, {0x40, 0x8A, 0x00, 0x00, 0x29, 0x19, 0xA5, 0x33}, 8, 0}, /* display output control adjust */
    {0xC1, {0x06}, 1, 0},             /* power control 2 */
    {0xC2, {0xA7}, 1, 0},             /* power control 3 */
    {0xC5, {0x18}, 1, 120},           /* VCOM control */
    {0xE0, {0xF0, 0x09, 0x0B, 0x06, 0x04, 0x15, 0x2F, 0x54, 0x42, 0x3C, 0x17, 0x14, 0x18, 0x1B}, 14, 0},   /* gamma + */
    {0xE1, {0xE0, 0x09, 0x0B, 0x06, 0x04, 0x03, 0x2B, 0x43, 0x42, 0x3B, 0x16, 0x14, 0x17, 0x1B}, 14, 120}, /* gamma - */
    {0xF0, {0x3C}, 1, 0},             /* disable extension part I */
    {0xF0, {0x69}, 1, 0},             /* disable extension part II */
};

static void pin_output(uint32_t gpio, uint8_t level)
{
    const gpio_pin_config_t cfg = {kGPIO_DigitalOutput, level};
    GPIO_PinInit(GPIO, gpio / 32U, gpio % 32U, &cfg);
}

static void pin_write(uint32_t gpio, uint8_t level)
{
    GPIO_PinWrite(GPIO, gpio / 32U, gpio % 32U, level);
}

void wheel_board_early_init(void)
{
    /* GPIO_PortInit resets the port, which would let go of PWR_HOLD: it is
     * done once, here, and not again in BOARD_InitHardware(). */
    GPIO_PortInit(GPIO, 0);
    GPIO_PortInit(GPIO, 1);

    /* The user is still holding the power button; from here on the board
     * stays on without it. */
    IO_MUX_SetPinMux(IO_MUX_GPIO59);
    pin_output(PIN_PWR_HOLD, 1U);

    /* Both have pull-downs on the board; driven low until they are needed */
    IO_MUX_SetPinMux(IO_MUX_GPIO58);
    pin_output(PIN_BOOST_EN, 0U);
    IO_MUX_SetPinMux(IO_MUX_GPIO1);
    pin_output(PIN_LCD_BL, 0U);
}

void wheel_board_lcd_power_on(void)
{
    pin_write(PIN_BOOST_EN, 1U);
    SDK_DelayAtLeastUs(LCD_POWER_UP_US, SystemCoreClock);
}

void wheel_board_panel_setup(void)
{
    dc_fb_dbi_handle_t *dc = (dc_fb_dbi_handle_t *)g_dc.prvData;
    dbi_iface_t *io        = &dc->dbiIface;
#if CONFIG_WHEEL_LCD_ROTATE_180
    const uint8_t madctl = MADCTL_LANDSCAPE_180;
#else
    const uint8_t madctl = MADCTL_LANDSCAPE;
#endif

    for (size_t i = 0; i < ARRAY_SIZE(s_panel_cmds); i++) {
        const panel_cmd_t *c = &s_panel_cmds[i];
        (void)DBI_IFACE_WriteCmdData(io, c->cmd, c->data, c->len);
        if (c->delay_ms != 0U) {
            vTaskDelay(pdMS_TO_TICKS(c->delay_ms));
        }
    }
    (void)DBI_IFACE_WriteCmdData(io, CMD_MADCTL, &madctl, 1U);
    /* The SDK turns inversion on for its IPS panel; this one needs it off */
    (void)DBI_IFACE_WriteCmdData(io, CMD_INVOFF, NULL, 0U);
}

void wheel_board_backlight(bool on)
{
    pin_write(PIN_LCD_BL, on ? 1U : 0U);
}

void wheel_board_power_off(void)
{
    pin_write(PIN_LCD_BL, 0U);
    pin_write(PIN_BOOST_EN, 0U);
    pin_write(PIN_PWR_HOLD, 0U);
    for (;;) {
        /* Power goes away once the power button is not pressed */
    }
}

#endif /* CONFIG_WHEEL_BOARD_IRT */
