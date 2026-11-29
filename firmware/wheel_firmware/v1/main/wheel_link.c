/*
 * Telemetry from the i.MX93 over Wi-Fi.
 *
 * The i.MX93 decodes the PMAC motor controller from CAN and broadcasts each
 * pmac_telem_t as one UDP datagram to PMAC_TELEM_UDP_PORT (wheel_link/
 * can2wheel.c). Here a task receives them and keeps the latest valid one; an
 * LVGL timer turns it into dashboard values ten times a second. The timer runs
 * in the LVGL task, so the network side never touches the UI.
 *
 * What the dashboard shows, and from what:
 *   speed        motor rpm through the sprockets and wheel size (menuconfig)
 *   gear         P: controller not Operational; R: wheel turning backwards;
 *                D otherwise. Nothing lit without data.
 *   battery      % bar estimated from the resting DC-link voltage (46.0 V = 0 %
 *                by default); the current decides when the voltage is at rest,
 *                and shows whether the pack is supplying or taking energy
 *   MOTOR        motor temperature
 *   BATERIA      no source on the CAN bus: "--"
 *   CONSUMO      battery power (V x I) over distance, last ~10 s of driving
 *   mode pills   no source: none lit
 *   status line  SIN WIFI / SIN DATOS (nothing for 1 s) / FALLA <Sevcon id> /
 *                BATERIA CRITICA (blinking), in that order of priority
 */
#include <math.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "nvs_flash.h"
#include "lwip/inet.h"
#include "lwip/sockets.h"
#include "sdkconfig.h"
#include "dashboard_ui.h"
#include "wheel_calc.h"
#include "wheel_link.h"

static const char *TAG = "wheel_link";

#define LINK_TIMEOUT_US   (1000 * 1000)  /* no message for 1 s = no data */
#define UI_PERIOD_MS      100
#define CONS_TAU_S        10.0f          /* consumption averaging window */
#define REVERSE_RPM       -30.0f         /* below this the car is reversing */
#define NMT_OPERATIONAL   0x05           /* CANopen: controller can drive */
#define BATT_SETTLE_S     3.0f           /* rest this long before trusting the voltage */
#define BATT_TAU_S        5.0f           /* smoothing of the resting voltage */

static const wheel_geom_t k_geom = {
    .motor_teeth     = (float)CONFIG_WHEEL_MOTOR_TEETH,
    .axle_teeth      = (float)CONFIG_WHEEL_AXLE_TEETH,
    .tire_diameter_m = (float)CONFIG_WHEEL_TIRE_DIAMETER_IN_X10 * 0.00254f, /* 0.1 in */
};

/* One object, so the status line can tell this message from the others */
static const char k_batt_crit_text[] = LV_SYMBOL_WARNING " BATERIA CRITICA";

static const wheel_batt_cfg_t k_batt = {
    .v_empty  = (float)CONFIG_WHEEL_BATT_V_EMPTY_X10 * 0.1f,
    .v_full   = (float)CONFIG_WHEEL_BATT_V_FULL_X10 * 0.1f,
    .rest_a   = (float)CONFIG_WHEEL_BATT_REST_A,
    .settle_s = BATT_SETTLE_S,
    .tau_s    = BATT_TAU_S,
};

/* Latest valid message, written by the UDP task, read by the UI timer. */
static portMUX_TYPE  s_mux = portMUX_INITIALIZER_UNLOCKED;
static pmac_telem_t  s_msg;
static int64_t       s_msg_us;
static uint32_t      s_rx_ok;
static uint32_t      s_rx_bad;
static volatile bool s_net_up;

/* ------------------------------------------------------------------------- */
/* UI                                                                        */
/* ------------------------------------------------------------------------- */

/* What is on screen, so a widget is only redrawn when its value changes. */
static struct {
    int speed, gear, motor_c, batt_pct, batt_dv, batt_amps, batt_flow, batt_crit, cons;
    const char *status;
    uint16_t fault;
} s_shown;

static void show_int(int *shown, int v, void (*set)(int))
{
    if (*shown != v) {
        *shown = v;
        set(v);
    }
}

