/* Host test for nav/ahrs.c: synthetic sensor data from a known truth. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ahrs.h"

#define D2R (3.14159265358979 / 180.0)
#define DT  0.005f
static int fails, checks;

static void check(const char *name, double got, double want, double tol)
{
    checks++;
    if (fabs(got - want) > tol) { fails++; printf("FAIL %-44s got %+.5f want %+.5f (tol %.5f)\n", name, got, want, tol); }
    else printf("ok   %-44s got %+.5f want %+.5f\n", name, got, want);
}

static double noise(double s) { return s * ((rand() / (double)RAND_MAX) * 2.0 - 1.0); }

/* Independent reference: rotation matrix from q, then ZYX angles from the matrix. */
static void ref_euler(const float q[4], double *r, double *p, double *y)
{
    double w = q[0], x = q[1], yy = q[2], z = q[3];
    double R00 = 1 - 2 * (yy * yy + z * z), R10 = 2 * (x * yy + w * z), R20 = 2 * (x * z - w * yy);
    double R21 = 2 * (yy * z + w * x), R22 = 1 - 2 * (x * x + yy * yy);
    *y = atan2(R10, R00); *p = -asin(R20); *r = atan2(R21, R22);
}

/* Specific force for a body at rest with roll/pitch (g, FRD). */
static void still_accel(double roll, double pitch, float f[3])
{
    f[0] = (float)(sin(pitch));
    f[1] = (float)(-sin(roll) * cos(pitch));
    f[2] = (float)(-cos(roll) * cos(pitch));
}

static void settle(ahrs_t *a, const float bias[3], double roll, double pitch)
{
    float g[3], f[3];
    for (int i = 0; i < 400 * 3; i++) {
        still_accel(roll, pitch, f);
        for (int k = 0; k < 3; k++) { g[k] = bias[k] + (float)noise(0.002); f[k] += (float)noise(0.003); }
        ahrs_update(a, g, f, DT);
    }
}

