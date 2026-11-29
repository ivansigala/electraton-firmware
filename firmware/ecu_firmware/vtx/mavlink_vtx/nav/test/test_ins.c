/*
 * Host simulation test for nav/ins.c (and nav/ahrs.c feeding it).
 *
 * A car drives laps of the Oscar Casillas kart track (550 m - the waypoints of
 * the Telemetry Suite's core/mock_source.py). Its true motion is integrated
 * from the track curvature and a grip-limited speed profile; every sensor is
 * synthesised from that truth with noise and bias; the filter's estimate is
 * compared with the truth.
 *
 *   IMU   200 Hz, 0.3 m/s^2 and 0.5 deg/s noise, 0.2 m/s^2-class accel bias
 *         with a slow drift, 0.5 m ahead of the rear axle (so the
 *         non-holonomic constraint is not exactly true at the IMU)
 *   GPS   10 Hz, 1 m position noise (reported hAcc 1-1.5 m), 0.1 m/s velocity
 *         noise, one 10-15 m outlier per lap, one 5 s dropout
 *   rpm   ~10 Hz, forward speed / k with 1 % noise
 *
 * Attitude comes either from the truth (to test the INS alone, and the only
 * fair way to check the bias estimate) or from nav/ahrs.c run on the same
 * synthetic IMU and GPS (the system as it runs on the car).
 *
 *   make -C nav/test        builds and runs everything; exit status 0 = pass
 *   ./test_ins -v           also prints a per-scenario trace
 *
 * Doubles are fine here: this is the host. ins.c and ahrs.c themselves are
 * compiled with -Wdouble-promotion -Werror by the Makefile.
 */

#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ahrs.h"
#include "ins.h"

#define PI     3.14159265358979323846
#define G      9.80665
#define DT     0.005
#define D2R    (PI / 180.0)

static int  s_fails, s_checks;
static bool s_verbose;

static void check(const char *name, bool ok, const char *fmt, double got, double lim)
{
    s_checks++;
    if (!ok) {
        s_fails++;
    }
    printf("%s %-58s ", ok ? "ok  " : "FAIL", name);
    printf(fmt, got, lim);
    printf("\n");
}

/*******************************************************************************
 * Random numbers: xorshift + Box-Muller, so every run is the same run.
 ******************************************************************************/

static uint64_t s_rng = 88172645463325252ULL;

static double urand(void)
{
    s_rng ^= s_rng << 13;
    s_rng ^= s_rng >> 7;
    s_rng ^= s_rng << 17;
    return (double)(s_rng >> 11) * (1.0 / 9007199254740992.0);
}

static double nrand(void)
{
    double u1 = urand(), u2 = urand();

    if (u1 < 1e-300) {
        u1 = 1e-300;
    }
    return sqrt(-2.0 * log(u1)) * cos(2.0 * PI * u2);
}

static double wrap(double a)
{
    return remainder(a, 2.0 * PI);
}

/*******************************************************************************
 * Track: closed Catmull-Rom spline through the suite's waypoints, scaled to
 * 550 m, resampled every TRACK_DS metres, with curvature and a speed profile.
 ******************************************************************************/

#define TRACK_LEN 550.0
#define TRACK_DS  0.25
#define TRACK_N   2200   /* TRACK_LEN / TRACK_DS */
#define V_MAX     21.0   /* m/s, ~76 km/h on the north straight */
#define A_LAT     7.0    /* m/s^2 */
#define A_ACC     2.5
#define A_BRK     5.0

static double s_kappa[TRACK_N];  /* 1/m, positive = turning right (clockwise) */
static double s_vprof[TRACK_N];  /* m/s */

