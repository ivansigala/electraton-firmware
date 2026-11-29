/*
 * Steering-wheel dashboard GUI (LVGL 9, 480x320 landscape).
 *
 *  +------------------------------------------------------+
 *  | P D R                             [ECO][SPORT][SPORT+]|
 *  |                    110 km/h                          |
 *  |              [=============      ]                   |
 *  |                     81%                              |
 *  |  [ MOTOR  ]     [ BATERIA ]     [ CONSUMO ]          |
 *  |  [ 54°C   ]     [ 34°C    ]     [ 17.9    ]          |
 *  +------------------------------------------------------+
 */
#include <stdio.h>
#include "dashboard_ui.h"

LV_FONT_DECLARE(font_speed_120);

#define COLOR_BG            lv_color_hex(0x07090D)
#define COLOR_CARD_BG       lv_color_hex(0x121620)
#define COLOR_CARD_BORDER   lv_color_hex(0x1F2531)
#define COLOR_TEXT          lv_color_hex(0xE9ECF1)
#define COLOR_TEXT_DIM      lv_color_hex(0x6E7583)
#define COLOR_TEXT_OFF      lv_color_hex(0x4A505C)
#define COLOR_ACCENT_GREEN  lv_color_hex(0x22D3A0)
#define COLOR_ACCENT_BLUE   lv_color_hex(0x3AA0FF)
#define COLOR_PILL_BG       lv_color_hex(0x0E1117)
#define COLOR_PILL_ACT_BG   lv_color_hex(0x0B1C2E)
#define COLOR_PILL_BORDER   lv_color_hex(0x262C38)
#define COLOR_BAR_BG        lv_color_hex(0x1C222D)
#define COLOR_ALERT         lv_color_hex(0xFF5A4F)
#define COLOR_WARN          lv_color_hex(0xFFB020)

#define BATTERY_LOW_PCT     30      /* bar turns amber at or below this */

typedef struct {
    lv_obj_t *gear[DASH_GEAR_COUNT];
    lv_obj_t *mode[DASH_MODE_COUNT];
    lv_obj_t *speed;
    lv_obj_t *battery_bar;
    lv_obj_t *battery_pct;
    lv_obj_t *battery_flow;
    int battery_level;
    bool battery_critical;
    lv_obj_t *motor_temp;
    lv_obj_t *battery_temp;
    lv_obj_t *consumption;
    lv_obj_t *status;
} dashboard_t;

static dashboard_t s_ui;

