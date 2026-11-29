#!/usr/bin/env bash
# imx93_setup.sh - put this repo's i.MX93 software on the FRDM-i.MX93.
#
#   ./imx93_setup.sh ssh <board-ip> [options]   over any network (Wi-Fi, Ethernet, ...)
#   ./imx93_setup.sh usb [options]              over USB-C networking
#
# Two boards, two sets of parts (--only picks them; the default is the VTX board):
#   VTX board  ./imx93_setup.sh ssh <ip> --services
#              m33, can2m33, speaker
#   car board  ./imx93_setup.sh ssh <ip> --only speaker,wheel,canlog --services
#              engine sound, telemetry to the steering wheel over Wi-Fi, CAN logger;
#              no M33. Wi-Fi to the wheel is set up once by wheel_link/imx93_wifi.sh.
#
# Steps, in order:
#   1. build the M33 firmware here (vtx/mavlink_vtx, CMake preset) - m33 only
#   2. reach the board (usb: bring up USB networking first - see below)
#   3. upload the parts into one tree on the board:
#        /home/root/irt/
#          speaker/     engine-sound program: sources + samples/  -> builds ./speaker
#          can2m33/     CAN -> M33 telemetry: sources            -> builds ./can2m33, ./can2m33_test
#          wheel_link/  CAN -> steering wheel over Wi-Fi          -> builds ./can2wheel
#                       + pmac_can_sim.py, a fake motor controller for bench tests
#          canlog/      CAN logger: sources; logs/ is its data    -> builds ./canlog
#          m33/         mavlink_vtx_cm33.elf (also copied to /lib/firmware)
#          bin/         m33-load.sh (remoteproc), usb-gadget.sh (USB network)
#          VERSION      git commit, parts, build preset, date
#      Each part carries its own copy of the shared sources (speaker/pmac.c,
#      can_setup.c, pmac_telem.h), so any set of parts builds. Uploading never
#      touches canlog/logs/.
#   4. compile the parts on the board (it has gcc). If the board has libasound
#      but no ALSA headers, this machine's /usr/include/alsa goes along for it.
#   5. m33: (re)start the M33 with the new firmware through remoteproc and
#      check that its RPMsg channel appears
#   6. with --services: boot services for the parts, or only the ones listed
#      (--services m33,can2m33). Without it, parts whose service is already
#      enabled are restarted on the new build.
#
# USB mode. The FRDM-i.MX93 has two kinds of USB-C port. The debug port
# (MCU-Link) gives a serial console, /dev/ttyACMx on this side; the OTG port
# can be made a USB network adapter ("gadget"). The script tries the USB
# network at 192.168.7.2 first. If nothing answers, it logs in on the serial
# console, creates the gadget (CDC-NCM, or ECM) on the board, gives this
# machine 192.168.7.1 on the new interface (NetworkManager, or sudo ip) and
# installs a boot service on the board so the USB network comes up by itself
# next time. Connect BOTH cables for the first run: debug port and OTG port.
#
# Everything on the board runs as root (no password), which is how the board
# is set up. Nothing outside /home/root/irt, /lib/firmware and (with
# --services or in usb mode) /etc/systemd/system is touched, except the
# board's clock: set from this machine's if it is more than 2 minutes off.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SPEAKER="$HERE/speaker"
CAN2M33="$HERE/vtx/can2m33"
M33="$HERE/vtx/mavlink_vtx"
WHEEL="$HERE/wheel_link"
CANLOG="$HERE/canlog"

BOARD_DIR=/home/root/irt
PRESET=debug
USB_BOARD_IP=192.168.7.2
USB_HOST_IP=192.168.7.1
USB_BOARD_MAC=02:00:93:00:00:02     # locally administered, fixed so the host
USB_HOST_MAC=02:00:93:00:00:01      # interface gets a stable name (enx020093000001)
NM_PROFILE=irt-imx93-usb
SERIAL=""
BUILD_M33=1
LOAD_M33=1
COMPILE=1
SERVICES=0
SERVICE_LIST=""                      # empty: every part
ALL_PARTS="m33 can2m33 speaker wheel canlog"
PARTS="m33 can2m33 speaker"          # the VTX board
NO_M33=0
STAGE_ONLY=""

MCUX_TOOLS="${MCUX_TOOLS:-$HOME/.mcuxpressotools}"
ARMGCC_DIR="${ARMGCC_DIR:-/usr/local/mcuxpressoide-25.6.136/ide/tools}"

# ---------------------------------------------------------------- output ---

