
# Copyright 2026 NXP
#
# SPDX-License-Identifier: BSD-3-Clause
#
# Steering-wheel dashboard on the FRDM-RW612: the port of wheel_firmware/v1
# (ESP32-C6). Started as the SDK's lvgl_guider freestanding project; the GUI
# Guider demo is replaced by the dashboard, and Wi-Fi + lwIP come from the
# SDK's wifi_ipv4_ipv6_echo (wifi/, frdmrw612/linker/). See readme.md.

cmake_minimum_required(VERSION 3.22.0)

cmake_path(APPEND conf_file_path ${CMAKE_CURRENT_LIST_DIR} ${board} prj.conf)
set(CONF_FILE ${conf_file_path} ${CONF_FILE})

# -DWHEEL_BOARD=irt builds for the IRT steering wheel board instead of the
# FRDM-RW612 (wheel_board.conf selects it in Kconfig; readme.md section 8).
if("${WHEEL_BOARD}" STREQUAL "irt")
    list(APPEND CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/wheel_board.conf)
endif()
include(${SdkRootDirPath}/cmake/extension/mcux.cmake)

project(frdmrw612_lvgl_guider LANGUAGES C CXX ASM PROJECT_BOARD_PORT_PATH ${board_root}/${board}/lvgl_examples/lvgl_guider)

include(${SdkRootDirPath}/CMakeLists.txt)


include(${board}/board_files.cmake)

mcux_add_include(
    INCLUDES lvgl_examples
             wifi
             # pmac_telem.h: the telemetry message, shared with the i.MX93
             # (can2wheel, can2m33), the M33 firmware and the ESP32-C6 wheel
             ../../ecu_firmware/vtx/mavlink_vtx/comms
)

mcux_add_source(
    SOURCES main.c
            dashboard_ui.c
            dashboard_ui.h
            wheel_link.c
            wheel_link.h
            wheel_calc.c
            wheel_calc.h
            wheel_board.c
            wheel_board.h
            fonts/font_speed_120.c
            wifi/lwipopts.h
            wifi/lwippools.h
            lvgl_examples/FreeRTOSConfig_frag.h
            lvgl_examples/lvgl_demo_utils.c
            lvgl_examples/lvgl_demo_utils.h
            lvgl_examples/lvgl_freertos.c
            lvgl_examples/lvgl_freertos.h
)

# Wi-Fi firmware inside this image ("monolithic"), as wifi_webconfig does, so
# one flash is enough; otherwise it has to be written to 0x08400000 on its own
# (SDK components/conn_fwloader/readme.txt). The firmware source
# (conn_fwloader/fw_bin/rw61x/rw61x_cpu1.c) needs the board's Wi-Fi module
# settings, which come in through wifi_config.h -> wifi_bt_module_config.h:
# hence the pre-include into every file, also as wifi_webconfig does.
mcux_add_macro(
    CC "-DCONFIG_MONOLITHIC_WIFI=1"
)
mcux_add_source(
    PREINCLUDE TRUE
    SOURCES wifi/wifi_config.h
)

mcux_add_source(
    SOURCES frdmrw612_lvgl_examples/app.h
            frdmrw612_lvgl_examples/hardware_init.c
            frdmrw612_lvgl_examples/pin_mux.c
            frdmrw612_lvgl_examples/pin_mux.h
)

mcux_add_include(
    INCLUDES frdmrw612_lvgl_examples
)
mcux_add_mdk_configuration(
    TARGETS debug flash_debug
    CC "-O0"
)

mcux_remove_mdk_configuration(
    TARGETS debug flash_debug
    CC "-O1"
)

mcux_convert_binary(BINARY ${APPLICATION_BINARY_DIR}/${MCUX_SDK_PROJECT_NAME}.bin)


mcux_add_include(INCLUDES .)
