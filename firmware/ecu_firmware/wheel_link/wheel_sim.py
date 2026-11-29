#!/usr/bin/env python3
"""Pretend to be can2wheel: broadcast simulated motor controller telemetry to
the steering-wheel dashboard, so the wheel can be tested from a laptop on the
same Wi-Fi network, without the i.MX93, the CAN bus or the controller.

Sends pmac_telem_t (vtx/mavlink_vtx/comms/pmac_telem.h) exactly as can2wheel
does: one 52-byte UDP datagram per message, little-endian, to port 4210.

The simulated drive repeats every 30 s: accelerate 0 -> 5000 rpm, cruise,
regen back to 0, stand still. Speed on the wheel should peak near 90 km/h
(14/41 sprockets, 11 in wheel).

    python3 wheel_sim.py                      # broadcast, 20 Hz
    python3 wheel_sim.py -d 10.100.64.255     # subnet broadcast, if the laptop
                                              # has several network interfaces
    python3 wheel_sim.py --rpm 3336           # hold 60 km/h
    python3 wheel_sim.py --fault 42           # wheel shows FALLA 42
    python3 wheel_sim.py --reverse            # negative rpm: gear R
    python3 wheel_sim.py --vcap 46.5          # nearly empty pack: BATERIA CRITICA
"""
import argparse
import math
import socket
import struct
import time

MAGIC, VERSION, PORT = 0x4D50, 1, 4210
NMT_OPERATIONAL = 0x05
FMT = "<HBBIIHH9f"   # pmac_telem_t: 16-byte header + 9 floats
assert struct.calcsize(FMT) == 52
CYCLE_S = 30.0


def drive(t):
    """(rpm, torque) of the repeating test drive at time t."""
    p = t % CYCLE_S
    if p < 10:                       # accelerate
        return 5000.0 * p / 10, 0.8
    if p < 18:                       # cruise
        return 5000.0, 0.3
    if p < 26:                       # regen to a stop
        return 5000.0 * (26 - p) / 8, -0.45
    return 0.0, 0.0                  # stand still


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-d", "--dest", default="255.255.255.255")
    ap.add_argument("-p", "--port", type=int, default=PORT)
    ap.add_argument("-r", "--rate", type=float, default=20.0)
    ap.add_argument("--rpm", type=float, help="hold this motor speed instead of the drive cycle")
    ap.add_argument("--reverse", action="store_true", help="negate the motor speed")
    ap.add_argument("--fault", type=int, default=0, help="Sevcon fault id to report")
    ap.add_argument("--vcap", type=float, default=53.5, help="resting pack voltage, V (default 53.5)")
    a = ap.parse_args()

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    t0, seq = time.monotonic(), 0
    print(f"wheel_sim: {a.dest}:{a.port} at {a.rate:.0f} Hz - Ctrl-C to stop")
    try:
        while True:
            t = time.monotonic() - t0
            rpm, torque = (a.rpm, 0.2) if a.rpm is not None else drive(t)
            if a.reverse:
                rpm = -rpm
            vcap = a.vcap - 4.0 * max(torque, 0.0)          # sags under load
            ibat = 120.0 * torque * abs(rpm) / 5000.0       # negative in regen
            tmot = 30.0 + min(t, 600.0) / 20.0              # creeps up
            v = [rpm, torque, ibat, vcap, tmot, tmot - 8.0,
                 150.0 * torque, -5.0, 90.0 * abs(rpm) / 5000.0]
            pkt = struct.pack(FMT, MAGIC, VERSION, NMT_OPERATIONAL, seq,
                              0x1FF, a.fault, 0x1000 if a.fault else 0, *v)
            s.sendto(pkt, (a.dest, a.port))
            seq += 1
            if seq % int(a.rate) == 0:
                kmh = abs(rpm) * 14 / 41 * math.pi * 11 * 0.0254 * 0.06
                print(f"\r  {rpm:6.0f} rpm  ~{kmh:5.1f} km/h  Vcap {vcap:4.1f} V  "
                      f"Ibat {ibat:+6.1f} A  Tmot {tmot:4.1f} C", end="", flush=True)
            time.sleep(1.0 / a.rate)
    except KeyboardInterrupt:
        print(f"\nwheel_sim: sent {seq}")


if __name__ == "__main__":
    main()