if [ -t 1 ]; then B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; N=$'\e[0m'; else B= G= Y= R= N=; fi
step() { printf '\n%s==> %s%s\n' "$B" "$*" "$N"; }
ok()   { printf '%s  ok%s  %s\n' "$G" "$N" "$*"; }
warn() { printf '%s  !!%s  %s\n' "$Y" "$N" "$*" >&2; }
die()  { printf '%s  error:%s %s\n' "$R" "$N" "$*" >&2; exit 1; }

usage() {
    cat <<EOF
usage: $0 ssh <board-ip> [options]
       $0 usb [options]

options:
  --only LIST              the parts to put on the board, comma-separated from
                           m33,can2m33,speaker,wheel,canlog (default m33,can2m33,speaker).
                           The car board: --only speaker,wheel,canlog
  --preset debug|release   M33 build preset (default debug - the one tested on hardware)
  --no-m33-build           use the ELF already built, do not run CMake
  --no-m33                 leave the M33 alone (no upload, no remoteproc)
  --no-compile             upload only, do not compile on the board
  --services [LIST]        install + enable boot services for the parts, or only
                           the ones in LIST (comma-separated); irt-* services not
                           in it are disabled and removed
  --serial <dev>           usb mode: debug console port (default: probe /dev/ttyACM*)
  --stage-only <dir>       build the upload tree into <dir> and stop (no board needed)
  -h, --help

environment: MCUX_TOOLS (default ~/.mcuxpressotools), ARMGCC_DIR (MCUXpresso IDE toolchain)
EOF
}

# ----------------------------------------------------------------- args ---

MODE="${1:-}"
[ -n "$MODE" ] || { usage; exit 2; }
shift
case "$MODE" in
    ssh) BOARD_IP="${1:-}"; [ -n "$BOARD_IP" ] || die "ssh mode needs the board's IP"; shift ;;
    usb) BOARD_IP="$USB_BOARD_IP" ;;
    -h|--help) usage; exit 0 ;;
    *) usage; exit 2 ;;
esac
while [ $# -gt 0 ]; do
    case "$1" in
        --preset) PRESET="${2:?}"; shift ;;
        --no-m33-build) BUILD_M33=0 ;;
        --no-m33) NO_M33=1 ;;
        --only) PARTS="${2:?--only needs a list, e.g. speaker,wheel,canlog}"; PARTS="${PARTS//,/ }"; shift ;;
        --no-compile) COMPILE=0 ;;
        --services)
            SERVICES=1
            # The list is optional: take the next word unless it is an option.
            if [ $# -gt 1 ] && [ "${2#-}" = "$2" ]; then SERVICE_LIST="${2//,/ }"; shift; fi ;;
        --serial) SERIAL="${2:?}"; shift ;;
        --stage-only) STAGE_ONLY="${2:?}"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "unknown option $1 (see --help)" ;;
    esac
    shift
done
case "$PRESET" in debug|release) ;; *) die "--preset is debug or release" ;; esac
has() { case " $PARTS " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
for s in $PARTS; do
    case " $ALL_PARTS " in *" $s "*) ;; *) die "--only: unknown part '$s' (${ALL_PARTS// /, })" ;; esac
done
[ "$NO_M33" = 1 ] && PARTS="$(for s in $PARTS; do [ "$s" = m33 ] || printf '%s ' "$s"; done)"
PARTS="$(echo $PARTS)"
[ -n "$PARTS" ] || die "no parts to put on the board"
has m33 || { BUILD_M33=0; LOAD_M33=0; }
[ -n "$SERVICE_LIST" ] || SERVICE_LIST="$PARTS"
for s in $SERVICE_LIST; do
    has "$s" || die "--services: '$s' is not one of the parts being uploaded ($PARTS)"
done
ELF="$M33/$PRESET/mavlink_vtx_cm33.elf"

# ------------------------------------------------------------------ ssh ---

SSH_OPTS=(-o ConnectTimeout=6 -o BatchMode=yes -o StrictHostKeyChecking=accept-new
          -o ServerAliveInterval=5 -o ServerAliveCountMax=3)
rsh() { ssh "${SSH_OPTS[@]}" "root@$BOARD_IP" "$@"; }
rexists() { rsh "for f in $*; do [ -e \$f ] && exit 0; done; exit 1"; }   # any of these on the board
reachable() { ssh "${SSH_OPTS[@]}" -o ConnectTimeout=3 "root@$BOARD_IP" true 2>/dev/null; }

# ------------------------------------------------------------ M33 build ---

