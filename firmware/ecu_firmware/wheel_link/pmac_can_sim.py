#!/usr/bin/env python3
"""pmac_can_sim.py - pretend to be the PMAC motor controller on the i.MX93's can0.

Bench test of the car board without the motor controller. It puts on can0 what
the PMAC sends: SYNC and TPDO1..5 every 40 ms (payload layout from
speaker/pmac.c), the heartbeat once a second, and one fault (EMCY) for a few
seconds. Everything that reads the bus then runs as in the car:
  can2wheel -> Wi-Fi -> the steering wheel shows speed, gear, battery, faults
  speaker   -> engine sound follows the simulated rpm and torque
  canlog    -> logs it (unless --bench paused it)

With nothing else on the bus, no node acknowledges the frames and they are
never delivered, so can0 has to be in loopback mode. --bench does that:

  python3 pmac_can_sim.py --bench    pause irt-canlog (keeps fake data out of the
                                     logs), can0 into loopback, run the 60 s
                                     drive cycle, then put both back, also on Ctrl-C
  python3 pmac_can_sim.py            only send: can0 already in loopback, or on a
                                     bus with another node that ACKs (no PMAC on it!)

Options: --loop (repeat until Ctrl-C), -i <if> (default can0), -n <node> (default 1),
-b <bit/s> (default 500000, for --bench). --bench needs root, as the board runs.
"""
import argparse
import signal
import socket
import struct
import subprocess
import sys
import time

PERIOD = 0.040                          # the PMAC's SYNC period

# (ends at s, what the wheel should show meanwhile)
PHASES = [
    (8,  "stopped, Operational: gear D, 0 km/h; battery 52.0 V -> ~70 % after 3 s at rest"),
    (23, "accelerating 0 -> 5000 rpm (0 -> 90 km/h), battery supplying 80 A (amber)"),
    (33, "cruising 3336 rpm = 60 km/h, 25 A"),
    (43, "regenerative braking 60 -> 0 km/h, battery taking 30 A back (green)"),
    (48, "stopped"),
    (54, "controller fault: status line FALLA 18564 (0x4884 Sequence Fault)"),
    (60, "fault cleared, controller Pre-operational: gear P"),
]
CYCLE = PHASES[-1][0]


def drive(t):
    """Motor rpm, battery current (A, + = from the battery), DC-link V, motor degC."""
    if t < 8:
        rpm, amps = 0.0, 0.0
    elif t < 23:
        rpm, amps = 5000.0 * (t - 8) / 15, 80.0
    elif t < 25:
        rpm, amps = 5000.0 - (5000 - 3336) * (t - 23) / 2, 5.0
    elif t < 33:
        rpm, amps = 3336.0, 25.0
    elif t < 43:
        rpm, amps = 3336.0 * (43 - t) / 10, -30.0
    else:
        rpm, amps = 0.0, 0.0
    volts = 52.0 - amps * 0.02          # sags under load, rises in regen
    return rpm, amps, volts, 40 + min(t, 43) * 0.35


def i16(x):
    return max(-32768, min(32767, int(round(x))))


class Bus:
    def __init__(self, ifname):
        self.s = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        self.s.bind((ifname,))

    def send(self, cid, data=b""):
        frame = struct.pack("=IB3x8s", cid, len(data), data.ljust(8, b"\0"))
        for _ in range(100):
            try:
                self.s.send(frame)
                return
            except OSError as e:
                if e.errno != 105:      # ENOBUFS: transmit queue full, wait
                    raise
                time.sleep(0.002)
        raise OSError("can0 transmit queue stays full: is it in loopback mode (or is a node ACKing)?")


