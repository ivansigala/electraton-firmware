/*
 * canlog.c - record every frame on the CAN bus to disk, to analyse later.
 *
 *   can0 --SocketCAN--> canlog --> /home/root/irt/canlog/logs/<session>/can0_000.log
 *
 * The car's black box: it runs from boot to power-off next to speaker and
 * can2wheel, reads can0 and never transmits.
 *
 * Format: candump -L lines ("log file" format), one frame per line,
 *   (1754408630.123456) can0 391#0011223344556677
 * which the usual CAN tools read: can-utils (canplayer, log2asc, ...),
 * python-can, SavvyCAN, cantools, and this repo's speaker
 * (`speaker -r <log> --csv`), which decodes the PMAC TPDOs into engineering
 * units.
 *
 * Everything the controller hands up: data frames of every id (standard and
 * extended), remote frames, and its error frames (bus-off, error-passive,
 * protocol errors...), so a bus problem is in the log where it happened.
 *
 * One session per start, normally one per boot:
 *   logs/0007_20250805-154350/
 *       can0_000.log   the frames; a new part every -s MB
 *       can0_001.log
 *       session.txt    when, how many, what was lost, a per-id table and the
 *                      interface's error counters. Rewritten every 10 s.
 * The number in front orders the sessions even when the board's clock is
 * wrong (no network time in the car): the date is only as good as the clock.
 *
 * Power is cut at any moment (the car is switched off, not shut down), so the
 * data is pushed to the eMMC every second (fdatasync) and a power cut loses at
 * most about the last second. session.txt is replaced atomically.
 *
 * Timestamps are the kernel's receive time, on a timeline that cannot jump:
 * if the wall clock is set while logging (network time arriving on the bench
 * hotspot), the log carries on smoothly and session.txt records the step, so
 * the true time can be worked out afterwards.
 *
 * Never deletes anything. With less than -f MB free on the disk it stops
 * writing, counts the frames it could not keep, and starts a new part once
 * there is room again. Copy the logs off with canlog_pull.sh.
 *
 * Build (see README.md):
 *   gcc -O2 -Wall -Wextra -I../speaker -o canlog canlog.c ../speaker/can_setup.c
 */

#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <net/if.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/types.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>
#include <linux/can.h>
#include <linux/can/raw.h>

#include "can_setup.h"

#define DEF_DIR       "/home/root/irt/canlog/logs"
#define VERSION_FILE  "/home/root/irt/VERSION"      /* written by imx93_setup.sh */
#define DEF_PART_MB   32UL
#define DEF_FLOOR_MB  512UL
#define RESUME_MB     64UL          /* above the floor before writing again */

#define NS            1000000000LL
#define SYNC_NS       (1 * NS)      /* fdatasync period                     */
#define META_NS       (10 * NS)     /* session.txt rewrite period           */
#define SPACE_NS      (5 * NS)      /* free-space check period              */
#define RETRY_NS      (5 * NS)      /* after a write error                  */
#define STEP_NS       (NS / 10)     /* a wall-clock change this big = a step */
#define MAX_AGE_NS    (10 * NS)     /* a receive stamp older than this is not believed */
#define MAX_STEPS     16
#define RCVBUF_BYTES  (8 * 1024 * 1024)  /* ~8000 frames: seconds of slack if the disk stalls */

/* can_id error class bits (linux/can/error.h), by value so older headers do. */
static const struct { uint32_t bit; const char *name; } k_err[] = {
    { 0x001, "tx-timeout" }, { 0x002, "lost-arbitration" }, { 0x004, "controller" },
    { 0x008, "protocol" },   { 0x010, "transceiver" },      { 0x020, "no-ack" },
    { 0x040, "bus-off" },    { 0x080, "bus-error" },        { 0x100, "restarted" },
    { 0x200, "counters" },
};
#define N_ERR (sizeof k_err / sizeof k_err[0])

typedef struct {
    unsigned long n;
    int64_t first, last;            /* ns from the session start            */
    uint8_t dmin, dmax;
} idstat;

static struct {
    /* options */
    const char *ifn, *base;
    unsigned long part_max, floor_mb;
    int verbose;