build_m33() {
    step "Building the M33 firmware ($PRESET)"
    export PATH="$MCUX_TOOLS/ninja-1.13.2:$MCUX_TOOLS/cmake-3.30.0-linux-x86_64/bin:$MCUX_TOOLS/.mcux-venv-3.12/bin:$PATH"
    export ARMGCC_DIR
    command -v cmake >/dev/null || die "cmake not found under $MCUX_TOOLS (set MCUX_TOOLS, or use --no-m33-build)"
    [ -x "$ARMGCC_DIR/bin/arm-none-eabi-gcc" ] || die "no arm-none-eabi-gcc in ARMGCC_DIR=$ARMGCC_DIR"
    # Configure only when needed: an incremental build works without
    # ARMGCC_DIR, a reconfigure does not, and it is exported above either way.
    if [ ! -f "$M33/$PRESET/build.ninja" ]; then
        (cd "$M33" && cmake --preset "$PRESET" >/dev/null) || die "cmake --preset $PRESET failed"
    fi
    local out
    out="$(cd "$M33" && cmake --build "$PRESET" 2>&1)" || { printf '%s\n' "$out" | tail -30; die "M33 build failed"; }
    printf '%s\n' "$out" | grep -E 'm_text|m_data' | sed 's/^/      /' || true
    ok "$ELF"
}

# ------------------------------------------------------ board-side files ---

write_m33_load() {
    cat <<'EOF'
#!/bin/sh
# m33-load.sh [elf] - (re)start the M33 with this firmware through remoteproc.
# Installed by imx93_setup.sh. Default: /home/root/irt/m33/mavlink_vtx_cm33.elf
RP=/sys/class/remoteproc/remoteproc0
ELF=${1:-/home/root/irt/m33/mavlink_vtx_cm33.elf}
NAME=$(basename "$ELF")
[ -f "$ELF" ] || { echo "m33-load: no $ELF"; exit 1; }
[ -d "$RP" ] || { echo "m33-load: no remoteproc (device tree without the M33 node?)"; exit 1; }
cp "$ELF" "/lib/firmware/$NAME"
modprobe rpmsg_char 2>/dev/null || true
[ "$(cat $RP/state)" = offline ] || echo stop > $RP/state
echo "$NAME" > $RP/firmware
if ! echo start > $RP/state; then
    echo "m33-load: remoteproc refused to start $NAME:"
    dmesg | grep -i -E 'remoteproc|rproc' | tail -6
    exit 1
fi
sleep 2
STATE=$(cat $RP/state)
echo "m33-load: M33 $STATE ($NAME)"
[ "$STATE" = running ] || exit 1
# The firmware announces its RPMsg channel ~1 s after start.
for i in 1 2 3 4 5 6; do
    for d in /sys/class/rpmsg/rpmsg[0-9]*; do
        [ "$(cat "$d/name" 2>/dev/null)" = rpmsg-raw ] && { echo "m33-load: RPMsg channel /dev/$(basename "$d")"; exit 0; }
    done
    sleep 1
done
echo "m33-load: WARNING no rpmsg-raw channel yet (check dmesg)"
exit 0
EOF
}

write_usb_gadget() {
    cat <<EOF
#!/bin/sh
# usb-gadget.sh up|down - the OTG USB-C port as a USB network adapter.
# Installed by imx93_setup.sh. Board $USB_BOARD_IP, host $USB_HOST_IP.
G=/sys/kernel/config/usb_gadget/irt
BOARD_MAC=$USB_BOARD_MAC
HOST_MAC=$USB_HOST_MAC
ADDR=$USB_BOARD_IP/24
EOF
    cat <<'EOF'
case "$1" in
up)
    modprobe libcomposite 2>/dev/null || true
    grep -q ' /sys/kernel/config ' /proc/mounts || mount -t configfs none /sys/kernel/config || {
        echo "usb-gadget: no configfs (kernel without USB gadget support?)"; exit 2; }
    UDC=$(ls /sys/class/udc 2>/dev/null | head -n 1)
    [ -n "$UDC" ] || { echo "usb-gadget: no USB device controller - kernel without gadget support, or the OTG port is host-only"; exit 2; }
    if [ ! -d "$G" ]; then
        mkdir -p "$G" || exit 2
        echo 0x1d6b > "$G/idVendor"            # Linux Foundation
        echo 0x0104 > "$G/idProduct"           # multifunction composite gadget
        mkdir -p "$G/strings/0x409" "$G/configs/c.1/strings/0x409"
        echo irt-imx93 > "$G/strings/0x409/serialnumber"
        echo "ITESO Racing" > "$G/strings/0x409/manufacturer"
        echo "FRDM-i.MX93 USB network" > "$G/strings/0x409/product"
        echo network > "$G/configs/c.1/strings/0x409/configuration"
        FN=""
        for f in ncm ecm; do                   # NCM is faster; ECM is the fallback
            if mkdir "$G/functions/$f.usb0" 2>/dev/null; then FN=$f; break; fi
        done
        [ -n "$FN" ] || { echo "usb-gadget: no NCM or ECM function (usb_f_ncm/usb_f_ecm missing)"; exit 3; }
        echo "$HOST_MAC" > "$G/functions/$FN.usb0/host_addr"
        echo "$BOARD_MAC" > "$G/functions/$FN.usb0/dev_addr"
        ln -s "$G/functions/$FN.usb0" "$G/configs/c.1/"
    fi
    FN=$(ls "$G/functions" | head -n 1)
    [ -n "$(cat "$G/UDC")" ] || echo "$UDC" > "$G/UDC" || { echo "usb-gadget: $UDC busy"; exit 4; }
    IFN=$(cat "$G/functions/$FN/ifname")
    ip addr flush dev "$IFN"
    ip addr add "$ADDR" dev "$IFN"
    ip link set "$IFN" up
    echo "usb-gadget: $IFN $ADDR ($FN on $UDC)"
    ;;
