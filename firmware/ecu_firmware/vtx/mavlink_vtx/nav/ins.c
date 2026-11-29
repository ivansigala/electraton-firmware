/*
 * ins.c - loosely coupled GPS / IMU Kalman filter. See ins.h for the design
 * and INS_PLAN.md for the reasoning behind it.
 *
 * Not reentrant: the matrix scratch space is file-static, because the task
 * that runs this has a small stack and a 10x10 float matrix is 400 bytes. One
 * filter, run from one task.
 *
 * SPDX-License-Identifier: BSD-3-Clause
 */

#include <math.h>
#include <string.h>

#include "ins.h"

#define INS_G      9.80665f
#define INS_PI     3.14159265f

/* State indices. */
#define IP 0U  /* position N E D */
#define IV 3U  /* velocity N E D */
#define IB 6U  /* accelerometer bias, body */
#define IK 9U  /* speed scale */

#define M_MAX 3U /* largest measurement */

typedef enum {
    kUpdOk,
    kUpdGated, /* failed the innovation gate: not applied */
    kUpdFault, /* numerically unusable: not applied, filter flagged */
} upd_t;

/* Scratch. See the note at the top. */
static float s_a[INS_N][INS_N];
static float s_b[INS_N][INS_N];

/*******************************************************************************
 * Small helpers
 ******************************************************************************/

/* Body FRD -> NED rotation from q = (w, x, y z). */
static void quat_to_dcm(const float q[4], float r[3][3])
{
    float w = q[0], x = q[1], y = q[2], z = q[3];

    r[0][0] = 1.0f - 2.0f * (y * y + z * z);
    r[0][1] = 2.0f * (x * y - w * z);
    r[0][2] = 2.0f * (x * z + w * y);
    r[1][0] = 2.0f * (x * y + w * z);
    r[1][1] = 1.0f - 2.0f * (x * x + z * z);
    r[1][2] = 2.0f * (y * z - w * x);
    r[2][0] = 2.0f * (x * z - w * y);
    r[2][1] = 2.0f * (y * z + w * x);
    r[2][2] = 1.0f - 2.0f * (x * x + y * y);
}

static bool is_finite(float v)
{
    return (v == v) && (v < 1e30f) && (v > -1e30f);
}

/* P = (P + P^T) / 2, and check it is still usable: finite, positive
 * diagonal. A covariance that fails this cannot be repaired by updating it. */
static bool p_tidy(float P[INS_N][INS_N])
{
    for (uint32_t i = 0U; i < INS_N; i++) {
        if (!is_finite(P[i][i]) || !(P[i][i] > 0.0f)) {
            return false;
        }
        for (uint32_t j = i + 1U; j < INS_N; j++) {
            float m = 0.5f * (P[i][j] + P[j][i]);

            if (!is_finite(m)) {
                return false;
            }
            P[i][j] = m;
            P[j][i] = m;
        }
    }
    return true;
}

/*
 * Inverse of a symmetric m x m matrix (m <= 3) through its Cholesky factor,
 * which doubles as the positive-definiteness check the plan asks for: an
 * innovation covariance that is not positive definite means the filter's
 * covariance has gone bad, and no update can be trusted.
 */
static bool spd_inverse(float s[M_MAX][M_MAX], uint32_t m, float inv[M_MAX][M_MAX])
{
    float l[M_MAX][M_MAX] = {{0.0f}};
    float li[M_MAX][M_MAX] = {{0.0f}};

    for (uint32_t i = 0U; i < m; i++) {
        for (uint32_t j = 0U; j <= i; j++) {
            float sum = s[i][j];

            for (uint32_t k = 0U; k < j; k++) {
                sum -= l[i][k] * l[j][k];
            }
            if (i == j) {
                if (!(sum > 1e-12f) || !is_finite(sum)) {
                    return false;
                }
                l[i][i] = sqrtf(sum);
            } else {
                l[i][j] = sum / l[j][j];
            }
        }
    }

    /* L^-1, lower triangular. */
    for (uint32_t i = 0U; i < m; i++) {
        li[i][i] = 1.0f / l[i][i];
        for (uint32_t j = 0U; j < i; j++) {
            float sum = 0.0f;

            for (uint32_t k = j; k < i; k++) {
                sum -= l[i][k] * li[k][j];
            }
            li[i][j] = sum / l[i][i];
        }
    }

    /* S^-1 = L^-T L^-1 */
    for (uint32_t i = 0U; i < m; i++) {
        for (uint32_t j = 0U; j < m; j++) {
            float sum = 0.0f;

            for (uint32_t k = (i > j) ? i : j; k < m; k++) {
                sum += li[k][i] * li[k][j];
            }
            inv[i][j] = sum;
        }
    }
    return true;
}