    /* session */
    unsigned num;
    char dir[PATH_MAX - 64];
    char name[64];
    char started[64];
    int64_t t0_real, t0_mono;       /* wall and monotonic clock at the start */
    int64_t t0_boot;
    int64_t off;                    /* wall - monotonic, last seen          */
    int64_t last_out;               /* last stamp written                   */

    /* the open part */
    FILE *f;
    unsigned part;                  /* number of the open (or next) part    */
    unsigned nparts;                /* parts created                        */
    unsigned long part_len;
    int paused;                     /* below the free-space floor           */
    int64_t retry_at;               /* reopen after a write error, 0 = no   */

    /* counters */
    unsigned long frames, data, rtr, eff, errfr, written;
    unsigned long long bytes;
    unsigned long lost_space, lost_io, io_errors, netdown;
    uint32_t ovfl;                  /* SO_RXQ_OVFL: dropped in the socket   */
    unsigned long errbits[N_ERR];
    unsigned long n_steps;
    int64_t step_at[MAX_STEPS], step_by[MAX_STEPS];
    unsigned long long free_mb;
    idstat sff[CAN_SFF_MASK + 1];
} g;

static volatile sig_atomic_t stop = 0;
static void on_signal(int sig) { (void)sig; stop = 1; }

static int64_t clk(clockid_t c)
{
    struct timespec ts;
    clock_gettime(c, &ts);
    return (int64_t)ts.tv_sec * NS + ts.tv_nsec;
}

static void usage(const char *me)
{
    fprintf(stderr,
"usage: %s [options]\n"
"  -i <if>    CAN interface (default can0)\n"
"  -o <dir>   where the sessions go (default " DEF_DIR ")\n"
"  -s <MB>    start a new part file every <MB> MB, 1..2048 (default %lu)\n"
"  -f <MB>    stop writing while the disk has less than <MB> MB free (default %lu)\n"
"  -v         one status line per second\n"
"  -b <bit/s> CAN bitrate it brings the interface up at (default 500000)\n"
"  --can-reset     reconfigure the interface even if already up with other settings\n"
"  --no-can-setup  leave the interface exactly as it is\n"
"\n"
"Every frame on the interface goes to <dir>/<NNNN_date-time>/<if>_000.log, ...\n"
"in candump -L format, with a session.txt summary beside them. Nothing is\n"
"ever deleted.\n", me, DEF_PART_MB, DEF_FLOOR_MB);
}

/* ------------------------------------------------------------- files --- */

static int mkdir_p(const char *path)
{
    char tmp[PATH_MAX];
    size_t n = strlen(path);

    if (n == 0 || n >= sizeof tmp) { errno = ENAMETOOLONG; return -1; }
    memcpy(tmp, path, n + 1);
    for (char *p = tmp + 1; *p; p++) {
        if (*p != '/') continue;
        *p = '\0';
        if (mkdir(tmp, 0755) < 0 && errno != EEXIST) return -1;
        *p = '/';
    }
    return mkdir(tmp, 0755) < 0 && errno != EEXIST ? -1 : 0;
}

/* Make a new or renamed directory entry survive a power cut. */
static void fsync_dir(const char *path)
{
    int fd = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (fd >= 0) {
        (void)fsync(fd);
        close(fd);
    }
}

/* Replace path with text: a power cut leaves the old file or the new one. */
static int write_atomic(const char *path, const char *text, size_t len)
{
    char tmp[PATH_MAX];
    size_t off = 0;
    int fd, ok;

    if (snprintf(tmp, sizeof tmp, "%s.tmp", path) >= (int)sizeof tmp) return -1;
    fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0) return -1;
    while (off < len) {
        ssize_t w = write(fd, text + off, len - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            break;
        }
        off += (size_t)w;
    }
    ok = off == len && fsync(fd) == 0;
    if (close(fd) != 0) ok = 0;
    if (!ok || rename(tmp, path) != 0) {
        unlink(tmp);
        return -1;
    }
    return 0;
}

/* One more than the highest session seen, in the directory or the counter
 * file: the counter keeps counting even if old sessions were deleted. */
