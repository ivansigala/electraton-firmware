#!/usr/bin/env bash
# imx93_wifi.sh - put the FRDM i.MX 93 on the steering wheel's Wi-Fi (IRT-WHEEL),
# for good: it rejoins at every boot.
#
# Based on imx93-wifi.sh, which brings Wi-Fi up once by typing these into the
# board's Linux console over the debug USB-C port (J22):
#   modprobe moal mod_para=nxp/wifi_mod_para.conf
#   wpa_passphrase <SSID> <PASSWORD> > imxrouter.conf
#   wpa_supplicant -B -i mlan0 -c ./imxrouter.conf
#   udhcpc -i mlan0
# Over the same console, this one installs those steps as a boot service:
#   /home/root/irt/wifi/wpa_supplicant.conf  IRT-WHEEL first, optionally this PC's network
#   /home/root/irt/wifi/irt-wifi.sh          moal -> wpa_supplicant -> udhcpc, kept running
#   /etc/systemd/system/irt-wifi.service     runs it at every boot
# then starts it and waits until the board has an address.
#
# Usage:
#   ./imx93_wifi.sh                  IRT-WHEEL, with this PC's current Wi-Fi as a fallback
#   ./imx93_wifi.sh --no-fallback    IRT-WHEEL only (the car)
#   ./imx93_wifi.sh /dev/ttyACM0     use this serial port
#   ./imx93_wifi.sh --print          only print what would be installed
#
# Optional environment overrides:
#   WHEEL_SSID (IRT-WHEEL)  WHEEL_PASS (change-me-1234)   the wheel's access point
#   WIFI_SSID / WIFI_PASS   fallback network instead of this PC's current one
#   BOARD_USER (root)  BOARD_PASS (asked if the board wants one)  WIFI_IF (mlan0)
#
# Close tio/minicom/picocom/screen on the port first. Needs read/write access to
# the port (on Ubuntu: sudo usermod -aG dialout "$USER", then log in again).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WIFI_IF=${WIFI_IF:-mlan0}
BOARD_USER=${BOARD_USER:-root}
WHEEL_SSID=${WHEEL_SSID:-IRT-WHEEL}
WHEEL_PASS=${WHEEL_PASS-change-me-1234}
BOARD_DIR=/home/root/irt/wifi
PROMPT_RE='@[^[:space:]]*[#$]'          # e.g. "root@imx93evk:~#"
SECRETS=()                              # never echoed to the terminal
QUIET=0

die()  { printf '\e[31mError:\e[0m %s\n' "$*" >&2; exit 1; }
info() { printf '\e[36m==>\e[0m %s\n' "$*" >&2; }
mask() {
    local s=$1 x
    for x in "${SECRETS[@]}"; do [[ -n $x ]] && s=${s//"$x"/********}; done
    printf '%s' "$s"
}

# ---------------------------------------------------------------- 1. networks
# The fallback: this PC's current Wi-Fi, read from NetworkManager.
get_pc_wifi() {
    if [[ -n ${WIFI_SSID:-} ]]; then FB_SSID=$WIFI_SSID; FB_PASS=${WIFI_PASS:-}; return; fi
    command -v nmcli >/dev/null || die "nmcli not found. Set WIFI_SSID and WIFI_PASS, or use --no-fallback."

    local uuid key_mgmt
    uuid=$(nmcli -t -f TYPE,UUID connection show --active |
           awk -F: '$1 == "802-11-wireless" { print $2; exit }')
    [[ -n $uuid ]] || die "This computer isn't on Wi-Fi right now. Set WIFI_SSID and WIFI_PASS, or use --no-fallback."

    FB_SSID=$(nmcli -e no -g 802-11-wireless.ssid connection show uuid "$uuid")
    key_mgmt=$(nmcli -e no -g 802-11-wireless-security.key-mgmt connection show uuid "$uuid" 2>/dev/null || true)

    case $key_mgmt in
        "")        FB_PASS="" ;;                                    # open network
        wpa-psk|sae)
            [[ $key_mgmt == sae ]] && info "Your PC uses WPA3 on this network; this works if the router also allows WPA2."
            FB_PASS=$(nmcli -e no -s -g 802-11-wireless-security.psk connection show uuid "$uuid" 2>/dev/null || true)
            if [[ -z $FB_PASS ]]; then
                info "Reading the saved Wi-Fi password needs sudo..."
                FB_PASS=$(sudo nmcli -e no -s -g 802-11-wireless-security.psk connection show uuid "$uuid" 2>/dev/null || true)
            fi
            if [[ -z $FB_PASS ]]; then
                read -rsp "Password for '$FB_SSID': " FB_PASS; echo >&2
            fi ;;
        *) die "'$FB_SSID' uses $key_mgmt security, which wpa_supplicant's psk can't set up here." ;;
    esac
}

# wpa_supplicant.conf is built into CONF in this shell (not a subshell), so the
# derived keys land in SECRETS. The SSID goes in as hex and the password as the
# derived key (what wpa_passphrase prints), so no quote, apostrophe or password
# text is ever typed into the board's shell.
CONF=""
conf() { CONF+="$1"$'\n'; }

