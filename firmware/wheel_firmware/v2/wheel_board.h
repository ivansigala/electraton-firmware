/*
 * wheel_board.h - what the IRT steering wheel board (hardware/steering_wheel)
 * needs on top of the FRDM-RW612 it is derived from.
 *
 * The RW612, its flash, crystals, console UART, SWD and the LCD's SPI pins are
 * wired as on the FRDM-RW612, so the SDK's board files run on both. The wheel
 * board adds a soft power latch, a switched 5 V rail for the display, a
 * backlight pin and a different ST7796S panel (LCDwiki MSP4031, the one
 * wheel_firmware/v1 drives). With CONFIG_WHEEL_BOARD_IRT off, every call here
 * compiles to nothing and the firmware is the FRDM-RW612 one.
 *
 *   GPIO59  PWR_HOLD    high keeps the board on after the power button is released
 *   GPIO58  BOOST_EN    high = 5 V rail on (display and its backlight)
 *   GPIO1   LCD_BL_PWM  high = backlight on
 *
 * Pin numbers: hardware/steering_wheel/docs/design_notes.md, section 4.
 */
#ifndef WHEEL_BOARD_H
#define WHEEL_BOARD_H

#include <stdbool.h>

#if CONFIG_WHEEL_BOARD_IRT

/* First thing after reset, before the clocks: holds the power latch, leaves
 * the 5 V rail and the backlight off. Also initialises both GPIO ports, so
 * BOARD_InitHardware() must not reset them again. */
void wheel_board_early_init(void);

/* Switches the 5 V rail on and waits for it. Call before the LCD pins are
 * driven: the panel must not be fed through its inputs while unpowered. */
void wheel_board_lcd_power_on(void);

/* Re-programs the panel for the MSP4031 after the SDK has initialised it for
 * NXP's LCD-PAR-S035. Call from a task, after lv_port_disp_init(). */
void wheel_board_panel_setup(void);

void wheel_board_backlight(bool on);

/* Backlight and 5 V off, then releases the power latch. The board loses power
 * as soon as the power button is not pressed. */
void wheel_board_power_off(void);

#else

static inline void wheel_board_early_init(void)
{
}
static inline void wheel_board_lcd_power_on(void)
{
}
static inline void wheel_board_panel_setup(void)
{
}
static inline void wheel_board_backlight(bool on)
{
    (void)on;
}
static inline void wheel_board_power_off(void)
{
}

#endif /* CONFIG_WHEEL_BOARD_IRT */

#endif /* WHEEL_BOARD_H */
