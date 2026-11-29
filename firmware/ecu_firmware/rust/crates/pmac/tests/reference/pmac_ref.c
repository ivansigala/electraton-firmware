/*
 * pmac_ref.c - the C side of the differential test.
 *
 * Runs a candump -L log through the decoder the car uses today (speaker/pmac.c)
 * and prints, for every line of the log, how the line was read and the whole
 * decoder state after it. It also builds the telemetry message as can2wheel.c
 * does, every 50 ms of log time starting 7 ms after the first frame and for
 * 5.5 s after the last one, and prints its 52 bytes.
 *
 * tests/differential.rs replays the same log through the Rust crate and must
 * produce the same text. scripts/make_expected.sh builds and runs this file.
 *
 * Output, one line each:
 *   M <seq> <52 bytes in hex>                         a telemetry message
 *   <line> SKIP | BAD                                 a line that is not a frame
 *   <line> <KIND> [tpdo] sync=.. tpdo=.. lenerr=.. emcy=<n>:<code>:<reg>:<fault>
 *          nmt=<state or -1> sig=<raw>:<value as IEEE-754 bits>,... ('-' = never received)
 */
#include <stdio.h>
#include <string.h>

#include "pmac.h"
#include "pmac_telem.h"

#define VALUE_STALE_S  0.5
#define NMT_STALE_S    5.0

#define TICK_OFFSET_S  0.007
#define TICK_PERIOD_S  0.050
#define TAIL_S         5.5

static const int k_map[PMAC_TV_COUNT] = {
    [PMAC_TV_SPEED_RPM]  = SIG_SPEED,
    [PMAC_TV_TORQUE_PU]  = SIG_TORQUE,
    [PMAC_TV_BATT_A]     = SIG_BATT_I,
    [PMAC_TV_CAP_V]      = SIG_CAP_V,
    [PMAC_TV_MOTOR_C]    = SIG_MOTOR_TEMP,
    [PMAC_TV_HEATSINK_C] = SIG_HEATSINK_TEMP,
    [PMAC_TV_IQ_A]       = SIG_IQ,
    [PMAC_TV_ID_A]       = SIG_ID,
    [PMAC_TV_MOD_PCT]    = SIG_MODULATION,
};

/* build() of wheel_link/can2wheel.c, unchanged. */
static void build(pmac_telem_t *m, const pmac_state *st, double t, uint32_t seq)
{
    memset(m, 0, sizeof *m);
    m->magic   = PMAC_TELEM_MAGIC;
    m->version = PMAC_TELEM_VERSION;
    m->seq     = seq;
    m->nmt     = (st->nmt_state >= 0 && t - st->t_hb < NMT_STALE_S)
                     ? (uint8_t)st->nmt_state : PMAC_NMT_NONE;
    if (st->n_emcy && st->emcy_code) {
        m->fault_id  = st->fault_id;
        m->emcy_code = st->emcy_code;
    }
    for (int i = 0; i < PMAC_TV_COUNT; i++) {
        int s = k_map[i];
        m->v[i] = (float)st->v[s];
        if (st->have[s] && t - st->t_sig[s] < VALUE_STALE_S)
            m->valid |= 1UL << i;
    }
}

static void print_message(const pmac_state *st, double t, uint32_t seq)
{
    pmac_telem_t m;
    const uint8_t *b = (const uint8_t *)&m;

    build(&m, st, t, seq);
    printf("M %u ", (unsigned)seq);
    for (size_t i = 0; i < sizeof m; i++)
        printf("%02x", b[i]);
    printf("\n");
}

static void print_state(const pmac_state *s)
{
    printf(" sync=%lu tpdo=", s->n_sync);
    for (int k = 0; k < PMAC_NTPDO; k++)
        printf("%s%lu", k ? "," : "", s->n_tpdo[k]);
    printf(" lenerr=");
    for (int k = 0; k < PMAC_NTPDO; k++)
        printf("%s%lu", k ? "," : "", s->n_len_err[k]);
    printf(" emcy=%lu:%04x:%02x:%04x nmt=%d sig=", s->n_emcy, (unsigned)s->emcy_code,
           (unsigned)s->emcy_reg, (unsigned)s->fault_id, s->nmt_state);
    for (int i = 0; i < SIG_COUNT; i++) {
        if (i)
            printf(",");
        if (s->have[i]) {
            unsigned long long bits;
            memcpy(&bits, &s->v[i], sizeof bits);
            printf("%d:%016llx", (int)s->raw[i], bits);
        } else {
            printf("-");
        }
    }
}

int main(int argc, char **argv)
{
    static const char *const kind_name[] = { "OTHER", "SYNC", "TPDO", "EMCY", "HEARTBEAT", "NMT" };
    char line[256];
    pmac_state st;
    double t = 0.0, t_start = 0.0;
    unsigned long tick = 0;
    uint32_t seq = 0;
    int lineno = 0, started = 0;
    FILE *f;

    if (argc != 2) {
        fprintf(stderr, "usage: %s <candump -L log>\n", argv[0]);
        return 2;
    }
    f = fopen(argv[1], "r");
    if (!f) {
        perror(argv[1]);
        return 1;
    }
    pmac_init(&st, 1);

    while (fgets(line, sizeof line, f)) {
        uint32_t id = 0;
        uint8_t d[8] = { 0 };
        int len = 0, which = 0;
        int r = pmac_parse_candump(line, &t, &id, &len, d);

        lineno++;
        if (r != 1) {
            printf("%d %s\n", lineno, r == 0 ? "SKIP" : "BAD");
            continue;
        }
        if (!started) {
            t_start = t + TICK_OFFSET_S;
            started = 1;
        }
        /* The messages due before this frame, built from the state before it. */
        while (t_start + (double)tick * TICK_PERIOD_S <= t)
            print_message(&st, t_start + (double)tick++ * TICK_PERIOD_S, seq++);

        frame_kind k = pmac_feed(&st, t, id, len, d, &which);
        printf("%d %s", lineno, kind_name[k]);
        if (k == FR_TPDO)
            printf(" %d", which);
        print_state(&st);
        printf("\n");
    }
    fclose(f);

    while (started && t_start + (double)tick * TICK_PERIOD_S <= t + TAIL_S)
        print_message(&st, t_start + (double)tick++ * TICK_PERIOD_S, seq++);
    return 0;
}
