#!/bin/bash
# Scene 1: plain relay, no protection. A forced disarm in flight crashes the simulated drone.
source "$(dirname "$0")/common.sh"
trap cleanup EXIT INT TERM
ports_free 15550 15560
"$ROOT/scripts/demo/stop_all.sh" >/dev/null 2>&1
clear
banner "WITHOUT PROTECTION: a plain relay. Simulated drone." "$C_RED"
sleep 2
run_bg GATEWAY "$C_GW" python3 -u "$ROOT/scripts/demo/relay.py" 15550 15560
sleep 1
run_bg DRONE "$C_DRONE" $PY sim/drone_sim.py --url udpout:127.0.0.1:15560 --control-port 0
sleep 2
run_bg CONTROL "$C_CTRL" $PY sim/gcs_sim.py --url udpout:127.0.0.1:15550 --alt 40
if wait_log DRONE "waypoint 1/" 40; then sleep 1; else echo "(no waypoint seen, attacking anyway)"; fi
echo; echo "${C_RED}>>> ATTACKER: forced disarm, drone is in flight${C_OFF}"; echo
run_fg ATTACKER "$C_RED" $PY sim/attacker.py disarm --port 15550
wait_log DRONE "CRASH" 10 && echo && echo "${C_RED}*** DRONE CRASHED: nothing stopped the attack ***${C_OFF}"
sleep 4
