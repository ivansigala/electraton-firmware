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
 *   speed        motor rpm through the sprockets and wheel size (Kconfig)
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
 *
 * FRDM-RW612 port of wheel_firmware/v1/main/wheel_link.c (ESP32-C6). The UI
 * half is the same code with the platform calls swapped (FreeRTOS ticks for
 * esp_timer, task critical sections for the spinlock). The network half uses
 * NXP's WPL layer (SDK components/edgefast_wifi) and lwIP sockets.
 */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "FreeRTOS.h"
#include "task.h"
#include "fsl_debug_console.h"
#include "lwip/inet.h"
#include "lwip/sockets.h"
#include "wlan.h"
#include "wpl.h"
#include "dashboard_ui.h"
#include "wheel_calc.h"
#include "wheel_link.h"

#define LOG(fmt, ...)     PRINTF("wheel_link: " fmt "\r\n", ##__VA_ARGS__)

#define LINK_TIMEOUT_MS   1000U          /* no message for 1 s = no data */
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

/* Latest valid message, written by the UDP task, read by the UI timer under
 * taskENTER_CRITICAL(). */
static pmac_telem_t  s_msg;
static uint32_t      s_msg_ms;
static uint32_t      s_rx_ok;
static uint32_t      s_rx_bad;
static volatile bool s_net_up;