net_block() {   # ssid password priority
    local hex psk
    hex=$(printf '%s' "$1" | od -An -tx1 | tr -d ' \n')
    conf "network={"
    conf "    # ${1//[^A-Za-z0-9 ._+-]/?}"
    conf "    ssid=$hex"
    if [[ -n $2 ]]; then
        (( ${#2} >= 8 && ${#2} <= 63 )) || die "The password for '$1' must be 8 to 63 characters."
        psk=$(python3 -c 'import hashlib, sys
print(hashlib.pbkdf2_hmac("sha1", sys.argv[1].encode(), sys.argv[2].encode(), 4096, 32).hex())' "$2" "$1")
        SECRETS+=("$psk")
        conf "    psk=$psk"
    else
        conf "    key_mgmt=NONE"
    fi
    conf "    priority=$3"
    conf "}"
}

build_conf() {
    conf "# Written by imx93_wifi.sh. Highest priority wins when both are in range."
    conf "ctrl_interface=/var/run/wpa_supplicant"
    net_block "$WHEEL_SSID" "$WHEEL_PASS" 10
    if [[ -n ${FB_SSID:-} ]]; then
        net_block "$FB_SSID" "$FB_PASS" 1
    fi
}

# ---------------------------------------------------------------- 2. serial console
open_port() {   # open $1 on fd 3 as a raw 115200 8N1 line
    local mode=(115200 cs8 -cstopb -parenb raw -echo -ixon -ixoff -crtscts -hupcl clocal)
    stty -F "$1" "${mode[@]}" 2>/dev/null || return 1      # set clocal first so open() can't block
    exec 3<>"$1" || return 1
    stty -F "$1" "${mode[@]}"
}
send() { printf '%s\r' "$1" >&3; }

# Show board output until a line matches regex $1 (sets MATCH, adds to OUT) or $2 s pass.
wait_for() {
    local end=$((SECONDS + $2)) line
    MATCH=""
    while (( SECONDS < end )); do
        line=""
        IFS= read -r -t 1 line <&3 || true
        line=${line//$'\r'/}
        while [[ $line =~ $'\e'\[[0-9\;?]*[A-Za-z] ]]; do line=${line/"${BASH_REMATCH[0]}"/}; done
        [[ -z $line ]] && continue
        OUT+="$line"$'\n'
        (( QUIET )) || printf '\e[2m  | %s\e[0m\n' "$(mask "$line")" >&2
        if [[ $line =~ $1 ]]; then MATCH=$line; return 0; fi
    done
    return 1
}

# Run a command on the board; returns its exit status (99 on timeout).
run() {
    OUT=""
    send "$1; echo \"__D\"\"ONE:\$?\""
    wait_for '__DONE:[0-9]+' "$2" || return 99
    return "${MATCH##*__DONE:}"
}

# Type a file into the board through a here-document, then check it arrived
# byte for byte. Content on stdin.
push_file() {   # board_path chmod_mode
    local path=$1 content sum line
    content=$(cat)$'\n'
    [[ $content != *$'\t'* ]] || die "$path contains a tab, which the board's shell would treat as completion"
    sum=$(printf '%s' "$content" | md5sum | cut -d' ' -f1)

    run "mkdir -p ${path%/*}" 10 || die "mkdir ${path%/*} failed on the board"
    QUIET=1
    send "cat > $path <<'__IRT_EOF__'"
    while IFS= read -r line; do send "$line"; sleep 0.02; done <<<"${content%$'\n'}"
    send "__IRT_EOF__"
    run "chmod $2 $path" 20 || { QUIET=0; die "Writing $path failed on the board"; }
    QUIET=0
    run "md5sum $path" 10 || true
    if [[ $OUT == *"not found"* ]]; then
        info "No md5sum on the board; $path not verified"
    elif [[ $OUT != *"$sum"* ]]; then
        die "$path arrived damaged over the serial line (checksum differs). Run again."
    fi
}

find_console() {
    local p out re="login:|$PROMPT_RE" cands=()
    if [[ -n ${1:-} ]]; then
        cands=("$1")
    else
        shopt -s nullglob
        cands=(/dev/serial/by-id/*1a86* /dev/serial/by-id/*WCH* /dev/ttyACM* /dev/ttyUSB*)
        shopt -u nullglob
    fi
    ((${#cands[@]})) || die "No serial ports found. Is the debug USB-C (J22) plugged into this PC?"

    for p in "${cands[@]}"; do
        [[ -e $p ]] || continue
        if [[ ! -r $p || ! -w $p ]]; then
            info "No permission for $p (sudo usermod -aG dialout \"\$USER\", then log in again)"; continue
        fi
        command -v fuser >/dev/null && fuser -s "$p" 2>/dev/null && info "$p is open in another program (tio?); close it if this fails"
        open_port "$p" 2>/dev/null || continue
        printf '\r' >&3
        out=$(timeout 2 cat <&3 || true)
        if [[ $out =~ $re ]]; then PORT=$p; return 0; fi
        [[ $out == *"=>"* ]] && info "$p is sitting at the U-Boot prompt. Type 'boot' there first."
        exec 3>&-
    done
    die "Couldn't find the board's Linux console. Is it powered and fully booted? You can also pass the port, e.g. $0 /dev/ttyACM0"
}

login() {
    send ""
    wait_for "login:|$PROMPT_RE" 5 || die "No response from the board on $PORT"
    [[ $MATCH == *login:* ]] || return 0
    send "$BOARD_USER"
    wait_for "assword:|$PROMPT_RE" 10 || die "Login as $BOARD_USER failed"
    if [[ $MATCH == *assword:* ]]; then
        [[ -n ${BOARD_PASS:-} ]] || { read -rsp "Board password for $BOARD_USER: " BOARD_PASS; echo >&2; }
        send "$BOARD_PASS"
        wait_for "$PROMPT_RE" 10 || die "Login as $BOARD_USER failed"
    fi
}

# ---------------------------------------------------------------- main
PRINT=0 FALLBACK=1 PORT_ARG=""
for a in "$@"; do
    case $a in
        -h|--help) sed -n '2,29p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        --print) PRINT=1 ;;
        --no-fallback) FALLBACK=0 ;;
        -*) die "Unknown option $a (see --help)" ;;
        *) PORT_ARG=$a ;;
    esac
done
for f in irt-wifi.sh irt-wifi.service; do
    [[ -f $HERE/$f ]] || die "Missing $HERE/$f - run this from the repo"
done

SECRETS+=("$WHEEL_PASS")
FB_SSID=""
if (( FALLBACK )); then
    get_pc_wifi
    SECRETS+=("${FB_PASS:-}")
    if [[ $FB_SSID == "$WHEEL_SSID" ]]; then
        info "This PC is on '$WHEEL_SSID' itself; no fallback network"
        FB_SSID=""
    fi
fi
info "Wheel network: '$WHEEL_SSID'${FB_SSID:+   fallback: '$FB_SSID'}"
build_conf

if (( PRINT )); then
    printf '\n# %s/wpa_supplicant.conf\n%s' "$BOARD_DIR" "$CONF"
    printf '\n# %s/irt-wifi.sh\n' "$BOARD_DIR"; cat "$HERE/irt-wifi.sh"
    printf '\n# /etc/systemd/system/irt-wifi.service\n'; cat "$HERE/irt-wifi.service"
    printf '\n# then: systemctl daemon-reload && systemctl enable --now irt-wifi\n'
    exit 0
fi

find_console "$PORT_ARG"
info "Board console: $PORT"
login
run "set +H 2>/dev/null; true" 10 || true        # no history expansion while typing files

info "Writing the Wi-Fi configuration and boot service"
push_file "$BOARD_DIR/wpa_supplicant.conf" 600 <<<"$CONF"
push_file "$BOARD_DIR/irt-wifi.sh" 755 < "$HERE/irt-wifi.sh"
push_file /etc/systemd/system/irt-wifi.service 644 < "$HERE/irt-wifi.service"

info "Enabling irt-wifi at boot and starting it"
run "systemctl daemon-reload && systemctl enable irt-wifi >/dev/null 2>&1 && systemctl restart irt-wifi" 30 ||
    die "systemctl could not start irt-wifi (on the board: journalctl -u irt-wifi -b)"

info "Waiting for a network and an address (up to ~60 s)"
ssid="" ip=""
for _ in $(seq 1 20); do
    QUIET=1
    run "echo \"__SS\"\"ID=[\$(iw dev $WIFI_IF link 2>/dev/null | sed -n 's/^[[:space:]]*SSID: //p')]\"; ip -4 -o addr show $WIFI_IF" 10 || true
    QUIET=0
    ssid=$(grep -oE '^__SSID=\[.*\]$' <<<"$OUT" | head -1 | sed 's/^__SSID=\[//; s/\]$//' || true)
    ip=$(grep -oE 'inet [0-9.]+' <<<"$OUT" | head -1 | cut -d' ' -f2 || true)
    [[ -n $ip && -n $ssid ]] && break
    sleep 2
done
run "systemctl is-active irt-wheel 2>/dev/null || true" 10 || true
wheel_svc=$(grep -m1 -oE '^(active|inactive|failed|activating|unknown)$' <<<"$OUT" || true)
exec 3>&-

[[ -n $ip ]] || die "irt-wifi is installed and will keep trying at every boot, but the board has no address yet. Is '$WHEEL_SSID' on? On the board: journalctl -u irt-wifi -b"
if [[ $ssid == "$WHEEL_SSID" ]]; then
    info "Done: the board is on the wheel's network '$ssid' at $ip, and rejoins it at every boot."
    info "irt-wheel (telemetry to the wheel): ${wheel_svc:-not installed}"
else
    info "The board is on '$ssid' at $ip - '$WHEEL_SSID' wasn't in range. It switches to it once the wheel is on and the current network drops or the board reboots."
fi