static unsigned next_session(const char *base)
{
    char path[PATH_MAX];
    unsigned long maxn = 0;
    DIR *d = opendir(base);
    FILE *f;

    if (d) {
        struct dirent *e;
        while ((e = readdir(d))) {
            char *end;
            unsigned long v;
            if (!isdigit((unsigned char)e->d_name[0])) continue;
            v = strtoul(e->d_name, &end, 10);
            if (*end == '_' && v > maxn && v < 100000000UL) maxn = v;
        }
        closedir(d);
    }
    snprintf(path, sizeof path, "%s/last_session", base);
    if ((f = fopen(path, "r"))) {
        unsigned long v;
        if (fscanf(f, "%lu", &v) == 1 && v > maxn && v < 100000000UL) maxn = v;
        fclose(f);
    }
    return (unsigned)maxn + 1;
}

static int session_create(void)
{
    char path[PATH_MAX], num[32];
    struct tm tm;
    time_t now = (time_t)(g.t0_real / NS);
    int n;

    if (mkdir_p(g.base) < 0) {
        fprintf(stderr, "canlog: cannot create %s: %s\n", g.base, strerror(errno));
        return -1;
    }
    localtime_r(&now, &tm);
    strftime(g.started, sizeof g.started, "%Y-%m-%d %H:%M:%S %Z", &tm);
    for (int tries = 0; tries < 100; tries++) {
        char stamp[32];
        g.num = next_session(g.base) + (unsigned)tries;
        strftime(stamp, sizeof stamp, "%Y%m%d-%H%M%S", &tm);
        snprintf(g.name, sizeof g.name, "%04u_%s", g.num, stamp);
        n = snprintf(g.dir, sizeof g.dir, "%s/%s", g.base, g.name);
        if (n < 0 || n >= (int)sizeof g.dir) {
            fprintf(stderr, "canlog: path too long: %s\n", g.base);
            return -1;
        }
        if (mkdir(g.dir, 0755) == 0) break;
        if (errno != EEXIST) {
            fprintf(stderr, "canlog: cannot create %s: %s\n", g.dir, strerror(errno));
            return -1;
        }
    }
    snprintf(path, sizeof path, "%s/last_session", g.base);
    n = snprintf(num, sizeof num, "%u\n", g.num);
    if (write_atomic(path, num, (size_t)n) < 0)
        fprintf(stderr, "canlog: cannot write %s: %s\n", path, strerror(errno));
    fsync_dir(g.base);
    return 0;
}

/* -------------------------------------------------------------- parts --- */

static int part_open(void)
{
    char path[PATH_MAX];
    int fd = -1;

    for (int tries = 0; tries < 1000 && fd < 0; tries++) {
        snprintf(path, sizeof path, "%s/%s_%03u.log", g.dir, g.ifn, g.part);
        fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
        if (fd < 0 && errno == EEXIST) { g.part++; continue; }
        if (fd < 0) break;
    }
    if (fd < 0) {
        fprintf(stderr, "canlog: cannot create %s: %s\n", path, strerror(errno));
        return -1;
    }
    g.f = fdopen(fd, "w");
    if (!g.f) {
        close(fd);
        return -1;
    }
    setvbuf(g.f, NULL, _IOFBF, 1 << 16);
    g.part_len = 0;
    g.nparts++;
    fsync_dir(g.dir);
    return 0;
}

/* Flush, sync and close the open part. The next part gets the next number. */
static int part_close(void)
{
    int rc = 0;

    if (!g.f) return 0;
    if (fflush(g.f) != 0) rc = -1;
    if (fdatasync(fileno(g.f)) != 0) rc = -1;
    if (fclose(g.f) != 0) rc = -1;
    g.f = NULL;
    g.part++;
    return rc;
}

/* A write failed (disk full, I/O error): drop the part, try a new one later.
 * What was still in the stdio buffer, up to about a second, is lost with it. */
static void io_error(const char *what)
{
    fprintf(stderr, "canlog: %s failed on part %03u: %s - new part in %lld s\n",
            what, g.part, strerror(errno), (long long)(RETRY_NS / NS));
    if (g.f) {
        fclose(g.f);
        g.f = NULL;
        g.part++;
    }
    g.io_errors++;
    g.retry_at = clk(CLOCK_MONOTONIC) + RETRY_NS;
}

static void part_sync(void)
{
    if (!g.f) return;
    if (fflush(g.f) != 0 || fdatasync(fileno(g.f)) != 0)
        io_error("write");
}

/* -------------------------------------------------------------- space --- */

