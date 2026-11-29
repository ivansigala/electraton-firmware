/* Host test for the magnetometer path of nav/ahrs.c. */
#include <math.h>
#include <stdio.h>
#include "ahrs.h"

#define D2R (3.14159265358979 / 180.0)
#define DT  0.005f
static int fails, checks;
static void check(const char *name, double got, double want, double tol)
{
    checks++;
    if (fabs(got - want) > tol) { fails++; printf("FAIL %-52s got %+9.4f want %+9.4f (tol %.4f)\n", name, got, want, tol); }
    else printf("ok   %-52s got %+9.4f want %+9.4f\n", name, got, want);
}
static double wrapd(double a) { return remainder(a, 360.0); }

/* Truth: yaw/pitch/roll (deg) -> body FRD specific force and magnetic field. */
typedef struct { double yaw, pitch, roll; double mag_rot; double mag_scale; } truth_t;
static void sense(const truth_t *t, float f[3], float m[3])
{
    double y = t->yaw * D2R, p = t->pitch * D2R, r = t->roll * D2R;
    double cy = cos(y), sy = sin(y), cp = cos(p), sp = sin(p), cr = cos(r), sr = sin(r);
    double R[3][3] = {{cy*cp, cy*sp*sr - sy*cr, cy*sp*cr + sy*sr},
                      {sy*cp, sy*sp*sr + cy*cr, sy*sp*cr - cy*sr},
                      {-sp,   cp*sr,            cp*cr}};
    double dip = 45 * D2R, h = (t->mag_rot) * D2R;           /* mag_rot: field rotated about down */
    double me[3] = {cos(dip) * cos(h), cos(dip) * sin(h), sin(dip)};
    for (int i = 0; i < 3; i++) {
        f[i] = (float)(-R[2][i]);                             /* -R^T e3 */
        m[i] = (float)(t->mag_scale * (R[0][i]*me[0] + R[1][i]*me[1] + R[2][i]*me[2]));
    }
}
/* Run n IMU steps; mag every 8th (25 Hz); GPS every 20th (10 Hz) if speed > 0. */
static void run(ahrs_t *a, const truth_t *t, int n, float gyro_bias_z, float speed, double course_deg)
{
    for (int i = 0; i < n; i++) {
        float f[3], m[3], g[3] = {0, 0, gyro_bias_z};
        sense(t, f, m);
        ahrs_update(a, g, f, DT);
        if (i % 8 == 0) ahrs_update_mag(a, m);
        if (i % 20 == 0 && speed > 0) ahrs_update_course(a, true, speed, (float)(fmod(course_deg + 360, 360) * D2R), 0.05f);
    }
}
static double yawd(const ahrs_t *a) { float r, p, y; ahrs_euler(a, &r, &p, &y); return y / D2R; }

