# Car boards

Electronics that replace the development board and the motor controller supplier's
distributor box in the car. The folder mirrors the working area the boards are designed
in; a board is worked on and checked there and then copied here.

| Folder | What it is | State |
|---|---|---|
| `ecu/baseboard/` | The vehicle computer (VCU): a base board for the system-on-module of NXP's i.MX 93 EVK. Two CAN buses (the motor controller's one isolated), VE.Direct to the battery monitor, isolated inputs for the battery management system, I2S amplifier for the mandatory sound, IMU, barometer, magnetometer, connector for a GNSS and compass module, Wi-Fi card, two Ethernet ports, microSD, RTC, LVDS | specification approved; schematic complete; layout on 8 layers in progress (the board file here is the unrouted starting board) |

Three facts bind every board here: the traction pack may power nothing but the motor
drive; the negative of the 12 V system is the chassis while the traction pack stays
isolated from it; and the motor controller's CAN bus is referenced to the pack's
negative, so every link to it crosses an isolation barrier.

Datasheets and the vendor's design files are not kept in this repository. The notes hold
the facts read from them, with the document, revision and page.