static void space_check(int64_t now)
{
    struct statvfs v;

    if (statvfs(g.dir, &v) != 0) return;
    g.free_mb = ((unsigned long long)v.f_bavail * v.f_frsize) >> 20;
    if (!g.paused && g.free_mb < g.floor_mb) {
        g.paused = 1;
        fprintf(stderr, "canlog: only %llu MB free (floor %lu MB) - NOT LOGGING until there is room."
                        " Copy the logs off (canlog_pull.sh) and delete old sessions.\n",
                g.free_mb, g.floor_mb);
        if (part_close() < 0)
            fprintf(stderr, "canlog: closing part: %s\n", strerror(errno));
    } else if (g.paused && g.free_mb >= g.floor_mb + RESUME_MB) {
        g.paused = 0;
        fprintf(stderr, "canlog: %llu MB free again, logging resumes in part %03u\n",
                g.free_mb, g.part);
        if (part_open() < 0) g.retry_at = now + RETRY_NS;
    }
}

/* ------------------------------------------------------------- frames --- */

/* Receive stamp (wall clock, -1 if none) -> stamp on the session timeline:
 * the wall clock at the start plus monotonic time since. A stamp that does not
 * fit (taken across a clock step) falls back to the read time. */
static int64_t log_time(int64_t rx_real, int64_t now_mono)
{
    int64_t mono = rx_real >= 0 ? rx_real - g.off : now_mono;
    int64_t t;

    if (mono > now_mono || mono < now_mono - MAX_AGE_NS) mono = now_mono;
    t = g.t0_real + (mono - g.t0_mono);
    if (t < g.last_out) t = g.last_out;
    g.last_out = t;
    return t;
}

/* candump -L, exactly as can-utils' lib.c prints it. */
static int fmt_frame(char *s, size_t cap, const struct can_frame *fr, int64_t t)
{
    static const char hx[] = "0123456789ABCDEF";
    uint32_t id = fr->can_id;
    int len = fr->can_dlc > 8 ? 8 : fr->can_dlc;
    int n = snprintf(s, cap, "(%010lld.%06lld) %s ", (long long)(t / NS),
                     (long long)(t % NS / 1000), g.ifn);

    if (n < 0 || (size_t)n + 32 > cap) return -1;
    if (id & CAN_ERR_FLAG)
        n += snprintf(s + n, cap - (size_t)n, "%08" PRIX32 "#", id & (CAN_ERR_MASK | CAN_ERR_FLAG));
    else if (id & CAN_EFF_FLAG)
        n += snprintf(s + n, cap - (size_t)n, "%08" PRIX32 "#", id & CAN_EFF_MASK);
    else
        n += snprintf(s + n, cap - (size_t)n, "%03" PRIX32 "#", id & CAN_SFF_MASK);
    if ((id & CAN_RTR_FLAG) && !(id & CAN_ERR_FLAG)) {
        s[n++] = 'R';
        if (len) s[n++] = hx[len];
    } else {
        for (int i = 0; i < len; i++) {
            s[n++] = hx[fr->data[i] >> 4];
            s[n++] = hx[fr->data[i] & 15];
        }
    }
    s[n++] = '\n';
    s[n] = '\0';
    return n;
}

static void count(const struct can_frame *fr, int64_t trel)
{
    uint32_t id = fr->can_id;
    uint8_t dlc = fr->can_dlc > 8 ? 8 : fr->can_dlc;

    g.frames++;
    if (id & CAN_ERR_FLAG) {
        g.errfr++;
        for (size_t b = 0; b < N_ERR; b++)
            if (id & k_err[b].bit) g.errbits[b]++;
        return;
    }
    if (id & CAN_RTR_FLAG) g.rtr++;
    else                   g.data++;
    if (id & CAN_EFF_FLAG) {
        g.eff++;
        return;
    }
    idstat *s = &g.sff[id & CAN_SFF_MASK];
    if (!s->n) {
        s->first = trel;
        s->dmin = s->dmax = dlc;
    }
    s->n++;
    s->last = trel;
    if (dlc < s->dmin) s->dmin = dlc;
    if (dlc > s->dmax) s->dmax = dlc;
}