int main(void)
{
    ahrs_t a;

    /* M1: absolute heading at power-up, before any GPS. */
    { truth_t t = {70, 0, 0, 0, 1}; ahrs_init(&a); run(&a, &t, 200 * 4, 0, 0, 0);
      check("M1 yaw from mag at power-up (deg)", yawd(&a), 70, 0.5);
      check("M1 state unverified, no GPS yet", a.mag_state, kAhrsMagUnverified, 0); }

    /* M2: parked, gyro yaw bias appears after start-up, no GPS for 120 s. */
    { truth_t t = {70, 0, 0, 0, 1}; ahrs_init(&a); run(&a, &t, 200 * 4, 0, 0, 0);
      run(&a, &t, 200 * 120, 0.02f, 0, 0);
      check("M2 mag holds yaw vs 1.1 dps bias, 120 s (deg)", yawd(&a), 70, 2.0);
      ahrs_init(&a); { truth_t t0 = t; t0.mag_scale = 0; } }

    /* M3: GPS agrees -> trusted. */
    { truth_t t = {30, 0, 0, 0, 1}; ahrs_init(&a); run(&a, &t, 200 * 4, 0, 0, 0);
      run(&a, &t, 200 * 2, 0, 6.0f, 30);
      check("M3 GPS agrees: trusted", a.mag_state, kAhrsMagTrusted, 0);
      check("M3 mag-GPS difference (deg)", a.mag_gps_err / D2R, 0, 0.5); }

    /* M4: magnetometer mounted 30 deg off. Dropped at first GPS check, offset
     *     learned while driving, trusted again, then holds yaw when parked. */
    { truth_t t = {0, 0, 0, -30, 1};  /* field rotated: mag reads heading +30 */
      ahrs_init(&a); run(&a, &t, 200 * 4, 0, 0, 0);
      check("M4 power-up yaw is the mag's, 30 deg off (deg)", yawd(&a), 30, 0.5);
      run(&a, &t, 200 * 1, 0, 6.0f, 0);
      check("M4 first GPS check drops it", a.mag_state, kAhrsMagRejected, 0);
      check("M4 yaw follows GPS, not mag (deg)", yawd(&a), 0, 0.5);
      run(&a, &t, 200 * 90, 0, 6.0f, 0);
      check("M4 offset learned from GPS (deg)", a.mag_offset / D2R, -30, 1.0);
      check("M4 trusted again after learning", a.mag_state, kAhrsMagTrusted, 0);
      run(&a, &t, 200 * 120, 0.02f, 0, 0);
      check("M4 parked 120 s with 1.1 dps bias: yaw (deg)", yawd(&a), 0, 2.0); }

    /* M5: motor current: field strength +30% -> every sample ignored. */
    { truth_t t = {0, 0, 0, 0, 1}; ahrs_init(&a); run(&a, &t, 200 * 4, 0, 0, 0);
      run(&a, &t, 200 * 2, 0, 6.0f, 0);
      uint32_t used = a.mag_used, dist = a.mag_disturbed;
      truth_t tm = t; tm.mag_scale = 1.3; tm.mag_rot = 60;
      run(&a, &tm, 200 * 5, 0, 0, 0);
      check("M5 disturbed samples used", a.mag_used - used, 0, 0);
      check("M5 disturbed samples counted (25 Hz x 5 s)", a.mag_disturbed - dist, 125, 1);
      check("M5 yaw unaffected (deg)", yawd(&a), 0, 0.2); }

    /* M6: disturbance that keeps strength and dip but turns the heading 17 deg:
     *     inside the per-sample gate, outside the GPS tolerance -> dropped. */
    { truth_t t = {0, 0, 0, 0, 1}; ahrs_init(&a); run(&a, &t, 200 * 4, 0, 0, 0);
      run(&a, &t, 200 * 2, 0, 6.0f, 0);
      truth_t tm = t; tm.mag_rot = -17;
      run(&a, &tm, 200 * 10, 0, 6.0f, 0);
      check("M6 heading-only disturbance: dropped", a.mag_state, kAhrsMagRejected, 0);
      check("M6 yaw stays on GPS (deg)", yawd(&a), 0, 1.0);
      run(&a, &t, 200 * 2, 0, 6.0f, 0);
      check("M6 disturbance gone: trusted again", a.mag_state, kAhrsMagTrusted, 0); }

    /* M7: tilt compensation - pitched and rolled, heading still right. */
    { truth_t t = {120, 15, -10, 0, 1}; ahrs_init(&a); run(&a, &t, 200 * 4, 0, 0, 0);
      float r, p, y; ahrs_euler(&a, &r, &p, &y);
      check("M7 tilted 15/-10: yaw (deg)", wrapd(y / D2R), 120, 0.5);
      check("M7 tilted: pitch (deg)", p / D2R, 15, 0.3);
      check("M7 tilted: roll (deg)", r / D2R, -10, 0.3); }

    /* M8: no magnetometer samples at all: behaves exactly as GPS-only. */
    { ahrs_init(&a); truth_t t = {0, 0, 0, 0, 1}; float f[3], m[3]; sense(&t, f, m);
      for (int i = 0; i < 200 * 4; i++) { float g[3] = {0, 0, 0}; ahrs_update(&a, g, f, DT); }
      check("M8 no mag: yaw relative 0 (deg)", yawd(&a), 0, 0.01);
      check("M8 no mag: GPS check never ran", isnan(a.mag_gps_err), 1, 0); }

    /* M9: a 90 s steady turn at 20 deg/s, 8 m/s, gyro scale error 2%: the GPS
     *     course is rejected the whole time (turn rate gate), the trusted mag
     *     keeps yaw on the truth. Without mag samples it would drift. */
    for (int use_mag = 1; use_mag >= 0; use_mag--) {
        truth_t t = {0, 0, 0, 0, 1}; ahrs_init(&a); run(&a, &t, 200 * 4, 0, 0, 0);
        run(&a, &t, 200 * 2, 0, 8.0f, 0);
        double rate = 20.0;
        for (int i = 0; i < 200 * 90; i++) {
            float f[3], m[3]; t.yaw += rate * DT; sense(&t, f, m);
            f[1] += (float)(rate * D2R * 8.0 / 9.80665);            /* centripetal */
            float g[3] = {0, 0, (float)(rate * D2R * 1.02)};
            ahrs_update(&a, g, f, DT);
            if (use_mag && i % 8 == 0) ahrs_update_mag(&a, m);
            if (i % 20 == 0) ahrs_update_course(&a, true, 8.0f, (float)(fmod(t.yaw, 360) * D2R), 0.05f);
        }
        double e = wrapd(yawd(&a) - t.yaw);
        if (use_mag) check("M9 90 s turn, gyro 2% scale error: yaw error (deg)", e, 0, 2.0);
        else printf("     (same turn without magnetometer: yaw error %.1f deg)\n", e);
    }

    printf("\n%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