down)
    [ -d "$G" ] && echo "" > "$G/UDC" 2>/dev/null
    echo "usb-gadget: down"
    ;;
*)
    echo "usage: $0 up|down"; exit 2 ;;
esac
EOF
}

write_service() {   # name description after exec [extra lines]
    cat <<EOF
[Unit]
Description=$2
After=$3
Wants=$3
# Keep restarting however often it fails: in the car there is nobody to do it.
StartLimitIntervalSec=0

[Service]
$4
$5

[Install]
WantedBy=multi-user.target
EOF
}

# ----------------------------------------------------------------- stage ---

SHARED_CAN=("$SPEAKER/pmac.c" "$SPEAKER/pmac.h" "$SPEAKER/can_setup.c" "$SPEAKER/can_setup.h" "$M33/comms/pmac_telem.h")

stage() {   # dir
    local d="$1"
    rm -rf "$d"
    mkdir -p "$d/bin"
    if has speaker; then
        mkdir -p "$d/speaker"
        cp "$SPEAKER"/*.c "$SPEAKER"/*.h "$SPEAKER/README.md" "$d/speaker/"
        cp -r "$SPEAKER/samples" "$d/speaker/"
        # For a board image with libasound but without its headers: used only
        # if the board has none of its own (compile_on_board).
        if [ -f /usr/include/alsa/asoundlib.h ]; then
            mkdir -p "$d/speaker/alsa_include"
            cp -r /usr/include/alsa "$d/speaker/alsa_include/"
        fi
    fi
    if has can2m33; then
        mkdir -p "$d/can2m33"
        cp "$CAN2M33"/can2m33.c "$CAN2M33"/can2m33_test.c "$CAN2M33"/README.md "${SHARED_CAN[@]}" "$d/can2m33/"
    fi
    if has wheel; then
        mkdir -p "$d/wheel_link"
        cp "$WHEEL"/can2wheel.c "$WHEEL"/irt-wheel.service "$WHEEL"/README.md "$WHEEL"/pmac_can_sim.py \
           "${SHARED_CAN[@]}" "$d/wheel_link/"
    fi
    if has canlog; then
        mkdir -p "$d/canlog"
        cp "$CANLOG"/canlog.c "$CANLOG"/irt-canlog.service "$CANLOG"/README.md \
           "$SPEAKER/can_setup.c" "$SPEAKER/can_setup.h" "$d/canlog/"
    fi
    if has m33; then
        mkdir -p "$d/m33"
        if [ "$LOAD_M33" = 1 ]; then
            [ -f "$ELF" ] || die "no $ELF - build it, or drop --no-m33-build"
            cp "$ELF" "$d/m33/"
        fi
        write_m33_load > "$d/bin/m33-load.sh"
    fi
    write_usb_gadget > "$d/bin/usb-gadget.sh"
    chmod +x "$d/bin/"*.sh
    {
        echo "commit  $(git -C "$HERE" rev-parse --short HEAD 2>/dev/null || echo unknown)$(git -C "$HERE" diff --quiet 2>/dev/null || echo ' (with uncommitted changes)')"
        echo "branch  $(git -C "$HERE" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
        echo "parts   $PARTS"
        echo "preset  $PRESET"
        echo "date    $(date '+%Y-%m-%d %H:%M:%S %z')"
        echo "from    $(hostname)"
    } > "$d/VERSION"
}

# ------------------------------------------------------------ USB network ---

host_usb_iface() {   # the host-side interface of the gadget, found by its fixed MAC
    ip -o link | awk -v mac="$USB_HOST_MAC" 'tolower($0) ~ mac { sub(":", "", $2); print $2; exit }'
}

configure_host_iface() {
    local ifc="$1"
    if [[ "$(ip -o addr show dev "$ifc" 2>/dev/null)" == *" $USB_HOST_IP/"* ]]; then
        return 0
    fi
    if command -v nmcli >/dev/null && nmcli -t general status >/dev/null 2>&1; then
        # A NetworkManager profile tied to the interface: it survives replugging
        # and needs no sudo for the desktop user.
        if [[ $'\n'"$(nmcli -t -f NAME con show)"$'\n' == *$'\n'"$NM_PROFILE"$'\n'* ]]; then
            nmcli con mod "$NM_PROFILE" connection.interface-name "$ifc" >/dev/null
        else
            nmcli con add type ethernet con-name "$NM_PROFILE" ifname "$ifc" \
                ipv4.method manual ipv4.addresses "$USB_HOST_IP/24" ipv6.method link-local >/dev/null
        fi
        nmcli con up "$NM_PROFILE" >/dev/null && return 0
        warn "NetworkManager could not bring up $NM_PROFILE, trying sudo ip"
    fi
    sudo ip addr add "$USB_HOST_IP/24" dev "$ifc" 2>/dev/null || true
    sudo ip link set "$ifc" up
}

# Serial console helpers: fd 3 is the board's Linux console.
SER_BUF=""
ser_read() {   # timeout_s : append whatever arrives within the time to SER_BUF
    local end=$((SECONDS + $1)) chunk
    while [ $SECONDS -lt $end ]; do
        chunk=""
        IFS= read -r -t 0.3 -n 2048 -u 3 chunk || true
        SER_BUF+="$chunk"
        [ -n "${2:-}" ] && [[ "$SER_BUF" == *"$2"* ]] && return 0
    done
    [ -z "${2:-}" ]
}
ser_send() { printf '%s\r' "$1" >&3; }
ser_cmd() {   # command [timeout] : run on the board, return its exit code
    local tag="__irt_$RANDOM$RANDOM"
    SER_BUF=""
    # The board echoes what is typed. Quoting "rc" makes the echoed command
    # read `_"rc"=$?` while only the real output reads `_rc=<code>`, so the
    # marker cannot match the echo and cut a slow command short.
    ser_send "$1; echo ${tag}_\"rc\"=\$?"
    ser_read "${2:-20}" "${tag}_rc=" || return 124
    ser_read 1 "" || true
    local rc="${SER_BUF##*${tag}_rc=}"
    rc="${rc%%[!0-9]*}"
    return "${rc:-1}"
}

serial_login() {   # dev : open, get a root shell prompt
    local dev="$1"
    stty -F "$dev" 115200 raw -echo -echoe -echok -echoctl -echoke -ixon -ixoff -crtscts 2>/dev/null || return 1
    exec 3<>"$dev"
    SER_BUF=""
    ser_send ""
    ser_read 3 "" || true
    if [[ "$SER_BUF" == *"login:"* ]]; then
        SER_BUF=""
        ser_send root
        ser_read 8 "#" || return 1
    fi
    SER_BUF=""
    ser_send ""
    ser_read 3 "#"
}

find_console() {
    local d
    if [ -n "$SERIAL" ]; then echo "$SERIAL"; return 0; fi
    for d in /dev/ttyACM*; do
        [ -e "$d" ] || continue
        # The debug port shows two ports: the A55 Linux console and the M33
        # console. Only Linux answers with a login or a shell prompt.
        if ( serial_login "$d" ) 2>/dev/null; then echo "$d"; return 0; fi
    done
    return 1
}

usb_bootstrap() {
    step "USB network: reaching the board at $USB_BOARD_IP"
    local ifc
    ifc="$(host_usb_iface || true)"
    if [ -n "$ifc" ]; then configure_host_iface "$ifc"; fi
    if reachable; then ok "board answers over USB ($ifc)"; return 0; fi

    step "USB network is not up: setting it up through the serial console"
    if [ -n "$SERIAL" ]; then
        [ -e "$SERIAL" ] || die "no $SERIAL"
    else
        ls /dev/ttyACM* >/dev/null 2>&1 || \
            die "no /dev/ttyACM* - connect the debug USB-C port (MCU-Link), or use: $0 ssh <ip>"
    fi
    id -nG | grep -qw dialout || warn "you are not in the 'dialout' group; opening the serial port may fail"
    local dev
    dev="$(find_console)" || die "no Linux login/shell on /dev/ttyACM* (board booted? try --serial /dev/ttyACMx)"
    ok "Linux console on $dev"
    serial_login "$dev" || die "could not get a shell on $dev"

    # Push usb-gadget.sh line by line (a quoted heredoc: nothing expands on the board).
    ser_cmd "mkdir -p $BOARD_DIR/bin" 10 || die "mkdir on the board failed"
    SER_BUF=""
    ser_send "cat > $BOARD_DIR/bin/usb-gadget.sh <<'__IRT_EOF__'"
    while IFS= read -r line; do ser_send "$line"; sleep 0.01; done < <(write_usb_gadget)
    ser_send "__IRT_EOF__"
    ser_read 2 "" || true
    ser_cmd "chmod +x $BOARD_DIR/bin/usb-gadget.sh" 10 || die "could not write usb-gadget.sh on the board"
    if ! ser_cmd "$BOARD_DIR/bin/usb-gadget.sh up" 20; then
        printf '%s\n' "$SER_BUF" | grep -o 'usb-gadget: .*' | sed -e 's/__irt_.*//' -e 's/^/      /' | tail -3 >&2
        exec 3>&-
        die "USB gadget did not start on the board (see above). Use: $0 ssh <ip>"
    fi
    printf '%s\n' "$SER_BUF" | grep -o 'usb-gadget: .*' | head -1 | sed -e 's/__irt_.*//' -e 's/^/      /'
    exec 3>&-

    step "Configuring this machine's end ($USB_HOST_IP)"
    for _ in $(seq 1 30); do ifc="$(host_usb_iface || true)"; [ -n "$ifc" ] && break; sleep 0.5; done
    [ -n "$ifc" ] || die "no USB network interface appeared here - is the OTG USB-C port connected to this machine?"
    configure_host_iface "$ifc"
    for _ in $(seq 1 20); do reachable && break; sleep 0.5; done
    reachable || die "the board does not answer on $USB_BOARD_IP over $ifc"
    ok "board answers over USB ($ifc)"
}

