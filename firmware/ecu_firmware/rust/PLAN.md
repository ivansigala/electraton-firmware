# Plan: the i.MX93 CAN programs in Rust

Status: milestone 1 is done. The `pmac` crate decodes the controller's frames and builds
the telemetry message, and is tested on a PC against the C decoder. The program
(`pmac-bridge`, milestones 2 to 5) is still empty, and nothing has run on the board yet.

| Milestone | State |
|---|---|
| 0 Toolchain | The workspace builds on the PC and cross-builds for `aarch64-unknown-linux-gnu`. Not run on the i.MX93 yet |
| 1 `pmac` crate | Done: 37 tests, see below |
| 2 to 7 | Not started |

What milestone 1 holds (`crates/pmac`, no standard library, no heap, no `unsafe`):

- `map.rs`: the TPDO map, row for row as in `pmac.c`.
- `decoder.rs`: `Decoder::feed`, with the heartbeat, the emergency object and the counters.
- `telemetry.rs`: the 52-byte message, written and read one field at a time.
- `candump.rs`: reader for one line of a `candump -L` log.

How it is checked, with `cargo test`:

- Unit tests for each field type and scaling, short and long frames, the heartbeat, the
  emergency object, staleness and the log reader.
- `tests/layout.rs` pins the 52 bytes of a message, byte by byte.
- `tests/differential.rs` replays `testdata/sim_drive.log` and must print exactly what
  the C decoder prints for it (`testdata/sim_drive.expected`): how each line is read,
  the whole decoder state after every frame with the values compared bit for bit, and
  the bytes of a telemetry message every 50 ms. `scripts/make_expected.sh` rebuilds that
  file from `speaker/pmac.c` through `tests/reference/pmac_ref.c`.

Two things to know about that comparison:

- The log is synthetic (`scripts/gen_testdata.py`: the simulator's drive cycle plus edge
  cases). A capture of the real controller should be added to `testdata/` as a second
  input; the script and the test take any `-L` log.
- Time is a `Duration` (whole nanoseconds) here and a `double` in C. The two can only
  disagree when a message is built exactly 0.5 s or 5 s after a frame, so the test log
  keeps message times away from those instants.

## 1. Goal

Port the car's CAN programs for the FRDM-i.MX93 from C to Rust, as one daemon, and measure
it against the C originals. The board and the scope stay the same: Linux on the i.MX93,
reading the motor controller on `can0`.

In scope:

| C program | What it does today | In the Rust port |
|---|---|---|
| `speaker/pmac.c`, `pmac.h` | Decodes the PMAC controller's CANopen frames (five TPDOs, heartbeat, emergency) into engineering units | crate `pmac` |
| `vtx/mavlink_vtx/comms/pmac_telem.h` | The 52-byte telemetry message shared with the wheel and the M33 | crate `pmac` |
| `wheel_link/can2wheel.c` | Sends that message to the steering wheel by UDP broadcast at a fixed rate | crate `pmac-bridge` |
| `canlog/canlog.c` | Writes every CAN frame to disk in sessions that survive a power cut | crate `pmac-bridge` |

Out of scope for now: the engine sound (`speaker`), the RPMsg link to the M33 (`can2m33`,
a possible last step), the Wi-Fi set-up scripts, and anything on the M33 or the wheel.

What the port adds, and the reason to do it: the sending loop runs at real-time priority
and the program measures its own timing, so the README can state how late a cycle ever
started, on this board, under load.

## 2. What must stay the same

The wheel, the ground tools and the log readers must not notice which program runs.

- **CAN side.** Node 1, 500 kbit/s, SYNC every 40 ms. TPDOs on 0x391, 0x330, 0x411, 0x271,
  0x454, with the field widths, types and scalings of the table in `pmac.c`. A frame
  shorter than its map keeps the previous value of the fields that do not fit. The
  program never transmits on the bus.
- **Telemetry message.** `pmac_telem_t`: 16-byte header (magic 0x4D50, version 1, heartbeat
  state, sequence number, valid bits, fault id, emergency code) and nine little-endian
  32-bit floats, 52 bytes, one message per UDP datagram to port 4210, broadcast by default.
  A value older than 0.5 s is not marked valid; a heartbeat older than 5 s is reported as
  none.
- **Rate.** 20 messages per second by default, settable from 1 to 50. When the loop falls
  behind it skips, it does not burst.
- **Log format.** candump `-L` lines, one frame per line, every frame kept: standard and
  extended ids, remote frames, error frames. One session folder per start
  (`<number>_<date-time>/can0_000.log`, a new part every 32 MB, `session.txt` rewritten
  every 10 s and replaced atomically). Data reaches the disk every second, so a power cut
  loses about one second. Nothing is ever deleted; with the disk nearly full it stops
  writing and counts what it could not keep.
- **Options.** The same command-line options as `can2wheel` and `canlog`, so the systemd
  units and `imx93_setup.sh` change only the program name.
- **Wi-Fi coming and going is normal.** A failed send is counted and retried next period.

## 3. Design

```
                    ┌──────────────── pmac-bridge ────────────────┐
 can0 ─SocketCAN──► │ real-time thread (fixed period)              │
                    │   read all waiting frames, with timestamps   │
                    │   pmac::feed() -> state                      │──UDP──► steering wheel
                    │   every N periods: build message, send       │
                    │   record how late this cycle started         │
                    │        │ frames (bounded queue, never waits) │
                    │        ▼                                     │
                    │ logger thread (normal priority)              │──files─► logs/<session>/
                    │   format lines, write, sync every second     │
                    │ statistics: counts, drops, latency histogram │──stdout / session.txt
                    └──────────────────────────────────────────────┘
```

