/*
 * can2wheel.c - send the PMAC motor controller's telemetry from can0 to the
 * steering-wheel dashboard over Wi-Fi.
 *
 *   can0 --SocketCAN--> pmac.c decode --> pmac_telem_t --UDP broadcast--> wheel
 *
 * The same decode and the same message as vtx/can2m33 (which sends it to the
 * M33 over RPMsg): speaker/pmac.c and mavlink_vtx/comms/pmac_telem.h. Each
 * message is one UDP datagram to PMAC_TELEM_UDP_PORT. The wheel (ESP32-C6,
 * wheel_firmware/v1) turns motor rpm into road speed itself, so the gearing
 * and wheel size live in one place.
 *
 * Broadcast by default (255.255.255.255), so neither end needs to know the
 * other's address: it works whether the board and the wheel share an existing
 * network or the board is connected to the wheel's own access point. -d sends
 * to one address instead.
 *
 * Only reads can0, never transmits, so it runs next to speaker and can2m33.
 * Wi-Fi coming and going is expected: a failed send is counted and retried at
 * the next period, never fatal.
 *
 * If the CAN interface is down it is brought up at 500 kbit/s first
 * (speaker/can_setup.c); if it is already up it is left as it is.
 *
 * Build (see README.md):
 *   gcc -O2 -Wall -Wextra -I../vtx/mavlink_vtx/comms -I../speaker \
 *       -o can2wheel can2wheel.c ../speaker/pmac.c ../speaker/can_setup.c
 */

#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <net/if.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <linux/can.h>
#include <linux/can/raw.h>

#include "can_setup.h"
#include "pmac.h"
#include "pmac_telem.h"

/* As can2m33: a value older than this is not marked valid (~12 missed 40 ms
 * TPDO cycles), and the heartbeat is much slower than the TPDOs. */
#define VALUE_STALE_S  0.5
#define NMT_STALE_S    5.0

/* pmac_telem_t.v[] slot -> pmac.c signal. Same table as can2m33.c. */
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

static volatile sig_atomic_t stop = 0;
static void on_signal(int sig) { (void)sig; stop = 1; }

static double now_s(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static void usage(const char *me)
{
    fprintf(stderr,
"usage: %s [options]\n"
"  -i <if>    CAN interface (default can0)\n"
"  -n <id>    PMAC node id (default 1)\n"
"  -r <hz>    messages per second to the wheel, 1..50 (default 20)\n"
"  -d <ip>    destination address (default 255.255.255.255, broadcast)\n"
"  -p <port>  UDP port (default %u)\n"
"  -I <if>    send only through this network interface, e.g. mlan0\n"
"  -v         one status line per second\n"
"  -b <bit/s> CAN bitrate it brings the interface up at (default 500000)\n"
"  --can-reset     reconfigure the interface even if already up with other settings\n"
"  --no-can-setup  leave the interface exactly as it is\n"
"\n"
"A CAN interface that is down is brought up at the bitrate above; one that is\n"
"already up is left alone.\n", me, PMAC_TELEM_UDP_PORT);
}

/* ---------------------------------------------------------------- CAN --- */

static int can_open(const char *ifname)
{
    struct sockaddr_can addr;
    struct ifreq ifr;
    int fd = socket(PF_CAN, SOCK_RAW, CAN_RAW);

    if (fd < 0) { perror("socket"); return -1; }
    memset(&ifr, 0, sizeof ifr);
    strncpy(ifr.ifr_name, ifname, IFNAMSIZ - 1);
    if (ioctl(fd, SIOCGIFINDEX, &ifr) < 0) { perror(ifname); close(fd); return -1; }
    memset(&addr, 0, sizeof addr);
    addr.can_family  = AF_CAN;
    addr.can_ifindex = ifr.ifr_ifindex;
    if (bind(fd, (struct sockaddr *)&addr, sizeof addr) < 0) { perror("bind"); close(fd); return -1; }
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    return fd;
}

/* Read every frame waiting. Returns frames read, or -1 if the interface went
 * away for good (it is not reopened: an interface that vanished needs a
 * restart). An interface taken down and brought back up is not that. */
static int can_drain(int fd, pmac_state *st, unsigned long *nframes)
{
    struct can_frame fr;
    int n = 0;

    for (;;) {
        ssize_t r = read(fd, &fr, sizeof fr);
        if (r < 0) {
            if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return n;
            if (errno == ENETDOWN) {
                /* Taken down, e.g. by another program reconfiguring it: the
                 * socket works again once it is back up. Reported once per
                 * time it goes down. */
                fprintf(stderr, "can2wheel: CAN interface went down, waiting for it\n");
                return n;
            }
            perror("can read");
            return -1;
        }
        if (r != (ssize_t)sizeof fr) continue;
        if (fr.can_id & (CAN_ERR_FLAG | CAN_RTR_FLAG | CAN_EFF_FLAG)) continue;
        pmac_feed(st, now_s(), fr.can_id & CAN_SFF_MASK, fr.can_dlc > 8 ? 8 : fr.can_dlc,
                  fr.data, NULL);
        n++;
        (*nframes)++;
    }
}

/* ---------------------------------------------------------------- UDP --- */

static int udp_open(const char *bind_if)
{
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    int one = 1;

    if (fd < 0) { perror("udp socket"); return -1; }
    if (setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &one, sizeof one) < 0) {
        perror("SO_BROADCAST"); close(fd); return -1;
    }
    if (bind_if && setsockopt(fd, SOL_SOCKET, SO_BINDTODEVICE, bind_if,
                              (socklen_t)strlen(bind_if) + 1) < 0) {
        perror(bind_if); close(fd); return -1;
    }
    return fd;
}