# --------------------------------------------------------------- deploy ---

upload() {   # staged dir
    step "Uploading to $BOARD_IP:$BOARD_DIR"
    rsh "mkdir -p $BOARD_DIR" || die "cannot run commands on the board"
    # One stream, one connection; the old sources are replaced, built binaries
    # are rebuilt below.
    # -o: files owned by root on the board, not by this machine's uid;
    # -m: stamped with the board's time, not this machine's, which may be in
    # its future (GNU and BusyBox tar both take them).
    tar -C "$1" -cf - . | rsh "tar -C $BOARD_DIR -xomf -" || die "upload failed"
    ok "$(du -sh "$1" | cut -f1) in $(find "$1" -type f | wc -l) files"
    rsh "cat $BOARD_DIR/VERSION" | sed 's/^/      /'
}

build_on_board() {   # dir output sources-and-flags...
    # Into a new file, then renamed over the old one: a program running from
    # the old binary (a service) keeps running until it is restarted.
    local dir="$1" out="$2"; shift 2
    rsh "cd $BOARD_DIR/$dir && gcc -O2 -Wall -Wextra -o $out.new $* && mv -f $out.new $out"
}

set_board_clock() {
    # No network time in the car, and the clock this image boots with can be
    # a year out: the CAN logs (canlog) are dated by it. Set it from this
    # machine when it is more than 2 minutes off, and store it in the RTCs so
    # it survives a reboot where the RTC is battery-backed.
    local here there diff
    here="$(date +%s)"
    there="$(rsh 'date +%s')" || return 0
    diff=$((there - here))
    [ "${diff#-}" -le 120 ] && return 0
    step "Board clock"
    if rsh "date -s @$(date +%s) >/dev/null && for r in /dev/rtc[0-9]; do hwclock -w -f \$r 2>/dev/null; done; true"; then
        local d="${diff#-}" way=ahead
        [ "$diff" -lt 0 ] && way=behind
        ok "was $((d / 86400)) days $(( (d % 86400) / 3600 )) h $way, set from this machine: $(rsh 'date')"
    else
        warn "the board clock is ${diff} s off and could not be set"
    fi
}

