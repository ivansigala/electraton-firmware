/*
 * can_setup.h - bring a SocketCAN interface up at the right bitrate, so the
 * programs that read the bus (speaker, vtx/can2m33) need no manual
 * `ip link set ...` first.
 *
 * Runs iproute2's `ip` directly (fork/exec, no shell). Needs root - or
 * CAP_NET_ADMIN - to change anything; reading the state needs nothing.
 */
#ifndef CAN_SETUP_H
#define CAN_SETUP_H

#include <stdio.h>

#define CAN_SETUP_DEFAULT_BITRATE 500000U   /* the PMAC */

typedef enum {
    CAN_SETUP_ALREADY_OK,   /* up, right bitrate, no loopback: left alone   */
    CAN_SETUP_BROUGHT_UP,   /* was down (or reset was asked for): configured */
    CAN_SETUP_MISMATCH,     /* up but wrong bitrate or loopback: left alone  */
    CAN_SETUP_FAILED,       /* no such interface, no permission, ip failed   */
} can_setup_result;

/*
 * Make `ifname` usable at `bitrate`:
 *   down                     -> bitrate, loopback off, restart-ms 100, up
 *   up and right             -> nothing
 *   up and wrong, !force     -> nothing, a warning saying how to fix it
 *   up and wrong, force      -> down, reconfigure, up
 * An interface that is already up is left alone by default because taking it
 * down interrupts every other program reading it, and its loopback setting may
 * be a deliberate test. Messages go to `log` (NULL = silent).
 */
can_setup_result can_setup(const char *ifname, unsigned bitrate, int force, FILE *log);

/* Parse `ip -details link show` output. Returns 0 on success. Exposed for
 * testing; bitrate is 0 when the output shows none (interface never set). */
int can_setup_parse(const char *text, int *up, unsigned *bitrate, int *loopback);

#endif