/* Milliseconds since boot. Wraps after 49 days; only differences are used. */
static uint32_t now_ms(void)
{
    return (uint32_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
}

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
    static uint32_t     last_ms;
    static bool         have_last;
    static wheel_cons_t cons;
    pmac_telem_t m;
    uint32_t at_ms;
    uint32_t n;

    (void)t;
    taskENTER_CRITICAL();
    m     = s_msg;
    at_ms = s_msg_ms;
    n     = s_rx_ok;
    taskEXIT_CRITICAL();

    uint32_t now = now_ms();
    float dt = have_last ? (float)(now - last_ms) * 1e-3f : 0.0f;
    last_ms   = now;
    have_last = true;

    bool live = (n > 0) && (now - at_ms < LINK_TIMEOUT_MS);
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

/* The Wi-Fi settings only exist in Kconfig while the demo is off. */
#if !CONFIG_WHEEL_DEMO

#define NET_TASK_PRIO     (tskIDLE_PRIORITY + 3)  /* above the LVGL task (+2) */
#define NET_STACK_WORDS   1024U
#define JOIN_RETRY_MS     2000U
#define NET_POLL_MS       1000U

static void udp_task(void *arg)
{
    uint8_t buf[128];
    struct in_addr sender = {0};

    (void)arg;
    for (;;) {
        int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        if (fd < 0) {
            LOG("socket: errno %d", errno);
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
            LOG("bind UDP %u: errno %d", (unsigned)PMAC_TELEM_UDP_PORT, errno);
            closesocket(fd);
            vTaskDelay(pdMS_TO_TICKS(1000));
            continue;
        }
        LOG("listening for telemetry on UDP %u", (unsigned)PMAC_TELEM_UDP_PORT);

        for (;;) {
            struct sockaddr_in from;
            socklen_t from_len = sizeof from;
            int len = recvfrom(fd, buf, sizeof buf, 0, (struct sockaddr *)&from, &from_len);
            if (len < 0) {
                LOG("recvfrom: errno %d, reopening", errno);
                break;
            }
            if (!wheel_telem_ok(buf, (size_t)len)) {
                if ((s_rx_bad++ % 100U) == 0U) {
                    LOG("ignored a %d-byte datagram: not pmac_telem_t v%u (%u so far)",
                        len, (unsigned)PMAC_TELEM_VERSION, (unsigned)s_rx_bad);
                }
                continue;
            }
            pmac_telem_t m;
            memcpy(&m, buf, sizeof m);
            uint32_t now = now_ms();
            taskENTER_CRITICAL();
            s_msg    = m;
            s_msg_ms = now;
            s_rx_ok++;
            taskEXIT_CRITICAL();

            if (from.sin_addr.s_addr != sender.s_addr) {
                sender = from.sin_addr;
                LOG("telemetry from %s", inet_ntoa(sender));
            }
        }
        closesocket(fd);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

/* WPL's link callback, from the Wi-Fi connection manager. Station only, and
 * only once the first join has succeeded: the link dropped, or came back. */
static void on_link(bool up)
{
    s_net_up = up;
    LOG("%s", up ? "link back" : "link lost, reconnecting");
}

#if CONFIG_WHEEL_WIFI_AP
static void wifi_ap_start(void)
{
    wpl_ret_t r = WPL_Start_AP(CONFIG_WHEEL_AP_SSID, CONFIG_WHEEL_AP_PASSWORD, CONFIG_WHEEL_AP_CHANNEL);

    if (r != WPLRET_SUCCESS) {
        LOG("access point did not start (WPL error %d)", (int)r);
        return;
    }
    s_net_up = true;
    LOG("access point \"%s\" (%s), channel %d", CONFIG_WHEEL_AP_SSID, WPL_WIFI_AP_IP_ADDR,
        CONFIG_WHEEL_AP_CHANNEL);
}
#else
/* Join, and keep joined. The connection manager reconnects by itself after a
 * link loss, but gives up after WLAN_RECONNECT_LIMIT tries (out of range,
 * hotspot off), so whenever it is idle and disconnected, join again. */
static void wifi_sta_run(void)
{
    static char label[] = "wheel";   /* WPL's name for the network profile */

    if (strlen(CONFIG_WHEEL_WIFI_SSID) == 0) {
        LOG("no network configured: Kconfig -> Wheel link -> Network to join");
        return;
    }
    if (WPL_AddNetwork(CONFIG_WHEEL_WIFI_SSID, CONFIG_WHEEL_WIFI_PASSWORD, label) != WPLRET_SUCCESS) {
        LOG("network \"%s\" rejected: the password must be 8 to 63 characters, or empty",
            CONFIG_WHEEL_WIFI_SSID);
        return;
    }
    for (;;) {
        enum wlan_connection_state st = WLAN_DISCONNECTED;
        (void)wlan_get_connection_state(&st);
        if (st == WLAN_DISCONNECTED) {
            s_net_up = false;
            (void)WPL_Leave();   /* clears WPL's "joined" flag, or WPL_Join refuses */
            LOG("joining \"%s\"", CONFIG_WHEEL_WIFI_SSID);
            wpl_ret_t r = WPL_Join(label);   /* blocks until joined (with DHCP) or failed */
            if (r == WPLRET_SUCCESS) {
                char ip[16];
                s_net_up = true;
                if (WPL_GetIP(ip, 1) == WPLRET_SUCCESS) {
                    LOG("connected, address %s", ip);
                }
            } else {
                LOG("join failed (WPL error %d), retrying", (int)r);
                vTaskDelay(pdMS_TO_TICKS(JOIN_RETRY_MS));
            }
        }
        vTaskDelay(pdMS_TO_TICKS(NET_POLL_MS));
    }
}
#endif

static void net_task(void *arg)
{
    (void)arg;
    /* Loads the firmware into the radio core and starts lwIP: no sockets
     * before this returns. Takes about a second. */
    if (WPL_Init() != WPLRET_SUCCESS || WPL_Start(on_link) != WPLRET_SUCCESS) {
        LOG("Wi-Fi did not start, the dashboard stays at SIN WIFI");
    } else {
        if (xTaskCreate(udp_task, "wheel_udp", NET_STACK_WORDS, NULL, NET_TASK_PRIO, NULL) != pdPASS) {
            LOG("cannot create the UDP task");
        }
#if CONFIG_WHEEL_WIFI_AP
        wifi_ap_start();
#else
        wifi_sta_run();   /* returns only if the settings are unusable */
#endif
    }
    vTaskDelete(NULL);
}

void wheel_link_start(void)
{
    if (xTaskCreate(net_task, "wheel_net", NET_STACK_WORDS, NULL, NET_TASK_PRIO, NULL) != pdPASS) {
        LOG("cannot create the network task");
    }
}

#endif /* !CONFIG_WHEEL_DEMO */