/*
 * One linear measurement: y is the innovation (z - H x), R diagonal.
 *
 * Joseph form, P = (I-KH) P (I-KH)^T + K R K^T. It costs a second N^3
 * multiply over the short form, and in single precision it is the difference
 * between a covariance that stays positive definite for a race and one that
 * slowly does not.
 *
 * gate > 0 rejects an innovation whose normalised squared size (NIS,
 * y^T S^-1 y) is above it.
 */
static upd_t kf_update(ins_t *ins, const float H[M_MAX][INS_N], const float y[M_MAX],
                       const float r[M_MAX], uint32_t m, float gate, float *nis_out)
{
    float pht[INS_N][M_MAX];
    float s[M_MAX][M_MAX];
    float si[M_MAX][M_MAX];
    float k[INS_N][M_MAX];
    float nis = 0.0f;

    /* P H^T */
    for (uint32_t i = 0U; i < INS_N; i++) {
        for (uint32_t a = 0U; a < m; a++) {
            float sum = 0.0f;

            for (uint32_t j = 0U; j < INS_N; j++) {
                sum += ins->P[i][j] * H[a][j];
            }
            pht[i][a] = sum;
        }
    }

    /* S = H P H^T + R */
    for (uint32_t a = 0U; a < m; a++) {
        for (uint32_t b = 0U; b < m; b++) {
            float sum = (a == b) ? r[a] : 0.0f;

            for (uint32_t j = 0U; j < INS_N; j++) {
                sum += H[a][j] * pht[j][b];
            }
            s[a][b] = sum;
        }
    }

    if (!spd_inverse(s, m, si)) {
        ins->faults++;
        ins->need_reset = true;
        return kUpdFault;
    }

    for (uint32_t a = 0U; a < m; a++) {
        for (uint32_t b = 0U; b < m; b++) {
            nis += y[a] * si[a][b] * y[b];
        }
    }
    if (nis_out != NULL) {
        *nis_out = nis;
    }
    if (!is_finite(nis)) {
        ins->faults++;
        ins->need_reset = true;
        return kUpdFault;
    }
    if ((gate > 0.0f) && (nis > gate)) {
        return kUpdGated;
    }

    /* K = P H^T S^-1 */
    for (uint32_t i = 0U; i < INS_N; i++) {
        for (uint32_t a = 0U; a < m; a++) {
            float sum = 0.0f;

            for (uint32_t b = 0U; b < m; b++) {
                sum += pht[i][b] * si[b][a];
            }
            k[i][a] = sum;
        }
    }

    for (uint32_t i = 0U; i < INS_N; i++) {
        for (uint32_t a = 0U; a < m; a++) {
            ins->x[i] += k[i][a] * y[a];
        }
    }

    /* s_a = I - K H */
    for (uint32_t i = 0U; i < INS_N; i++) {
        for (uint32_t j = 0U; j < INS_N; j++) {
            float sum = (i == j) ? 1.0f : 0.0f;

            for (uint32_t a = 0U; a < m; a++) {
                sum -= k[i][a] * H[a][j];
            }
            s_a[i][j] = sum;
        }
    }
    /* s_b = (I - K H) P */
    for (uint32_t i = 0U; i < INS_N; i++) {
        for (uint32_t j = 0U; j < INS_N; j++) {
            float sum = 0.0f;

            for (uint32_t l = 0U; l < INS_N; l++) {
                sum += s_a[i][l] * ins->P[l][j];
            }
            s_b[i][j] = sum;
        }
    }
    /* P = s_b (I - K H)^T + K R K^T, upper triangle, mirrored by p_tidy */
    for (uint32_t i = 0U; i < INS_N; i++) {
        for (uint32_t j = i; j < INS_N; j++) {
            float sum = 0.0f;

            for (uint32_t l = 0U; l < INS_N; l++) {
                sum += s_b[i][l] * s_a[j][l];
            }
            for (uint32_t a = 0U; a < m; a++) {
                sum += k[i][a] * r[a] * k[j][a];
            }
            ins->P[i][j] = sum;
            ins->P[j][i] = sum;
        }
    }

    for (uint32_t i = 0U; i < INS_N; i++) {
        if (!is_finite(ins->x[i])) {
            ins->faults++;
            ins->need_reset = true;
            return kUpdFault;
        }
    }
    if (!p_tidy(ins->P)) {
        ins->faults++;
        ins->need_reset = true;
        return kUpdFault;
    }

    return kUpdOk;
}