static void put_frame(const struct can_frame *fr, int64_t t)
{
    char line[128];
    int n;

    count(fr, t - g.t0_real);
    if (!g.f) {
        if (g.paused) g.lost_space++;
        else          g.lost_io++;
        return;
    }
    n = fmt_frame(line, sizeof line, fr, t);
    if (n < 0) return;
    if (fwrite(line, 1, (size_t)n, g.f) != (size_t)n) {
        io_error("write");
        g.lost_io++;
        return;
    }
    g.written++;
    g.part_len += (unsigned long)n;
    g.bytes += (unsigned long long)n;
    if (g.part_len >= g.part_max) {
        if (part_close() < 0) {
            io_error("closing part");
            return;
        }
        if (part_open() < 0) g.retry_at = clk(CLOCK_MONOTONIC) + RETRY_NS;
    }
}

/* Track wall - monotonic, and notice when the wall clock is set. Called on
 * every pass of the main loop, frames or not. Returns the monotonic now. */
static int64_t clock_check(void)
{
    int64_t now_real = clk(CLOCK_REALTIME), now_mono = clk(CLOCK_MONOTONIC);
    int64_t off = now_real - now_mono;

    if (off - g.off > STEP_NS || g.off - off > STEP_NS) {
        if (g.n_steps < MAX_STEPS) {
            g.step_at[g.n_steps] = g.last_out - g.t0_real;
            g.step_by[g.n_steps] = off - g.off;
        }
        g.n_steps++;
        fprintf(stderr, "canlog: wall clock stepped by %+.3f s - the log's timeline carries on unchanged\n",
                (double)(off - g.off) / NS);
    }
    g.off = off;
    return now_mono;
}

/* Read every frame waiting. Returns -1 if the interface is gone for good. */
static int drain(int fd)
{
    int64_t now_mono = clock_check();

    for (int k = 0; k < 1024; k++) {
        struct can_frame fr;
        union {
            char buf[CMSG_SPACE(sizeof(struct timespec)) + CMSG_SPACE(sizeof(uint32_t))];
            struct cmsghdr align;
        } ctrl;
        struct iovec iov = { .iov_base = &fr, .iov_len = sizeof fr };
        struct msghdr mh = {
            .msg_iov = &iov, .msg_iovlen = 1,
            .msg_control = ctrl.buf, .msg_controllen = sizeof ctrl.buf,
        };
        int64_t rx = -1;
        ssize_t r = recvmsg(fd, &mh, MSG_DONTWAIT);

        if (r < 0) {
            if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return 0;
            if (errno == ENETDOWN) {
                /* Taken down, e.g. to be reconfigured: the socket keeps
                 * working once it is back up. */
                g.netdown++;
                fprintf(stderr, "canlog: %s went down, waiting for it\n", g.ifn);
                return 0;
            }
            fprintf(stderr, "canlog: %s: %s\n", g.ifn, strerror(errno));
            return -1;
        }
        if (r != (ssize_t)sizeof fr) continue;
        for (struct cmsghdr *c = CMSG_FIRSTHDR(&mh); c; c = CMSG_NXTHDR(&mh, c)) {
            if (c->cmsg_level != SOL_SOCKET) continue;
            if (c->cmsg_type == SO_TIMESTAMPNS) {
                struct timespec ts;
                memcpy(&ts, CMSG_DATA(c), sizeof ts);
                rx = (int64_t)ts.tv_sec * NS + ts.tv_nsec;
            } else if (c->cmsg_type == SO_RXQ_OVFL) {
                memcpy(&g.ovfl, CMSG_DATA(c), sizeof g.ovfl);
            }
        }
        put_frame(&fr, log_time(rx, now_mono));
    }
    return 0;
}

