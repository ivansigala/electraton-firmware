/*
 *  Copyright 2020-2024 NXP
 *  All rights reserved.
 *
 *  SPDX-License-Identifier: BSD-3-Clause
 *
 *  From the SDK's examples/wifi_examples/wifi_ipv4_ipv6_echo, plus
 *  CONFIG_WIFI_AUTO_POWER_SAVE below.
 */

#ifndef _WIFI_CONFIG_H_
#define _WIFI_CONFIG_H_

#ifndef RW610
#include "wifi_bt_module_config.h"
#endif

#define CONFIG_IPV6 1
#define CONFIG_MAX_IPV6_ADDRESSES 3

/* Wheel dashboard: no Wi-Fi power save. A sleeping station wakes only for
 * some beacons and picks the i.MX93's broadcasts up late or not at all; the
 * dashboard is powered by the car. (The SDK default is 1. The ESP32-C6
 * version does the same with esp_wifi_set_ps(WIFI_PS_NONE).) */
#define CONFIG_WIFI_AUTO_POWER_SAVE 0

/* WLCMGR debug */
#define CONFIG_WLCMGR_DEBUG 0

/*
 * Wifi extra debug options
 */
#define CONFIG_WIFI_EXTRA_DEBUG 0
#define CONFIG_WIFI_EVENTS_DEBUG 0
#define CONFIG_WIFI_CMD_RESP_DEBUG 0
#define CONFIG_WIFI_PKT_DEBUG 0
#define CONFIG_WIFI_SCAN_DEBUG 0
#define CONFIG_WIFI_IO_INFO_DUMP 0
#define CONFIG_WIFI_IO_DEBUG 0
#define CONFIG_WIFI_IO_DUMP 0
#define CONFIG_WIFI_MEM_DEBUG 0
#define CONFIG_WIFI_AMPDU_DEBUG 0
#define CONFIG_WIFI_TIMER_DEBUG 0
#define CONFIG_WIFI_SDIO_DEBUG 0
#define CONFIG_WIFI_FW_DEBUG 0
#define CONFIG_WIFI_UAP_DEBUG 0
#define CONFIG_WPS_DEBUG 0
#define CONFIG_FW_VDLL_DEBUG 0
#define CONFIG_DHCP_SERVER_DEBUG 0
#define CONFIG_FWDNLD_IO_DEBUG 0

/*
 * Heap debug options
 */
#define CONFIG_HEAP_DEBUG 0
#define CONFIG_HEAP_STAT 0

#endif /* _WIFI_CONFIG_H_ */