/*******************************************************************************
 * Coordinates
 ******************************************************************************/

/*
 * Metres per 1e-7 degree at the origin, from the WGS-84 series. 111 320 m per
 * degree for both would be off by 0.6 % in latitude here (20.7 N): small, but
 * it is a scale disagreement between the GPS position and the GPS velocity,
 * which the filter would then spend effort fighting.
 */
static void set_origin(ins_t *ins, const ins_gps_t *fix)
{
    float lat = (float)fix->lat_1e7 * (1e-7f * INS_PI / 180.0f);

    ins->lat0_1e7  = fix->lat_1e7;
    ins->lon0_1e7  = fix->lon_1e7;
    ins->hmsl0_mm  = fix->hmsl_mm;
    ins->m_per_lat = (111132.954f - 559.822f * cosf(2.0f * lat) + 1.175f * cosf(4.0f * lat)) * 1e-7f;
    ins->m_per_lon = (111412.84f * cosf(lat) - 93.5f * cosf(3.0f * lat)) * 1e-7f;
    ins->origin_set = true;
}

/* The fix in local NED metres. Integer difference first, so nothing is lost
 * to float before the numbers are small. */
static void fix_to_ned(const ins_t *ins, const ins_gps_t *fix, float ned[3])
{
    int64_t dlat = (int64_t)fix->lat_1e7 - (int64_t)ins->lat0_1e7;
    int64_t dlon = (int64_t)fix->lon_1e7 - (int64_t)ins->lon0_1e7;
    int64_t dalt = (int64_t)fix->hmsl_mm - (int64_t)ins->hmsl0_mm;

    ned[0] = (float)dlat * ins->m_per_lat;
    ned[1] = (float)dlon * ins->m_per_lon;
    ned[2] = -(float)dalt * 1e-3f;
}

static int32_t round_i32(float v)
{
    return (int32_t)floorf(v + 0.5f);
}

/*******************************************************************************
 * Noise
 ******************************************************************************/

static void gps_noise(const ins_gps_t *fix, float rp[3], float rv[3])
{
    float h = fmaxf(fix->h_acc, INS_GPS_HACC_MIN) * INS_GPS_POS_SCALE;
    float v = fmaxf(fix->v_acc, INS_GPS_VACC_MIN) * INS_GPS_POS_SCALE;
    float s = fmaxf(fix->s_acc, INS_GPS_SACC_MIN) * INS_GPS_VEL_SCALE;

    rp[0] = h * h;
    rp[1] = h * h;
    rp[2] = v * v;
    rv[0] = s * s;
    rv[1] = s * s;
    rv[2] = s * s;
}

/*
 * Restart from a fix: position and velocity are the GPS's, with the GPS's
 * uncertainty and no correlation with anything. The bias and speed scale are
 * kept - they are properties of the hardware, not of where the car is - unless
 * the numbers themselves have gone bad.
 */