static int can_open(const char *ifname)
{
    struct sockaddr_can addr;
    struct ifreq ifr;
    int one = 1, rcvbuf = RCVBUF_BYTES;
    can_err_mask_t emask = CAN_ERR_MASK;
    int fd = socket(PF_CAN, SOCK_RAW | SOCK_CLOEXEC, CAN_RAW);

    if (fd < 0) { perror("socket"); return -1; }
    memset(&ifr, 0, sizeof ifr);
    strncpy(ifr.ifr_name, ifname, IFNAMSIZ - 1);
    if (ioctl(fd, SIOCGIFINDEX, &ifr) < 0) { perror(ifname); close(fd); return -1; }
    memset(&addr, 0, sizeof addr);
    addr.can_family  = AF_CAN;
    addr.can_ifindex = ifr.ifr_ifindex;

    /* Error frames too; the kernel's receive time on every frame; the
     * socket's drop count on every frame; room for seconds of frames if the
     * disk stalls (FORCE needs root, which is how the board runs it). */
    setsockopt(fd, SOL_CAN_RAW, CAN_RAW_ERR_FILTER, &emask, sizeof emask);
    if (setsockopt(fd, SOL_SOCKET, SO_TIMESTAMPNS, &one, sizeof one) < 0)
        perror("SO_TIMESTAMPNS (stamps will be read times)");
    setsockopt(fd, SOL_SOCKET, SO_RXQ_OVFL, &one, sizeof one);
    if (setsockopt(fd, SOL_SOCKET, SO_RCVBUFFORCE, &rcvbuf, sizeof rcvbuf) < 0)
        setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &rcvbuf, sizeof rcvbuf);

    if (bind(fd, (struct sockaddr *)&addr, sizeof addr) < 0) { perror("bind"); close(fd); return -1; }
    return fd;
}

/* -------------------------------------------------------- session.txt --- */

static void fmt_stamp(char *s, size_t cap, int64_t t)
{
    snprintf(s, cap, "%lld.%06lld", (long long)(t / NS), (long long)(t % NS / 1000));
}

static void copy_cmd(FILE *m, const char *cmd)
{
    char line[256];
    int bol = 1;
    FILE *p = popen(cmd, "r");

    if (!p) return;
    while (fgets(line, sizeof line, p)) {
        fprintf(m, "%s%s", bol ? "  " : "", line);
        bol = strchr(line, '\n') != NULL;
    }
    pclose(p);
}

