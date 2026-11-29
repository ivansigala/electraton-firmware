#!/usr/bin/env python3
"""gen_testdata.py - write testdata/sim_drive.log, the input of the differential test.

The log is in candump -L format and is made of three parts:

  1. a short drive cycle, the frames wheel_link/pmac_can_sim.py puts on the bus
     (SYNC, TPDO1..5, heartbeat, one fault and its clearing),
  2. edge cases: extreme values, frames shorter and longer than their map, frames
     that are not the controller's, lines a reader must skip and lines that are
     malformed,
  3. silences of 0.7 s and 6 s, so values and the heartbeat go stale.

It is synthetic: no capture of the real controller is in this repository yet.
After changing it, run scripts/make_expected.sh to rebuild the expected output
from the C decoder.

    python3 scripts/gen_testdata.py
"""
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "testdata", "sim_drive.log")

BASE_S = 1767225600                     # 2026-01-01 00:00:00 UTC
NODE = 1


class Log:
    """Frames are written in 10 ms slots, 200 us apart inside a slot.

    The differential test builds a telemetry message every 50 ms, 7 ms after the
    first frame. With every frame in the first 2 ms of a 10 ms slot, no message
    time ever falls on a frame time or exactly 0.5 s / 5 s after one, where the C
    decoder (time as a double) and the Rust one (integer time) could disagree.
    """

    def __init__(self):
        self.lines = []
        self.us = 0

    def slot(self, ms=10):
        """Move to the start of a later slot, ms after the start of this one."""
        assert ms % 10 == 0 and ms > 0
        self.us = (self.us // 10000) * 10000 + ms * 1000

    def stamp(self):
        assert self.us % 10000 < 2000, "too many frames in one 10 ms slot"
        s = "(%d.%06d)" % (BASE_S + self.us // 1000000, self.us % 1000000)
        self.us += 200
        return s

    def frame(self, cob_id, data=b""):
        self.lines.append("%s can0 %03X#%s" % (self.stamp(), cob_id, data.hex().upper()))

    def token(self, text):
        """A line with a valid timestamp and interface, and anything as the frame."""
        self.lines.append("%s can0 %s" % (self.stamp(), text))

    def raw(self, text):
        self.lines.append(text)


def i16(x):
    return max(-32768, min(32767, int(round(x))))


def drive(t):
    """As pmac_can_sim.py: motor rpm, battery A, DC-link V, motor degC at time t of its cycle."""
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
    return rpm, amps, 52.0 - amps * 0.02, 40 + min(t, 43) * 0.35


def cycle(log, t, heartbeat=None):
    """One 40 ms cycle of the controller at time t of the simulated drive."""
    rpm, amps, volts, motor_c = drive(t)
    torque = 0.6 if amps > 40 else 0.15 if amps > 0 else -0.3 if amps < 0 else 0.0
    log.frame(0x080)
    log.frame(0x391, struct.pack("<4h", 0, i16(amps * 32), 0, i16(amps * 32)))
    log.frame(0x330, struct.pack("<hhhH", 0, i16(volts * 0.4 * 16), i16(40 * 2.55), 3000))
    log.frame(0x411, struct.pack("<HHHh", 600, 0, 400, i16(motor_c)))
    log.frame(0x271, struct.pack("<Hbhh", int(volts * 16), 35, i16(amps * 16), i16(torque * 1000)))
    log.frame(0x454, struct.pack("<Bi", 0x01, int(round(rpm))))
    if heartbeat is not None:
        log.frame(0x700 + NODE, bytes([heartbeat]))


def main():
    log = Log()

    # 1. The 60 s drive cycle of the simulator, sampled every 2.4 s: 25 cycles of 40 ms.
    fault_sent = cleared = False
    for k in range(25):
        t = k * 2.4
        cycle(log, t, heartbeat=(0x7F if t >= 54 else 0x05) if k % 10 == 0 else None)
        if t >= 48 and not fault_sent:
            log.frame(0x080 + NODE, struct.pack("<HBH3x", 0x4210, 0x01, 0x4884))
            fault_sent = True
        if t >= 54 and not cleared:
            log.frame(0x080 + NODE, bytes(8))
            cleared = True
        log.slot(40)

    # 2a. Extreme values of every field type.
    log.frame(0x391, struct.pack("<4h", -32768, 32767, -32767, -1))
    log.frame(0x330, struct.pack("<hhhH", -1, 1, 255, 0xFFFF))
    log.frame(0x411, struct.pack("<HHHh", 0xFFFF, 0, 0x8000, -40))
    log.frame(0x271, struct.pack("<Hbhh", 0xFFFF, -128, -1, -1000))
    log.frame(0x454, struct.pack("<Bi", 0xFF, -2147483648))
    log.slot()
    log.frame(0x454, struct.pack("<Bi", 0x00, 2147483647))
    log.frame(0x271, struct.pack("<Hbhh", 0, 127, 32767, 1000))
    log.frame(0x454, struct.pack("<Bi", 0xA5, -1))
    log.slot()

    # 2b. Frames shorter than their map: the fields that fit are updated, the rest keep
    # their value. Each one counts as a length error.
    full = {
        0x391: struct.pack("<4h", 100, 200, 300, 400),
        0x330: struct.pack("<hhhH", 110, 220, 128, 4000),
        0x411: struct.pack("<HHHh", 500, 10, 300, 55),
        0x271: struct.pack("<Hbhh", 800, 40, 160, 250),
        0x454: struct.pack("<Bi", 0x03, 1234),
    }
    for cob_id, lengths in ((0x391, (0, 1, 2, 3, 7)), (0x330, (4, 5)), (0x411, (5, 6)),
                            (0x271, (2, 3, 4, 6)), (0x454, (1, 4))):
        for n in lengths:
            log.frame(cob_id, full[cob_id][:n])
        log.slot()

    # 2c. Frames longer than their map: every field decodes, and it is a length error.
    log.frame(0x271, struct.pack("<Hbhh", 832, 36, -160, -250) + b"\xEE")
    log.frame(0x454, struct.pack("<Bi", 0x01, -1500) + b"\xAA\xBB\xCC")
    log.slot()

    # 2d. Frames that are not TPDOs.
    log.frame(0x123, bytes.fromhex("DEADBEEF"))        # unknown id
    log.frame(0x7FF)                                   # unknown id, no data
    log.frame(0x000, bytes([0x01, NODE]))              # NMT command: start node
    log.frame(0x000, bytes([0x01]))                    # too short for an NMT command
    log.frame(0x080, bytes([0x00]))                    # SYNC id with data: not a SYNC
    log.slot()
    log.frame(0x700 + NODE, bytes([0x00]))             # heartbeat: boot-up
    log.frame(0x700 + NODE, bytes([0x04]))             # Stopped
    log.frame(0x700 + NODE)                            # no state byte: not a heartbeat
    log.frame(0x700 + NODE + 1, bytes([0x05]))         # another node's heartbeat
    log.frame(0x700 + NODE, bytes([0x85]))             # toggle bit set: state 0x05
    log.frame(0x700 + NODE, bytes([0x7F, 0x04]))       # extra byte: the first one counts
    log.slot()
    log.frame(0x080 + NODE, struct.pack("<HB", 0x3210, 0x04))             # EMCY, no fault id
    log.slot(60)
    log.frame(0x080 + NODE, struct.pack("<HBB", 0x4210, 0x09, 0x84))      # half a fault id
    log.frame(0x080 + NODE, struct.pack("<H", 0x4210))                    # too short: ignored
    log.frame(0x080 + NODE + 1, struct.pack("<HBH3x", 0x8130, 1, 0x4881))  # another node
    log.slot(60)
    log.frame(0x080 + NODE, struct.pack("<HBH", 0x4210, 0x01, 0x4887))    # fault 0x4887
    log.slot(60)
    log.frame(0x080 + NODE, bytes(8))                                      # cleared
    log.slot(60)
    log.frame(0x700 + NODE, bytes([0x05]))
    log.slot()

    # 2e. Lines a reader skips: blank, comment, extended id, remote request, CAN FD.
    log.raw("")
    log.raw("# a comment")
    log.token("18FF50E5#0102030405060708")
    log.token("391#R")
    log.token("391#R8")
    log.token("391##1AABBCCDD")
    log.slot()

    # 2f. Malformed lines.
    log.token("391#001")                       # half a byte
    log.token("391#00112233445566778899")      # more than 8 bytes
    log.token("391#00GG")                      # not hexadecimal
    log.token("XYZ#00")                        # id not hexadecimal
    log.token("#00")                           # no id
    log.token("123456789#00")                  # id too long
    log.token("391")                           # no '#'
    log.slot()
    log.raw("(%d.300000 can0 391#00" % (BASE_S + 3))   # timestamp never closed
    log.raw("(x) can0 391#00")                          # timestamp not a number
    log.raw("%s can0" % log.stamp())                    # no frame
    log.slot()

    # 3. Silences. After 0.7 s the values are stale but the heartbeat is not; one frame
    # then makes only its own values fresh. After 6 s the heartbeat is stale too.
    cycle(log, 30.0, heartbeat=0x05)
    log.slot(700)
    log.frame(0x454, struct.pack("<Bi", 0x01, 3000))
    log.slot(6000)
    log.frame(0x080)
    log.frame(0x271, struct.pack("<Hbhh", 820, 37, 400, 500))
    log.slot(40)
    cycle(log, 30.0, heartbeat=0x05)

    with open(OUT, "w", newline="\n") as f:
        f.write("\n".join(log.lines) + "\n")
    print("%s: %d lines, %.2f s" % (os.path.normpath(OUT), len(log.lines), log.us / 1e6))


if __name__ == "__main__":
    main()