compile_on_board() {
    step "Compiling on the board"
    rsh "command -v gcc >/dev/null" || die "no gcc on the board"
    if has speaker; then
        local inc lib
        if rsh "test -f /usr/include/alsa/asoundlib.h"; then
            inc=""
        elif rsh "test -f $BOARD_DIR/speaker/alsa_include/alsa/asoundlib.h"; then
            inc="-Ialsa_include"
        else
            die "the board has no ALSA headers and neither has this machine to lend it (sudo apt install libasound2-dev here), or leave speaker out of --only"
        fi
        # Images without the -dev package have only the versioned library.
        if rexists /usr/lib/libasound.so /lib/libasound.so /usr/lib64/libasound.so; then
            lib="-lasound"
        elif rexists /usr/lib/libasound.so.2 /lib/libasound.so.2 /usr/lib64/libasound.so.2; then
            lib="-l:libasound.so.2"
        else
            die "no libasound on the board: the speaker cannot play (leave speaker out of --only)"
        fi
        build_on_board speaker speaker "$inc sampler.c can_feed.c pmac.c can_setup.c $lib -lm -lpthread" \
            || die "speaker did not compile"
        ok "speaker${inc:+ (built with the ALSA headers from this machine)}"
    fi
    if has can2m33; then
        build_on_board can2m33 can2m33 "-I. can2m33.c pmac.c can_setup.c" || die "can2m33 did not compile"
        build_on_board can2m33 can2m33_test "-I. can2m33_test.c -lm" || die "can2m33_test did not compile"
        ok "can2m33, can2m33_test"
    fi
    if has wheel; then
        build_on_board wheel_link can2wheel "-I. can2wheel.c pmac.c can_setup.c" || die "can2wheel did not compile"
        ok "can2wheel"
    fi
    if has canlog; then
        build_on_board canlog canlog "-I. canlog.c can_setup.c" || die "canlog did not compile"
        ok "canlog"
    fi
}

