# canlog: every CAN frame, kept on the car's i.MX93

Records everything on `can0` to the board's eMMC, from boot to power-off, so
the data can be analysed after the run. It runs alongside `speaker` (engine
sound) and `can2wheel` (steering wheel), and it only reads the bus. It never
transmits.

```
can0 ─▶ canlog ─▶ /home/root/irt/canlog/logs/0007_20250805-154350/can0_000.log
                                                          session.txt
                  ─▶ canlog_pull.sh (laptop) ─▶ ~/irt-can-logs/<board>/…/pmac.csv
```

## What gets written

One **session** per start of `canlog`, which normally means one per boot:

```
logs/
  last_session                 counter, so numbers never repeat
  0007_20250805-154350/        <number>_<board date-time at start>
    can0_000.log               the frames; a new part every 32 MB (-s)
    can0_001.log
    session.txt                summary, rewritten every 10 s
```

**`.log` files** use candump `-L` format, one frame per line, the same text
`candump -L can0` prints:

```
(1754408630.123456) can0 271#9C0F2D00E8FF2C01      data frame, standard id
(1754408630.123901) can0 080#                       SYNC (no data)
(1754408630.124310) can0 1ABCDEF0#DEAD               extended id
(1754408630.130002) can0 20000040#0020000000000000   controller error frame (bus-off here)
```

Every frame is kept: all ids, standard and extended, remote frames, and the
controller's error frames. Bus-off, error-passive and protocol errors show up
at the moment they happened. Most CAN tools read this format: can-utils
(`canplayer`, `log2asc`), python-can, cantools, SavvyCAN. So does this repo's
`speaker -r`.

**`session.txt`** holds the following:

- start time, uptime and boot id
- frame counts by type
- **dropped**: frames the kernel threw away before `canlog` read them. This
  should be 0.
- frames not written because the disk was full or a write failed
- bus error counts and wall-clock steps
- free disk space
- the software version (from `imx93_setup.sh`)
- a per-id table: frames, mean rate, first and last seen, length
- the interface's own counters (`ip -details -statistics link show can0`):
  bitrate, bus-errors, restarts

`state` tells you how the session ended. `stopped (signal)` means a clean stop.
`running ...` in an old session means the power was cut, and the summary is
from at most 10 s before the cut.

### Power cuts

The car is switched off, not shut down. The log is flushed and synced
(`fdatasync`) every second, so a power cut loses about the last second at
most. New files and `session.txt` are written so that a cut leaves either the
old version or the new one, never half of each.

### Clock

The board has no network time in the car, and its clock can be far off (this
board's showed 2025-08-05 in November 2026). So:

- The session **number** is what orders sessions. The date in the name is
  only as good as the board's clock.
- Timestamps are the kernel's receive times, on a timeline that never jumps.
  If the clock gets set while logging (network time arriving on the bench
  hotspot), the log carries on smoothly and `clock_steps` in `session.txt`
  records the jump and when it happened, so absolute times can be corrected.
- For time *within* a session (periods, latencies, sequences of events), the
  stamps are accurate to the kernel's receive time.

### Disk

`canlog` never deletes anything. The car's traffic (PMAC: 5 TPDOs + SYNC every
40 ms, about 175 frames/s) is about 8 KB/s, roughly **30 MB per hour**. With
3 GB free, that is ~100 hours. If free space drops below 512 MB (`-f`), it
stops writing and counts the frames it could not keep (`lost_disk_full`),
says so in the journal, and starts a new part when there is room again. Copy
the logs off and delete old sessions on the board by hand.

The root partition is 8.6 GB of a 29 GB eMMC. If more space is ever needed,
grow the partition rather than lowering the floor.

## Install

It's one of the parts of `imx93_setup.sh`. From `firmware/ecu_firmware/`, with
the board reachable over ssh:

```bash
./imx93_setup.sh ssh <board-ip> --only speaker,wheel,canlog --services
```

That uploads to `/home/root/irt/canlog/`, builds `canlog` on the board, and
enables `irt-canlog.service`, which starts it at boot and restarts it if it
stops. Uploading again never touches `logs/`.

By hand, the same thing:

```bash
B=root@<board-ip>
ssh $B mkdir -p /home/root/irt/canlog
scp canlog/canlog.c canlog/irt-canlog.service speaker/can_setup.[ch] $B:/home/root/irt/canlog/
ssh $B 'cd /home/root/irt/canlog && gcc -O2 -Wall -Wextra -I. -o canlog canlog.c can_setup.c &&
        cp irt-canlog.service /etc/systemd/system/ && systemctl daemon-reload &&
        systemctl enable --now irt-canlog'
```

## Checking it on the board

```bash
systemctl status irt-canlog
journalctl -u irt-canlog -b -o cat         # "canlog: can0 -> .../logs/0007_..."
cat "$(ls -d /home/root/irt/canlog/logs/[0-9]*_* | sort -n | tail -1)/session.txt"
tail -f /home/root/irt/canlog/logs/*/can0_*.log | head     # frames arriving
```

`canlog -v` prints one status line per second, but run that way it starts a
session of its own. Use `-o /tmp/x` for a quick look without adding to the
real logs.

## Getting the data off and analysing it

From the laptop, on the same network as the board:

```bash
canlog/canlog_pull.sh <board-ip>           # into ~/irt-can-logs/<board>/
```

It copies each session that is new or has grown since the last pull. The one
being recorded is copied as far as it has got. Then it decodes each one with
the speaker's PMAC decoder:

| File | Contents |
|---|---|
| `pmac.csv` | one row per 40 ms PMAC cycle: currents, voltages, temperatures, torque, speed, NMT state, faults, and the virtual engine rpm/gear/load the speaker derives from them |
| `pmac_summary.txt` | per-TPDO counts, periods and length checks, node state, last fault |

The same decode by hand, or for a few minutes of a session:

```bash
cd speaker && gcc -O2 -o speaker sampler.c can_feed.c pmac.c can_setup.c -lasound -lm -lpthread
cat ~/irt-can-logs/<board>/0007_*/can0_*.log | ./speaker -r - --csv > s7.csv
cat ~/irt-can-logs/<board>/0007_*/can0_*.log | ./speaker -r - | less   # readable, frame by frame
```

Other tools:

```bash
canplayer -I can0_000.log vcan0=can0       # replay onto a virtual bus (can-utils)
log2asc -I can0_000.log > can0_000.asc     # Vector ASC, for CANalyzer/SavvyCAN
```

```python
import can                                  # python-can
for msg in can.CanutilsLogReader("can0_000.log"):
    print(msg.timestamp, hex(msg.arbitration_id), msg.data.hex())
```

## Options

| Option | Default | |
|---|---|---|
| `-i <if>` | `can0` | CAN interface |
| `-o <dir>` | `/home/root/irt/canlog/logs` | where sessions go |
| `-s <MB>` | 32 | new part file every this many MB |
| `-f <MB>` | 512 | stop writing below this much free disk |
| `-v` | | status line every second |
| `-b <bit/s>` | 500000 | bitrate it brings `can0` up at, if it is down |
| `--can-reset`, `--no-can-setup` | | as in `speaker` |

Like `speaker` and `can2wheel`, it brings `can0` up at 500 kbit/s if it's down
and leaves it alone if it's already up. The three of them start together at
boot, so `can_setup()` takes a lock (`/run/irt-can_setup-can0.lock`) and only
the first one configures it.
