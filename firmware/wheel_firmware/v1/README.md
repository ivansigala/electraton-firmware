# Steering-wheel dashboard v1 — LVGL on ESP32-C6

**Date:** 2026-10-10
**Branch:** `firmware/dev`
**Board:** UNIT Electronics **Pulsar ESP32-C6** + 4.0" **ST7796S** SPI display
(LCDwiki MSP4030/MSP4031, 320×480 panel used as 480×320 landscape)
**Stack:** ESP-IDF v6.1, LVGL 9.4, `esp_lvgl_port` 2.9
**Stage:** live data over Wi-Fi from the i.MX93 (§6). **On the hardware since
2026-11-11.** Checked from the logs: the `IRT-WHEEL` access point comes up, the
car's i.MX93 joins it by itself and the telemetry arrives. It also ran a 60 s
simulated drive (`pmac_can_sim.py`, §6) without a reset, inside the metal
enclosure too. Only looking at the screen during the drive shows whether the
values are right. The maths is host-tested.

This project started from ESP-IDF's `hello_world` example (`~/hello_world`). It
was renamed to `wheel_dashboard`, so the build produces
`build/wheel_dashboard.bin`, and `hello_world_main.c` is now `main/main.c`.

---

## 1. What it shows

```
 +------------------------------------------------------+
 | P D R                             [ECO][SPORT][SPORT+]|
 |                    110 km/h                          |
 |              [=============      ]                   |
 |                     81%                              |
 |  [ MOTOR  ]     [ BATERIA ]     [ CONSUMO ]          |
 |  [ 54°C   ]     [ 34°C    ]     [ 17.9    ]          |
 +------------------------------------------------------+
```

| Element | Setter | Unit |
|---|---|---|
| Gear P / D / R | `dashboard_set_gear(dash_gear_t)` | — |
| Drive mode ECO / SPORT / SPORT+ | `dashboard_set_mode(dash_mode_t)` | — |
| Speed (120 px digits) | `dashboard_set_speed(int)` | km/h |
| Battery bar + percentage | `dashboard_set_battery_pct(int)` | % |
| MOTOR card | `dashboard_set_motor_temp(int)` | °C |
| BATERIA card | `dashboard_set_battery_temp(int)` | °C |
| CONSUMO card | `dashboard_set_consumption(int)` | tenths of kWh/100 km (`179` shows `17.9`) |

By default the screen shows live motor-controller data sent by the i.MX93
over Wi-Fi (§6). The original demo is still there: menuconfig → Wheel link →
"Demo animation instead of live data" runs `dashboard_start_demo()`, a 50 ms
LVGL timer with a fake drive cycle, and leaves Wi-Fi off.

`DASH_UNKNOWN` passed to a numeric setter shows `--`. `DASH_GEAR_NONE` and
`DASH_MODE_NONE` light nothing. `dashboard_set_battery(pct, volts_x10)` shows
the voltage next to the % (or alone), and `dashboard_set_status()` shows an
alert line above the cards.

The display's capacitive touch controller (FT6336U) is not used.

## 2. Wiring

| Display pin | Pulsar C6 | GPIO |
|---|---|---|
| VCC | 3V3 | – |
| GND | GND | – |
| LCD_CS | D10 | 18 |
| LCD_RST | D7 | 21 |
| LCD_RS (DC) | D6 | 20 |
| SDI (MOSI) | D11 | 7 |
| SCK | D13 | 6 |
| LED (backlight) | D5 | 19 |
| SDO (MISO) | n.c. | – |
| CTP_\*, SD_CS | n.c. | – |

The display uses SPI2 (FSPI) at 40 MHz, write-only. The backlight stays off
until 100 ms after the UI is built, which gives LVGL time to draw the first
frame, so the panel's power-on garbage is never visible.

## 3. Build and flash

ESP-IDF v6.1 is installed under `~/.espressif`:

```bash
source ~/.espressif/tools/activate_idf_v6.1.sh
cd firmware/wheel_firmware/v1
idf.py menuconfig                     # optional: Wheel link -> Wi-Fi role, gearing, wheel size (§6)
idf.py build                          # target esp32c6 comes from sdkconfig.defaults
idf.py -p /dev/ttyACM0 flash monitor  # Ctrl-] leaves the monitor
```