load_m33() {
    step "Starting the M33 (remoteproc)"
    # Anything using the old RPMsg channel is about to lose it.
    rsh "systemctl stop irt-can2m33 2>/dev/null; true"
    if ! rsh "$BOARD_DIR/bin/m33-load.sh $BOARD_DIR/m33/mavlink_vtx_cm33.elf" | sed 's/^/      /'; then
        die "the M33 did not start (see above)"
    fi
}

install_services() {
    step "Boot services"
    rsh "command -v systemctl >/dev/null" || { warn "no systemd on the board - services skipped"; return; }
    local tmp; tmp="$(mktemp -d)"
    write_service irt-m33 "IRT M33 firmware (mavlink_vtx) via remoteproc" "local-fs.target" \
        "Type=oneshot" "RemainAfterExit=yes
ExecStart=$BOARD_DIR/bin/m33-load.sh $BOARD_DIR/m33/mavlink_vtx_cm33.elf" > "$tmp/irt-m33.service"
    write_service irt-can2m33 "IRT CAN -> M33 telemetry (can2m33)" "irt-m33.service" \
        "ExecStart=$BOARD_DIR/can2m33/can2m33" "Restart=always
RestartSec=2" > "$tmp/irt-can2m33.service"
    # The sound card (MQS) can register after the service starts, and ordering
    # after sound.target does not wait for it: wait up to 10 s for card 0's
    # playback device (plughw:0,0) instead of failing the first start.
    write_service irt-speaker "IRT engine sound (speaker)" "sound.target" \
        "WorkingDirectory=$BOARD_DIR/speaker
Environment=ALSA_DEV=plughw:0,0
ExecStartPre=/bin/sh -c 'for t in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do [ -e /dev/snd/pcmC0D0p ] && exit 0; sleep 0.5; done; exit 0'
ExecStart=$BOARD_DIR/speaker/speaker -q" "Restart=always
RestartSec=2" > "$tmp/irt-speaker.service"
    cp "$WHEEL/irt-wheel.service" "$tmp/irt-wheel.service"
    cp "$CANLOG/irt-canlog.service" "$tmp/irt-canlog.service"
    write_service irt-usb-gadget "IRT USB network on the OTG USB-C port" "local-fs.target" \
        "Type=oneshot" "RemainAfterExit=yes
ExecStart=$BOARD_DIR/bin/usb-gadget.sh up" > "$tmp/irt-usb-gadget.service"
    local units="" u s svc states
    for s in $SERVICE_LIST; do units="$units irt-$s"; done
    svc="${units# }"
    units="$svc"
    [ "$MODE" = usb ] && units="$units irt-usb-gadget"
    for u in $units; do
        rsh "cat > /etc/systemd/system/$u.service" < "$tmp/$u.service"
    done
    rm -rf "$tmp"
    # Not in the list: stop it and take it out, so the list is exactly what
    # runs at boot.
    for u in irt-m33 irt-can2m33 irt-speaker irt-wheel irt-canlog; do
        case " $units " in
            *" $u "*) ;;
            *) rsh "systemctl disable --now $u.service >/dev/null 2>&1; rm -f /etc/systemd/system/$u.service" ;;
        esac
    done
    rsh "systemctl daemon-reload && systemctl enable $(for u in $units; do printf '%s.service ' "$u"; done) >/dev/null 2>&1"
    # Start them the way boot will, which proves the units themselves work.
    # For irt-m33 that runs m33-load.sh again, so the M33 restarts once more.
    # Not the USB gadget: restarting it would drop this connection.
    states="$(rsh "systemctl restart $svc; systemctl is-active $svc" 2>/dev/null | paste -sd' ' || true)"
    printf '      %s: %s\n' "$svc" "$states"
    case " $states " in   # "  ": no answer at all
        "  "|*" failed "*|*" inactive "*|*" activating "*)
            warn "not every service is running - on the board: journalctl -b -u <unit>" ;;
    esac
    ok "enabled at boot: $units"
}