/* ------------------------------------------------------------- message --- */

/* Same as can2m33.c's build(). */
static void build(pmac_telem_t *m, const pmac_state *st, double t, uint32_t seq)
{
    memset(m, 0, sizeof *m);
    m->magic   = PMAC_TELEM_MAGIC;
    m->version = PMAC_TELEM_VERSION;
    m->seq     = seq;
    m->nmt     = (st->nmt_state >= 0 && t - st->t_hb < NMT_STALE_S)
                     ? (uint8_t)st->nmt_state : PMAC_NMT_NONE;
    /* As can_feed.c reads it: an EMCY with code 0000 means "cleared". */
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

int main(int argc, char **argv)
{
    const char *ifn = "can0", *dest = "255.255.255.255", *bind_if = NULL;
    int node = 1, verbose = 0, can_setup_mode = 1;
    unsigned bitrate = CAN_SETUP_DEFAULT_BITRATE;
    unsigned long port = PMAC_TELEM_UDP_PORT;
    double rate = 20.0;

    for (int a = 1; a < argc; a++) {
        if      (!strcmp(argv[a], "-i") && a + 1 < argc) ifn = argv[++a];
        else if (!strcmp(argv[a], "-n") && a + 1 < argc) node = atoi(argv[++a]);
        else if (!strcmp(argv[a], "-r") && a + 1 < argc) rate = atof(argv[++a]);
        else if (!strcmp(argv[a], "-d") && a + 1 < argc) dest = argv[++a];
        else if (!strcmp(argv[a], "-p") && a + 1 < argc) port = strtoul(argv[++a], NULL, 10);
        else if (!strcmp(argv[a], "-I") && a + 1 < argc) bind_if = argv[++a];
        else if (!strcmp(argv[a], "-v")) verbose = 1;
        else if (!strcmp(argv[a], "-b") && a + 1 < argc) bitrate = (unsigned)strtoul(argv[++a], NULL, 10);
        else if (!strcmp(argv[a], "--can-reset")) can_setup_mode = 2;
        else if (!strcmp(argv[a], "--no-can-setup")) can_setup_mode = 0;
        else { usage(argv[0]); return strcmp(argv[a], "-h") && strcmp(argv[a], "--help") ? 2 : 0; }
    }
    struct sockaddr_in to;
    memset(&to, 0, sizeof to);
    to.sin_family = AF_INET;
    to.sin_port   = htons((uint16_t)port);
    if (node < 1 || node > 127 || !(rate >= 1.0 && rate <= 50.0) ||
        bitrate < 10000U || bitrate > 1000000U || port < 1 || port > 65535 ||
        inet_pton(AF_INET, dest, &to.sin_addr) != 1) { usage(argv[0]); return 2; }

    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_signal;
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);

    if (can_setup_mode)
        (void)can_setup(ifn, bitrate, can_setup_mode == 2, stderr);
    int can_fd = can_open(ifn);
    if (can_fd < 0) return 1;
    int udp_fd = udp_open(bind_if);
    if (udp_fd < 0) { close(can_fd); return 1; }

    pmac_state st;
    pmac_init(&st, node);

    uint32_t seq = 0;
    unsigned long nframes = 0, nsent = 0, nfail = 0;
    int net_down_said = 0;
    const double period = 1.0 / rate;
    double t_next = now_s(), t_status = now_s() + 1.0;

    fprintf(stderr, "can2wheel: %s node %d -> %s:%lu%s%s at %.0f Hz\n", ifn, node, dest, port,
            bind_if ? " via " : "", bind_if ? bind_if : "", rate);

    while (!stop) {
        double t = now_s();
        int wait_ms = (int)((t_next - t) * 1000.0);
        struct pollfd p = { .fd = can_fd, .events = POLLIN };

        if (wait_ms > 0 && poll(&p, 1, wait_ms) > 0 && can_drain(can_fd, &st, &nframes) < 0)
            break;

        t = now_s();
        if (t < t_next) continue;
        t_next += period;
        if (t_next < t) t_next = t + period;       /* fell behind: do not burst */

        pmac_telem_t m;
        build(&m, &st, t, seq);
        if (sendto(udp_fd, &m, sizeof m, 0, (struct sockaddr *)&to, sizeof to) == (ssize_t)sizeof m) {
            seq++;
            nsent++;
            if (net_down_said) {
                fprintf(stderr, "can2wheel: sending again\n");
                net_down_said = 0;
            }
        } else {
            /* Wi-Fi not associated yet, or dropped: keep trying every period,
             * say so once per outage. */
            nfail++;
            if (!net_down_said) {
                fprintf(stderr, "can2wheel: send to %s failed (%s), retrying\n", dest, strerror(errno));
                net_down_said = 1;
            }
        }

        if (verbose && t >= t_status) {
            t_status = t + 1.0;
            printf("%s  frames %lu  sent %lu  fail %lu  valid 0x%03X  nmt %s  speed %.0f rpm"
                   "  Vcap %.1f V  Ibat %.1f A  Tmot %.0f C  fault %u\n",
                   net_down_said ? "----" : "SEND", nframes, nsent, nfail, (unsigned)m.valid,
                   pmac_nmt_name(m.nmt == PMAC_NMT_NONE ? -1 : m.nmt),
                   m.v[PMAC_TV_SPEED_RPM], m.v[PMAC_TV_CAP_V], m.v[PMAC_TV_BATT_A],
                   m.v[PMAC_TV_MOTOR_C], (unsigned)m.fault_id);
            fflush(stdout);
        }
    }

    close(udp_fd);
    close(can_fd);
    fprintf(stderr, "can2wheel: stopped, %lu CAN frames, %lu messages sent\n", nframes, nsent);
    return 0;
}