- **Workspace with two crates.** `pmac` is a library with no I/O: frames in, values and
  message bytes out. Everything in it is tested on a PC. `pmac-bridge` is the program:
  sockets, threads, files, options.
- **Real-time thread.** Fixed priority (SCHED_FIFO), memory locked, absolute sleeps on the
  monotonic clock. It never allocates, never blocks on the disk or on the network, and
  never waits for the logger: if the queue to the logger is full, the frame is counted as
  dropped and the loop carries on.
- **Logger thread.** Normal priority. Takes frames from the queue, writes them, and does
  the slow work: `fdatasync`, session summary, new parts, free-space checks.
- **Timing measurement.** Each cycle the real-time thread compares the time it woke with
  the time it asked for and adds the difference to a histogram. On exit, and in the
  session summary, it reports the count, the median, the 99th percentile and the worst
  case.
- **Errors.** No panics in the two loops. A bad frame, a failed send or a full disk is
  counted and reported; only a missing CAN interface at start is fatal.

Crates to consider, added with `cargo add` when their turn comes so the versions are
current: `socketcan` (CAN sockets), `libc` or `nix` (scheduling policy, memory lock,
absolute sleep), `clap` (options), a bounded single-producer single-consumer queue such as
`rtrb` or `crossbeam-channel`. UDP and files come from the standard library. Read each
crate's documentation before depending on it; where one does not fit, the system calls
through `libc` are a few lines each.

## 4. Milestones

Each one ends with something that can be checked.

| # | Work | Checked by |
|---|---|---|
| 0 | Toolchain: `rustup`, the `aarch64-unknown-linux-gnu` target, the cross linker (`.cargo/config.toml`), a "hello" built on the PC and run on the board | It runs on the i.MX93. If the board's C library is older than the PC's, build for `aarch64-unknown-linux-musl` instead, which links statically |
| 1 | `pmac`: TPDO table, frame decoding, heartbeat and emergency handling, the telemetry message and its 52 bytes | Unit tests per field type and scaling. A differential test: the same candump log through the C decoder and through `pmac`, values equal. The byte layout pinned by a test |
| 2 | `pmac-bridge`, first version without real-time settings: CAN socket, decode, UDP sender, the options of `can2wheel` | On a virtual CAN interface with `wheel_link/pmac_can_sim.py`: the wheel simulator and the real wheel show the same as with the C program. Datagrams from the C and the Rust program on the same bus compared field by field |
| 3 | Real-time thread: priority, memory lock, absolute sleep, the latency histogram | Histogram on the PC and on the i.MX93, idle and under CPU and disk load. Numbers go in the README. Note which kernel the board runs and whether it is a real-time kernel |
| 4 | Logger thread: line format, sessions, parts, sync every second, disk-full behaviour, session summary | `canplayer` and `speaker -r` read the logs. Cutting power or killing the program loses at most about a second. At a full 500 kbit/s bus (`cangen`) the summary shows no dropped frames |
| 5 | Running on the car: cross-build script, systemd unit, deployment next to the C programs, a version file | The car board starts it at boot; a drive with the Rust program logging and feeding the wheel |
| 6 | Write-up and CI: README with a C-against-Rust table (binary size, memory, CPU share, latency), GitHub Actions running format check, lints, tests and the cross-build | The table is filled with measured numbers; CI is green |
| 7 | Optional: the same message to the M33 over RPMsg, replacing `can2m33` | The ground station receives the motor values through the M33 as before |

## 5. Testing without the car

- A virtual CAN interface on the PC (`vcan0`) and on the board, set up by a script in
  `scripts/`.
- `wheel_link/pmac_can_sim.py` as the motor controller, `wheel_link/wheel_sim.py` or the
  real wheel as the receiver.
- Candump logs in `testdata/` as fixed inputs for the differential tests: a synthetic one
  today, recorded logs of the real controller to add. `canplayer` replays them on a bus.

## 6. Open points

- Which kernel the car's i.MX93 image runs. The timing numbers are reported for whatever it
  is; a real-time kernel is a comparison to add if one can be booted.
- Real-time priority needs root or the matching capability; the systemd unit has to grant
  it.
- Whether the logger keeps the kernel's receive timestamps exactly as `canlog` does when
  the wall clock steps. `canlog.c` has the details and the Rust version must match it.
- Units of the C-against-Rust comparison: same compiler optimisation level, same board,
  same load, both programs running on the same bus at the same time.

## 7. Layout

```
rust/
├── PLAN.md
├── Cargo.toml                 workspace
├── rustfmt.toml               formatting options
├── .cargo/config.toml         cross linker for the i.MX93
├── crates/
│   ├── pmac/                  library: decoder and telemetry message
│   │   ├── src/               lib.rs, map.rs, decoder.rs, telemetry.rs, candump.rs
│   │   └── tests/             differential.rs, layout.rs, reference/pmac_ref.c
│   └── pmac-bridge/           program: CAN, real-time loop, UDP, logger
│       └── src/main.rs
├── testdata/                  candump logs used by the tests and the C decoder's output
├── scripts/                   test data (gen_testdata.py, make_expected.sh); later the
│                              virtual CAN set-up, cross-build and deployment
└── systemd/                   unit file for the car board
```

## 8. Order of work

Milestones 0 to 2 are the Rust learning part and need only a PC. Milestone 3 is the part
that makes the project worth showing and needs the board. Milestone 4 is the largest piece
of code. A reasonable pace is one milestone per week of evenings, with milestone 4 taking
two.
