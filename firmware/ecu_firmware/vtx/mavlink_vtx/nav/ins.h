/*
 * ins.h - GPS / IMU fusion: a smooth position and velocity from a jittery fix.
 *
 * A loosely coupled Kalman filter in a local north-east-down (NED) frame whose
 * origin is the first good GPS fix. See INS_PLAN.md for the full design.
 *
 *   - Prediction, every IMU sample: the accelerometer, rotated into NED by the
 *     attitude from nav/ahrs.c, integrated into velocity and position.
 *   - Corrections: GPS position and velocity (10 Hz), the car's non-holonomic
 *     constraint (it does not slide sideways or jump), zero velocity while
 *     parked, and the motor speed once its scale to road speed is learned.
 *
 * Attitude is NOT a state. It comes from nav/ahrs.c and is treated as known,
 * which keeps the filter linear - a plain Kalman filter with time-varying
 * matrices - and small enough for the M33.
 *
 * State (INS_N = 10):
 *   0..2  p   position north, east, down from the origin, m
 *   3..5  v   velocity north, east, down, m/s
 *   6..8  b   accelerometer bias, BODY frame, m/s^2
 *   9     k   motor speed scale: forward speed per 1000 motor rpm, m/s
 *
 * k is kept per 1000 rpm rather than per rpm so that its variance sits within
 * a few decades of the others - in single precision that matters.
 *
 * Heading. Until the attitude filter's yaw is referenced to north, a wrong
 * yaw would rotate the car's acceleration into the wrong direction, so the
 * horizontal channel runs GPS-only (velocity as a random walk) and the
 * constraints that need heading are skipped. The vertical channel needs only
 * roll and pitch and always uses the accelerometer.
 *
 * Coordinates. The M33 FPU is single precision, and a float latitude in
 * degrees resolves about a metre. So the origin is kept as the receiver's own
 * int32 1e-7 degrees and millimetres, each fix is converted by integer
 * difference first and scaled after, and only the small local offsets are
 * float. Output is converted back the same way.
 *
 * Pure C with no SDK dependencies, so it runs unchanged on the host - see
 * nav/test/. No dynamic allocation; no double.
 *
 * SPDX-License-Identifier: BSD-3-Clause
 */

#ifndef _INS_H_
#define _INS_H_

#include <stdbool.h>
#include <stdint.h>

#define INS_N 10U

/* ---- Prediction --------------------------------------------------------- */
#define INS_SIGMA_ACCEL      0.5f   /*!< m/s^2 / sqrt(Hz): accelerometer white noise.
                                     *   Far above the datasheet - a car vibrates. */
/* Horizontal velocity random walk while heading is unknown, standing in for
 * the acceleration the filter cannot use: a car pulls about a g at most. */
#define INS_SIGMA_ACCEL_NOHDG 3.0f
#define INS_SIGMA_BIAS_RW    1e-3f  /*!< m/s^2 / sqrt(s): accelerometer bias drift */
#define INS_SIGMA_K_RW       1e-3f  /*!< (m/s per krpm) / sqrt(s): speed scale drift */
#define INS_SIGMA_BIAS0      0.3f   /*!< m/s^2: initial bias uncertainty */
#define INS_SIGMA_K0         10.0f  /*!< m/s per krpm: initial speed scale uncertainty */
/* Starting speed scale, m/s per 1000 motor rpm. 0 = unknown, learned from GPS.
 * From the gear ratio G and wheel diameter D (m): 1000 / 60 / G * pi * D. */
#define INS_K_INIT           0.0f
#define INS_DT_MAX           0.05f  /*!< a longer gap is a stall, not a sample period */

/* ---- GPS ---------------------------------------------------------------- */
/* The receiver's accuracy figures, scaled up: they are its 1-sigma estimates,
 * and the fix-to-fix error is not white, so they flatter it. Applied to the
 * standard deviation. */
