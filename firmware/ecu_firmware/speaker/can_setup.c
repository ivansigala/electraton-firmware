/*
 * can_setup.c - see can_setup.h.
 */
#define _GNU_SOURCE
#include "can_setup.h"

#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/wait.h>
#include <unistd.h>

/* Run argv[0] with argv, no shell. Captures stdout+stderr into out (if
 * given). Returns the exit status, or -1 if it could not be run. */
static int run(char *const argv[], char *out, size_t len)
{
    int fd[2];
    pid_t pid;
    int status;
    size_t n = 0;

    if (pipe(fd) < 0)
        return -1;
    pid = fork();
    if (pid < 0) {
        close(fd[0]);
        close(fd[1]);
        return -1;
    }
    if (pid == 0) {
        dup2(fd[1], 1);
        dup2(fd[1], 2);
        close(fd[0]);
        close(fd[1]);
        execvp(argv[0], argv);
        _exit(127);
    }
    close(fd[1]);
    for (;;) {
        char tmp[512];
        ssize_t r = read(fd[0], tmp, sizeof tmp);
        if (r <= 0)
            break;
        if (out && n + 1 < len) {
            size_t k = (size_t)r < len - 1 - n ? (size_t)r : len - 1 - n;
            memcpy(out + n, tmp, k);
            n += k;
        }
    }
    close(fd[0]);
    if (out && len)
        out[n] = '\0';
    if (waitpid(pid, &status, 0) < 0)
        return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

int can_setup_parse(const char *text, int *up, unsigned *bitrate, int *loopback)
{
    /* First line: "7: can0: <NOARP,UP,LOWER_UP,ECHO> mtu 16 ...". The UP
     * flag is the administrative state - what `ip link set up` sets. */
    const char *lt = strchr(text, '<'), *gt = lt ? strchr(lt, '>') : NULL;
    const char *br;

    if (!lt || !gt)
        return -1;
    *up = 0;
    for (const char *p = lt + 1; p < gt;) {
        const char *e = memchr(p, ',', (size_t)(gt - p));
        size_t n = (size_t)((e ? e : gt) - p);
        if (n == 2 && !strncmp(p, "UP", 2))
            *up = 1;
        p += n + 1;
    }

    /* The CAN details: "    can <LOOPBACK> state ERROR-ACTIVE ..." when a
     * ctrlmode is set, then "bitrate 500000 sample-point ..." once a bitrate
     * has ever been configured. */
    *loopback = strstr(gt, "<LOOPBACK") != NULL || strstr(gt, ",LOOPBACK") != NULL;
    br = strstr(gt, "bitrate ");
    *bitrate = br ? (unsigned)strtoul(br + 8, NULL, 10) : 0U;
    return 0;
}

static int show(const char *ifname, char *out, size_t len)
{
    char *argv[] = {"ip", "-details", "link", "show", (char *)ifname, NULL};
    return run(argv, out, len);
}

static can_setup_result setup_locked(const char *ifname, unsigned bitrate, int force, FILE *log)
{
    char text[4096], err[1024], rate[16];
    int up, loopback, rc;
    unsigned have;

    if (show(ifname, text, sizeof text) != 0) {
        if (log) {
            const char *why = strtok(text, "\n");
            fprintf(log, "can_setup: no interface %s (%s)\n", ifname, why ? why : "ip failed");
        }
        return CAN_SETUP_FAILED;
    }
    if (can_setup_parse(text, &up, &have, &loopback) != 0) {
        if (log)
            fprintf(log, "can_setup: could not read the state of %s\n", ifname);
        return CAN_SETUP_FAILED;
    }

    if (up && have == bitrate && !loopback)
        return CAN_SETUP_ALREADY_OK;

    if (up && !force) {
        if (log) {
            fprintf(log, "can_setup: %s is already up but %s", ifname,
                    loopback ? "in LOOPBACK mode (frames from the bus never arrive)"
                             : "at a different bitrate");
            if (!loopback || have != bitrate)
                fprintf(log, " - %u bit/s, expected %u", have, bitrate);
            fprintf(log, ".\n  Left alone, in case another program needs it this way. "
                         "To fix: run with --can-reset, or\n"
                         "  ip link set %s down && ip link set %s up type can bitrate %u loopback off\n",
                    ifname, ifname, bitrate);
        }
        return CAN_SETUP_MISMATCH;
    }

    snprintf(rate, sizeof rate, "%u", bitrate);
    {
        char *down[] = {"ip", "link", "set", (char *)ifname, "down", NULL};
        (void)run(down, NULL, 0);
    }
    {
        /* restart-ms: recover from bus-off by itself after 100 ms, instead of
         * staying off the bus until someone restarts it by hand. */
        char *cfg[] = {"ip", "link", "set", (char *)ifname, "type", "can", "bitrate", rate,
                       "loopback", "off", "restart-ms", "100", NULL};
        rc = run(cfg, err, sizeof err);
    }
    if (rc == 0) {
        char *upc[] = {"ip", "link", "set", (char *)ifname, "up", NULL};
        rc = run(upc, err, sizeof err);
    }
    if (rc != 0) {
        if (log)
            fprintf(log, "can_setup: could not configure %s: %s%s", ifname, err,
                    geteuid() != 0 ? "  (needs root)\n" : "");
        return CAN_SETUP_FAILED;
    }

    /* Read back rather than trust the exit codes. */
    if (show(ifname, text, sizeof text) != 0 ||
        can_setup_parse(text, &up, &have, &loopback) != 0 || !up || have != bitrate || loopback) {
        if (log)
            fprintf(log, "can_setup: %s still not up at %u bit/s after configuring\n", ifname, bitrate);
        return CAN_SETUP_FAILED;
    }
    if (log)
        fprintf(log, "can_setup: %s up at %u bit/s\n", ifname, bitrate);
    return CAN_SETUP_BROUGHT_UP;
}

/* At boot speaker, can2wheel and canlog start together and all find the
 * interface down. Unserialised, one takes it down to configure it just after
 * another brought it up, and the first one's socket sees ENETDOWN. With the
 * lock the second finds it up and right, and leaves it alone. No lock (no
 * writable /run or /tmp) only means no serialisation. */
static int setup_lock(const char *ifname)
{
    static const char *const dirs[] = {"/run", "/tmp"};
    char path[96];

    for (size_t i = 0; i < sizeof dirs / sizeof dirs[0]; i++) {
        int fd;
        if (snprintf(path, sizeof path, "%s/irt-can_setup-%s.lock", dirs[i], ifname) >= (int)sizeof path)
            return -1;
        fd = open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0666);
        if (fd < 0)
            continue;
        if (flock(fd, LOCK_EX) == 0)
            return fd;
        close(fd);
    }
    return -1;
}

can_setup_result can_setup(const char *ifname, unsigned bitrate, int force, FILE *log)
{
    int lk = setup_lock(ifname);
    can_setup_result r = setup_locked(ifname, bitrate, force, log);

    if (lk >= 0)
        close(lk);      /* releases the lock */
    return r;
}