int main(void)
{
    ahrs_t a; float r, p, y;
    const float bias[3] = {0.01f, -0.02f, 0.005f};

    /* 1. Parked level, biased gyro: bias measured, then 60 s of no drift. */
    ahrs_init(&a); settle(&a, bias, 0, 0);
    check("1 settled into running", a.state == kAhrsRunning, 1, 0);
    for (int i = 0; i < 200 * 60; i++) { float g[3], f[3]; still_accel(0, 0, f);
        for (int k = 0; k < 3; k++) g[k] = bias[k] + (float)noise(0.002); ahrs_update(&a, g, f, DT); }
    ahrs_euler(&a, &r, &p, &y);
    check("1 level roll (deg)", r / D2R, 0, 0.3); check("1 level pitch (deg)", p / D2R, 0, 0.3);
    check("1 yaw drift after 60 s, no GPS (deg)", y / D2R, 0, 1.0);

    /* 2. Parked on a slope. */
    ahrs_init(&a); settle(&a, bias, 30 * D2R, -20 * D2R);
    for (int i = 0; i < 200 * 5; i++) { float g[3], f[3]; still_accel(30 * D2R, -20 * D2R, f);
        for (int k = 0; k < 3; k++) g[k] = bias[k]; ahrs_update(&a, g, f, DT); }
    ahrs_euler(&a, &r, &p, &y);
    check("2 slope roll (deg)", r / D2R, 30, 0.3); check("2 slope pitch (deg)", p / D2R, -20, 0.3);

    /* 3. Gyro integration: level, 0.5 rad/s yaw for 2 s. */
    ahrs_init(&a); settle(&a, bias, 0, 0);
    for (int i = 0; i < 400; i++) { float g[3] = {bias[0], bias[1], bias[2] + 0.5f}, f[3]; still_accel(0, 0, f);
        ahrs_update(&a, g, f, DT); }
    ahrs_euler(&a, &r, &p, &y);
    check("3 yaw after 0.5 rad/s x 2 s (rad)", y, 1.0, 0.01);

    /* 4. Euler extraction against the matrix reference, random attitudes. */
    { double worst = 0; srand(7);
      for (int n = 0; n < 20000; n++) {
        for (int k = 0; k < 4; k++) a.q[k] = (float)noise(1.0);
        double nn = sqrt(a.q[0]*a.q[0]+a.q[1]*a.q[1]+a.q[2]*a.q[2]+a.q[3]*a.q[3]);
        for (int k = 0; k < 4; k++) a.q[k] = (float)(a.q[k] / nn);
        double rr, pp, yy; ref_euler(a.q, &rr, &pp, &yy); ahrs_euler(&a, &r, &p, &y);
        if (fabs(pp) > 85 * D2R) continue;            /* gimbal lock: roll/yaw split is arbitrary */
        double e = fmax(fabs(remainder(r - rr, 2*M_PI)), fmax(fabs(p - pp), fabs(remainder(y - yy, 2*M_PI))));
        if (e > worst) worst = e; }
      check("4 euler vs matrix reference, worst (deg)", worst / D2R, 0, 0.01); }

    /* 5. Course alignment, then tracking a 0.2 rad change. */
    ahrs_init(&a); settle(&a, bias, 0, 0);
    ahrs_update_course(&a, true, 5.0f, 1.0f, 0.05f);
    ahrs_euler(&a, &r, &p, &y);
    check("5 first course snaps yaw (rad)", y, 1.0, 0.001);
    check("5 aligned flag", a.yaw_aligned, 1, 0);
    for (int i = 0; i < 200 * 5; i++) { float g[3] = {bias[0], bias[1], bias[2]}, f[3]; still_accel(0, 0, f);
        ahrs_update(&a, g, f, DT); if (i % 20 == 0) ahrs_update_course(&a, true, 5.0f, 1.2f, 0.05f); }
    ahrs_euler(&a, &r, &p, &y);
    check("5 yaw follows course to 1.2 (rad)", y, 1.2, 0.005);

    /* 6. Steady turn at 10 m/s, 0.3 rad/s, level: centripetal 0.306 g sideways. */
    for (int comp = 1; comp >= 0; comp--) {
        ahrs_init(&a); settle(&a, bias, 0, 0);
        for (int i = 0; i < 200 * 20; i++) {
            float g[3] = {bias[0], bias[1], bias[2] + 0.3f};
            float f[3] = {0.0f, (float)(0.3 * 10.0 / 9.80665), -1.0f};
            ahrs_update(&a, g, f, DT);
            if (i % 20 == 0) ahrs_update_course(&a, comp != 0, 10.0f, -1.0f, 1.0f);
        }
        ahrs_euler(&a, &r, &p, &y);
        if (comp) check("6 turn, centripetal removed: roll (deg)", r / D2R, 0, 0.5);
        else      printf("     (same turn without GPS speed: roll %.1f deg - what the compensation prevents)\n", r / D2R);
    }

    /* 7. Reversing: aligned at 0, then course reads pi for 3 s. */
    ahrs_init(&a); settle(&a, bias, 0, 0);
    ahrs_update_course(&a, true, 5.0f, 0.0f, 0.05f);
    for (int i = 0; i < 200 * 3; i++) { float g[3] = {bias[0], bias[1], bias[2]}, f[3]; still_accel(0, 0, f);
        ahrs_update(&a, g, f, DT); if (i % 20 == 0) ahrs_update_course(&a, true, 4.0f, 3.14159f, 0.05f); }
    ahrs_euler(&a, &r, &p, &y);
    check("7 reversing course ignored: yaw (rad)", y, 0.0, 0.01);

    /* 8. Gyro yaw bias that appears after start-up, held off by the course. */
    ahrs_init(&a); settle(&a, bias, 0, 0);
    ahrs_update_course(&a, true, 8.0f, 0.5f, 0.05f);
    for (int i = 0; i < 200 * 120; i++) { float g[3] = {bias[0], bias[1], bias[2] + 0.02f}, f[3]; still_accel(0, 0, f);
        ahrs_update(&a, g, f, DT); if (i % 20 == 0) ahrs_update_course(&a, true, 8.0f, 0.5f, 0.05f); }
    ahrs_euler(&a, &r, &p, &y);
    check("8 +1.1 dps new yaw bias, after 120 s (rad)", y, 0.5, 0.005);
    check("8 bias learned by i_term (rad/s)", -a.i_term[2], 0.02, 0.003);

    /* 9. No still period at boot: still starts, within the timeout. */
    ahrs_init(&a);
    for (int i = 0; i < 200 * 11; i++) { float g[3] = {0.2f, 0.0f, 0.3f}, f[3]; still_accel(0, 0, f); ahrs_update(&a, g, f, DT); }
    check("9 moving at boot: running after timeout", a.state == kAhrsRunning, 1, 0);

    printf("\n%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