static void set_gear_int(int g)
{
    dashboard_set_gear((dash_gear_t)g);
}

static void ui_tick(lv_timer_t *t)
{
    static int64_t      last_us;
    static wheel_cons_t cons;
    pmac_telem_t m;
    int64_t at_us;
    uint32_t n;

    (void)t;
    portENTER_CRITICAL(&s_mux);
    m     = s_msg;
    at_us = s_msg_us;
    n     = s_rx_ok;
    portEXIT_CRITICAL(&s_mux);

    int64_t now = esp_timer_get_time();
    float dt = last_us ? (float)(now - last_us) * 1e-6f : 0.0f;
    last_us = now;

    bool live = (n > 0) && (now - at_us < LINK_TIMEOUT_US);
#define VALID(i) (live && (m.valid & (1UL << (i))) != 0U)

    /* Speed, and the gear guessed from it and the controller state. */
    float kmh = VALID(PMAC_TV_SPEED_RPM) ? wheel_speed_kmh(m.v[PMAC_TV_SPEED_RPM], &k_geom) : NAN;
    show_int(&s_shown.speed, isnan(kmh) ? DASH_UNKNOWN : (int)lroundf(fabsf(kmh)), dashboard_set_speed);

    int gear = DASH_GEAR_NONE;
    if (live) {
        if (m.nmt != PMAC_NMT_NONE && m.nmt != NMT_OPERATIONAL) {
            gear = DASH_GEAR_P;
        } else if (!isnan(kmh) && m.v[PMAC_TV_SPEED_RPM] < REVERSE_RPM) {
            gear = DASH_GEAR_R;
        } else {
            gear = DASH_GEAR_D;
        }
    }
    show_int(&s_shown.gear, gear, set_gear_int);

    show_int(&s_shown.motor_c,
             VALID(PMAC_TV_MOTOR_C) ? (int)lroundf(m.v[PMAC_TV_MOTOR_C]) : DASH_UNKNOWN,
             dashboard_set_motor_temp);

    /* Battery: the charge estimate only believes the voltage while the pack
     * rests (wheel_batt_update); the current also says which way energy flows. */
    static wheel_batt_t batt = WHEEL_BATT_INIT;
    static bool         batt_crit;
    float ibat = VALID(PMAC_TV_BATT_A) ? m.v[PMAC_TV_BATT_A] : NAN;
    int dv = DASH_UNKNOWN, pct = DASH_UNKNOWN, amps = DASH_UNKNOWN, flow = 0;
    if (VALID(PMAC_TV_CAP_V)) {
        float v = m.v[PMAC_TV_CAP_V];
        if (dt > 0.0f && dt < 1.0f) {
            wheel_batt_update(&batt, &k_batt, v, ibat, dt);
        }
        int p = wheel_batt_est_pct(&batt, &k_batt, v);
        dv  = (int)lroundf(v * 10.0f);
        pct = (p < 0) ? DASH_UNKNOWN : p;
    }
    if (!isnan(ibat)) {
        flow = wheel_batt_flow(ibat, k_batt.rest_a);
        amps = (int)lroundf(fabsf(ibat));
    }
    batt_crit = wheel_batt_critical(batt_crit, pct == DASH_UNKNOWN ? -1 : pct, CONFIG_WHEEL_BATT_CRIT_PCT);

    if (dv != s_shown.batt_dv || pct != s_shown.batt_pct) {
        s_shown.batt_dv  = dv;
        s_shown.batt_pct = pct;
        dashboard_set_battery(pct, dv);
    }
    if ((int)batt_crit != s_shown.batt_crit) {
        s_shown.batt_crit = batt_crit;
        dashboard_set_battery_critical(batt_crit);
    }
    if (flow != s_shown.batt_flow || (flow != 0 && amps != s_shown.batt_amps)) {
        s_shown.batt_flow = flow;
        s_shown.batt_amps = amps;
        dashboard_set_battery_current(amps, flow);
    }

    /* Consumption: integrate only samples where all three inputs are fresh. */
    if (VALID(PMAC_TV_CAP_V) && VALID(PMAC_TV_BATT_A) && !isnan(kmh) && dt > 0.0f && dt < 1.0f) {
        wheel_cons_add(&cons, m.v[PMAC_TV_CAP_V] * m.v[PMAC_TV_BATT_A], kmh, dt, CONS_TAU_S);
    }
    float kwh100;
    show_int(&s_shown.cons,
             (live && wheel_cons_get(&cons, &kwh100)) ? (int)lroundf(kwh100 * 10.0f) : DASH_UNKNOWN,
             dashboard_set_consumption);

    /* Status line: the most important problem, or nothing. */
    const char *status = NULL;
    uint16_t fault = 0;
    if (!s_net_up) {
        status = "SIN WIFI";
    } else if (!live) {
        status = "SIN DATOS";
    } else if (m.fault_id != 0) {
        status = "FALLA";
        fault  = m.fault_id;
    } else if (batt_crit) {
        status = k_batt_crit_text;
    }
    if (status != s_shown.status || fault != s_shown.fault) {
        s_shown.status = status;
        s_shown.fault  = fault;
        dashboard_set_status_blink(status == k_batt_crit_text);
        if (fault != 0) {
            char txt[24];
            snprintf(txt, sizeof txt, "FALLA %u", (unsigned)fault);
            dashboard_set_status(txt);
        } else {
            dashboard_set_status(status);
        }
    }
#undef VALID
}

