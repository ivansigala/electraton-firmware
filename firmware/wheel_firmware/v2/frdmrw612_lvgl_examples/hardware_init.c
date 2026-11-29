/*
 * Copyright 2022 NXP
 * All rights reserved.
 *
 * SPDX-License-Identifier: BSD-3-Clause
 */
/*${header:start}*/
#include "pin_mux.h"
#include "clock_config.h"
#include "board.h"
#include "app.h"
#include "fsl_inputmux.h"
#include "fsl_dma.h"
#include "fsl_gpio.h"
#include "display_support.h"
#include "fsl_power.h"
#include "wheel_board.h"
/*${header:end}*/

/*${function:start}*/
void BOARD_InitHardware(void)
{
    /* IRT wheel board: hold the power latch before anything else (no-op on
     * the FRDM-RW612). */
    wheel_board_early_init();

    BOARD_InitBootPins();
    BOARD_InitBootClocks();
    BOARD_InitDebugConsole();

    /* Wi-Fi, from the SDK's wifi_examples/common/hardware_init.c. OTP and
     * ELS are for the loader of the radio firmware (a signed image). (That
     * file also switches to BOARD_BootClockLPR when running from flash; RUN,
     * used here for the LCD, is the same 260 MHz core clock with more PLL
     * outputs enabled.) */
    CLOCK_EnableClock(kCLOCK_Otp);
    CLOCK_EnableClock(kCLOCK_Els);
    CLOCK_EnableClock(kCLOCK_ElsApb);
    RESET_PeripheralReset(kOTP_RST_SHIFT_RSTn);
    RESET_PeripheralReset(kELS_APB_RST_SHIFT_RSTn);
    RESET_PeripheralReset(kGDMA_RST_SHIFT_RSTn);
    /* CPU1 (Wi-Fi) uses the internal clock in low-power mode. */
    POWER_ConfigCauInSleep(false);

    /* IRT wheel board: the display runs from the switched 5 V rail, which
     * has to be up before its pins are driven. */
    wheel_board_lcd_power_on();

#if (DEMO_PANEL == DEMO_PANEL_LCD_PAR_S035)
    BOARD_InitLcd1Pins();

    /* LCDIC clock. */
    CLOCK_AttachClk(kMAIN_CLK_to_LCD_CLK);
    CLOCK_SetClkDiv(kCLOCK_DivLcdClk, 13);
    RESET_PeripheralReset(kLCDIC_RST_SHIFT_RSTn);
#else
    BOARD_InitLcd0Pins();

    /* SPI clock. */
    CLOCK_AttachClk(kSFRO_to_FLEXCOMM1);
    RESET_PeripheralReset(kFC1_RST_SHIFT_RSTn);
#endif

    /* Use 16 MHz clock for the FLEXCOMM2 */
    CLOCK_AttachClk(kSFRO_to_FLEXCOMM2);

    /* DMA */
    DMA_Init(DMA0);
    /* GPIO. On the IRT wheel board wheel_board_early_init() has done this:
     * a second reset of the port would release the power latch. */
#if !CONFIG_WHEEL_BOARD_IRT
    GPIO_PortInit(GPIO, 0);
    GPIO_PortInit(GPIO, 1);
#endif

    /* inputmux */
    INPUTMUX_Init(INPUTMUX);
    RESET_PeripheralReset(kINPUTMUX_RST_SHIFT_RSTn);
}
/*${function:end}*/