restart_enabled() {
    # No --services: whatever already runs at boot should run the new build now.
    # Not irt-m33: load_m33 has just restarted the M33.
    rsh "command -v systemctl >/dev/null" || return 0
    local s units="" done_
    for s in $PARTS; do [ "$s" = m33 ] || units="$units irt-$s"; done
    [ -n "$units" ] || return 0
    done_="$(rsh "for u in $units; do systemctl is-enabled --quiet \$u 2>/dev/null && systemctl restart \$u && printf '%s ' \$u; done; true")"
    if [ -n "$done_" ]; then ok "restarted on the new build: $done_"; fi
}

install_usb_service_only() {
    # usb mode without --services: still make the USB network survive a reboot,
    # which is the point of setting it up once.
    rsh "command -v systemctl >/dev/null" || return 0
    local tmp; tmp="$(mktemp)"
    write_service irt-usb-gadget "IRT USB network on the OTG USB-C port" "local-fs.target" \
        "Type=oneshot" "RemainAfterExit=yes
ExecStart=$BOARD_DIR/bin/usb-gadget.sh up" > "$tmp"
    rsh "cat > /etc/systemd/system/irt-usb-gadget.service" < "$tmp"
    rm -f "$tmp"
    rsh "systemctl daemon-reload && systemctl enable irt-usb-gadget.service >/dev/null 2>&1" \
        && ok "USB network enabled at boot (irt-usb-gadget.service)"
}

# ------------------------------------------------------------------ main ---

for f in "$SPEAKER/sampler.c" "$SPEAKER/can_setup.c" "$CAN2M33/can2m33.c" "$M33/comms/pmac_telem.h" \
         "$WHEEL/can2wheel.c" "$CANLOG/canlog.c"; do
    [ -f "$f" ] || die "missing $f - run this from the repo"
done
printf '%sparts:%s %s\n' "$B" "$N" "$PARTS"

[ "$BUILD_M33" = 1 ] && build_m33

if [ -n "$STAGE_ONLY" ]; then
    stage "$STAGE_ONLY"
    step "Staged into $STAGE_ONLY"
    (cd "$STAGE_ONLY" && find . -type f -not -path './speaker/samples/*' -not -path './speaker/alsa_include/*' \
         | sort | sed 's/^/      /'
     [ -d speaker/samples ] && echo "      ./speaker/samples/ ($(ls speaker/samples | wc -l) files)"
     [ -d speaker/alsa_include ] && echo "      ./speaker/alsa_include/ (this machine's ALSA headers)"
     true)
    exit 0
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
stage "$STAGE"

if [ "$MODE" = usb ]; then
    usb_bootstrap
else
    step "Reaching the board at $BOARD_IP"
    reachable || die "no ssh to root@$BOARD_IP (address changed? board booted? host key changed after a reflash: ssh-keygen -R $BOARD_IP)"
    ok "board answers"
fi

set_board_clock
upload "$STAGE"
[ "$COMPILE" = 1 ] && compile_on_board
[ "$LOAD_M33" = 1 ] && load_m33
if [ "$SERVICES" = 1 ]; then
    install_services
else
    [ "$COMPILE" = 1 ] && restart_enabled
    [ "$MODE" = usb ] && install_usb_service_only
fi

step "Done"
echo "      board:    root@$BOARD_IP   ($BOARD_DIR)"
has speaker && echo "      speaker:  cd $BOARD_DIR/speaker && ALSA_DEV=plughw:0,0 ./speaker"
has can2m33 && echo "      can2m33:  $BOARD_DIR/can2m33/can2m33 -v      (or can2m33_test for mock data)"
has m33     && echo "      M33:      $BOARD_DIR/bin/m33-load.sh         (restart it)"
has wheel   && echo "      wheel:    $BOARD_DIR/wheel_link/can2wheel -v (stop irt-wheel first)"
has canlog  && echo "      canlog:   $BOARD_DIR/canlog/logs/   copy them here: canlog/canlog_pull.sh $BOARD_IP"
[ "$SERVICES" = 1 ] && echo "      services: systemctl status$(for s in $SERVICE_LIST; do printf ' irt-%s' "$s"; done)"
exit 0
