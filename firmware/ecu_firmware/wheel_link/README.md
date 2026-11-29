# wheel_link: motor controller data from the i.MX93 to the steering wheel

Sends the PMAC motor controller data from the i.MX93 to the steering-wheel
dashboard (ESP32-C6, `wheel_firmware/v1`) over Wi-Fi.

```
can0 ─▶ can2wheel (A55, Linux) ─▶ UDP broadcast, port 4210 ─▶ Wi-Fi ─▶ wheel (ESP32-C6)
        speaker/pmac.c decode      one pmac_telem_t per datagram       speed, gear, temps…
```

The message is `pmac_telem_t` from `vtx/mavlink_vtx/comms/pmac_telem.h`, the
same one `can2m33` sends to the M33. It's 52 bytes: a header and nine values in
engineering units. The wheel turns motor rpm into road speed itself, so the
gearing and wheel size live only in the wheel firmware.

The message is broadcast (to `255.255.255.255`), so neither side needs the
other's IP address. It works whether the board and the wheel are on the same
existing network (for example the phone hotspot) or the board joins the
wheel's own access point. `can2wheel` only reads `can0`, so it runs alongside
`speaker` and `can2m33`.

## Files

| File | Where it runs | Role |
|---|---|---|
| `can2wheel.c` | i.MX93 | the daemon |
| `irt-wheel.service` | i.MX93 | starts it at boot |
| `imx93_wifi.sh` | laptop | puts the board on the wheel's Wi-Fi for good, over the serial console |
| `irt-wifi.sh`, `irt-wifi.service` | i.MX93 | installed by `imx93_wifi.sh`: joins the network at every boot |
| `wheel_sim.py` | laptop | fake telemetry, to test the wheel without the i.MX93 |
| `pmac_can_sim.py` | i.MX93 | fake motor controller on `can0`, to test the whole car board (wheel, speaker, logger) without the PMAC |
| `pmac.c`, `can_setup.c` | `../speaker/` | CAN decoder and interface setup, shared with the speaker |
| `pmac_telem.h` | `../vtx/mavlink_vtx/comms/` | the message, shared with the M33 and the wheel |

## Install on the board

It's the `wheel` part of `imx93_setup.sh`. For the car's board (engine sound,
wheel, CAN logger, no M33), from `firmware/ecu_firmware/`:

```bash
./imx93_setup.sh ssh <board-ip> --only speaker,wheel,canlog --services
```

Everything goes into `/home/root/irt/wheel_link` and is built there with the
board's gcc (no ALSA needed). It doesn't depend on anything else being on the
board. By hand, from `firmware/ecu_firmware/` on the laptop, with the board
reachable over ssh:

```bash
B=root@<board-ip>
ssh $B mkdir -p /home/root/irt/wheel_link
scp wheel_link/can2wheel.c wheel_link/irt-wheel.service \
    speaker/pmac.c speaker/pmac.h speaker/can_setup.c speaker/can_setup.h \
    vtx/mavlink_vtx/comms/pmac_telem.h $B:/home/root/irt/wheel_link/
ssh $B 'cd /home/root/irt/wheel_link &&
        gcc -O2 -Wall -Wextra -I. -o can2wheel can2wheel.c pmac.c can_setup.c &&
        cp irt-wheel.service /etc/systemd/system/ &&
        systemctl daemon-reload && systemctl enable --now irt-wheel'
```

Check it:

```bash
ssh $B 'systemctl is-active irt-wheel; journalctl -u irt-wheel -b -o cat | tail -3'
ssh $B 'systemctl stop irt-wheel; /home/root/irt/wheel_link/can2wheel -v'   # live view, Ctrl-C, then: systemctl start irt-wheel
```

`-v` prints `SEND` while datagrams go out, and `----` while there's no network.
`can2wheel` brings `can0` up at 500 kbit/s if it's down, and runs alongside
`irt-speaker`.

Options: `-r <hz>` (default 20), `-d <ip>` (send to one address instead of
broadcasting), `-I <if>` (send only through, e.g., `mlan0`), `-p <port>`, `-n
<node>`, and `-b`, `--can-reset`, `--no-can-setup` as in `speaker`.

## Networks

Both ends must be on the same network. By default the wheel creates
`IRT-WHEEL` (password `change-me-1234`), and the board joins it.

connman doesn't manage Wi-Fi on this board image ("wifi is not available").
Wi-Fi is the NXP way: `moal` driver, `wpa_supplicant`, `udhcpc`. Brought up by
hand, it's gone after a reboot. `imx93_wifi.sh` installs those steps as a boot
service, typing everything into the board's Linux console over the debug
USB-C port, so no network is needed to set up the network:

