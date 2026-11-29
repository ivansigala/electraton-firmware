
# Copyright 2026 NXP
#
# SPDX-License-Identifier: BSD-3-Clause

mcux_set_variable(gcc_wireless_linker_file RW61x_flash.ld)

mcux_set_variable(iar_wireless_linker_file RW61x_flash.icf)
mcux_add_configuration(
    CC "-DSDK_DEBUGCONSOLE=1"
    CX "-DSDK_DEBUGCONSOLE=1"
)


mcux_add_source(
    SOURCES frdmrw612/board.c
            frdmrw612/board.h
)

mcux_add_include(
    INCLUDES frdmrw612
)

mcux_add_source(
    SOURCES frdmrw612/clock_config.c
            frdmrw612/clock_config.h
)

mcux_add_include(
    INCLUDES frdmrw612
)

# Wi-Fi: the SDK's Wi-Fi linker script instead of the device default. It adds
# the shared-memory regions (m_mbox*, m_txq*) the driver uses to talk to the
# radio core. From examples/_boards/frdmrw612/wifi_examples/common/linker,
# as wifi_ipv4_ipv6_echo uses it.
mcux_remove_armgcc_linker_script(
    BASE_PATH ${SdkRootDirPath}
    TARGETS debug release flash_debug flash_release
    LINKER ${device_root}/${soc_portfolio}/${soc_series}/${device}/gcc/${CONFIG_MCUX_TOOLCHAIN_LINKER_DEVICE_PREFIX}_flash.ld
)
mcux_add_armgcc_linker_script(
    TARGETS flash_debug flash_release
    LINKER linker/RW610_flash.ld
)
