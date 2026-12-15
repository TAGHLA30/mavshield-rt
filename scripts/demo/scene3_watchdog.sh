#!/bin/bash
# Scene 3: detector runs as a 2nd process; it is frozen (kill -STOP) and the supervisor restarts it.
source "$(dirname "$0")/common.sh"
trap cleanup EXIT INT TERM
need_vm
ports_free 14550 14560 14570
"$ROOT/scripts/demo/stop_all.sh" >/dev/null 2>&1
clear
banner "RECORDED LIVE: QNX 8.0 in a QEMU VM. Our simulator, not real hardware." "$C_GW"
sleep 2
run_bg GATEWAY "$C_GW" "$ROOT/scripts/qnx_vm.sh" ssh "cd $VMDIR && slay mavshield >/dev/null 2>&1; rm -f q.csv; exec ./mavshield -m -b normal_flight.csv -q q.csv"
wait_log GATEWAY "detector started, pid" 20 || { echo "no detector started"; exit 1; }
PID=$(grep -o 'detector started, pid [0-9]*' "$RUN/GATEWAY.log" | head -1 | grep -o '[0-9]*$')
run_bg DRONE "$C_DRONE" $PY sim/drone_sim.py --control-port 0
sleep 2
run_bg CONTROL "$C_CTRL" $PY sim/gcs_sim.py --alt 40 --mission-time 30
wait_log GATEWAY "-> MISSION" 60 || { echo "never reached MISSION"; exit 1; }
sleep 2
banner "FREEZE THE DETECTOR PROCESS (pid $PID)" "$C_RED"
echo "${C_CTRL}\$ pidin | grep mavshield${C_OFF}"; vm "pidin | grep mavshield"; sleep 2
echo; echo "${C_CTRL}\$ kill -STOP $PID${C_OFF}"; vm "kill -STOP $PID"
sleep 4
echo; echo "${C_CTRL}\$ grep detector /dev/mavshield${C_OFF}"; echo; vm "grep detector /dev/mavshield"; sleep 3
wait_log CONTROL "land acknowledged\|flight complete" 40 || true
sleep 3