static lv_obj_t *create_plain_container(lv_obj_t *parent)
{
    lv_obj_t *obj = lv_obj_create(parent);
    lv_obj_remove_style_all(obj);
    lv_obj_set_size(obj, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_remove_flag(obj, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    return obj;
}

static lv_obj_t *create_label(lv_obj_t *parent, const lv_font_t *font, lv_color_t color, const char *text)
{
    lv_obj_t *label = lv_label_create(parent);
    lv_obj_set_style_text_font(label, font, 0);
    lv_obj_set_style_text_color(label, color, 0);
    lv_label_set_text(label, text);
    return label;
}

static void create_top_bar(lv_obj_t *scr)
{
    /* Gear selector: P D R */
    static const char *gear_txt[DASH_GEAR_COUNT] = {"P", "D", "R"};
    lv_obj_t *gears = create_plain_container(scr);
    lv_obj_set_flex_flow(gears, LV_FLEX_FLOW_ROW);
    lv_obj_set_style_pad_column(gears, 18, 0);
    lv_obj_align(gears, LV_ALIGN_TOP_LEFT, 20, 12);
    for (int i = 0; i < DASH_GEAR_COUNT; i++) {
        s_ui.gear[i] = create_label(gears, &lv_font_montserrat_28, COLOR_TEXT_OFF, gear_txt[i]);
    }

    /* Drive mode pills: ECO / SPORT / SPORT+ */
    static const char *mode_txt[DASH_MODE_COUNT] = {"ECO", "SPORT", "SPORT+"};
    lv_obj_t *modes = create_plain_container(scr);
    lv_obj_set_flex_flow(modes, LV_FLEX_FLOW_ROW);
    lv_obj_set_style_pad_column(modes, 6, 0);
    lv_obj_align(modes, LV_ALIGN_TOP_RIGHT, -16, 16);
    for (int i = 0; i < DASH_MODE_COUNT; i++) {
        lv_obj_t *pill = create_plain_container(modes);
        lv_obj_set_style_pad_hor(pill, 9, 0);
        lv_obj_set_style_pad_ver(pill, 5, 0);
        lv_obj_set_style_radius(pill, 4, 0);
        lv_obj_set_style_border_width(pill, 1, 0);
        lv_obj_set_style_bg_opa(pill, LV_OPA_COVER, 0);
        create_label(pill, &lv_font_montserrat_14, COLOR_TEXT_DIM, mode_txt[i]);
        s_ui.mode[i] = pill;
    }
}

static void create_speed_area(lv_obj_t *scr)
{
    /* Speed number and "km/h" sit in a row, bottom aligned, centred as a group */
    lv_obj_t *row = create_plain_container(scr);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_END);
    lv_obj_set_style_pad_column(row, 6, 0);
    lv_obj_align(row, LV_ALIGN_TOP_MID, 0, 18);

    s_ui.speed = create_label(row, &font_speed_120, COLOR_TEXT, "0");

    lv_obj_t *unit = create_label(row, &lv_font_montserrat_16, COLOR_TEXT_DIM, "km/h");
    /* Lift the unit so both labels share the same baseline */
    lv_obj_set_style_translate_y(unit, -(font_speed_120.base_line - lv_font_montserrat_16.base_line), 0);

    /* Battery charge bar + percentage */
    s_ui.battery_bar = lv_bar_create(scr);
    lv_obj_set_size(s_ui.battery_bar, 240, 8);
    lv_obj_align(s_ui.battery_bar, LV_ALIGN_TOP_MID, 0, 152);
    lv_bar_set_range(s_ui.battery_bar, 0, 100);
    lv_obj_set_style_bg_color(s_ui.battery_bar, COLOR_BAR_BG, LV_PART_MAIN);
    lv_obj_set_style_bg_opa(s_ui.battery_bar, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_radius(s_ui.battery_bar, LV_RADIUS_CIRCLE, LV_PART_MAIN);
    lv_obj_set_style_bg_color(s_ui.battery_bar, COLOR_ACCENT_GREEN, LV_PART_INDICATOR);
    lv_obj_set_style_radius(s_ui.battery_bar, LV_RADIUS_CIRCLE, LV_PART_INDICATOR);
    lv_obj_set_style_anim_duration(s_ui.battery_bar, 400, LV_PART_MAIN);

    s_ui.battery_pct = create_label(scr, &lv_font_montserrat_16, COLOR_ACCENT_GREEN, "0%");
    lv_obj_align(s_ui.battery_pct, LV_ALIGN_TOP_MID, 0, 168);

    /* Battery current to the right of the bar: supplying or taking energy */
    s_ui.battery_flow = create_label(scr, &lv_font_montserrat_16, COLOR_WARN, "");
    lv_obj_align_to(s_ui.battery_flow, s_ui.battery_bar, LV_ALIGN_OUT_RIGHT_MID, 12, 0);
    lv_obj_add_flag(s_ui.battery_flow, LV_OBJ_FLAG_HIDDEN);

    /* Alert line in the gap above the cards, hidden while all is well */
    s_ui.status = create_label(scr, &lv_font_montserrat_14, COLOR_ALERT, "");
    lv_obj_set_style_text_letter_space(s_ui.status, 1, 0);
    lv_obj_align(s_ui.status, LV_ALIGN_TOP_MID, 0, 190);
    lv_obj_add_flag(s_ui.status, LV_OBJ_FLAG_HIDDEN);
}

static lv_obj_t *create_card(lv_obj_t *parent, const char *title, const char *unit, lv_obj_t **value_out)
{
    lv_obj_t *card = create_plain_container(parent);
    lv_obj_set_size(card, 146, 96);
    lv_obj_set_style_bg_color(card, COLOR_CARD_BG, 0);
    lv_obj_set_style_bg_opa(card, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(card, COLOR_CARD_BORDER, 0);
    lv_obj_set_style_border_width(card, 1, 0);
    lv_obj_set_style_radius(card, 8, 0);
    lv_obj_set_style_pad_ver(card, 10, 0);
    lv_obj_set_flex_flow(card, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(card, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_row(card, 6, 0);

    lv_obj_t *t = create_label(card, &lv_font_montserrat_12, COLOR_TEXT_DIM, title);
    lv_obj_set_style_text_letter_space(t, 1, 0);

    *value_out = create_label(card, &lv_font_montserrat_28, COLOR_TEXT, "--");

    if (unit) {
        lv_obj_t *u = create_label(card, &lv_font_montserrat_12, COLOR_TEXT_OFF, unit);
        lv_obj_set_style_pad_top(u, -4, 0);
    }
    return card;
}

static void create_cards(lv_obj_t *scr)
{
    lv_obj_t *row = create_plain_container(scr);
    lv_obj_set_width(row, lv_pct(100));
    lv_obj_set_style_pad_hor(row, 12, 0);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_align(row, LV_ALIGN_BOTTOM_MID, 0, -12);

    create_card(row, "MOTOR", NULL, &s_ui.motor_temp);
    create_card(row, "BATERIA", NULL, &s_ui.battery_temp);
    create_card(row, "CONSUMO", "kWh/100km", &s_ui.consumption);
}

void dashboard_create(lv_obj_t *scr)
{
    lv_obj_remove_flag(scr, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_style_bg_color(scr, COLOR_BG, 0);
    lv_obj_set_style_bg_opa(scr, LV_OPA_COVER, 0);

    create_top_bar(scr);
    create_speed_area(scr);
    create_cards(scr);

    dashboard_set_gear(DASH_GEAR_P);
    dashboard_set_mode(DASH_MODE_SPORT);
    dashboard_set_speed(0);
    dashboard_set_battery_pct(81);
    dashboard_set_motor_temp(54);
    dashboard_set_battery_temp(34);
    dashboard_set_consumption(179);
}

void dashboard_set_speed(int kmh)
{
    if (kmh == DASH_UNKNOWN) {
        lv_label_set_text(s_ui.speed, "--");
    } else {
        lv_label_set_text_fmt(s_ui.speed, "%d", kmh);
    }
}

/* Bar and label colour: red when critical, amber when low, green otherwise */
static void battery_colors(void)
{
    lv_color_t c = s_ui.battery_critical ? COLOR_ALERT
                 : (s_ui.battery_level != DASH_UNKNOWN && s_ui.battery_level <= BATTERY_LOW_PCT) ? COLOR_WARN
                 : COLOR_ACCENT_GREEN;

    lv_obj_set_style_bg_color(s_ui.battery_bar, c, LV_PART_INDICATOR);
    lv_obj_set_style_text_color(s_ui.battery_pct, c, 0);
}

void dashboard_set_battery(int pct, int volts_x10)
{
    s_ui.battery_level = pct;
    battery_colors();
    if (pct == DASH_UNKNOWN) {
        lv_obj_add_flag(s_ui.battery_bar, LV_OBJ_FLAG_HIDDEN);
    } else {
        lv_obj_remove_flag(s_ui.battery_bar, LV_OBJ_FLAG_HIDDEN);
        lv_bar_set_value(s_ui.battery_bar, pct, LV_ANIM_ON);
    }

    if (pct != DASH_UNKNOWN && volts_x10 != DASH_UNKNOWN) {
        lv_label_set_text_fmt(s_ui.battery_pct, "%d%%  %d.%d V", pct, volts_x10 / 10, volts_x10 % 10);
    } else if (volts_x10 != DASH_UNKNOWN) {
        lv_label_set_text_fmt(s_ui.battery_pct, "%d.%d V", volts_x10 / 10, volts_x10 % 10);
    } else if (pct != DASH_UNKNOWN) {
        lv_label_set_text_fmt(s_ui.battery_pct, "%d%%", pct);
    } else {
        lv_label_set_text(s_ui.battery_pct, "--");
    }
}

void dashboard_set_battery_pct(int pct)
{
    dashboard_set_battery(pct, DASH_UNKNOWN);
}

void dashboard_set_battery_critical(bool critical)
{
    s_ui.battery_critical = critical;
    battery_colors();
}

void dashboard_set_battery_current(int amps, int dir)
{
    if (amps == DASH_UNKNOWN || dir == 0) {
        lv_obj_add_flag(s_ui.battery_flow, LV_OBJ_FLAG_HIDDEN);
        return;
    }
    if (dir > 0) {
        lv_label_set_text_fmt(s_ui.battery_flow, LV_SYMBOL_DOWN " %d A", amps);   /* energy out */
        lv_obj_set_style_text_color(s_ui.battery_flow, COLOR_WARN, 0);
    } else {
        lv_label_set_text_fmt(s_ui.battery_flow, LV_SYMBOL_CHARGE " %d A", amps); /* energy in */
        lv_obj_set_style_text_color(s_ui.battery_flow, COLOR_ACCENT_GREEN, 0);
    }
    lv_obj_remove_flag(s_ui.battery_flow, LV_OBJ_FLAG_HIDDEN);
}

void dashboard_set_gear(dash_gear_t gear)
{
    for (int i = 0; i < DASH_GEAR_COUNT; i++) {
        lv_obj_set_style_text_color(s_ui.gear[i], i == gear ? COLOR_ACCENT_GREEN : COLOR_TEXT_OFF, 0);
    }
}

void dashboard_set_mode(dash_mode_t mode)
{
    for (int i = 0; i < DASH_MODE_COUNT; i++) {
        bool active = (i == mode);
        lv_obj_t *pill = s_ui.mode[i];
        lv_obj_set_style_bg_color(pill, active ? COLOR_PILL_ACT_BG : COLOR_PILL_BG, 0);
        lv_obj_set_style_border_color(pill, active ? COLOR_ACCENT_BLUE : COLOR_PILL_BORDER, 0);
        lv_obj_set_style_text_color(lv_obj_get_child(pill, 0), active ? COLOR_ACCENT_BLUE : COLOR_TEXT_DIM, 0);
    }
}

static void set_temp(lv_obj_t *label, int celsius)
{
    if (celsius == DASH_UNKNOWN) {
        lv_label_set_text(label, "--");
    } else {
        lv_label_set_text_fmt(label, "%d°C", celsius);
    }
}

void dashboard_set_motor_temp(int celsius)
{
    set_temp(s_ui.motor_temp, celsius);
}

void dashboard_set_battery_temp(int celsius)
{
    set_temp(s_ui.battery_temp, celsius);
}

void dashboard_set_consumption(int kwh_per_100km_x10)
{
    int v = kwh_per_100km_x10;

    if (v == DASH_UNKNOWN) {
        lv_label_set_text(s_ui.consumption, "--");
    } else {
        /* sign printed separately: -12 / 10 and -12 % 10 would give "-1.-2" */
        int a = v < 0 ? -v : v;
        lv_label_set_text_fmt(s_ui.consumption, "%s%d.%d", v < 0 ? "-" : "", a / 10, a % 10);
    }
}

static void status_opa_cb(void *obj, int32_t v)
{
    lv_obj_set_style_opa(obj, (lv_opa_t)v, 0);
}

void dashboard_set_status_blink(bool on)
{
    lv_anim_delete(s_ui.status, status_opa_cb);
    lv_obj_set_style_opa(s_ui.status, LV_OPA_COVER, 0);
    if (on) {
        lv_anim_t a;
        lv_anim_init(&a);
        lv_anim_set_var(&a, s_ui.status);
        lv_anim_set_exec_cb(&a, status_opa_cb);
        lv_anim_set_values(&a, LV_OPA_COVER, LV_OPA_20);
        lv_anim_set_duration(&a, 400);
        lv_anim_set_reverse_duration(&a, 400);
        lv_anim_set_repeat_count(&a, LV_ANIM_REPEAT_INFINITE);
        lv_anim_start(&a);
    }
}

void dashboard_set_status(const char *text)
{
    if (text == NULL || text[0] == '\0') {
        lv_obj_add_flag(s_ui.status, LV_OBJ_FLAG_HIDDEN);
    } else {
        lv_label_set_text(s_ui.status, text);
        lv_obj_remove_flag(s_ui.status, LV_OBJ_FLAG_HIDDEN);
    }
}

/* ------------------------------------------------------------------------- */
/* Demo: simulated drive cycle                                               */
/* ------------------------------------------------------------------------- */

#define DEMO_PERIOD_MS 50

typedef struct {
    uint32_t tick;
    float speed;
    int target;
    int shown_speed;
    float motor_temp;
    float battery_temp;
    float battery;
    int consumption;
    dash_gear_t gear;
    dash_mode_t mode;
} demo_state_t;

static demo_state_t s_demo;

static void demo_timer_cb(lv_timer_t *t)
{
    (void)t;
    demo_state_t *d = &s_demo;
    d->tick++;

    /* Park for 2 s, then drive */
    if (d->gear == DASH_GEAR_P && d->tick > 2000 / DEMO_PERIOD_MS) {
        d->gear = DASH_GEAR_D;
        dashboard_set_gear(d->gear);
    }

    /* Pick a new target speed every 4 s */
    if (d->gear == DASH_GEAR_D && d->tick % (4000 / DEMO_PERIOD_MS) == 0) {
        static const int max_speed[DASH_MODE_COUNT] = {90, 140, 190};
        d->target = (int)lv_rand(20, max_speed[d->mode]);
    }

    /* Change drive mode every 12 s */
    if (d->tick % (12000 / DEMO_PERIOD_MS) == 0) {
        d->mode = (d->mode + 1) % DASH_MODE_COUNT;
        dashboard_set_mode(d->mode);
    }

    /* Simple acceleration model, stronger in sportier modes */
    static const float accel[DASH_MODE_COUNT] = {0.5f, 0.9f, 1.4f};
    float diff = (float)d->target - d->speed;
    float step = diff * 0.05f;
    if (step > accel[d->mode]) {
        step = accel[d->mode];
    } else if (step < -1.2f) {
        step = -1.2f;
    }
    d->speed += step;
    if (d->speed < 0) {
        d->speed = 0;
    }

    int speed = (int)(d->speed + 0.5f);
    if (speed != d->shown_speed) {
        d->shown_speed = speed;
        dashboard_set_speed(speed);
    }

    /* Slow-changing values: update once per second */
    if (d->tick % (1000 / DEMO_PERIOD_MS) == 0) {
        float load = d->speed / 190.0f + (step > 0 ? step : 0) * 0.3f;
        d->motor_temp += ((40.0f + load * 45.0f) - d->motor_temp) * 0.08f;
        d->battery_temp += ((28.0f + load * 14.0f) - d->battery_temp) * 0.03f;
        d->battery -= 0.05f + load * 0.15f;
        if (d->battery < 15.0f) {
            d->battery = 95.0f;   /* "recharge" */
        }
        d->consumption = 120 + (int)(load * 110.0f) + (int)lv_rand(0, 8);

        dashboard_set_motor_temp((int)(d->motor_temp + 0.5f));
        dashboard_set_battery_temp((int)(d->battery_temp + 0.5f));
        dashboard_set_battery_pct((int)(d->battery + 0.5f));
        dashboard_set_consumption(d->consumption);
    }
}

void dashboard_start_demo(void)
{
    s_demo = (demo_state_t) {
        .speed = 0,
        .target = 110,
        .shown_speed = -1,
        .motor_temp = 54,
        .battery_temp = 34,
        .battery = 81,
        .consumption = 179,
        .gear = DASH_GEAR_P,
        .mode = DASH_MODE_SPORT,
    };
    dashboard_set_gear(s_demo.gear);
    dashboard_set_mode(s_demo.mode);
    lv_timer_create(demo_timer_cb, DEMO_PERIOD_MS, NULL);
}
