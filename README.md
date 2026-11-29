# Electratón 2026: Vehicle Electronics Firmware and Steering Wheel Board

My embedded work for **Be Key ITESO Racing Team**, the team of ITESO in the Mexican **Electratón** championship for electric race cars. It covers the car's on-board computer (an NXP FRDM-i.MX93 running Linux on its Cortex-A55 cores and FreeRTOS firmware on its Cortex-M33), the telemetry link to the pits, the steering wheel dashboard, and the steering wheel circuit board.

This repository holds the parts I wrote, published with the team's permission. The commits up to October 2026 are my commits from the team's private repository, limited to these folders.

**Hardware:** NXP FRDM-i.MX93, ESP32-C6, NXP FRDM-RW612, custom RW612 board  
**Software:** C on Linux (SocketCAN, ALSA, RPMsg), FreeRTOS on the Cortex-M33, ESP-IDF, LVGL, Python tools  
**Board design:** KiCad 10, generated from Python

---

## System Overview

```mermaid
graph LR
    PMAC[Motor controller<br/>CANopen] -->|CAN| A55

    subgraph IMX[FRDM-i.MX93]
        A55[Linux on the Cortex-A55<br/>speaker, canlog,<br/>can2wheel, can2m33]
        M33[Firmware on the Cortex-M33<br/>IMU, GPS, barometer,<br/>attitude and position filter]
        A55 -->|RPMsg| M33
    end

    A55 -->|audio| SPK[Speaker<br/>engine sound]
    A55 -->|UDP over Wi-Fi| WHEEL[Steering wheel dashboard<br/>ESP32-C6 or RW612, LVGL]
    M33 -->|MAVLink over UART| VTX[Video transmitter<br/>radio link]
    VTX -->|radio| GS[Ground station<br/>Python dashboard]
```

The motor controller publishes speed, torque, temperatures and voltages on the CAN bus. On the i.MX93, Linux programs read that bus: one turns it into an engine sound, one logs every frame, one sends the values to the steering wheel over Wi-Fi, and one passes them to the Cortex-M33. The M33 firmware reads its own sensors, estimates attitude and position, and sends everything to the pits as MAVLink through the car's video transmitter.

---

## What Is in This Repository

| Where | What it is | State |
|-------|------------|-------|
| `firmware/ecu_firmware/speaker/` | Engine sound for an electric drivetrain: reads the motor controller over SocketCAN and plays a crossfaded, pitch-corrected sample bank through ALSA. `drive_kbd` runs it on a PC with the keyboard as throttle. | The sample bank is not part of this repository |
| `firmware/ecu_firmware/canlog/` | Logs every CAN frame to the board's storage from boot to power-off, as a systemd service, with a script that pulls and decodes the logs on a laptop | |
| `firmware/ecu_firmware/wheel_link/` | `can2wheel` broadcasts the decoded motor data over UDP to the steering wheel; scripts set up the Wi-Fi link on the i.MX93; a simulator stands in for the motor controller on the bench | |
| `firmware/ecu_firmware/vtx/can2m33/` | Sends the decoded motor data from Linux to the Cortex-M33 over RPMsg | |
| `firmware/ecu_firmware/vtx/mavlink_vtx/` | Cortex-M33 firmware (MCUXpresso SDK, FreeRTOS): GPIO, I2C, SPI, UART and timer drivers with DMA, drivers for the ICM-42686-P IMU, u-blox M10 GPS, BMP581 barometer and BMM350 magnetometer, an attitude filter, a GPS/IMU position filter, and a minimal MAVLink implementation | Telemetry works end to end over the radio link. The magnetometer does not answer on this board. The position filter is implemented and simulated; its tests on the car are still open |
| `firmware/ecu_firmware/vtx/mavlink_vtx/tools/` | Ground station in Python: MAVLink decoder, live dashboard, magnetometer calibration | |
| `firmware/ecu_firmware/DEVICETREE.md` | How the Linux device tree hands UARTs, SPI, I2C and GPIO of the 40-pin header to the Cortex-M33 | Both device trees build and were checked against the stock one |
| `firmware/ecu_firmware/imx93_setup.sh` | Installs all the i.MX93 programs on the board over SSH or USB networking and builds them there | |
| `firmware/ecu_firmware/rust/` | Port of the i.MX93 CAN programs to Rust, in progress. The `pmac` crate decodes the motor controller's frames and builds the telemetry message for the steering wheel, with no standard library, heap or `unsafe`. A differential test replays a CAN log through it and through the C decoder and compares the two outputs | Milestone 1 of 7 (`PLAN.md`): the crate and its tests. The program that reads the bus is not written yet |
| `firmware/wheel_firmware/v1/` | Steering wheel dashboard on an ESP32-C6 with a 4" ST7796S display: ESP-IDF, LVGL, Wi-Fi access point, host-side unit tests of the speed and gear maths | Running on the hardware since November 2026 |
| `firmware/wheel_firmware/v2/` | Second version of the dashboard on the RW612 (MCUXpresso SDK, FreeRTOS, LVGL, lwIP). One source builds for the NXP FRDM-RW612 and for the steering wheel board below | Builds for both boards; has not run on either yet |
| `hardware/steering_wheel/` | The steering wheel controller board: RW612 Wi-Fi MCU, display and touch connector, battery charger and fuel gauge, connectors for encoders and buttons. Four layers, generated from Python (SKiDL schematic, scripted layout) | Design-rule and electrical checks pass; order files in `fab/` |

Each folder has its own README or status document with the details: wiring, build commands, measurements and what is still open.

### Left Out on Purpose

- The engine sound samples used by `speaker`.
- The schematic of the sensor expansion board the Cortex-M33 firmware was brought up on, and NXP's design files for the FRDM boards. Some documents still mention them by file name.

---

## Building

Every part builds on its own; the commands are in each folder's README. In short:

| Part | Toolchain |
|------|-----------|
| Linux programs (`speaker`, `canlog`, `wheel_link`, `can2m33`) | `gcc` on the board or on a PC; `speaker` needs `libasound2-dev` |
| `mavlink_vtx`, `wheel_firmware/v2` | MCUXpresso SDK 26.09 with ARM GCC and CMake |
| `wheel_firmware/v1` | ESP-IDF v6.1 |
| Host tests (`nav/test`, `wheel_firmware/v1/test_host`) | `make` with the PC's `gcc` |
| Rust port (`ecu_firmware/rust`) | Rust stable; `cargo test` runs on a PC |
| Steering wheel board | KiCad 10; Python with SKiDL to regenerate the schematic |

---

## License

MIT License, copyright ElectratonITESO, see `LICENSE`. Files that come from the NXP MCUXpresso SDK, ESP-IDF, LVGL and KiCad's libraries keep their own notices.

## Author

Diego Iván Sigala Sánchez, for Be Key ITESO Racing Team