static void write_meta(const char *state)
{
    char *buf = NULL, path[PATH_MAX], stamp[40], cmd[128];
    size_t len = 0;
    FILE *m = open_memstream(&buf, &len);
    FILE *v;
    int64_t dur = g.last_out > g.t0_real ? g.last_out - g.t0_real : 0;
    char boot_id[64] = "?", host[64] = "?";

    if (!m) return;
    if ((v = fopen("/proc/sys/kernel/random/boot_id", "r"))) {
        if (!fgets(boot_id, sizeof boot_id, v)) strcpy(boot_id, "?");
        boot_id[strcspn(boot_id, "\n")] = '\0';
        fclose(v);
    }
    gethostname(host, sizeof host - 1);

    fprintf(m, "# canlog session %u: every frame on %s, in %s_*.log (candump -L format).\n"
               "# Rewritten every %lld s while logging; \"state\" says how it ended.\n\n",
            g.num, g.ifn, g.ifn, (long long)(META_NS / NS));
    fmt_stamp(stamp, sizeof stamp, g.t0_real);
    fprintf(m, "session         %u\n", g.num);
    fprintf(m, "interface       %s\n", g.ifn);
    fprintf(m, "started         %s  (board clock - only right if the clock was set)\n", g.started);
    fprintf(m, "start_stamp     %s  (the log's clock at the start, same scale as the .log lines)\n", stamp);
    fprintf(m, "uptime_at_start %.1f s\n", (double)g.t0_boot / NS);
    fprintf(m, "boot_id         %s\n", boot_id);
    fprintf(m, "host            %s\n", host);
    fprintf(m, "state           %s\n", state);
    fprintf(m, "duration        %.1f s\n", (double)dur / NS);
    fprintf(m, "parts           %u (%s_000.log ...), %.1f MB written\n\n",
            g.nparts, g.ifn, (double)g.bytes / 1048576.0);

    fprintf(m, "frames          %lu\n", g.frames);
    fprintf(m, "  data          %lu\n", g.data);
    fprintf(m, "  remote        %lu\n", g.rtr);
    fprintf(m, "  extended id   %lu  (data/remote frames with a 29-bit id)\n", g.eff);
    fprintf(m, "  error         %lu  (controller error frames, see bus_errors)\n", g.errfr);
    fprintf(m, "written         %lu\n", g.written);
    fprintf(m, "dropped         %lu  (the kernel dropped them before canlog read them)\n",
            (unsigned long)g.ovfl);
    fprintf(m, "lost_disk_full  %lu  (not written: less than %lu MB free)\n", g.lost_space, g.floor_mb);
    fprintf(m, "lost_io_error   %lu  (not written: %lu write errors)\n", g.lost_io, g.io_errors);
    fprintf(m, "iface_down      %lu  (times %s went down while logging)\n", g.netdown, g.ifn);
    fprintf(m, "bus_errors     ");
    int any = 0;
    for (size_t b = 0; b < N_ERR; b++)
        if (g.errbits[b]) {
            fprintf(m, "%s %s %lu", any ? "," : "", k_err[b].name, g.errbits[b]);
            any = 1;
        }
    fprintf(m, "%s\n", any ? "" : " none");
    fprintf(m, "clock_steps     %lu", g.n_steps);
    for (unsigned long i = 0; i < g.n_steps && i < MAX_STEPS; i++)
        fprintf(m, "%s %+.3f s at %.1f s", i ? "," : "  (wall clock set while logging:",
                (double)g.step_by[i] / NS, (double)g.step_at[i] / NS);
    fprintf(m, "%s\n", g.n_steps ? ")" : "");
    fprintf(m, "disk_free       %llu MB%s\n", g.free_mb, g.paused ? "  - BELOW THE FLOOR, NOT LOGGING" : "");

    if ((v = fopen(VERSION_FILE, "r"))) {
        char line[256];
        fprintf(m, "\nsoftware (%s)\n", VERSION_FILE);
        while (fgets(line, sizeof line, v))
            fprintf(m, "  %s", line);
        fclose(v);
    }

    fprintf(m, "\n# per standard id: frames, mean rate, first/last seen (s from the start), length\n");
    fprintf(m, "# (rate: over the time the id was seen, when that is at least 1 s)\n");
    fprintf(m, "id     frames      rate_hz   first_s     last_s  dlc\n");
    for (unsigned id = 0; id <= CAN_SFF_MASK; id++) {
        const idstat *s = &g.sff[id];
        double span;
        char rate[24] = "-";
        if (!s->n) continue;
        span = (double)(s->last - s->first) / NS;
        if (s->n > 2 && span >= 1.0)
            snprintf(rate, sizeof rate, "%.2f", (double)(s->n - 1) / span);
        fprintf(m, "%03X %9lu %12s %9.3f %10.3f  ", id, s->n, rate,
                (double)s->first / NS, (double)s->last / NS);
        if (s->dmin == s->dmax) fprintf(m, "%u\n", s->dmin);
        else                    fprintf(m, "%u-%u\n", s->dmin, s->dmax);
    }
    if (g.eff)
        fprintf(m, "extended ids: %lu frames, not broken down per id\n", g.eff);

    snprintf(cmd, sizeof cmd, "ip -details -statistics link show %s 2>&1", g.ifn);
    fprintf(m, "\n# %s\n", cmd);
    copy_cmd(m, cmd);

    if (fclose(m) != 0) {
        free(buf);
        return;
    }
    snprintf(path, sizeof path, "%s/session.txt", g.dir);
    if (write_atomic(path, buf, len) < 0)
        fprintf(stderr, "canlog: cannot write %s: %s\n", path, strerror(errno));
    else
        fsync_dir(g.dir);
    free(buf);
}

/* --------------------------------------------------------------- main --- */

static int ifname_ok(const char *s)
{
    size_t n = strlen(s);
    if (n == 0 || n >= IFNAMSIZ) return 0;
    for (size_t i = 0; i < n; i++)
        if (!isalnum((unsigned char)s[i]) && s[i] != '-' && s[i] != '_' && s[i] != '.')
            return 0;
    return 1;
}

