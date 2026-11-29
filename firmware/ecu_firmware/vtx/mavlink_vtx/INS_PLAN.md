# Plan: GPS/IMU fusion (INS) on the M33

Status: **implemented and simulated; hardware steps open** (2026-10-07). Done:
steps 1-4, 6 and 7 (phase 2 learns k inside the filter), and the host tests (§6),
which all pass. Still open, because they need the board: step 0 (flash release
and smoke-test), step 5 (read `INS_US` over MAVLink), and the hardware tests in
§6. See STATUS.md §7h for results, deviations, and the AHRS fix the simulation
forced. This file was the hand-off; it is kept as the design record. Read STATUS.md for the bring-up history; the parts of the
system this plan touches are summarised below.

## 1. Goal

The GPS (u-blox M10, 10 Hz NAV-PVT) jitters by about a metre fix to fix, and its
track is a polyline of 10 Hz points. Fuse it with the IMU (200 Hz), the
attitude filter that already runs, the car's motion constraints and the motor
speed into a **smooth 50 Hz position and velocity**, which:

- removes fix-to-fix jitter and rejects outlier fixes,
- bridges short GPS dropouts (a few seconds; longer with the motor-speed aid),
- gives a clean speed at low speed, where GPS speed is poor,
- is published over MAVLink as **GLOBAL_POSITION_INT** next to the raw GPS, and
  drawn on the ground-station dashboard over the raw fixes.