The Pulsar's USB-C port is the ESP32-C6's own USB serial/JTAG. It shows up as
`/dev/ttyACMx` (`ls /dev/serial/by-id/` lists it as `usb-Espressif_USB_JTAG...`).
If the NXP board's debug cable is also plugged in, that one takes `ttyACM0`/`1`.
If flashing can't connect, hold **BOOT**, tap **RESET**, release BOOT, and
flash again.

A password for "join an existing network" ends up in `sdkconfig`, which is
not committed, so it stays out of git. The access point's own password is the
Kconfig default, `change-me-1234`; change it in menuconfig if you like.

On the first build the component manager downloads LVGL and `esp_lvgl_port`
into `managed_components/`. `dependencies.lock` pins the versions.

| File | Committed? | Why |
|---|---|---|
| `sdkconfig.defaults` | yes | the configuration source: target, 4 MB flash, large app partition, `-O2`, LVGL fonts and memory |
| `dependencies.lock` | yes | pins LVGL 9.4.0 and `esp_lvgl_port` 2.9.0 |
| `sdkconfig` | no | generated from `sdkconfig.defaults` on the first build |
| `build/`, `managed_components/` | no | build output and downloaded components, ~380 MB |

If you change something in `idf.py menuconfig`, copy the setting into
`sdkconfig.defaults` as well. Otherwise the change is lost, because
`sdkconfig` is not committed.

Size: the app is 1.37 MB with Wi-Fi, 89% of the 1.5 MB app partition (11%
free). If it outgrows that, switch to a custom partition table: the flash is
4 MB.

## 4. Layout

```
v1/
├── CMakeLists.txt            project(wheel_dashboard), MINIMAL_BUILD
├── sdkconfig.defaults        target + LVGL configuration
├── dependencies.lock         pinned component versions
├── main/
│   ├── main.c                pins, SPI bus, panel init, LVGL port, starts the UI
│   ├── lcd_st7796.{c,h}      small esp_lcd driver for the ST7796S
│   ├── dashboard_ui.{c,h}    the GUI, dashboard_set_*() setters, demo timer
│   ├── wheel_link.{c,h}      Wi-Fi, UDP telemetry receiver, live dashboard updates
│   ├── wheel_calc.{c,h}      speed from rpm, consumption, battery % (no ESP-IDF)
│   ├── Kconfig.projbuild     menuconfig "Wheel link": Wi-Fi, gearing, wheel size
│   ├── fonts/font_speed_120.c  120 px Montserrat digits for the speed
│   └── idf_component.yml     LVGL + esp_lvgl_port dependencies
├── test_host/                host test of wheel_calc.c and the message format
└── tools/
    ├── gen_lv_font.py        TTF → LVGL C font converter
    └── fonts/Montserrat-Medium.ttf
```