```bash
./imx93_wifi.sh                  # IRT-WHEEL first; this PC's current Wi-Fi as a fallback
./imx93_wifi.sh --no-fallback    # IRT-WHEEL only (the car)
./imx93_wifi.sh --print          # show what it would install, touch nothing
```

Close `tio`/`minicom` on the port first. It writes:

| On the board | What |
|---|---|
| `/home/root/irt/wifi/wpa_supplicant.conf` | `IRT-WHEEL` at priority 10, the fallback at priority 1. Network names in hex and pre-derived keys, so no password is ever typed into the board's shell. |
| `/home/root/irt/wifi/irt-wifi.sh` | `moal` → `wpa_supplicant` → `udhcpc`, restarting DHCP whenever the board changes network |
| `/etc/systemd/system/irt-wifi.service` | runs it at every boot, and restarts it if it stops |

Then it checks each file arrived intact (`md5sum`), starts the service, and
reports which network the board joined and its address.

The fallback (by default, the network this PC is on, e.g. the phone hotspot)
keeps ssh working on the bench while the wheel is off. With both in range,
the board picks `IRT-WHEEL` when it scans: at boot, or after losing its
current network. It doesn't jump from the hotspot to the wheel mid-session.
For the car, run it with `--no-fallback`.

On `IRT-WHEEL` the board gets `192.168.4.x`, and the wheel is `192.168.4.1`.
From then on the board is reachable only from that network (or the serial
console).

Checking on the board:

```bash
systemctl status irt-wifi
journalctl -u irt-wifi -b          # "joined "IRT-WHEEL", asking for an address", udhcpc lease
iw dev mlan0 link; ip -4 addr show mlan0
```

**Bench alternative:** set the wheel to join an existing network instead
(menuconfig → Wheel link → Wi-Fi role → join), and keep the board on that same
network. The ESP32-C6 only does 2.4 GHz.

## Testing the whole car board without the motor controller

`pmac_can_sim.py` runs on the i.MX93 and plays the PMAC on `can0`: SYNC and
TPDO1..5 every 40 ms, the heartbeat, and one fault, over a 60 s drive cycle.
Everything that reads the bus then works as it would in the car. `can2wheel`
sends the values to the wheel, and the speaker plays the engine (with a
speaker connected). `imx93_setup.sh` installs it with the `wheel` part. On the
board, over ssh or the serial console:

```bash
python3 /home/root/irt/wheel_link/pmac_can_sim.py --bench
```

With no other node on the bus nothing acknowledges the frames, so `--bench`
puts `can0` in loopback mode for the run. It also pauses `irt-canlog` so the
fake data stays out of the logs. Both are put back afterwards, also after
Ctrl-C (the logger resumes in a new session). `--loop` repeats the cycle until
Ctrl-C. What the wheel should show, phase by phase, is printed as each phase
starts:

| Time | Wheel |
|---|---|
| 0–8 s | gear D, 0 km/h, battery 52.0 V, ~70 % after 3 s at rest |
| 8–23 s | 0 → 90 km/h, battery supplying 80 A (amber) |
| 23–33 s | 60 km/h, 25 A |
| 33–43 s | braking to 0, battery taking 30 A back (green) |
| 48–54 s | `FALLA 18564` (Sevcon 0x4884, Sequence Fault) |
| 54–60 s | gear P (controller Pre-operational) |
| after | `--` once the values go stale |

To watch what `can2wheel` sends at the same time, start a second copy that
sends only to the board itself:
`/home/root/irt/wheel_link/can2wheel -v -d 127.0.0.1 -p 4299 --no-can-setup`.

To check the radio link while it runs: `iw dev mlan0 station dump` (signal,
`tx retries`, `tx failed`) and `ping -i 0.2 -c 300 192.168.4.1`.

Measured on 2026-11-11 on the bench, board and wheel a short distance apart:

| | Signal | Wi-Fi frames to the wheel | Ping (300) |
|---|---|---|---|
| open | -50 to -55 dBm | 0 failed of 4613 | — |
| in the metal enclosure | -44 to -45 dBm | 1 retry, 0 failed of 1577 | 299/300, avg 9 ms, max 48 ms |

So the enclosure caused no measurable loss at that distance. The signal was
even stronger, most likely because of where things ended up rather than the
enclosure itself. Repeat it in the car, where the distance and the car's own
metal are different. Below about -70 dBm, or
with `tx failed` climbing, the antenna placement needs a look.

## Testing the wheel from the laptop

With the laptop on the same network as the wheel:

```bash
python3 wheel_sim.py                    # 30 s drive cycle, up to ~90 km/h
python3 wheel_sim.py --rpm 3336         # holds 60 km/h
python3 wheel_sim.py --fault 42         # wheel shows FALLA 42
python3 wheel_sim.py -d 10.100.64.255   # subnet broadcast, if 255.255.255.255
                                        # leaves through the wrong interface
```