It will **not** improve absolute accuracy: errors common to every fix
(multipath, the receiver's ~1 m bias) pass straight through. That needs RTK.

## 2. The system today

```
ICM-42686-P IMU (LPSPI4, 200 Hz) ─┐
BMM350 magnetometer (LPI2C4, 25 Hz)┼─▶ M33 FreeRTOS firmware (this project)
u-blox M10 GPS (LPUART3, 10 Hz) ──┘      imu_task: ahrs (nav/ahrs.c) + MAVLink
PMAC motor controller ─CAN─▶ Linux can2m33 ─RPMsg─▶ M33 comms/pmac_link.c
M33 ─LPUART6 115200─▶ VTX (OpenIPC, mavfwd) ─wfb-ng radio─▶ laptop UDP 14550
laptop: tools/vtx_dashboard.py (PyQt6: live data, video, CSV recording)
```

Verified on hardware: IMU, magnetometer, GPS (3D fix, 10 Hz), attitude filter
output, MAVLink end to end, RPMsg from Linux (mock data), dashboard with video.

Relevant code:

| file | what it gives this work |
|---|---|
| `main.c` `imu_task()` | the 200 Hz loop. Reads the IMU, runs `ahrs_update()`, feeds GPS/mag/RPMsg snapshots, queues MAVLink. **The only writer of the VTX queue and the MAVLink sequence**: everything goes out from here. |
| `main.c` `k_imu_to_body` | sensor → body forward-right-down (FRD). **Still unverified on the car** (see §8). |
| `main.c` `gps_snapshot_t`, `gps_publish()` | the GPS hand-off from `gps_task` (critical-section copy, single producer). Today it carries lat/lon/alt, fix type, speed, course, heading accuracy - **not** the NED velocity or accuracy figures this plan needs (§5.1). |
| `sensors/gps_ubx.h` `gps_ubx_pvt_t` | NAV-PVT decoded: `lat_1e7`, `lon_1e7`, `hmsl_mm`, `h_acc_mm`, `v_acc_mm`, `vel_n/e/d_mm_s`, `gspeed_mm_s`, `s_acc_mm_s`, `fix_type`, `fix_ok`, `num_sv`, `itow_ms`. Reached as `gps->ubx.pvt` in `gps_publish()`. |
| `nav/ahrs.{c,h}` | Mahony attitude: `ahrs.q[4]` (body FRD → NED, w x y z), `ahrs.rate[3]` (bias-corrected rad/s), `ahrs.state` (`kAhrsRunning` once gyro bias is measured), `ahrs.yaw_aligned` (yaw referenced to north via GPS course), `ahrs.mag_state` (`kAhrsMagTrusted` = magnetometer heading usable). Accelerometer input is specific force in **g**, body FRD: reads (0, 0, -1) level at rest. |
| `comms/pmac_link.h` | `pmac_link_latest(&t)` → latest `pmac_telem_t` and its age (ms). `t.v[PMAC_TV_SPEED_RPM]` is motor rpm, valid when `t.valid & (1 << PMAC_TV_SPEED_RPM)`. Arrives ~10 Hz. |
| `comms/mavlink_min.{c,h}` | hand-rolled MAVLink v2 encoder. Add GLOBAL_POSITION_INT here. |
| `tools/vtx_mavlink.py` | ground-side decoder (CRC table, `decode_payload`, `summary`). |
| `tools/vtx_dashboard.py` | ground-side GUI: `LiveState._ingest`, `LiveTrackMap`, `Recorder`. |

## 3. Design

A **loosely coupled Kalman filter** in a local north-east-down (NED) frame
whose origin is the first good GPS fix. Attitude is *not* in the filter: it
comes from `ahrs.c` and is treated as known. That keeps the filter linear (a
plain KF with time-varying matrices, no EKF Jacobians of attitude) and small
enough for the M33.

### 3.1 State (10)

| | | units |
|---|---|---|
| p | position N, E, D from the origin | m |
| v | velocity N, E, D | m/s |
| b | accelerometer bias, **body** frame | m/s² |
| k | motor rpm → forward speed scale (phase 2) | m/s per rpm |

Covariance P is 10×10 single-precision float. k can start as a separate scalar
estimate (phase 2, §4) and join the state only if that proves worth it.

### 3.2 Prediction - every IMU sample (200 Hz)

```
f_b  = accel_g * 9.80665                     body specific force, m/s²
a_n  = R(q) · (f_b - b) + [0, 0, 9.80665]     NED acceleration
p   += v·dt + ½·a_n·dt²
v   += a_n·dt
F    = [[I, I·dt, -½R·dt²], [0, I, -R·dt], [0, 0, I]]   (k: identity)
P    = F·P·Fᵀ + Q
```

Sign check: level and still, f_b = (0, 0, -9.81), R = I → a_n = 0.

Q: accelerometer white noise σa ≈ 0.5 m/s² to start (a car vibrates far more
than the datasheet noise), bias random walk ≈ 1e-3 m/s²/√s, k random walk
small. Tune from logs.

**Do not predict horizontally until heading is known**: if neither
`ahrs.yaw_aligned` nor `ahrs.mag_state == kAhrsMagTrusted`, a wrong yaw rotates
the acceleration into the wrong direction. Until then run GPS-only (inflate Q
on horizontal velocity, or skip the accel term).

### 3.3 Corrections

Joseph-form update (`P = (I-KH)P(I-KH)ᵀ + KRKᵀ`) for numerical safety in
float. All measurements are linear given R(q) and the current rpm.

| measurement | when | z, H | noise |
|---|---|---|---|
| GPS position | each new NAV-PVT, 3D fix and `fix_ok` | NED of the fix (§3.5); H selects p | diag(hAcc², hAcc², vAcc²) from the receiver, × 1.5-2 |
| GPS velocity | same | (vel_n, vel_e, vel_d); H selects v | sAcc² each |
| Non-holonomic | every 10-20 ms | body lateral and vertical velocity = 0: rows 2-3 of Rᵀ applied to v | σ ≈ 0.2-0.3 m/s (body roll/bumps) |
| Zero velocity (ZUPT) | parked: gyro and accel quiet for > 1 s, rpm ≈ 0 | v = 0 | σ ≈ 0.02 m/s |
| Motor speed (phase 2) | new RPMsg sample, rpm valid and < 300 ms old | forward body velocity − k·rpm = 0: row 1 of Rᵀ on v, −rpm on k | σ ≈ 0.2 m/s; skip under wheelspin (torque near max) and hard braking |

The non-holonomic constraint is what makes this work on a car: it pins the
two directions the IMU drifts in fastest, with no sensor at all.

### 3.4 Outliers and recovery

- **Innovation gate** on each GPS update: NIS = yᵀS⁻¹y; reject a 3-D position
  above 16.3 (χ², 3 DOF, 99.9%). Count rejections.
- **Re-anchor**: more than 20 consecutive rejections (2 s) means the filter,
  not the GPS, is wrong - reset p and v to the GPS and P to the GPS
  covariances.
- **States**: 0 = waiting for first fix / heading, 1 = GPS-aided,
  2 = dead reckoning (no fix accepted for > 1 s), 3 = re-anchored.
- Guard every update against NaN and a non-positive-definite S; on failure,
  reset to GPS rather than continuing.

### 3.5 Coordinates - mind float precision

The M33 FPU is **single precision only** (fpv5-sp-d16); a double is
soft-float. A float latitude in degrees has ~1 m resolution - useless here.
So:

- keep the origin as int32 `lat_1e7`, `lon_1e7` and `hmsl_mm` exactly as the
  receiver gives them;
- convert each fix to local metres in a way that stays exact: the int32
  difference from the origin first, then scale to metres
  (`dN = (lat − lat0)·1e-7·111 320`, `dE = (lon − lon0)·1e-7·111 320·cos(lat0)`,
  cos(lat0) computed once);
- keep p, v, b in float metres (small numbers, fine);
- convert back for output the same way, rounding to int32 1e-7 degrees.

The track is ≤ a few km, so the flat-earth approximation error is negligible.

### 3.6 Output

**GLOBAL_POSITION_INT (id 33) at 25 Hz**, every second `VTX_IMU_DIVISOR` pass:

| field (wire order) | type | value |
|---|---|---|
| time_boot_ms | uint32 | `micros64()/1000` |
| lat, lon | int32 | degE7, fused |
| alt | int32 | mm, MSL, fused |
| relative_alt | int32 | mm above the origin (= −pD) |
| vx, vy, vz | int16 | cm/s, N/E/D |
| hdg | uint16 | cdeg, AHRS yaw 0..35999, 65535 if not aligned |

28-byte payload, **CRC_EXTRA 104**. That value was derived, not captured: the
standard derivation (x25 over the message and field names) was checked by
reproducing all the hardware-confirmed constants in `mavlink_min.h`
(HEARTBEAT 50, RAW_IMU 144, SCALED_IMU 170, ATTITUDE 39). If the dashboard
shows bad CRCs for id 33 once it runs, this is the first suspect.

Plus, at 1 Hz with the heartbeat, NAMED_VALUE_FLOAT `INS_STATE` (§3.4),
`INS_PSTD` (horizontal position σ, m) and `INS_REJ` (rejected fixes).

Link budget: today ~42% of the 115200 link, +12% while motor controller data
flows; this adds ~40 B × 25 Hz = 1 kB/s, ~9%, so ~63% worst case. Fine.

## 4. Work plan

Do these in order; each step ends in something testable.

0. **Switch to the release build and re-validate.** The debug build (`-O0`)
   uses 117 KB of the 127 KB code TCM (90%); the release preset (`-Os`) builds
   clean at **54 KB (42%)** - measured, but never flashed. Flash
   `release/mavlink_vtx_cm33.elf` and repeat the smoke checks: console has no
   warnings; dashboard shows ATTITUDE, RAW_IMU, GPS_RAW_INT, magnetometer
   status; `can2m33/can2m33_test` on the board gives `PMAC LIVE`. Fix anything
   `-Os` exposes before adding code.
1. **Extend `gps_snapshot_t`** with `fix_ok`, `vel_n/e/d_mm_s`, `h_acc_mm`,
   `v_acc_mm`, `s_acc_mm_s`, `hmsl_mm`, `itow_ms`, filled in `gps_publish()`
   from `gps->ubx.pvt` when `d->from_ubx` (mark them invalid on NMEA).
2. **`nav/ins.{c,h}`**, pure C with no SDK dependency (like `ahrs.c`):
   `ins_init`, `ins_predict(ins, q, accel_g_body, dt)`,
   `ins_update_gps(ins, fix)`, `ins_update_nhc(ins, q)`, `ins_update_zupt(ins)`,
   `ins_position(ins, &lat_1e7, &lon_1e7, &alt_mm)`. Small fixed-size matrix
   helpers inside; no dynamic allocation. Must compile clean under
   `-Wall -Wextra -Wshadow -Wconversion -Wdouble-promotion -Werror`.
3. **Host tests** (§6) before any hardware - **commit them this time**, e.g.
   `nav/test/test_ins.c` with a small Makefile. The AHRS tests from the
   previous session lived only in that session's scratch directory and are
   not in the repo; porting them into the same folder is worthwhile.
4. **Wire into `imu_task`**: predict after `ahrs_update()`; NHC every 4th
   sample; GPS update on each new snapshot (`gps.updates` changes); ZUPT
   detection; GLOBAL_POSITION_INT on alternate divisor passes; the 1 Hz
   NAMED_VALUE_FLOATs with the heartbeat. Add `mavlink_global_position_int()`
   to `comms/mavlink_min.c`.
5. **Measure CPU** on the M33 with the DWT cycle counter around the INS calls
   (`micros64()` exists in `main.c`). Budget: < 10% of a 5 ms tick. If the
   10×10 covariance at 200 Hz is too slow, propagate P at 50 Hz with
   accumulated F.
6. **Ground side**: `tools/vtx_mavlink.py` decodes id 33 (add 104 to
   `CRC_EXTRA`, a `decode_payload` branch, a `summary` line);
   `tools/vtx_dashboard.py` draws the fused track as a line over the raw GPS
   points (raw dimmer), adds fused speed to the speed chart and a gauge, and
   the recorder writes fused `lat`/`lon`/`speed_kmh` into the Telemetry Suite
   columns with the raw fix in extra columns (`gps_lat_raw`, `gps_lon_raw`,
   `gps_speed_raw_kmh`) - confirm that choice with the user (§9).
7. **Phase 2 - motor speed.** Estimate k on straights at steady speed
   (> 5 m/s, |yaw rate| small, |torque| < 0.5): k ≈ GPS speed / motor rpm,
   smoothed; when converged, use it as the measurement in §3.3. Or use the
   real gear ratio and wheel diameter if the user provides them (§9).
8. **Phase 3, only if logs show the need**: GPS latency compensation (the
   NAV-PVT solution is ~50-100 ms old when it arrives) with a short state
   history; GPS antenna lever arm.

## 5. Interfaces to respect

1. Single producer: only `imu_task` writes the VTX queue
   (`vtx_queue_frame`) and the MAVLink sequence. Other tasks publish
   snapshots under `taskENTER_CRITICAL()`, as `gps_publish` and `mag_task` do.
2. `VTX_SLOT_BYTES` is 48: GLOBAL_POSITION_INT is 12 + 28 = 40, fits. The
   busiest pass already queues ~11 of `VTX_TX_SLOTS` (16) frames - keep the
   new message off the heartbeat pass or raise the slot count.
3. The `micros64()` carry is single-caller (imu_task only).
4. `k_imu_to_body` and `k_mag_to_body` in `main.c` are shared by AHRS and INS.

## 6. Tests

Host simulation, same approach as the AHRS tests: generate a truth trajectory,
synthesise the sensors from it, check the estimate against the truth.

- **Trajectory**: a closed track - the Telemetry Suite's
  `core/mock_source.py` (branch `tools/telemetry-gui-dashboard`) builds a
  550 m "Óscar Casillas" kart track and is a ready source of waypoints - or a
  figure-8, driven with realistic speed (3-20 m/s) and lateral acceleration.
- **IMU** from truth: body specific force and rates, plus noise (0.3 m/s²,
  0.5°/s), a constant accel bias (0.2 m/s²) and a slow bias drift.
- **GPS** at 10 Hz: position noise σ = 1 m (reported hAcc 1-1.5 m), velocity
  noise 0.1 m/s, one 10-15 m outlier per lap, and one 5 s dropout.
- **rpm** = forward speed / k_true with 1% noise.

Acceptance:

| check | target |
|---|---|
| horizontal RMS error, fused vs raw GPS | fused ≤ 0.6 × raw |
| velocity RMS error | ≤ 0.15 m/s |
| 5 s dropout, end error | < 10 m without motor speed, < 3 m with |
| injected outliers | all rejected (`INS_REJ` counts them), track unmoved |
| accel bias estimate | within 0.05 m/s² after 2 laps |
| 30 simulated minutes | no NaN, no divergence, P stays positive definite |
| parked 5 min with ZUPT | fused position wanders < 0.3 m while raw wanders ~1 m |
| `-Wconversion -Wdouble-promotion -Werror` | clean |

On hardware:

1. **Parked**: dashboard map, fused vs raw - fused should sit still.
2. **Walking the board around a known loop**, then **driving**: fused
   track smooth, through corners, no lag behind the raw fixes on straights.
3. **Antenna covered for ~5 s while moving** (dropout): fused continues,
   rejoins without a jump.
4. Record CSVs (dashboard ⏺) and keep them - they are the tuning data.

## 7. Build, deploy, run

```bash
# M33 firmware (see memory note "MCUXpresso CLI builds" for the toolchain)
export PATH="$HOME/.mcuxpressotools/ninja-1.13.2:$HOME/.mcuxpressotools/cmake-3.30.0-linux-x86_64/bin:$HOME/.mcuxpressotools/.mcux-venv-3.12/bin:$PATH"
export ARMGCC_DIR=/usr/local/mcuxpressoide-25.6.136/ide/tools
cmake --preset release && cmake --build release     # or debug

# deploy: the board is root@<ip>, no password; the IP changes (phone
# hotspot) - ask the user for the current one
scp release/mavlink_vtx_cm33.elf root@<ip>:/home/root/
ssh root@<ip> './m33_setup.sh mavlink_vtx_cm33.elf'

# ground station
cd tools && .venv/bin/python vtx_dashboard.py
```

## 8. Known risks and gotchas

- **`k_imu_to_body` has not been verified with the board mounted in the car.**
  The INS rotates the accelerometer with it; a wrong axis turns a forward
  acceleration into a sideways one. Verify first (comment in `main.c`: level
  reads roll ≈ pitch ≈ 0; nose up → pitch positive; right side down → roll
  positive; turning right → yaw increases).
- Yaw quality limits horizontal prediction. Before GPS course alignment the
  AHRS yaw is relative; gate the INS on `yaw_aligned` or a trusted
  magnetometer (§3.2).
- The accelerometer reads ~1.03 g at rest (RAW_IMU z ≈ 2116 LSB at
  2048 LSB/g, seen on the dashboard): a 3% scale or offset error. The bias
  state absorbs the offset part. If the bias
  estimate keeps wandering with orientation, add a one-time 6-position
  accelerometer calibration.
- Interrupt priorities: any new ISR that calls FreeRTOS must be at or below
  `configMAX_SYSCALL_INTERRUPT_PRIORITY` (numerically ≥ 2). Priority 0 froze
  the whole system silently twice (STATUS.md §6). This plan adds no ISR.
- Linker: `mcimx93evk/freertos_hello/MIMX9352_cm33_ram.ld` is a project copy
  with `.bss/.heap/.stack AT> m_data`; without it Linux remoteproc refuses the
  image once it grows (`bad phdr da ...`). Don't switch back to the SDK's.
- Many earlier changes are **uncommitted** (the user commits). Don't reset or
  stash the working tree.

## 9. Questions for the user

1. Motor-to-wheel gear ratio and wheel diameter, if known (otherwise phase 2
   learns k from GPS).
2. In the recorded CSV, should the Telemetry Suite's `lat`/`lon`/`speed_kmh`
   columns carry the fused or the raw GPS values? (Plan: fused, raw in extra
   columns.)
3. GPS antenna position relative to the board, if it is more than ~0.5 m away
   (lever arm, phase 3).
4. OK to make the release build the default for flashing (step 0)?
