# Shared helpers for the demo scenes. Source it, do not run it.
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT"
PY="$ROOT/.venv/bin/python -u"
RUN=${TMPDIR:-/tmp}/mavshield_demo
mkdir -p "$RUN"
VMDIR=/data/home/root/mavshield
vm() { "$ROOT/scripts/qnx_vm.sh" ssh "$@"; }

# QNX environment (only needed for the VM scripts, harmless otherwise)
# shellcheck disable=SC1090
. ~/qnx800/qnxsdp-env.sh >/dev/null 2>&1 || true

C_DRONE=$'\e[1;32m'; C_GW=$'\e[1;36m'; C_CTRL=$'\e[1;33m'; C_RED=$'\e[1;31m'; C_OFF=$'\e[0m'

banner() {   # banner "text" [color]
    local c=${2:-$C_CTRL}
    printf '\n\n%s' "$c"
    printf '=%.0s' $(seq 1 70); printf '\n\n   %s\n\n' "$1"
    printf '=%.0s' $(seq 1 70); printf '%s\n\n\n' "$C_OFF"
}

# helper that reads stdin and prints each line with a coloured prefix, and copies it to a log
prefixer() {  # prefixer NAME COLOR LOGFILE
    local l
    while IFS= read -r l; do
        printf '%s[%s]%s %s\n' "$2" "$1" "$C_OFF" "$l"
        printf '%s\n' "$l" >> "$3"
    done
}
export -f prefixer; export C_OFF

# run_bg NAME COLOR command...   -> own process group, output in this terminal
run_bg() {
    local name=$1 color=$2; shift 2
    : > "$RUN/$name.log"
    NAME=$name COLOR=$color LOGF="$RUN/$name.log" \
        setsid bash -c '"$@" 2>&1 | prefixer "$NAME" "$COLOR" "$LOGF"' _ "$@" &
    echo $! > "$RUN/$name.pgid"
}
# run in the foreground (still prefixed); returns the command exit status
run_fg() {
    local name=$1 color=$2; shift 2
    : > "$RUN/$name.log"
    "$@" 2>&1 | prefixer "$name" "$color" "$RUN/$name.log"
    return "${PIPESTATUS[0]}"
}
wait_log() {  # wait_log NAME PATTERN SECONDS
    local i=0
    until grep -q -- "$2" "$RUN/$1.log" 2>/dev/null; do
        sleep 0.5; i=$((i + 1))
        [ $i -lt $(($3 * 2)) ] || return 1
    done
}
kill_pgid() {
    local f p
    for f in "$RUN"/*.pgid; do
        [ -f "$f" ] || continue
        p=$(cat "$f"); kill -TERM -- "-$p" 2>/dev/null
        sleep 0.2; kill -KILL -- "-$p" 2>/dev/null
        rm -f "$f"
    done
}
stop_gateway_vm() { vm 'slay mavshield >/dev/null 2>&1; true' 2>/dev/null || true; }
cleanup() { trap - EXIT INT TERM; kill_pgid; stop_gateway_vm; }

# --- checks ---
need_vm() {
    if ! [ -f "$ROOT/qnxvm/output/qemu.pid" ] || ! kill -0 "$(cat "$ROOT/qnxvm/output/qemu.pid")" 2>/dev/null; then
        echo "QNX VM is not running, starting it..."
        "$ROOT/scripts/qnx_vm.sh" start || { echo "VM start failed"; exit 1; }
    fi
    vm true 2>/dev/null || { echo "VM does not answer on ssh"; exit 1; }
}
# ports_free PORT...  (UDP 14550/14560 may be held only by QEMU, the VM forward)
ports_free() {
    local p who
    for p in "$@"; do
        who=$(ss -ulnp "sport = :$p" 2>/dev/null | tail -n +2)
        [ -z "$who" ] && continue
        if echo "$who" | grep -q qemu-system && { [ "$p" = 14550 ] || [ "$p" = 14560 ]; }; then continue; fi
        echo "UDP port $p is in use by something else:"; echo "$who"; exit 1
    done
}