Why there is a custom display driver: Espressif's `esp_lcd_st7796` component
does not list the ESP32-C6 as a supported target. `lcd_st7796.c` uses the init
sequence LCDwiki ships for this module (TFT_eSPI's `ST7796_Init.h`). MADCTL and
COLMOD are set from the panel config instead of being hard-coded.

Why there is a custom font: LVGL's built-in Montserrat stops at 48 px. To
regenerate the speed digits, or to add characters, run:

```bash
pip install pillow
python3 tools/gen_lv_font.py --ttf tools/fonts/Montserrat-Medium.ttf \
    --size 120 --chars "0123456789-" --name font_speed_120 \
    --out main/fonts/font_speed_120.c
```

## 5. Display settings

Every setting is a `#define` at the top of `main/main.c`:

| Symptom | Change |
|---|---|
| Colours look like a negative | `LCD_INVERT_COLOR 1` (IPS variants) |
| Red and blue swapped | `LCD_BGR_ORDER 0` |
| Image upside down | `LCD_MIRROR_X 1` and `LCD_MIRROR_Y 1` |
| Noise or garbage on screen | `LCD_PIXEL_CLOCK_HZ` down to 20–26 MHz, or shorter wires |
| Backlight wired straight to 3V3 | `LCD_PIN_BL GPIO_NUM_NC` |

`swap_bytes` is on in the LVGL port because the ST7796 expects big-endian
RGB565. Turning it off produces wrong colours in a way that looks like a
colour-order problem, but changing the BGR setting will not fix it.

## 6. Live data from the car (Wi-Fi)

```
PMAC ─CAN─▶ i.MX93: can2wheel ─UDP broadcast, port 4210─▶ Wi-Fi ─▶ this wheel
```

The i.MX93 decodes the motor controller from CAN and broadcasts each
`pmac_telem_t` (`ecu_firmware/vtx/mavlink_vtx/comms/pmac_telem.h`, 52 bytes)
as one UDP datagram, 20 times a second. The program, its boot service and how
to install them are in `ecu_firmware/wheel_link/`. `main/wheel_link.c`
receives the datagrams and keeps the latest valid one. An LVGL timer turns it
into screen values ten times a second, so the network task never touches the
UI. The header is compiled straight from the ECU tree (`PRIV_INCLUDE_DIRS` in
`main/CMakeLists.txt`), so a change to the message breaks this build instead
of misreading data.

### Network

menuconfig → **Wheel link (telemetry from the i.MX93)**:

| Wi-Fi role | Use when | Set |
|---|---|---|
| **Create the network** (default) | the car on its own, with no phone | access point `IRT-WHEEL` / `change-me-1234`; the i.MX93 joins it once (`wheel_link/README.md`) |
| **Join an existing network** | the bench, with the i.MX93 already on e.g. a phone hotspot (2.4 GHz only) | network name and password |

The i.MX93 broadcasts, so neither side needs the other's address. Both just
have to be on the same network.

### What each field shows

| Field | Source | Notes |
|---|---|---|
| Speed | motor rpm (PMAC 606Ch) | `rpm × 14/41 × π × 11 in`, i.e. **0.01798 km/h per motor rpm**: 3336 rpm = 60 km/h, 5000 rpm = 90 km/h. Shown without sign. |
| P / D / R | controller state + rpm sign | P: controller not Operational. R: motor below −30 rpm. D otherwise. Nothing lit without data. |
| Battery bar | resting DC-link voltage (`CAP_V`) | **estimate**: linear from 46.0 V = 0 % to 54.6 V = 100 % (a 13-cell lithium pack; both in menuconfig). Updates only after the current has stayed under 3 A for 3 s (stopped, coasting), because the voltage sags under load and rises in regen; holds otherwise. Green, amber at 30 % or less, red when critical. |
| Battery current | `BATT_A` | right of the bar: amber ▼ and amps while the battery supplies energy, green ⚡ while it takes energy back (regen); hidden at rest |
| MOTOR | motor temperature | |
| BATERIA | — | no battery temperature on the CAN bus: `--` |
| CONSUMO | `CAP_V × BATT_A` over distance | last ~10 s of driving; `--` below ~2 km/h; negative while regenerating |
| ECO / SPORT / SPORT+ | — | no source: nothing lit |
| Alert line | link, controller, battery | `SIN WIFI`, `SIN DATOS` (nothing for 1 s), `FALLA <Sevcon fault id>`, `⚠ BATERIA CRITICA` blinking at 10 % or less (clears at 13 %), in that order |

Gearing and wheel size are menuconfig settings too: 14 and 41 teeth, 110 =
11.0 in.

### Testing without the car

```bash
make -C test_host                          # host test: speed, consumption, % and the 52-byte format
python3 ../../ecu_firmware/wheel_link/wheel_sim.py   # laptop on the same network as the wheel:
                                           # 30 s drive cycle up to ~90 km/h
```

The whole chain, with the car's i.MX93 but without the motor controller: on
the i.MX93, `python3 /home/root/irt/wheel_link/pmac_can_sim.py --bench` plays
the PMAC on its `can0` for a 60 s drive cycle. That covers 0 to 90 km/h,
battery current both ways, a fault and gear P. `can2wheel` decodes it and
sends it here exactly as in the car. The phases, what the screen should show
and the measured Wi-Fi link (also through the metal enclosure) are in
`ecu_firmware/wheel_link/README.md`.

`idf.py monitor` logs the Wi-Fi connection, the IP address, every station that
joins (`station <mac> joined`, then the DHCP address it got) and
`telemetry from <ip>` when the first datagram arrives. After that it stays
quiet, so a silent monitor while data flows is normal. A crash or watchdog
reset prints a new boot log.

### Open questions for the team

- Battery: its real full voltage (54.6 V is assumed), and whether a BMS will
  provide charge and temperature. A voltage-based % is non-linear for lithium
  cells and goes stale during long stretches without coasting.
- Whether P/D/R should come from the controller's forward/reverse inputs (in
  TPDO5's DIN field) rather than being guessed from rpm.
- What ECO / SPORT / SPORT+ should mean, if anything.
- Whether the wheel needs inputs (buttons, paddles). Nothing is wired for them
  yet, and the touch controller isn't used.
