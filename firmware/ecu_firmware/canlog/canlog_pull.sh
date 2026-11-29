#!/usr/bin/env bash
# canlog_pull.sh - copy the CAN logs from the car's i.MX93 to this machine and
# decode the PMAC data in them to CSV.
#
#   ./canlog_pull.sh <board-ip> [dest]    dest defaults to ~/irt-can-logs
#   ./canlog_pull.sh <board-ip> --no-csv  copy only
#
# Copies every session (canlog/logs/NNNN_date-time/ on the board) that is new
# or has grown since the last pull into <dest>/<board>/, where <board> is the
# board's hostname plus the start of its machine-id, so two boards with the
# same hostname never mix. The session being recorded right now is copied as
# far as it has got, and topped up by the next pull.
#
# Then each session it copied is decoded with speaker's PMAC decoder (built
# here from ../speaker; needs gcc and libasound2-dev):
#   pmac.csv          one row per 40 ms PMAC cycle, in engineering units
#   pmac_summary.txt  frame counts, TPDO periods and length checks, faults
#
# Nothing on the board is changed or deleted.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SPEAKER="$HERE/../speaker"
LOGS="${CANLOG_DIR:-/home/root/irt/canlog/logs}"   # on the board

if [ -t 1 ]; then G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; N=$'\e[0m'; else G= Y= R= N=; fi
die()  { printf '%serror:%s %s\n' "$R" "$N" "$*" >&2; exit 1; }
ok()   { printf '%s  ok%s  %s\n' "$G" "$N" "$*"; }
warn() { printf '%s  !!%s  %s\n' "$Y" "$N" "$*" >&2; }

BOARD_IP="" DEST="" CSV=1
for a in "$@"; do
    case "$a" in
        --no-csv) CSV=0 ;;
        -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) die "unknown option $a" ;;
        *) if [ -z "$BOARD_IP" ]; then BOARD_IP="$a"; elif [ -z "$DEST" ]; then DEST="$a"; else die "too many arguments"; fi ;;
    esac
done
[ -n "$BOARD_IP" ] || die "usage: $0 <board-ip> [dest] [--no-csv]"
DEST="${DEST:-$HOME/irt-can-logs}"

SSH_OPTS=(-o ConnectTimeout=6 -o BatchMode=yes -o StrictHostKeyChecking=accept-new
          -o ServerAliveInterval=5 -o ServerAliveCountMax=3)
rsh() { ssh "${SSH_OPTS[@]}" "root@$BOARD_IP" "$@"; }

rsh true 2>/dev/null || die "no ssh to root@$BOARD_IP"
board="$(rsh 'echo "$(hostname)-$(cut -c1-8 /etc/machine-id 2>/dev/null)"')"
OUT="$DEST/$board"
mkdir -p "$OUT"

# "size path" for every log and session.txt on the board (never the .tmp of a
# session.txt being replaced: it may be gone by the time tar gets to it).
remote="$(rsh "cd $LOGS 2>/dev/null && wc -c [0-9]*_*/*.log [0-9]*_*/session.txt 2>/dev/null" \
          | awk '$2 ~ /\//' || true)"
[ -n "$remote" ] || die "no sessions on the board yet ($LOGS) - is irt-canlog running? systemctl status irt-canlog"

# Sessions with a file missing here or of another size.
changed="" files=()
while read -r size path; do
    have="$(stat -c %s "$OUT/$path" 2>/dev/null || echo -1)"
    if [ "$have" != "$size" ]; then
        s="${path%%/*}"
        case " $changed " in *" $s "*) ;; *) changed="$changed $s" ;; esac
    fi
done <<< "$remote"
changed="${changed# }"
total="$(awk '{ split($2, p, "/"); s[p[1]] = 1 } END { print length(s) }' <<< "$remote")"
if [ -z "$changed" ]; then
    ok "all $total sessions already here: $OUT"
    exit 0
fi
while read -r size path; do
    case " $changed " in *" ${path%%/*} "*) files+=("$path") ;; esac
done <<< "$remote"

echo "copying $(wc -w <<< "$changed") of $total sessions from $board to $OUT"
# GNU tar exits 1 when a file grew while it was read (the session being
# recorded); what it sends is still consistent, up to the size it started at.
rsh "cd $LOGS && tar -cf - ${files[*]}; rc=\$?; [ \$rc -le 1 ]" | tar -C "$OUT" -xf - \
    || die "copy failed"
for s in $changed; do
    printf '      %-28s %s\n' "$s" \
        "$(awk '$1 == "duration" { d = $2 } $1 == "frames" { f = $2 } $1 == "state" { $1 = ""; st = $0 }
                END { printf "%s s, %s frames,%s", d, f, st }' "$OUT/$s/session.txt" 2>/dev/null)"
done

[ "$CSV" = 1 ] || exit 0

# ------------------------------------------------------------------ decode ---
DEC="$OUT/.decoder"
mkdir -p "$DEC"
if ! gcc -O2 -o "$DEC/speaker" "$SPEAKER/sampler.c" "$SPEAKER/can_feed.c" "$SPEAKER/pmac.c" \
        "$SPEAKER/can_setup.c" -lasound -lm -lpthread 2>"$DEC/build.log"; then
    warn "could not build the decoder (needs gcc and libasound2-dev; see $DEC/build.log) - copied, not decoded"
    exit 0
fi
for s in $changed; do
    parts=("$OUT/$s"/*_[0-9][0-9][0-9].log)
    [ -e "${parts[0]}" ] || continue
    cat "${parts[@]}" | "$DEC/speaker" -r - --csv > "$OUT/$s/pmac.csv" 2> "$OUT/$s/pmac_summary.txt" \
        || warn "$s: decode failed (see $OUT/$s/pmac_summary.txt)"
done
ok "decoded: <session>/pmac.csv and pmac_summary.txt"
