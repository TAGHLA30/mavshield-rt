#!/bin/bash
# Scene 2: MAVShield on QNX 8.0 (QEMU VM) blocks the same forced disarm.
source "$(dirname "$0")/common.sh"
trap cleanup EXIT INT TERM
need_vm
ports_free 14550 14560 14570
"$ROOT/scripts/demo/stop_all.sh" >/dev/null 2>&1
clear
banner "RECORDED LIVE: QNX 8.0 in a QEMU VM. Our simulator, not real hardware." "$C_GW"
sleep 2
run_bg GATEWAY "$C_GW" "$ROOT/scripts/qnx_vm.sh" ssh "cd $VMDIR && slay mavshield >/dev/null 2>&1; rm -f q.csv; exec ./mavshield -b normal_flight.csv -q q.csv"
wait_log GATEWAY "/dev/mavshield" 20 || { echo "gateway did not start"; exit 1; }
run_bg DRONE "$C_DRONE" $PY sim/drone_sim.py --control-port 0
sleep 2
run_bg CONTROL "$C_CTRL" $PY sim/gcs_sim.py --alt 40 --mission-time 30
wait_log GATEWAY "TAKEOFF -> MISSION" 60 || { echo "never reached MISSION"; exit 1; }
sleep 2
echo; echo "${C_RED}>>> ATTACKER: forced disarm, drone is in flight${C_OFF}"; echo
run_fg ATTACKER "$C_RED" $PY sim/attacker.py disarm
sleep 3
show() { echo; echo "${C_CTRL}\$ $1${C_OFF}"; echo; vm "cd $VMDIR; $1"; sleep 2; }
banner "INSIDE THE QNX VM" "$C_GW"
show "grep -E 'blocked|flight_state' /dev/mavshield"
show "cut -c1-100 q.csv"
show "slog2info | grep mavshield | tail"
show "pidin | grep mavshield"
wait_log CONTROL "flight complete" 40 || true
sleep 3