#define INS_GPS_POS_SCALE    1.5f
#define INS_GPS_VEL_SCALE    1.5f
#define INS_GPS_HACC_MIN     0.5f   /*!< m: floors, so a boastful receiver */
#define INS_GPS_VACC_MIN     0.8f   /*!< m:   cannot pin the filter to a fix */
#define INS_GPS_SACC_MIN     0.1f   /*!< m/s */
#define INS_GPS_HACC_MAX     20.0f  /*!< m: worse than this, the fix is not used */
/* chi-squared, 99.9 %: 3 degrees of freedom for position and velocity. */
#define INS_GATE_3DOF        16.27f
#define INS_GATE_2DOF        13.82f
#define INS_GATE_1DOF        10.83f
/* This many consecutive rejected positions (2 s at 10 Hz) means the filter,
 * not the GPS, is wrong: reset to the GPS. */
#define INS_REANCHOR_N       20U
#define INS_DR_AFTER_S       1.0f   /*!< no fix accepted for this long = dead reckoning */
#define INS_REANCHOR_SHOW_S  1.0f   /*!< kInsReanchored is reported this long */

/* ---- Constraints -------------------------------------------------------- */
#define INS_SIGMA_NHC_LAT    0.3f   /*!< m/s: sideslip */
#define INS_SIGMA_NHC_VERT   0.3f   /*!< m/s: bumps, body pitch */
/*
 * How far the IMU sits ahead of the rear axle, m (negative = behind). The
 * no-sideslip constraint holds at the rear axle; a point ahead of it swings
 * sideways at (distance x yaw rate) in every turn - 0.35 m/s for 0.5 m at a
 * kart's 0.7 rad/s - and an uncorrected constraint drags the velocity
 * estimate toward zero lateral speed through every corner. Default for
 * ins_t.nhc_lever_x; MEASURE IT ON THE CAR.
 */
#define INS_NHC_LEVER_X      0.0f
#define INS_SIGMA_ZUPT       0.02f  /*!< m/s */
#define INS_SIGMA_SPEED      0.2f   /*!< m/s: motor speed as forward speed */
/* Motor speed is not road speed under wheelspin or locked wheels. */
#define INS_SPEED_MAX_TORQUE 0.5f   /*!< |torque|, fraction of rated */
#define INS_SPEED_MAX_ACCEL  4.0f   /*!< m/s^2, |longitudinal|: hard braking */

/*
 * Stillness detector for ZUPT: over a running window of about
 * INS_STILL_TAU_S, the mean rotation rate and the spread of |f| both small,
 * for INS_STILL_TIME_S. Statistics rather than per-sample thresholds: one
 * noisy sample must not restart the clock. The thresholds are loose enough
 * for a parked car being leaned on; the caller adds the decisive checks (GPS
 * speed, motor rpm), because a car cruising on a smooth road can look as
 * quiet as a parked one.
 */
#define INS_STILL_RATE       0.05f  /*!< rad/s, mean |gyro| */
#define INS_STILL_ACCEL      0.5f   /*!< m/s^2, standard deviation of |f| */
#define INS_STILL_TAU_S      0.5f
#define INS_STILL_TIME_S     1.0f

typedef enum {
    kInsWaiting       = 0, /*!< no fix yet, or heading unknown (GPS-only smoothing) */
    kInsAided         = 1, /*!< IMU prediction with GPS corrections */
    kInsDeadReckoning = 2, /*!< no fix accepted for INS_DR_AFTER_S */
    kInsReanchored    = 3, /*!< just reset to the GPS */
} ins_state_t;

/*! @brief One GPS solution, as the receiver reports it. */
typedef struct {
    bool     fix_ok;       /*!< 3-D fix and gnssFixOK */
    int32_t  lat_1e7;
    int32_t  lon_1e7;
    int32_t  hmsl_mm;
    float    vel_ned[3];   /*!< m/s */
    float    h_acc;        /*!< m, receiver's horizontal accuracy */
    float    v_acc;        /*!< m */
    float    s_acc;        /*!< m/s, speed accuracy */
} ins_gps_t;

typedef enum {
    kInsGpsIgnored,        /*!< no fix, or too inaccurate to use */
    kInsGpsAccepted,
    kInsGpsRejected,       /*!< position failed the innovation gate */
    kInsGpsReset,          /*!< the filter was (re)started from this fix */
} ins_gps_result_t;

