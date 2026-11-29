# Steering-wheel dashboard v2: FRDM-RW612 and the IRT wheel board

**Date:** 2026-10-11
**Branch:** `firmware/dev`
**Board:** NXP **FRDM-RW612** + **LCD-PAR-S035** (3.5" ST7796S, 480×320) on PMOD J7,
or the **IRT steering wheel board** (`hardware/steering_wheel`, RW612 + 4.0" MSP4031), §8
**Stack:** MCUXpresso SDK 26.09, FreeRTOS, LVGL 9.4, NXP Wi-Fi driver (WPL) + lwIP
**Stage:** a port of `wheel_firmware/v1` (ESP32-C6). It builds in all three
modes (access point, station, demo) with no warnings, but it **has not run on
the hardware yet**, on either board.

The screen, the telemetry it reads and the maths are the same as v1, so
`wheel_firmware/v1/README.md` §1 (what it shows) and §6 (where each value
comes from) apply unchanged. This file covers what is different on the RW612.

The project still carries its SDK name, `frdmrw612_lvgl_guider`: it started as
the SDK's `lvgl_guider` example. The GUI Guider demo files are gone, and the
binary is still called `frdmrw612_lvgl_guider.bin`.

---

## 1. Hardware

| Part | Setting |
|---|---|
| LCD-PAR-S035 | switch **SW1 = 111** (SPI mode), plugged into **PMOD J7** |
| USB | micro-USB to **J10** (MCU-Link): power, flashing and the debug console |
| Console | `/dev/ttyACMx`, 115200 8N1 |

The SDK's own display code drives the panel (`display_support.c` and
`lvgl_support.c` for RW61x: the LCDIC in 4-wire SPI mode, with DMA), so there
is no panel driver in this project, and no orientation, colour order or
byte-order settings to get right. The panel's GT911 touch controller is not
used, as in v1. The SDK code doesn't switch the backlight, so it is on from
power-up (v1 keeps it off until the first frame is drawn).

## 2. Build and flash

**VS Code (MCUXpresso extension):** import the folder, pick the `flash_debug`
preset, Build, then Flash or Debug (LinkServer).

**Command line** (the tool paths as for the i.MX93 builds; the build directory
`flash_debug/` is created inside the project):

```bash
export PATH="$HOME/.mcuxpressotools/ninja-1.13.2:$HOME/.mcuxpressotools/cmake-3.30.0-linux-x86_64/bin:$HOME/.mcuxpressotools/.mcux-venv-3.12/bin:/usr/local/LinkServer:$PATH"
export ARMGCC_DIR=/usr/local/mcuxpressoide-25.6.136/ide/tools
cd firmware/wheel_firmware/v2
cmake --preset flash_debug               # once, or after editing prj.conf / Kconfig.wheel
cmake --build flash_debug                # -> flash_debug/frdmrw612_lvgl_guider.elf / .bin
cmake --build flash_debug --target flash # LinkServer through J10 (not tried yet: no board here)
```

The Wi-Fi radio firmware is linked into the image ("monolithic"), so that one
flash is everything. (The SDK's simpler Wi-Fi examples instead expect it
written separately to 0x08400000.)

Size, `flash_debug`: 1.14 MB of the 2 MB code region (the radio firmware is
about 350 KB of that), 772 KB of the 1164 KB of RAM.

## 3. Settings (Kconfig)

The same settings as v1's menuconfig, with the same names (`Kconfig.wheel`),
under **Wheel link (telemetry from the i.MX93)**:

```bash
cmake --build flash_debug --target menuconfig   # or guiconfig
```

| Wi-Fi role | Set | Notes |
|---|---|---|
| **Create the network** (default) | access point `IRT-WHEEL` / `change-me-1234`, channel 6, address 192.168.4.1 | the same as the ESP32-C6 wheel, so `ecu_firmware/wheel_link` works unchanged |
| **Join an existing network** | network name and password | WPA2 or open; 2.4 or 5 GHz |

Also there: gearing and wheel size, the battery voltages, and "Demo animation
instead of live data", as in v1.

A menuconfig change lives in `flash_debug/.config` only, and is lost when the
build directory is recreated (`cmake --preset` on a fresh folder, or a "clean
reconfigure" in VS Code). To keep a setting, put it in `prj.conf` as well,
e.g. `CONFIG_WHEEL_WIFI_STA=y`. **But not a network password:** `prj.conf` is
committed.

If an ESP32-C6 wheel is also powered, don't run both as access points: they
would both be `IRT-WHEEL`. Put one of them in station mode on the other's
network.

## 4. Layout

```
v2/
├── main.c                    board, LVGL task, builds the dashboard, starts the link
├── dashboard_ui.{c,h}        the GUI          ┐
├── wheel_calc.{c,h}          the maths        ├ identical to wheel_firmware/v1/main/
├── fonts/font_speed_120.c    speed digits     ┘ (dashboard_ui.h: one comment differs)
├── wheel_link.{c,h}          Wi-Fi (WPL), UDP receiver, dashboard refresh: v1's, ported
├── Kconfig.wheel             the "Wheel link" settings
├── prj.conf                  LVGL fonts/widgets, Wi-Fi components
├── wifi/                     lwIP and Wi-Fi driver config, from SDK wifi_ipv4_ipv6_echo
├── frdmrw612/                board files (SDK) + prj.conf (Wi-Fi, FreeRTOS sizes)
│   └── linker/RW610_flash.ld the SDK's Wi-Fi linker script (radio shared memory)
├── frdmrw612_lvgl_examples/  pins (SDK) and hardware_init.c (SDK + the Wi-Fi clocks)
└── lvgl_examples/            SDK LVGL helpers (idle-time measurement)
```

`pmac_telem.h` is compiled straight from `../../ecu_firmware/vtx/mavlink_vtx/comms/`, as in v1.

The GUI and maths files are copies of v1's, not shared, so each project
builds on its own. A change in one should go into the other:

```bash
cd firmware
for f in wheel_calc.c wheel_calc.h dashboard_ui.c fonts/font_speed_120.c; do
    cmp wheel_firmware/v1/main/$f wheel_firmware/v2/$f
done
```

`wheel_firmware/v1/test_host` tests `wheel_calc.c`, and so covers this copy too.

## 5. What differs from v1

| | ESP32-C6 (v1) | FRDM-RW612 (here) |
|---|---|---|
| Display | own ST7796 `esp_lcd` driver, SPI 40 MHz | SDK driver, LCDIC + DMA |
| LVGL locking | `esp_lvgl_port` task + lock | one LVGL task; everything UI runs in its timers |
| Wi-Fi | `esp_wifi` + events | NXP WPL (`components/edgefast_wifi`) |
| Station reconnect | on every disconnect event | the driver retries 5 times, then a 1 s supervisor in `wheel_link.c` joins again, for as long as it takes |
| Power save | `WIFI_PS_NONE` | `CONFIG_WIFI_AUTO_POWER_SAVE 0` in `wifi/wifi_config.h` (the SDK default is on) |
| Clock for LVGL | `esp_timer` | FreeRTOS ticks (`lv_tick_set_cb`); the tick hook belongs to the Wi-Fi driver |
| Logs | `idf.py monitor` | serial console: `wheel_link: access point "IRT-WHEEL" (192.168.4.1)`, `telemetry from <ip>` |

## 6. Testing without the car

As with v1: put a laptop on the wheel's network and run
`python3 ecu_firmware/wheel_link/wheel_sim.py` for a 30 s drive cycle, or set
"Demo animation" in Kconfig for the stand-alone animation (Wi-Fi off).

## 7. Not done / to check on the board

- Run it: display, Wi-Fi start-up and the access point, then the i.MX93's
  broadcasts arriving (the console says `telemetry from <ip>`).
- The station mode's rejoin after the hotspot disappears and comes back.
- IAR and MDK project settings (the SDK's `example.yml` still lists them):
  only the GCC build was changed and checked.

## 8. The IRT steering wheel board

The team's own board (`hardware/steering_wheel`) carries the same RW612, flash,
crystals, console UART, SWD and LCD pins as the FRDM-RW612, so the SDK's board
files serve both. It differs in four things, all handled in `wheel_board.c`
when the build is made for it:

| On the board | Pin | What the firmware does |
|---|---|---|
| Soft power latch: the power button only starts the board | GPIO59 `PWR_HOLD` | driven high first thing after reset, before the clocks, so the board stays on when the button is released |
| The display runs from a switched 5 V rail | GPIO58 `BOOST_EN` | switched on, then a 50 ms wait, before the LCD pins are driven |
| Backlight with a pull-down | GPIO1 `LCD_BL_PWM` | switched on after the first frame is drawn |
| Panel is the LCDwiki MSP4031, not NXP's LCD-PAR-S035 | - | after the SDK's own panel set-up, the registers, orientation and inversion are written again with v1's values for this panel |

Build it with the `wheel_flash_debug` / `wheel_flash_release` presets, or on the
command line with one more option:

```bash
cmake --preset wheel_flash_debug
cmake --build wheel_flash_debug
# without presets: add -DWHEEL_BOARD=irt to the cmake command of section 2
```

`-DWHEEL_BOARD=irt` adds `wheel_board.conf` to the Kconfig input, which sets
`CONFIG_WHEEL_BOARD_IRT`. "Turn the picture 180 degrees" in the **Wheel board**
menu is there for a panel mounted the other way up.

Flash and debug through the 10-pin SWD header (J201); the console is on the
3-pin UART header (J202), 115200 8N1. Hold the power button until the screen
lights up.

Not done for this board:

- **It has not run**: the board has not been built yet. The FRDM-RW612 build
  and this one both compile without warnings; nothing more is known.
- **Switching off.** `wheel_board_power_off()` releases the latch, but nothing
  calls it. The power button cannot be used for it on this board revision: it
  pulls the same node the latch transistor holds low, so `PWR_BTN` (GPIO60)
  reads "pressed" for as long as the firmware keeps the board on.
- **Charge state.** After the 4-layer pin swap `MCU_CHG_STAT_N` is on GPIO45,
  which the SDK's LCD pin set-up (`IO_MUX_LCD_SPI`) claims as the panel's TE
  input. The firmware does not use TE, so nothing clashes, but reading the pin
  needs the LCD pins muxed one by one.
- Fuel gauge, the eight buttons on the I/O expander, the encoders, the LED
  strip and touch: no code yet.
- Wi-Fi uses the SDK's FRDM-RW612 radio settings. The RF section follows the
  FRDM layout but ends in a U.FL connector, so range has to be measured.