static void reset_to_fix(ins_t *ins, const ins_gps_t *fix, const float ned[3])
{
    float rp[3], rv[3];
    bool  keep = ins->valid;

    for (uint32_t i = IB; i < INS_N; i++) {
        keep = keep && is_finite(ins->x[i]) && (ins->P[i][i] > 0.0f);
        for (uint32_t j = IB; j < INS_N; j++) {
            keep = keep && is_finite(ins->P[i][j]);
        }
    }

    gps_noise(fix, rp, rv);

    if (!keep) {
        (void)memset(ins->P, 0, sizeof(ins->P));
        for (uint32_t i = IB; i < IK; i++) {
            ins->x[i]     = 0.0f;
            ins->P[i][i]  = INS_SIGMA_BIAS0 * INS_SIGMA_BIAS0;
        }
        ins->x[IK]     = INS_K_INIT;
        ins->P[IK][IK] = INS_SIGMA_K0 * INS_SIGMA_K0;
    }

    for (uint32_t i = 0U; i < IB; i++) {
        for (uint32_t j = 0U; j < INS_N; j++) {
            ins->P[i][j] = 0.0f;
            ins->P[j][i] = 0.0f;
        }
    }
    for (uint32_t i = 0U; i < 3U; i++) {
        ins->x[IP + i]               = ned[i];
        ins->x[IV + i]               = fix->vel_ned[i];
        ins->P[IP + i][IP + i]       = rp[i];
        ins->P[IV + i][IV + i]       = rv[i];
    }

    if (ins->valid) {
        ins->resets++;
        ins->reanchor_s = 0.0f;
    }
    ins->valid       = true;
    ins->need_reset  = false;
    ins->reject_run  = 0U;
    ins->since_fix_s = 0.0f;
}

/*******************************************************************************
 * API
 ******************************************************************************/

void ins_init(ins_t *ins)
{
    (void)memset(ins, 0, sizeof(*ins));
    ins->state       = kInsWaiting;
    ins->since_fix_s = 1e9f;
    ins->reanchor_s  = 1e9f;
    ins->f_mean      = INS_G;
    ins->last_nis    = NAN;
    ins->x[IK]       = INS_K_INIT;
    ins->nhc_lever_x = INS_NHC_LEVER_X;
}

static void update_state(ins_t *ins)
{
    if (!ins->valid) {
        ins->state = kInsWaiting;
    } else if (ins->reanchor_s < INS_REANCHOR_SHOW_S) {
        ins->state = kInsReanchored;
    } else if (ins->since_fix_s > INS_DR_AFTER_S) {
        ins->state = kInsDeadReckoning;
    } else if (!ins->heading_ok) {
        ins->state = kInsWaiting;
    } else {
        ins->state = kInsAided;
    }
}