def run_cycle(bus, node):
    """One 60 s drive cycle, frame for frame like the PMAC."""
    t0 = time.monotonic()
    k, phase = 0, -1
    fault_sent = cleared = False
    while True:
        t = time.monotonic() - t0
        if t >= CYCLE:
            return
        p = next(i for i, (end, _) in enumerate(PHASES) if t < end)
        if p != phase:
            phase = p
            print("%5.1f s  %s" % (t, PHASES[p][1]), flush=True)
        rpm, amps, volts, motor_c = drive(t)
        torque = 0.6 if amps > 40 else 0.15 if amps > 0 else -0.3 if amps < 0 else 0.0

        bus.send(0x080)                                                       # SYNC
        bus.send(0x391, struct.pack("<4h", 0, i16(amps * 32), 0, i16(amps * 32)))   # Id*/Iq*/Id/Iq
        bus.send(0x330, struct.pack("<hhhH", 0, i16(volts * 0.4 * 16), i16(40 * 2.55), 3000))
        bus.send(0x411, struct.pack("<HHHh", 600, 0, 400, i16(motor_c)))
        bus.send(0x271, struct.pack("<Hbhh", int(volts * 16), 35, i16(amps * 16), i16(torque * 1000)))
        bus.send(0x454, struct.pack("<Bi", 0x01, int(round(rpm))))           # DIN, speed
        if k % 25 == 0:                                                       # heartbeat, 1 s
            bus.send(0x700 + node, bytes([0x7F if t >= 54 else 0x05]))       # Pre-op / Operational
        if t >= 48 and not fault_sent:
            bus.send(0x080 + node, struct.pack("<HBH3x", 0x4210, 0x01, 0x4884))
            fault_sent = True
        if t >= 54 and not cleared:
            bus.send(0x080 + node, bytes(8))                                  # code 0000: cleared
            cleared = True

        k += 1
        delay = t0 + k * PERIOD - time.monotonic()
        if delay > 0:
            time.sleep(delay)


def sh(*cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def can_mode(ifname, bitrate, loopback):
    sh("ip", "link", "set", ifname, "down")
    r = sh("ip", "link", "set", ifname, "type", "can", "bitrate", str(bitrate),
           "loopback", "on" if loopback else "off", "restart-ms", "100")
    if r.returncode == 0:
        r = sh("ip", "link", "set", ifname, "up")
    if r.returncode != 0:
        sys.exit("pmac_can_sim: could not set %s: %s" % (ifname, r.stdout.strip()))


def on_term(signum, frame):
    """SIGTERM (kill, timeout) restores can0 and the logger like Ctrl-C does."""
    raise KeyboardInterrupt


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bench", action="store_true", help="pause irt-canlog, can0 loopback, restore after")
    ap.add_argument("--loop", action="store_true", help="repeat the drive cycle until Ctrl-C")
    ap.add_argument("-i", dest="ifname", default="can0")
    ap.add_argument("-n", dest="node", type=int, default=1)
    ap.add_argument("-b", dest="bitrate", type=int, default=500000)
    a = ap.parse_args()

    signal.signal(signal.SIGTERM, on_term)

    canlog_was_on = False
    if a.bench:
        canlog_was_on = sh("systemctl", "is-active", "--quiet", "irt-canlog").returncode == 0
        if canlog_was_on:
            sh("systemctl", "stop", "irt-canlog")
            print("bench: irt-canlog paused", flush=True)
        can_mode(a.ifname, a.bitrate, True)
        print("bench: %s in loopback at %d bit/s" % (a.ifname, a.bitrate), flush=True)
    try:
        bus = Bus(a.ifname)
        while True:
            run_cycle(bus, a.node)
            if not a.loop:
                break
        print("%5.1f s  done: no more frames (the wheel shows -- once the values go stale)" % CYCLE,
              flush=True)
    except KeyboardInterrupt:
        print("stopped", flush=True)
    finally:
        if a.bench:
            can_mode(a.ifname, a.bitrate, False)
            print("bench: %s back to normal (loopback off)" % a.ifname, flush=True)
            if canlog_was_on:
                sh("systemctl", "start", "irt-canlog")
                print("bench: irt-canlog running again (a new session)", flush=True)


if __name__ == "__main__":
    main()
