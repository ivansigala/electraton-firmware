idf_component_register(SRCS "main.c"
                            "lcd_st7796.c"
                            "dashboard_ui.c"
                            "wheel_link.c"
                            "wheel_calc.c"
                            "fonts/font_speed_120.c"
                       PRIV_REQUIRES esp_lcd esp_driver_gpio esp_driver_spi
                                     esp_wifi esp_netif esp_event esp_timer nvs_flash lwip
                       INCLUDE_DIRS "."
                       # pmac_telem.h: the telemetry message, shared with the
                       # i.MX93 (can2wheel) and the M33 firmware
                       PRIV_INCLUDE_DIRS "../../../ecu_firmware/vtx/mavlink_vtx/comms")