void ins_predict(ins_t *ins, const float q[4], const float accel_g[3], bool heading_ok,
                 float dt)
{
    float r[3][3];
    float a[3];
    float qa_h, qa_v;

    if ((ins == NULL) || !(dt > 0.0f) || (dt > INS_DT_MAX)) {
        return;
    }

    ins->heading_ok   = heading_ok;
    ins->since_fix_s += dt;
    ins->reanchor_s  += dt;

    quat_to_dcm(q, r);
    for (uint32_t i = 0U; i < 3U; i++) {
        ins->f_body[i] = accel_g[i] * INS_G - ins->x[IB + i];
    }

    if (!ins->valid) {
        update_state(ins);
        return;
    }

    /*
     * Without a heading the horizontal rows of R would rotate the car's
     * acceleration to an arbitrary compass direction. Zeroing them makes the
     * horizontal channel a constant-velocity model, and the same zeros in F
     * keep the bias from being blamed for what the GPS then corrects.
     */
    if (!heading_ok) {
        for (uint32_t j = 0U; j < 3U; j++) {
            r[0][j] = 0.0f;
            r[1][j] = 0.0f;
        }
    }

    for (uint32_t i = 0U; i < 3U; i++) {
        a[i] = r[i][0] * ins->f_body[0] + r[i][1] * ins->f_body[1] + r[i][2] * ins->f_body[2];
    }
    a[2] += INS_G;

    for (uint32_t i = 0U; i < 3U; i++) {
        ins->x[IP + i] += ins->x[IV + i] * dt + 0.5f * a[i] * dt * dt;
        ins->x[IV + i] += a[i] * dt;
    }

    /*
     * P = F P F^T + Q, F = I except
     *   dp/dv = I dt,  dp/db = -1/2 R dt^2,  dv/db = -R dt.
     * Rows of F are sparse, so F P is done by rows rather than as a full
     * multiply: row i of F P is row i of P plus the few extra terms.
     */
    for (uint32_t i = 0U; i < 3U; i++) {
        for (uint32_t j = 0U; j < INS_N; j++) {
            float pb = r[i][0] * ins->P[IB][j] + r[i][1] * ins->P[IB + 1U][j] +
                       r[i][2] * ins->P[IB + 2U][j];

            s_a[IP + i][j] = ins->P[IP + i][j] + dt * ins->P[IV + i][j] - 0.5f * dt * dt * pb;
            s_a[IV + i][j] = ins->P[IV + i][j] - dt * pb;
        }
    }
    for (uint32_t i = IB; i < INS_N; i++) {
        for (uint32_t j = 0U; j < INS_N; j++) {
            s_a[i][j] = ins->P[i][j];
        }
    }
    /* (F P) F^T: the same row operation on the columns. */
    for (uint32_t i = 0U; i < INS_N; i++) {
        for (uint32_t j = 0U; j < 3U; j++) {
            float pb = s_a[i][IB] * r[j][0] + s_a[i][IB + 1U] * r[j][1] + s_a[i][IB + 2U] * r[j][2];

            ins->P[i][IP + j] = s_a[i][IP + j] + dt * s_a[i][IV + j] - 0.5f * dt * dt * pb;
            ins->P[i][IV + j] = s_a[i][IV + j] - dt * pb;
        }
        for (uint32_t j = IB; j < INS_N; j++) {
            ins->P[i][j] = s_a[i][j];
        }
    }

    /* Q: white acceleration on each NED axis, integrated exactly over dt. */
    qa_v = INS_SIGMA_ACCEL * INS_SIGMA_ACCEL;
    qa_h = heading_ok ? qa_v : INS_SIGMA_ACCEL_NOHDG * INS_SIGMA_ACCEL_NOHDG;
    for (uint32_t i = 0U; i < 3U; i++) {
        float qa = (i < 2U) ? qa_h : qa_v;

        ins->P[IP + i][IP + i] += qa * dt * dt * dt / 3.0f;
        ins->P[IP + i][IV + i] += qa * dt * dt / 2.0f;
        ins->P[IV + i][IP + i] += qa * dt * dt / 2.0f;
        ins->P[IV + i][IV + i] += qa * dt;
        ins->P[IB + i][IB + i] += INS_SIGMA_BIAS_RW * INS_SIGMA_BIAS_RW * dt;
    }
    ins->P[IK][IK] += INS_SIGMA_K_RW * INS_SIGMA_K_RW * dt;

    for (uint32_t i = 0U; i < INS_N; i++) {
        if (!is_finite(ins->x[i])) {
            ins->faults++;
            ins->need_reset = true;
        }
    }
    if (!p_tidy(ins->P)) {
        ins->faults++;
        ins->need_reset = true;
    }

    update_state(ins);
}