void wheel_link_ui_start(void)
{
    /* Nothing known yet: force every widget to redraw on the first tick. */
    s_shown.speed = s_shown.gear = s_shown.motor_c = INT_MIN + 1;
    s_shown.batt_pct = s_shown.batt_dv = s_shown.cons = INT_MIN + 1;
    s_shown.batt_amps = s_shown.batt_flow = s_shown.batt_crit = INT_MIN + 1;
    s_shown.status = "";
    s_shown.fault = 0;

    dashboard_set_mode(DASH_MODE_NONE);          /* no drive-mode signal */
    dashboard_set_battery_temp(DASH_UNKNOWN);    /* no battery temperature */
    ui_tick(NULL);
    lv_timer_create(ui_tick, UI_PERIOD_MS, NULL);
}

/* ------------------------------------------------------------------------- */
/* Network                                                                   */
/* ------------------------------------------------------------------------- */

static void udp_task(void *arg)
{
    uint8_t buf[128];
    struct in_addr sender = {0};

    (void)arg;
    for (;;) {
        int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        if (fd < 0) {
            ESP_LOGE(TAG, "socket: errno %d", errno);
            vTaskDelay(pdMS_TO_TICKS(1000));
            continue;
        }
        /* The telemetry is broadcast; lwIP only delivers broadcasts to
         * sockets that asked for them. */
        int one = 1;
        setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &one, sizeof one);

        struct sockaddr_in addr = {
            .sin_family      = AF_INET,
            .sin_port        = htons(PMAC_TELEM_UDP_PORT),
            .sin_addr.s_addr = htonl(INADDR_ANY),
        };
        if (bind(fd, (struct sockaddr *)&addr, sizeof addr) < 0) {
            ESP_LOGE(TAG, "bind UDP %u: errno %d", (unsigned)PMAC_TELEM_UDP_PORT, errno);
            close(fd);
            vTaskDelay(pdMS_TO_TICKS(1000));
            continue;
        }
        ESP_LOGI(TAG, "listening for telemetry on UDP %u", (unsigned)PMAC_TELEM_UDP_PORT);

        for (;;) {
            struct sockaddr_in from;
            socklen_t from_len = sizeof from;
            int len = recvfrom(fd, buf, sizeof buf, 0, (struct sockaddr *)&from, &from_len);
            if (len < 0) {
                ESP_LOGW(TAG, "recvfrom: errno %d, reopening", errno);
                break;
            }
            if (!wheel_telem_ok(buf, (size_t)len)) {
                if ((s_rx_bad++ % 100U) == 0U) {
                    ESP_LOGW(TAG, "ignored a %d-byte datagram: not pmac_telem_t v%u (%u so far)",
                             len, (unsigned)PMAC_TELEM_VERSION, (unsigned)s_rx_bad);
                }
                continue;
            }
            pmac_telem_t m;
            memcpy(&m, buf, sizeof m);
            int64_t now = esp_timer_get_time();
            portENTER_CRITICAL(&s_mux);
            s_msg    = m;
            s_msg_us = now;
            s_rx_ok++;
            portEXIT_CRITICAL(&s_mux);

            if (from.sin_addr.s_addr != sender.s_addr) {
                sender = from.sin_addr;
                ESP_LOGI(TAG, "telemetry from %s", inet_ntoa(sender));
            }
        }
        close(fd);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

static void on_wifi_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    if (base == WIFI_EVENT) {
        switch (id) {
        case WIFI_EVENT_STA_START:
            esp_wifi_connect();
            break;
        case WIFI_EVENT_STA_DISCONNECTED:
            /* Out of range, hotspot off, wrong password: keep trying. */
            s_net_up = false;
            esp_wifi_connect();
            break;
        case WIFI_EVENT_AP_START:
            s_net_up = true;
            break;
        case WIFI_EVENT_AP_STACONNECTED: {
            const wifi_event_ap_staconnected_t *e = data;
            ESP_LOGI(TAG, "station " MACSTR " joined", MAC2STR(e->mac));
            break;
        }
        default:
            break;
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *e = data;
        ESP_LOGI(TAG, "connected, address " IPSTR, IP2STR(&e->ip_info.ip));
        s_net_up = true;
    }
}

static void wifi_start(void)
{
    esp_err_t err = nvs_flash_init();   /* the Wi-Fi driver keeps calibration in NVS */
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_wifi_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_wifi_event, NULL));

    wifi_config_t cfg = {0};