int main(int argc, char **argv)
{
    int can_setup_mode = 1, rc = 0;
    unsigned bitrate = CAN_SETUP_DEFAULT_BITRATE;
    unsigned long part_mb = DEF_PART_MB;
    const char *why = "stopped (signal)";

    g.ifn = "can0";
    g.base = DEF_DIR;
    g.floor_mb = DEF_FLOOR_MB;
    for (int a = 1; a < argc; a++) {
        if      (!strcmp(argv[a], "-i") && a + 1 < argc) g.ifn = argv[++a];
        else if (!strcmp(argv[a], "-o") && a + 1 < argc) g.base = argv[++a];
        else if (!strcmp(argv[a], "-s") && a + 1 < argc) part_mb = strtoul(argv[++a], NULL, 10);
        else if (!strcmp(argv[a], "-f") && a + 1 < argc) g.floor_mb = strtoul(argv[++a], NULL, 10);
        else if (!strcmp(argv[a], "-v")) g.verbose = 1;
        else if (!strcmp(argv[a], "-b") && a + 1 < argc) bitrate = (unsigned)strtoul(argv[++a], NULL, 10);
        else if (!strcmp(argv[a], "--can-reset")) can_setup_mode = 2;
        else if (!strcmp(argv[a], "--no-can-setup")) can_setup_mode = 0;
        else { usage(argv[0]); return strcmp(argv[a], "-h") && strcmp(argv[a], "--help") ? 2 : 0; }
    }
    if (!ifname_ok(g.ifn) || part_mb < 1 || part_mb > 2048 || g.floor_mb > 1000000UL ||
        bitrate < 10000U || bitrate > 1000000U || !g.base[0]) {
        usage(argv[0]);
        return 2;
    }
    g.part_max = part_mb << 20;

    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_signal;
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
    signal(SIGPIPE, SIG_IGN);

    if (can_setup_mode)
        (void)can_setup(g.ifn, bitrate, can_setup_mode == 2, stderr);
    int fd = can_open(g.ifn);
    if (fd < 0) return 1;

    g.t0_real = clk(CLOCK_REALTIME);
    g.t0_mono = clk(CLOCK_MONOTONIC);
    g.t0_boot = clk(CLOCK_BOOTTIME);
    g.off = g.t0_real - g.t0_mono;
    g.last_out = g.t0_real;
    if (session_create() < 0) { close(fd); return 1; }

    int64_t now = clk(CLOCK_MONOTONIC);
    space_check(now);
    if (!g.paused && part_open() < 0) g.retry_at = now + RETRY_NS;
    write_meta("running");
    fprintf(stderr, "canlog: %s -> %s (new part every %lu MB, stops below %lu MB free; %llu MB free now)\n",
            g.ifn, g.dir, part_mb, g.floor_mb, g.free_mb);

    int64_t next_sync = now + SYNC_NS, next_meta = now + META_NS;
    int64_t next_space = now + SPACE_NS, next_status = now + NS;
    unsigned long frames_then = 0;

    while (!stop) {
        int64_t due = next_sync;
        if (next_meta < due) due = next_meta;
        if (next_space < due) due = next_space;
        if (g.verbose && next_status < due) due = next_status;
        if (g.retry_at && g.retry_at < due) due = g.retry_at;
        now = clk(CLOCK_MONOTONIC);
        int ms = due > now ? (int)((due - now) / 1000000) + 1 : 0;
        struct pollfd p = { .fd = fd, .events = POLLIN };

        if (poll(&p, 1, ms) > 0 && (p.revents & (POLLIN | POLLERR)) && drain(fd) < 0) {
            why = "stopped: the CAN interface went away";
            rc = 1;
            break;
        }

        now = clock_check();
        if (now >= next_sync) {
            part_sync();
            next_sync = now + SYNC_NS;
        }
        if (now >= next_space) {
            space_check(now);
            next_space = now + SPACE_NS;
        }
        if (g.retry_at && now >= g.retry_at) {
            g.retry_at = 0;
            if (!g.paused && !g.f && part_open() < 0) g.retry_at = now + RETRY_NS;
        }
        if (now >= next_meta) {
            write_meta("running (or the power was cut - see duration)");
            next_meta = now + META_NS;
        }
        if (g.verbose && now >= next_status) {
            printf("%s  %s part %03u  frames %lu (+%lu/s)  err %lu  dropped %lu  lost %lu"
                   "  %.2f MB  free %llu MB\n",
                   g.f ? "LOG " : g.paused ? "FULL" : "ERR ", g.name, g.part, g.frames,
                   g.frames - frames_then, g.errfr, (unsigned long)g.ovfl,
                   g.lost_space + g.lost_io, (double)g.bytes / 1048576.0, g.free_mb);
            fflush(stdout);
            frames_then = g.frames;
            next_status = now + NS;
        }
    }

    if (part_close() < 0)
        fprintf(stderr, "canlog: closing the last part: %s\n", strerror(errno));
    write_meta(why);
    close(fd);
    fprintf(stderr, "canlog: %s, %lu frames in %s (%lu dropped, %lu not written)\n",
            why, g.frames, g.dir, (unsigned long)g.ovfl, g.lost_space + g.lost_io);
    return rc;
}