ins_gps_result_t ins_update_gps(ins_t *ins, const ins_gps_t *fix)
{
    float H[M_MAX][INS_N];
    float y[M_MAX];
    float rp[3], rv[3];
    float ned[3];
    upd_t u;

    if ((ins == NULL) || (fix == NULL) || !fix->fix_ok || !(fix->h_acc <= INS_GPS_HACC_MAX)) {
        return kInsGpsIgnored;
    }

    if (!ins->origin_set) {
        set_origin(ins, fix);
    }
    fix_to_ned(ins, fix, ned);

    if (!ins->valid || ins->need_reset) {
        reset_to_fix(ins, fix, ned);
        update_state(ins);
        return kInsGpsReset;
    }

    gps_noise(fix, rp, rv);
    (void)memset(H, 0, sizeof(H));

    /* Position. */
    for (uint32_t i = 0U; i < 3U; i++) {
        H[i][IP + i] = 1.0f;
        y[i]         = ned[i] - ins->x[IP + i];
    }
    u = kf_update(ins, H, y, rp, 3U, INS_GATE_3DOF, &ins->last_nis);
    if (u == kUpdGated) {
        ins->gps_rejected++;
        if (++ins->reject_run >= INS_REANCHOR_N) {
            reset_to_fix(ins, fix, ned);
            update_state(ins);
            return kInsGpsReset;
        }
        update_state(ins);
        return kInsGpsRejected;
    }
    if (u == kUpdFault) {
        reset_to_fix(ins, fix, ned);
        update_state(ins);
        return kInsGpsReset;
    }
    ins->reject_run  = 0U;
    ins->since_fix_s = 0.0f;
    ins->gps_used++;

    /* Velocity, gated on its own: Doppler velocity survives the multipath
     * that throws a position out. */
    (void)memset(H, 0, sizeof(H));
    for (uint32_t i = 0U; i < 3U; i++) {
        H[i][IV + i] = 1.0f;
        y[i]         = fix->vel_ned[i] - ins->x[IV + i];
    }
    u = kf_update(ins, H, y, rv, 3U, INS_GATE_3DOF, NULL);
    if (u == kUpdGated) {
        ins->vel_rejected++;
    }

    update_state(ins);
    return kInsGpsAccepted;
}

void ins_update_nhc(ins_t *ins, const float q[4], const float rate_rad_s[3])
{
    float H[M_MAX][INS_N];
    float y[M_MAX];
    float r[3][3];
    float rn[M_MAX] = {INS_SIGMA_NHC_LAT * INS_SIGMA_NHC_LAT,
                       INS_SIGMA_NHC_VERT * INS_SIGMA_NHC_VERT, 0.0f};
    /*
     * What the IMU's own right and down velocity should be: zero at the rear
     * axle, plus omega x (IMU - axle) = omega x (l, 0, 0) = (0, l wz, -l wy).
     */
    float expect[2];

    if ((ins == NULL) || !ins->valid || ins->need_reset || !ins->heading_ok) {
        return;
    }
    expect[0] = ins->nhc_lever_x * rate_rad_s[2];
    expect[1] = -ins->nhc_lever_x * rate_rad_s[1];

    quat_to_dcm(q, r);
    (void)memset(H, 0, sizeof(H));

    /* Body right and down velocity, = column 2 and 3 of R dotted with v. */
    for (uint32_t a = 0U; a < 2U; a++) {
        float vb = 0.0f;

        for (uint32_t j = 0U; j < 3U; j++) {
            H[a][IV + j] = r[j][a + 1U];
            vb += r[j][a + 1U] * ins->x[IV + j];
        }
        y[a] = expect[a] - vb;
    }

    if (kf_update(ins, H, y, rn, 2U, INS_GATE_2DOF, NULL) == kUpdGated) {
        ins->nhc_rejected++;
    }
}

void ins_update_zupt(ins_t *ins)
{
    float H[M_MAX][INS_N];
    float y[M_MAX];
    float rn[M_MAX];

    if ((ins == NULL) || !ins->valid || ins->need_reset) {
        return;
    }

    (void)memset(H, 0, sizeof(H));
    for (uint32_t i = 0U; i < 3U; i++) {
        H[i][IV + i] = 1.0f;
        y[i]         = -ins->x[IV + i];
        rn[i]        = INS_SIGMA_ZUPT * INS_SIGMA_ZUPT;
    }

    if (kf_update(ins, H, y, rn, 3U, INS_GATE_3DOF, NULL) == kUpdOk) {
        ins->zupt_used++;
    }
}