typedef struct {
    float x[INS_N];
    float P[INS_N][INS_N];

    bool    origin_set;
    int32_t lat0_1e7, lon0_1e7, hmsl0_mm;
    float   m_per_lat;     /*!< metres per 1e-7 degree of latitude at the origin */
    float   m_per_lon;     /*!< and of longitude */

    bool  valid;           /*!< has a position to report */
    bool  heading_ok;      /*!< as given to the last ins_predict() */
    float f_body[3];       /*!< last specific force, m/s^2, bias removed */
    bool  need_reset;      /*!< a numerical failure: restart from the next fix */

    ins_state_t state;
    float    since_fix_s;  /*!< since the last accepted GPS position */
    float    reanchor_s;   /*!< since the last reset to the GPS */
    uint32_t reject_run;   /*!< consecutive rejected positions */

    float nhc_lever_x;     /*!< m, see INS_NHC_LEVER_X */

    /* Stillness detector. */
    float still_s;
    float f_mean;          /*!< running mean of |f|, m/s^2 */
    float f_var;           /*!< and its running variance */
    float w_mean;          /*!< running mean of |gyro|, rad/s */

    /* Diagnostics, for a debugger, a log, or NAMED_VALUE_FLOAT. */
    uint32_t gps_used;
    uint32_t gps_rejected; /*!< positions failing the gate - outliers */
    uint32_t vel_rejected;
    uint32_t nhc_rejected;
    uint32_t speed_used;
    uint32_t zupt_used;
    uint32_t resets;       /*!< re-anchors and numerical restarts */
    uint32_t faults;       /*!< numerical failures */
    float    last_nis;     /*!< of the last GPS position */
} ins_t;

void ins_init(ins_t *ins);

/*!
 * @brief One IMU sample.
 * @param q           attitude, body FRD -> NED, w x y z (ahrs.q)
 * @param accel_g     specific force, body FRD, g: reads (0, 0, -1) level at rest
 * @param heading_ok  yaw is referenced to north (ahrs.yaw_aligned, or a trusted
 *                    magnetometer). False runs the horizontal channel GPS-only.
 * @param dt          seconds since the previous call
 */
void ins_predict(ins_t *ins, const float q[4], const float accel_g[3], bool heading_ok,
                 float dt);

/*! @brief One new GPS solution. Call once per solution, not per IMU sample. */
ins_gps_result_t ins_update_gps(ins_t *ins, const ins_gps_t *fix);

/*!
 * @brief The car neither slides sideways nor moves vertically in its own
 *        frame, at the rear axle. 50 Hz is plenty. Needs heading; ignored
 *        without it.
 * @param rate_rad_s  body rates (ahrs.rate), for the IMU's offset from the
 *                    rear axle - see INS_NHC_LEVER_X
 */
void ins_update_nhc(ins_t *ins, const float q[4], const float rate_rad_s[3]);

/*! @brief Parked: velocity is zero. The caller decides when - see
 *         ins_still() - and should also check the GPS speed and motor rpm. */
void ins_update_zupt(ins_t *ins);

/*!
 * @brief Motor speed, phase 2. Forward body speed = k x rpm / 1000, with k
 *        learned by the filter itself while the GPS is up.
 * @param rpm        motor speed, signed
 * @param torque_pu  motor torque as a fraction of rated, or NAN if unknown;
 *                   above INS_SPEED_MAX_TORQUE the wheels may be spinning
 */
void ins_update_speed(ins_t *ins, const float q[4], float rpm, float torque_pu);

/*!
 * @brief Stillness detector, fed every IMU sample.
 * @param gyro_rad_s  body rates, bias-corrected (ahrs.rate)
 * @return true once the IMU has been quiet for INS_STILL_TIME_S
 */
bool ins_still(ins_t *ins, const float gyro_rad_s[3], const float accel_g[3], float dt);

/*! @brief Fused position. @return false if there is none yet. */
bool ins_position(const ins_t *ins, int32_t *lat_1e7, int32_t *lon_1e7, int32_t *hmsl_mm);

/*! @brief Fused NED velocity, m/s. */
void ins_velocity(const ins_t *ins, float v_ned[3]);

/*! @brief Height above the origin, m (= -pD). */
float ins_height(const ins_t *ins);

/*! @brief Horizontal position standard deviation, m. */
float ins_hpos_std(const ins_t *ins);

/*! @brief Learned speed scale, m/s per 1000 rpm, and its standard deviation. */
float ins_speed_scale(const ins_t *ins, float *std);

#endif /* _INS_H_ */