static void track_build(void)
{
    /* x east, y north, metres - from mock_source.py, last point dropped
     * because it repeats the first. */
    static const double wp[][2] = {
        {-15, -32}, {-40, -32}, {-48, -20}, {-48, 15}, {-45, 40}, {-20, 48},
        {20, 48},   {45, 45},   {52, 30},   {30, 22},  {0, 20},   {-15, 8},
        {-22, -10}, {-5, -15},  {32, -10},  {50, -20}, {38, -32}, {10, -32},
    };
    enum { NW = sizeof(wp) / sizeof(wp[0]), SUB = 64, ND = NW * SUB };
    static double dn[ND + 1], de[ND + 1], dl[ND + 1];
    static double hd[TRACK_N];
    double scale;
    int    j = 0;

    for (int i = 0; i < NW; i++) {
        const double *p0 = wp[(i + NW - 1) % NW], *p1 = wp[i], *p2 = wp[(i + 1) % NW],
                     *p3 = wp[(i + 2) % NW];

        for (int k = 0; k < SUB; k++) {
            double t = (double)k / SUB, t2 = t * t, t3 = t2 * t;
            double x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t +
                              (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                              (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3);
            double y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t +
                              (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                              (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3);
            dn[j] = y;
            de[j] = x;
            j++;
        }
    }
    dn[ND] = dn[0];
    de[ND] = de[0];
    dl[0]  = 0.0;
    for (int i = 1; i <= ND; i++) {
        dl[i] = dl[i - 1] + hypot(dn[i] - dn[i - 1], de[i] - de[i - 1]);
    }
    scale = TRACK_LEN / dl[ND];

    /* Heading at uniform arc length. */
    for (int i = 0, k = 0; i < TRACK_N; i++) {
        double s = i * TRACK_DS / scale;

        while ((k < ND - 1) && (dl[k + 1] < s)) {
            k++;
        }
        hd[i] = atan2(de[k + 1] - de[k], dn[k + 1] - dn[k]);
    }

    /* Curvature, then smoothed: a Catmull-Rom corner is sharper than a kart
     * can follow. A circular moving average keeps the total turn at 2 pi. */
    for (int i = 0; i < TRACK_N; i++) {
        s_kappa[i] = wrap(hd[(i + 1) % TRACK_N] - hd[(i + TRACK_N - 1) % TRACK_N]) / (2 * TRACK_DS);
    }
    for (int pass = 0; pass < 4; pass++) {
        static double tmp[TRACK_N];
        const int     w = 12; /* +-3 m */

        for (int i = 0; i < TRACK_N; i++) {
            double sum = 0.0;

            for (int k = -w; k <= w; k++) {
                sum += s_kappa[(i + k + TRACK_N) % TRACK_N];
            }
            tmp[i] = sum / (2 * w + 1);
        }
        memcpy(s_kappa, tmp, sizeof(tmp));
    }

    /* Grip-limited speed, then acceleration and braking limits, twice round
     * so the lap joins up. */
    for (int i = 0; i < TRACK_N; i++) {
        double k = fabs(s_kappa[i]);

        s_vprof[i] = (k > 1e-6) ? fmin(V_MAX, sqrt(A_LAT / k)) : V_MAX;
    }
    for (int pass = 0; pass < 2; pass++) {
        for (int i = 1; i <= TRACK_N; i++) {
            int a = i - 1, b = i % TRACK_N;

            s_vprof[b] = fmin(s_vprof[b], sqrt(s_vprof[a] * s_vprof[a] + 2 * A_ACC * TRACK_DS));
        }
        for (int i = TRACK_N; i >= 1; i--) {
            int a = i - 1, b = i % TRACK_N;

            s_vprof[a] = fmin(s_vprof[a], sqrt(s_vprof[b] * s_vprof[b] + 2 * A_BRK * TRACK_DS));
        }
    }
}

static double track_at(const double *tab, double s)
{
    double u = fmod(s, TRACK_LEN) / TRACK_DS;
    int    i = (int)u;
    double f = u - i;

    return tab[i % TRACK_N] * (1 - f) + tab[(i + 1) % TRACK_N] * f;
}

/*******************************************************************************
 * Truth
 ******************************************************************************/

#define LEVER_X    0.5    /* m, IMU ahead of the rear axle */
#define ROLL_PER_G 0.035  /* rad of body roll per g of lateral acceleration */

typedef struct {
    double t;
    double s;            /* arc length driven */
    double v;            /* rear axle forward speed */
    double a_long;
    double psi, psi_d, psi_dd;
    double rn, re;       /* rear axle position */
    /* IMU point */
    double pos[3], vel[3], acc[3];
    double roll, roll_d;
    double q[4];
    double gyro[3];      /* body rates, rad/s */
    double f[3];         /* body specific force, m/s^2 */
} truth_t;

static void truth_init(truth_t *tr)
{
    memset(tr, 0, sizeof(*tr));
    tr->psi = -PI / 2.0; /* the start straight runs west */
}

/* Advance one step. moving = false holds the car parked. */
static void truth_step(truth_t *tr, bool moving)
{
    double a_cmd = 0.0, psi_d_old = tr->psi_d, roll_old = tr->roll;
    double cy, sy, cr, sr;
    double a_n[3], lat;

    if (moving) {
        a_cmd = (track_at(s_vprof, tr->s) - tr->v) / 0.2;
        a_cmd = fmax(-A_BRK, fmin(A_ACC, a_cmd));
    } else {
        a_cmd = (tr->v > 0.0) ? -A_BRK : 0.0;
    }

    /* Midpoint integration of the rear axle. */
    {
        double v0 = tr->v, v1 = fmax(0.0, v0 + a_cmd * DT), vm = 0.5 * (v0 + v1);
        double k  = track_at(s_kappa, tr->s + 0.5 * vm * DT);
        double pm = tr->psi + 0.5 * vm * k * DT;

        tr->rn += vm * cos(pm) * DT;
        tr->re += vm * sin(pm) * DT;
        tr->psi = wrap(tr->psi + vm * k * DT);
        tr->s += vm * DT;
        tr->a_long = (v1 - v0) / DT;
        tr->v      = v1;
        tr->psi_d  = v1 * track_at(s_kappa, tr->s);
    }
    tr->psi_dd = (tr->psi_d - psi_d_old) / DT;
    tr->t += DT;

    cy = cos(tr->psi);
    sy = sin(tr->psi);

    /* IMU point = rear axle + LEVER_X forward. */
    tr->pos[0] = tr->rn + LEVER_X * cy;
    tr->pos[1] = tr->re + LEVER_X * sy;
    tr->pos[2] = 0.0;
    tr->vel[0] = tr->v * cy - LEVER_X * tr->psi_d * sy;
    tr->vel[1] = tr->v * sy + LEVER_X * tr->psi_d * cy;
    tr->vel[2] = 0.0;

    /* Acceleration of the IMU point, in the heading frame (forward, right)
     * and then NED. */
    {
        double fwd = tr->a_long - LEVER_X * tr->psi_d * tr->psi_d;
        double rgt = tr->v * tr->psi_d + LEVER_X * tr->psi_dd;

        a_n[0] = fwd * cy - rgt * sy;
        a_n[1] = fwd * sy + rgt * cy;
        a_n[2] = 0.0;
        lat    = rgt;
    }
    memcpy(tr->acc, a_n, sizeof(a_n));

    /* Body roll outward in a turn: turning right leans the car left. */
    tr->roll   = -ROLL_PER_G * lat / G;
    tr->roll_d = (tr->roll - roll_old) / DT;
    cr = cos(tr->roll);
    sr = sin(tr->roll);

    /* q = yaw(psi) * roll(phi) */
    {
        double ch = cos(tr->psi / 2), sh = sin(tr->psi / 2), cp = cos(tr->roll / 2),
               sp = sin(tr->roll / 2);

        tr->q[0] = ch * cp;
        tr->q[1] = ch * sp;
        tr->q[2] = sh * sp;
        tr->q[3] = sh * cp;
    }

    /* Body rates for ZYX with zero pitch. */
    tr->gyro[0] = tr->roll_d;
    tr->gyro[1] = tr->psi_d * sr;
    tr->gyro[2] = tr->psi_d * cr;

    /* f = R^T (a - g), R = Rz(psi) Rx(phi). */
    {
        double d[3] = {a_n[0], a_n[1], a_n[2] - G};
        double h0   = cy * d[0] + sy * d[1];   /* heading frame forward */
        double h1   = -sy * d[0] + cy * d[1];  /* heading frame right */

        tr->f[0] = h0;
        tr->f[1] = cr * h1 + sr * d[2];
        tr->f[2] = -sr * h1 + cr * d[2];
    }
}

/*******************************************************************************
 * Scenario
 ******************************************************************************/

typedef struct {
    const char *name;
    double duration_s;
    double park_s;         /* parked at the start */
    bool   use_ahrs;       /* attitude from nav/ahrs.c, else truth */
    bool   use_speed;      /* motor speed aid */
    bool   outliers;
    double dropout_t;      /* start of the GPS dropout, s; 0 = none */
    double dropout_len;
    double gps_latency_s;  /* GPS solution age on arrival */
    double lever_x;        /* what the filter is told of LEVER_X */
    uint64_t seed;
} scenario_t;

typedef struct {
    double fused_sq, raw_sq, vel_sq;
    long   fused_n, raw_n, vel_n;
    double dropout_err;
    double max_err;        /* outside the dropout */
    uint32_t outliers_injected;
    uint32_t outliers_moved; /* outliers that dragged the estimate > 1 m */
    double bias_err_2laps[3], bias_err_end[3];
    double k_est, k_std;
    bool   nan_seen, pd_fail;
    double park_wander_fused, park_wander_raw;
    double max_dt_us;
    ins_t  ins;
} result_t;

#define K_TRUE 5.2   /* m/s per 1000 rpm */

/* Cholesky in double: is P still positive definite? */
static bool p_is_pd(const float P[INS_N][INS_N])
{
    double l[INS_N][INS_N] = {{0}};

    for (unsigned i = 0; i < INS_N; i++) {
        for (unsigned j = 0; j <= i; j++) {
            double sum = P[i][j];

            for (unsigned k = 0; k < j; k++) {
                sum -= l[i][k] * l[j][k];
            }
            if (i == j) {
                if (!(sum > 0.0)) {
                    return false;
                }
                l[i][i] = sqrt(sum);
            } else {
                l[i][j] = sum / l[j][j];
            }
        }
    }
    return true;
}

static void ned_of(const ins_t *ins, int32_t lat, int32_t lon, int32_t alt, double ned[3])
{
    ned[0] = (double)(lat - ins->lat0_1e7) * ins->m_per_lat;
    ned[1] = (double)(lon - ins->lon0_1e7) * ins->m_per_lon;
    ned[2] = -(double)(alt - ins->hmsl0_mm) * 1e-3;
}

/* Origin of the simulated world, and metres per 1e-7 degree there - the same
 * WGS-84 series ins.c uses, so the test's conversion is not a source of
 * error of its own. */
#define LAT0 207366500
#define LON0 (-1034840500)
#define ALT0 1580000
static double s_mlat, s_mlon;

static void world_init(void)
{
    double lat = LAT0 * 1e-7 * D2R;

    s_mlat = (111132.954 - 559.822 * cos(2 * lat) + 1.175 * cos(4 * lat)) * 1e-7;
    s_mlon = (111412.84 * cos(lat) - 93.5 * cos(3 * lat)) * 1e-7;
}

static void run(const scenario_t *sc, result_t *res)
{
    static ahrs_t ahrs;
    ins_t        *ins = &res->ins;
    truth_t       tr;
    double        bias[3]   = {0.20, -0.15, 0.10};
    double        gbias[3]  = {0.3 * D2R, -0.2 * D2R, 0.4 * D2R};
    double        next_outlier = sc->park_s + 20.0 + 10.0 * urand();
    double        lap_time_2 = -1.0;
    long          step = 0;
    /* GPS solutions waiting out their latency: ring of truth snapshots. */
    enum { HIST = 64 };
    static truth_t hist[HIST];
    double park_sq = 0.0;
    long   park_n  = 0;
    float  h_acc_rep = 1.2f;
    bool   heading_ok_truth = false;
    float  last_gps_speed = 0.0f;
    double last_rpm_t = -1.0;
    float  last_rpm = NAN;
    bool   in_dropout_prev = false;

    s_rng = sc->seed;
    memset(res, 0, sizeof(*res));
    ins_init(ins);
    ins->nhc_lever_x = (float)sc->lever_x;
    ahrs_init(&ahrs);
    truth_init(&tr);

    while (tr.t < sc->duration_s) {
        bool   moving = tr.t >= sc->park_s;
        float  acc_g[3], gyr[3], q[4];
        bool   heading_ok;

        truth_step(&tr, moving);
        hist[step % HIST] = tr;
        step++;

        /* Slow accelerometer bias drift. */
        for (int i = 0; i < 3; i++) {
            bias[i] += 5e-4 * sqrt(DT) * nrand();
        }

        for (int i = 0; i < 3; i++) {
            acc_g[i] = (float)((tr.f[i] + bias[i] + 0.3 * nrand()) / G);
            gyr[i]   = (float)(tr.gyro[i] + gbias[i] + 0.5 * D2R * nrand());
        }

        if (sc->use_ahrs) {
            ahrs_update(&ahrs, gyr, acc_g, (float)DT);
            memcpy(q, ahrs.q, sizeof(q));
            heading_ok = ahrs.yaw_aligned;
        } else {
            for (int i = 0; i < 4; i++) {
                q[i] = (float)tr.q[i];
            }
            /* As the AHRS would: north-referenced once the car first moves. */
            heading_ok_truth = heading_ok_truth || (tr.v > 3.0);
            heading_ok       = heading_ok_truth;
        }

        ins_predict(ins, q, acc_g, heading_ok, (float)DT);

        /* NHC at 50 Hz. */
        if ((step % 4) == 0) {
            float rate[3];

            for (int i = 0; i < 3; i++) {
                rate[i] = sc->use_ahrs ? ahrs.rate[i] : (float)(gyr[i] - gbias[i]);
            }
            ins_update_nhc(ins, q, rate);
        }

        /* ZUPT, gated as main.c gates it. */
        {
            float rate[3];

            for (int i = 0; i < 3; i++) {
                rate[i] = sc->use_ahrs ? ahrs.rate[i] : (float)(gyr[i] - gbias[i]);
            }
            if (ins_still(ins, rate, acc_g, (float)DT) && (last_gps_speed < 0.5f) &&
                (!sc->use_speed || (fabsf(last_rpm) < 50.0f))) {
                ins_update_zupt(ins);
            }
        }

        /* rpm at ~10 Hz, staggered from the GPS. */
        if (tr.t - last_rpm_t >= 0.1 - 1e-9) {
            last_rpm_t = tr.t;
            last_rpm   = (float)(tr.v / K_TRUE * 1000.0 * (1.0 + 0.01 * nrand()));
            if (sc->use_speed) {
                ins_update_speed(ins, q, last_rpm, (float)(tr.a_long / 4.0));
            }
        }

        /* GPS at 10 Hz, offset from the rpm by half a period. */
        if ((step % 20) == 10) {
            long     lag = (long)floor(sc->gps_latency_s / DT + 0.5);
            truth_t *gt  = &hist[(step - 1 - lag + HIST * 1000) % HIST];
            bool     in_dropout = (sc->dropout_t > 0) && (tr.t >= sc->dropout_t) &&
                                   (tr.t < sc->dropout_t + sc->dropout_len);
            ins_gps_t fix;
            double    e[3] = {nrand(), nrand(), 1.5 * nrand()};
            bool      outlier = false;

            if (urand() < 0.02) {
                h_acc_rep = (float)(1.0 + 0.5 * urand());
            }

            if (in_dropout_prev && !in_dropout) {
                /* The first fix after the dropout: how far did dead reckoning
                 * carry the estimate from the truth? */
                int32_t la, lo, al;
                double  p[3];

                ins_position(ins, &la, &lo, &al);
                ned_of(ins, la, lo, al, p);
                res->dropout_err = hypot(p[0] - (tr.pos[0] + (LAT0 - ins->lat0_1e7) * s_mlat),
                                         p[1] - (tr.pos[1] + (LON0 - ins->lon0_1e7) * s_mlon));
            }
            in_dropout_prev = in_dropout;

            if (sc->outliers && !in_dropout && (tr.t >= next_outlier)) {
                double ang = 2 * PI * urand(), mag = 10.0 + 5.0 * urand();

                e[0] += mag * cos(ang);
                e[1] += mag * sin(ang);
                outlier = true;
                next_outlier = tr.t + 35.0 + 10.0 * urand();
                res->outliers_injected++;
            }

            fix.fix_ok     = !in_dropout;
            fix.lat_1e7    = LAT0 + (int32_t)floor((gt->pos[0] + e[0]) / s_mlat + 0.5);
            fix.lon_1e7    = LON0 + (int32_t)floor((gt->pos[1] + e[1]) / s_mlon + 0.5);
            fix.hmsl_mm    = ALT0 + (int32_t)floor(-(gt->pos[2] + e[2]) * 1000.0 + 0.5);
            for (int i = 0; i < 3; i++) {
                fix.vel_ned[i] = (float)(gt->vel[i] + 0.1 * nrand());
            }
            fix.h_acc = h_acc_rep;
            fix.v_acc = 2.0f;
            fix.s_acc = 0.15f;

            if (in_dropout && sc->use_ahrs) {
                /* As main.c does: the receiver still reports, without a fix. */
                ahrs_update_course(&ahrs, false, 0.0f, -1.0f, 1.0f);
            }
            if (!in_dropout) {
                double before[3] = {ins->x[0], ins->x[1], ins->x[2]};

                last_gps_speed = (float)hypot(fix.vel_ned[0], fix.vel_ned[1]);
                if (sc->use_ahrs) {
                    float course = (float)atan2(fix.vel_ned[1], fix.vel_ned[0]);

                    if (course < 0.0f) {
                        course += (float)(2 * PI);
                    }
                    ahrs_update_course(&ahrs, true, last_gps_speed,
                                       (last_gps_speed > 0.5f) ? course : -1.0f, 0.05f);
                }
                (void)ins_update_gps(ins, &fix);

                if (outlier) {
                    if (hypot(ins->x[0] - before[0], ins->x[1] - before[1]) > 1.0) {
                        res->outliers_moved++;
                    }
                } else if (tr.t > sc->park_s + 60.0) {
                    double gx = gt->pos[0] + e[0], gy = gt->pos[1] + e[1];

                    /* Raw error against the truth at the time of the fix. */
                    res->raw_sq += (gx - gt->pos[0]) * (gx - gt->pos[0]) +
                                   (gy - gt->pos[1]) * (gy - gt->pos[1]);
                    res->raw_n++;
                }

                /* Parked: fused, the worst distance from the truth after
                 * 30 s of averaging; raw, the RMS scatter of the fixes. */
                if (!moving && tr.t > 30.0) {
                    double ex = ins->x[0] - (gt->pos[0] + (LAT0 - ins->lat0_1e7) * s_mlat);
                    double ey = ins->x[1] - (gt->pos[1] + (LON0 - ins->lon0_1e7) * s_mlon);

                    res->park_wander_fused = fmax(res->park_wander_fused, hypot(ex, ey));
                    park_sq += e[0] * e[0] + e[1] * e[1];
                    park_n++;
                    res->park_wander_raw = sqrt(park_sq / park_n);
                }
            }
        }

        /* Fused error against the truth, every sample, after a minute of
         * driving and away from the dropout. */
        if (ins->valid) {
            double ex = ins->x[0] - (tr.pos[0] + (LAT0 - ins->lat0_1e7) * s_mlat);
            double ey = ins->x[1] - (tr.pos[1] + (LON0 - ins->lon0_1e7) * s_mlon);
            bool   near_dropout = (sc->dropout_t > 0) && (tr.t >= sc->dropout_t - 1.0) &&
                                (tr.t < sc->dropout_t + sc->dropout_len + 10.0);

            if ((tr.t > sc->park_s + 60.0) && !near_dropout) {
                double evx = ins->x[3] - tr.vel[0], evy = ins->x[4] - tr.vel[1];

                res->fused_sq += ex * ex + ey * ey;
                res->fused_n++;
                res->vel_sq += evx * evx + evy * evy;
                res->vel_n++;
                res->max_err = fmax(res->max_err, hypot(ex, ey));
            }
        }

        for (unsigned i = 0; i < INS_N; i++) {
            if (!isfinite(ins->x[i])) {
                res->nan_seen = true;
            }
        }
        if ((step % 200) == 0) {
            if (ins->valid && !p_is_pd(ins->P)) {
                res->pd_fail = true;
            }
            if (s_verbose && ((step % 2000) == 0)) {
                float  rr, pp, yy;
                ahrs_t tmp;

                memcpy(tmp.q, q, sizeof(q));
                ahrs_euler(&tmp, &rr, &pp, &yy);
                printf("    att err roll %+6.2f pitch %+6.2f yaw %+7.2f deg  hdg_ok %d\n",
                       (rr - tr.roll) / D2R, pp / D2R, wrap(yy - tr.psi) / D2R, heading_ok);
                printf("    t %6.1f  v %5.1f  state %d  hstd %.2f  nis %6.2f  b %+.3f %+.3f %+.3f"
                       "  k %.3f  rej %u  resets %u\n",
                       tr.t, tr.v, ins->state, (double)ins_hpos_std(ins), (double)ins->last_nis,
                       (double)ins->x[6], (double)ins->x[7], (double)ins->x[8], (double)ins->x[9],
                       ins->gps_rejected, ins->resets);
            }
        }

        /* Bias after two laps of driving, truth attitude only. */
        if (moving && (lap_time_2 < 0.0) && (tr.s >= 2.0 * TRACK_LEN)) {
            lap_time_2 = tr.t;
            for (int i = 0; i < 3; i++) {
                res->bias_err_2laps[i] = ins->x[6 + i] - bias[i];
            }
        }
    }

    for (int i = 0; i < 3; i++) {
        res->bias_err_end[i] = ins->x[6 + i] - bias[i];
    }
    {
        float sd;

        res->k_est = ins_speed_scale(ins, &sd);
        res->k_std = sd;
    }
}

static double rms(double sq, long n)
{
    return (n > 0) ? sqrt(sq / (double)n) : NAN;
}

/*******************************************************************************
 * Tests
 ******************************************************************************/

static void test_coordinates(void)
{
    ins_t     ins;
    ins_gps_t fix = {.fix_ok = true, .lat_1e7 = LAT0, .lon_1e7 = LON0, .hmsl_mm = ALT0,
                     .h_acc = 1.0f, .v_acc = 2.0f, .s_acc = 0.2f};
    float     q[4] = {1, 0, 0, 0};
    float     f[3] = {0, 0, -1};
    int32_t   la, lo, al;
    double    worst = 0.0;

    printf("\n-- coordinates and start-up\n");
    ins_init(&ins);
    check("no position before the first fix", !ins_position(&ins, &la, &lo, &al), "%.0f %.0f", 0, 0);
    check("first fix starts the filter", ins_update_gps(&ins, &fix) == kInsGpsReset, "%.0f %.0f", 0, 0);
    ins_position(&ins, &la, &lo, &al);
    check("first fix round-trips exactly (1e-7 deg)",
          (la == LAT0) && (lo == LON0) && (al == ALT0), "%.0f %.0f", (double)(la - LAT0), 0);

    /* Round trip of offsets across a 4 km box: integer in, integer out. */
    for (int dy = -20000; dy <= 20000; dy += 1237) {
        for (int dx = -20000; dx <= 20000; dx += 1543) {
            ins_gps_t g = fix;
            double    n, e;

            g.lat_1e7 = LAT0 + dy;
            g.lon_1e7 = LON0 + dx;
            ins_init(&ins);
            (void)ins_update_gps(&ins, &fix);
            /* Teleport the state to the fix: the conversion is what is under
             * test, not the filter. */
            n          = (double)dy * ins.m_per_lat;
            e          = (double)dx * ins.m_per_lon;
            ins.x[0]   = (float)n;
            ins.x[1]   = (float)e;
            ins_position(&ins, &la, &lo, &al);
            worst = fmax(worst, fmax(fabs((double)(la - g.lat_1e7)), fabs((double)(lo - g.lon_1e7))));
        }
    }
    check("+-2 km offsets round-trip within 1e-7 deg", worst <= 1.0, "worst %.0f, limit %.0f", worst, 1.0);

    /* Level and still: the prediction must not move. */
    ins_init(&ins);
    (void)ins_update_gps(&ins, &fix);
    for (int i = 0; i < 200 * 10; i++) {
        ins_predict(&ins, q, f, true, (float)DT);
    }
    check("level and still, 10 s, no GPS: drift (m)",
          hypot(ins.x[0], ins.x[1]) < 0.01 && fabs(ins.x[2]) < 0.05,
          "%.4f, limit %.2f", hypot(hypot(ins.x[0], ins.x[1]), ins.x[2]), 0.01);
    check("level and still: P positive definite", p_is_pd(ins.P), "%.0f %.0f", 0, 0);

    /* Ignored fixes. */
    fix.fix_ok = false;
    check("no-fix solution ignored", ins_update_gps(&ins, &fix) == kInsGpsIgnored, "%.0f %.0f", 0, 0);
    fix.fix_ok = true;
    fix.h_acc  = 50.0f;
    check("50 m hAcc solution ignored", ins_update_gps(&ins, &fix) == kInsGpsIgnored, "%.0f %.0f", 0, 0);
    fix.h_acc  = NAN;
    check("NaN hAcc solution ignored", ins_update_gps(&ins, &fix) == kInsGpsIgnored, "%.0f %.0f", 0, 0);
}

static void test_reanchor(void)
{
    ins_t     ins;
    ins_gps_t fix = {.fix_ok = true, .lat_1e7 = LAT0, .lon_1e7 = LON0, .hmsl_mm = ALT0,
                     .h_acc = 1.0f, .v_acc = 2.0f, .s_acc = 0.2f};
    float     q[4] = {1, 0, 0, 0};
    float     f[3] = {0, 0, -1};
    int       n_rej = 0;
    ins_gps_result_t r = kInsGpsAccepted;

    printf("\n-- re-anchor and fault recovery\n");
    ins_init(&ins);
    for (int i = 0; i < 100; i++) {
        for (int k = 0; k < 20; k++) {
            ins_predict(&ins, q, f, true, (float)DT);
            ins_update_zupt(&ins);
        }
        (void)ins_update_gps(&ins, &fix);
    }
    /* The GPS jumps 50 m and stays there - a real move the filter refuses at
     * first. It must give in after INS_REANCHOR_N fixes. */
    fix.lat_1e7 += (int32_t)(50.0 / ins.m_per_lat);
    for (int i = 0; i < 40; i++) {
        for (int k = 0; k < 20; k++) {
            ins_predict(&ins, q, f, true, (float)DT);
        }
        r = ins_update_gps(&ins, &fix);
        if (r == kInsGpsRejected) {
            n_rej++;
        }
        if (r == kInsGpsReset) {
            break;
        }
    }
    check("persistent 50 m jump: re-anchored", r == kInsGpsReset, "%.0f %.0f", (double)r, 0);
    check("... after INS_REANCHOR_N - 1 rejections", n_rej == (int)INS_REANCHOR_N - 1,
          "%.0f, want %.0f", n_rej, (double)INS_REANCHOR_N - 1);
    check("... and reports kInsReanchored", ins.state == kInsReanchored, "%.0f %.0f",
          (double)ins.state, 0);
    check("... at the GPS position (m)", fabs(ins.x[0] - 50.0) < 0.1, "%.3f, want %.1f",
          (double)ins.x[0], 50.0);

    /* A NaN in the measurement path must not poison the state. */
    {
        float nanq[4] = {NAN, 0, 0, 0};

        ins_update_nhc(&ins, nanq, (float[3]){0, 0, 0});
        ins_update_speed(&ins, nanq, 1000.0f, 0.0f);
    }
    check("NaN attitude: state still finite", isfinite(ins.x[3]) && isfinite(ins.x[0]), "%.0f %.0f",
          0, 0);
    check("NaN attitude: P still positive definite", p_is_pd(ins.P), "%.0f %.0f", 0, 0);
    ins_predict(&ins, (float[4]){NAN, NAN, NAN, NAN}, f, true, (float)DT);
    check("NaN in prediction: flagged for reset", ins.need_reset, "%.0f %.0f", 0, 0);
    r = ins_update_gps(&ins, &fix);
    check("... next fix restarts the filter", r == kInsGpsReset && !ins.need_reset, "%.0f %.0f",
          (double)r, 0);
    check("... and it is finite again", isfinite(ins.x[0]) && p_is_pd(ins.P), "%.0f %.0f", 0, 0);
}

static void report(const scenario_t *sc, const result_t *r)
{
    printf("    %-34s fused %.2f m  raw %.2f m  vel %.3f m/s  max %.2f m  dropout %.2f m\n",
           sc->name, rms(r->fused_sq, r->fused_n), rms(r->raw_sq, r->raw_n),
           rms(r->vel_sq, r->vel_n), r->max_err, r->dropout_err);
    printf("    %-34s outliers %u injected, %u rejected, %u moved it; resets %u; "
           "k %.3f +- %.3f (true %.1f)\n",
           "", r->outliers_injected, r->ins.gps_rejected, r->outliers_moved, r->ins.resets,
           r->k_est, r->k_std, K_TRUE);
}

int main(int argc, char **argv)
{
    static result_t r;

    s_verbose = (argc > 1) && (strcmp(argv[1], "-v") == 0);
    track_build();
    world_init();

    test_coordinates();
    test_reanchor();

    /* ---- The INS alone, attitude from the truth. ---- */
    {
        scenario_t sc = {.name = "truth attitude, 30 min", .duration_s = 1810.0, .park_s = 10.0,
                         .outliers = true, .dropout_t = 300.0, .dropout_len = 5.0, .seed = 1, .lever_x = LEVER_X};

        printf("\n-- %s\n", sc.name);
        run(&sc, &r);
        report(&sc, &r);
        check("horizontal RMS: fused <= 0.6 x raw",
              rms(r.fused_sq, r.fused_n) <= 0.6 * rms(r.raw_sq, r.raw_n), "%.3f m, limit %.3f m",
              rms(r.fused_sq, r.fused_n), 0.6 * rms(r.raw_sq, r.raw_n));
        check("velocity RMS", rms(r.vel_sq, r.vel_n) <= 0.15, "%.3f m/s, limit %.2f",
              rms(r.vel_sq, r.vel_n), 0.15);
        check("5 s dropout, end error, no motor speed", r.dropout_err < 10.0, "%.2f m, limit %.0f",
              r.dropout_err, 10.0);
        check("outliers all rejected", r.ins.gps_rejected >= r.outliers_injected &&
              r.outliers_moved == 0, "%.0f rejected, %.0f injected",
              (double)r.ins.gps_rejected, (double)r.outliers_injected);
        check("no false rejections (<= 1 per 10 min)",
              r.ins.gps_rejected <= r.outliers_injected + 3U, "%.0f extra, limit %.0f",
              (double)r.ins.gps_rejected - (double)r.outliers_injected, 3.0);
        check("no re-anchor", r.ins.resets == 0U, "%.0f, limit %.0f", (double)r.ins.resets, 0.0);
        for (int i = 0; i < 3; i++) {
            char name[64];

            snprintf(name, sizeof(name), "accel bias %c after 2 laps", "xyz"[i]);
            check(name, fabs(r.bias_err_2laps[i]) < 0.05, "err %+.3f m/s^2, limit %.2f",
                  r.bias_err_2laps[i], 0.05);
        }
        for (int i = 0; i < 3; i++) {
            char name[64];

            snprintf(name, sizeof(name), "accel bias %c after 30 min (drifting)", "xyz"[i]);
            check(name, fabs(r.bias_err_end[i]) < 0.05, "err %+.3f m/s^2, limit %.2f",
                  r.bias_err_end[i], 0.05);
        }
        check("30 min: no NaN", !r.nan_seen, "%.0f %.0f", 0, 0);
        check("30 min: P positive definite throughout", !r.pd_fail, "%.0f %.0f", 0, 0);
        check("30 min: no divergence (max error outside dropout)", r.max_err < 5.0,
              "%.2f m, limit %.0f", r.max_err, 5.0);
        check("30 min: no numerical faults", r.ins.faults == 0U, "%.0f, limit %.0f",
              (double)r.ins.faults, 0.0);
    }

    {
        scenario_t sc = {.name = "truth attitude + motor speed", .duration_s = 600.0,
                         .park_s = 10.0, .use_speed = true, .outliers = true,
                         .dropout_t = 300.0, .dropout_len = 5.0, .seed = 1, .lever_x = LEVER_X};

        printf("\n-- %s\n", sc.name);
        run(&sc, &r);
        report(&sc, &r);
        check("5 s dropout, end error, with motor speed", r.dropout_err < 3.0,
              "%.2f m, limit %.0f", r.dropout_err, 3.0);
        check("speed scale learned within 2 %", fabs(r.k_est - K_TRUE) < 0.02 * K_TRUE,
              "%.3f, true %.1f", r.k_est, K_TRUE);
        check("horizontal RMS: fused <= 0.6 x raw",
              rms(r.fused_sq, r.fused_n) <= 0.6 * rms(r.raw_sq, r.raw_n), "%.3f m, limit %.3f m",
              rms(r.fused_sq, r.fused_n), 0.6 * rms(r.raw_sq, r.raw_n));
    }

    /* ---- The system: attitude from nav/ahrs.c. ---- */
    {
        scenario_t sc = {.name = "AHRS attitude, 30 min", .duration_s = 1810.0, .park_s = 10.0,
                         .use_ahrs = true, .outliers = true, .dropout_t = 300.0,
                         .dropout_len = 5.0, .seed = 2, .lever_x = LEVER_X};

        printf("\n-- %s\n", sc.name);
        run(&sc, &r);
        report(&sc, &r);
        check("horizontal RMS: fused <= 0.6 x raw",
              rms(r.fused_sq, r.fused_n) <= 0.6 * rms(r.raw_sq, r.raw_n), "%.3f m, limit %.3f m",
              rms(r.fused_sq, r.fused_n), 0.6 * rms(r.raw_sq, r.raw_n));
        check("velocity RMS", rms(r.vel_sq, r.vel_n) <= 0.15, "%.3f m/s, limit %.2f",
              rms(r.vel_sq, r.vel_n), 0.15);
        check("5 s dropout, end error, no motor speed", r.dropout_err < 10.0, "%.2f m, limit %.0f",
              r.dropout_err, 10.0);
        check("outliers all rejected", r.ins.gps_rejected >= r.outliers_injected &&
              r.outliers_moved == 0, "%.0f rejected, %.0f injected",
              (double)r.ins.gps_rejected, (double)r.outliers_injected);
        check("no re-anchor", r.ins.resets == 0U, "%.0f, limit %.0f", (double)r.ins.resets, 0.0);
        check("30 min: no NaN, P positive definite", !r.nan_seen && !r.pd_fail, "%.0f %.0f", 0, 0);
        check("30 min: no divergence (max error outside dropout)", r.max_err < 5.0,
              "%.2f m, limit %.0f", r.max_err, 5.0);
    }

    {
        scenario_t sc = {.name = "AHRS attitude + motor speed", .duration_s = 600.0,
                         .park_s = 10.0, .use_ahrs = true, .use_speed = true, .outliers = true,
                         .dropout_t = 300.0, .dropout_len = 5.0, .seed = 2, .lever_x = LEVER_X};

        printf("\n-- %s\n", sc.name);
        run(&sc, &r);
        report(&sc, &r);
        check("5 s dropout, end error, with motor speed", r.dropout_err < 3.0,
              "%.2f m, limit %.0f", r.dropout_err, 3.0);
    }

    /* ---- Parked. ---- */
    {
        scenario_t sc = {.name = "parked 5 min, ZUPT", .duration_s = 330.0, .park_s = 1e9,
                         .use_ahrs = true, .seed = 3};

        printf("\n-- %s\n", sc.name);
        run(&sc, &r);
        printf("    fused: worst %.3f m from the truth; raw: %.3f m RMS; ZUPT updates %u\n",
               r.park_wander_fused, r.park_wander_raw, r.ins.zupt_used);
        check("parked: fused wander", r.park_wander_fused < 0.3, "%.3f m, limit %.1f",
              r.park_wander_fused, 0.3);
        check("parked: ZUPT active", r.ins.zupt_used > 200U * 250U, "%.0f updates, want > %.0f",
              (double)r.ins.zupt_used, 200.0 * 250.0);
    }

    /* ---- Information only: what GPS latency would cost (phase 3). ---- */
    {
        scenario_t sc = {.name = "info: AHRS, 80 ms GPS latency", .duration_s = 600.0,
                         .park_s = 10.0, .use_ahrs = true, .outliers = true, .seed = 2,
                         .gps_latency_s = 0.08, .lever_x = LEVER_X};

        printf("\n-- %s (not a pass/fail check)\n", sc.name);
        run(&sc, &r);
        report(&sc, &r);
    }

    {
        scenario_t sc = {.name = "info: AHRS, lever arm left at 0", .duration_s = 600.0,
                         .park_s = 10.0, .use_ahrs = true, .outliers = true, .seed = 2,
                         .dropout_t = 300.0, .dropout_len = 5.0, .lever_x = 0.0};

        printf("\n-- %s (not a pass/fail check; true %.1f m)\n", sc.name, LEVER_X);
        run(&sc, &r);
        report(&sc, &r);
    }

    printf("\n%d checks, %d failed\n", s_checks, s_fails);
    return s_fails != 0;
}