#if CONFIG_WHEEL_WIFI_AP
    esp_netif_create_default_wifi_ap();
    strlcpy((char *)cfg.ap.ssid, CONFIG_WHEEL_AP_SSID, sizeof cfg.ap.ssid);
    strlcpy((char *)cfg.ap.password, CONFIG_WHEEL_AP_PASSWORD, sizeof cfg.ap.password);
    cfg.ap.ssid_len       = (uint8_t)strlen(CONFIG_WHEEL_AP_SSID);
    cfg.ap.channel        = CONFIG_WHEEL_AP_CHANNEL;
    cfg.ap.max_connection = 4;
    cfg.ap.authmode       = strlen(CONFIG_WHEEL_AP_PASSWORD) ? WIFI_AUTH_WPA2_PSK : WIFI_AUTH_OPEN;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &cfg));
    ESP_LOGI(TAG, "access point \"%s\" (192.168.4.1), channel %d", CONFIG_WHEEL_AP_SSID,
             CONFIG_WHEEL_AP_CHANNEL);
#else
    esp_netif_create_default_wifi_sta();
    if (strlen(CONFIG_WHEEL_WIFI_SSID) == 0) {
        ESP_LOGE(TAG, "no network configured: idf.py menuconfig -> Wheel link -> Network to join");
    }
    strlcpy((char *)cfg.sta.ssid, CONFIG_WHEEL_WIFI_SSID, sizeof cfg.sta.ssid);
    strlcpy((char *)cfg.sta.password, CONFIG_WHEEL_WIFI_PASSWORD, sizeof cfg.sta.password);
    cfg.sta.threshold.authmode = strlen(CONFIG_WHEEL_WIFI_PASSWORD) ? WIFI_AUTH_WPA2_PSK : WIFI_AUTH_OPEN;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &cfg));
    ESP_LOGI(TAG, "joining \"%s\"", CONFIG_WHEEL_WIFI_SSID);
#endif
    ESP_ERROR_CHECK(esp_wifi_start());
#if !CONFIG_WHEEL_WIFI_AP
    /* Power save makes a station sleep between beacons and pick broadcasts up
     * late or not at all; the dashboard is mains-powered from the car. */
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
#endif
}

void wheel_link_start(void)
{
    wifi_start();
    xTaskCreate(udp_task, "wheel_udp", 4096, NULL, 5, NULL);
}