void ins_update_speed(ins_t *ins, const float q[4], float rpm, float torque_pu)
{
    float H[M_MAX][INS_N];
    float y[M_MAX];
    float rn[M_MAX] = {INS_SIGMA_SPEED * INS_SIGMA_SPEED, 0.0f, 0.0f};
    float r[3][3];
    float krpm = rpm * 1e-3f;
    float vf   = 0.0f;

    if ((ins == NULL) || !ins->valid || ins->need_reset || !ins->heading_ok ||
        !is_finite(rpm)) {
        return;
    }
    /* Wheelspin under power, locked or sliding wheels under braking: either
     * way the motor is not measuring road speed. NAN torque means unknown. */
    if ((fabsf(torque_pu) > INS_SPEED_MAX_TORQUE) ||
        (fabsf(ins->f_body[0]) > INS_SPEED_MAX_ACCEL)) {
        return;
    }

    quat_to_dcm(q, r);
    (void)memset(H, 0, sizeof(H));
    for (uint32_t j = 0U; j < 3U; j++) {
        H[0][IV + j] = r[j][0];
        vf += r[j][0] * ins->x[IV + j];
    }
    H[0][IK] = -krpm;
    y[0]     = -(vf - ins->x[IK] * krpm);

    if (kf_update(ins, H, y, rn, 1U, INS_GATE_1DOF, NULL) == kUpdOk) {
        ins->speed_used++;
    }
}

bool ins_still(ins_t *ins, const float gyro_rad_s[3], const float accel_g[3], float dt)
{
    float w = sqrtf(gyro_rad_s[0] * gyro_rad_s[0] + gyro_rad_s[1] * gyro_rad_s[1] +
                    gyro_rad_s[2] * gyro_rad_s[2]);
    float f = INS_G * sqrtf(accel_g[0] * accel_g[0] + accel_g[1] * accel_g[1] +
                            accel_g[2] * accel_g[2]);
    float alpha;

    float d;

    if ((ins == NULL) || !(dt > 0.0f)) {
        return false;
    }

    /* Spread of |f| about its own running mean, not about 1 g: that keeps an
     * accelerometer scale error out of the decision. */
    alpha        = fminf(dt / INS_STILL_TAU_S, 1.0f);
    d            = f - ins->f_mean;
    ins->f_mean += alpha * d;
    ins->f_var  += alpha * (d * d - ins->f_var);
    ins->w_mean += alpha * (w - ins->w_mean);

    if ((ins->w_mean < INS_STILL_RATE) &&
        (ins->f_var < INS_STILL_ACCEL * INS_STILL_ACCEL)) {
        ins->still_s += dt;
    } else {
        ins->still_s = 0.0f;
    }
    return ins->still_s >= INS_STILL_TIME_S;
}

bool ins_position(const ins_t *ins, int32_t *lat_1e7, int32_t *lon_1e7, int32_t *hmsl_mm)
{
    if ((ins == NULL) || !ins->valid) {
        return false;
    }
    *lat_1e7 = ins->lat0_1e7 + round_i32(ins->x[IP] / ins->m_per_lat);
    *lon_1e7 = ins->lon0_1e7 + round_i32(ins->x[IP + 1U] / ins->m_per_lon);
    *hmsl_mm = ins->hmsl0_mm + round_i32(-ins->x[IP + 2U] * 1000.0f);
    return true;
}

void ins_velocity(const ins_t *ins, float v_ned[3])
{
    for (uint32_t i = 0U; i < 3U; i++) {
        v_ned[i] = ins->x[IV + i];
    }
}

float ins_height(const ins_t *ins)
{
    return -ins->x[IP + 2U];
}

float ins_hpos_std(const ins_t *ins)
{
    return sqrtf(ins->P[IP][IP] + ins->P[IP + 1U][IP + 1U]);
}

float ins_speed_scale(const ins_t *ins, float *std)
{
    if (std != NULL) {
        *std = sqrtf(ins->P[IK][IK]);
    }
    return ins->x[IK];
}
