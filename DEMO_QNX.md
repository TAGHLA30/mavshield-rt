# QNX demo (3 min) - tested once on 2026-12-15
Every scene below was run once as written (QNX 8.0 in QEMU/KVM). Nothing else may use UDP 14550/14560 (only QEMU does).
**Terminals** (all `cd ~/mavshield; . ~/qnx800/qnxsdp-env.sh` first; big font, 3 panes):
- **T1 PC** drone simulator. **T2 PC** ground station and attacker. **T3 VM** shell: `scripts/qnx_vm.sh ssh`, then `cd /data/home/root/mavshield`.
**Before recording:** `scripts/qnx_vm.sh start` (VM is already running now), T1: `.venv/bin/python -u sim/drone_sim.py`
**Rule:** restart the gateway before every scene. The first valid sender keeps the operator role for 30 s, a new flight right after the old one gets no telemetry.

## Scene A - normal flight through QNX (60 s)
T3: `slay mavshield; ./mavshield -b normal_flight.csv -q q.csv`   (stays in front, prints events)
T2: `.venv/bin/python -u sim/gcs_sim.py --alt 40`
See: `/dev/mavshield created`, then `[gcs] OK:` lines (arm, takeoff, mission, land) and `[gcs] flight complete`; T3 prints `flight state DISARMED -> TAKEOFF -> MISSION -> LANDING`. Exit code 0.

## Scene B - disarm attack in flight, BLOCKED (65 s)
T3: Ctrl+C, then `slay mavshield; rm -f q.csv; ./mavshield -b normal_flight.csv -q q.csv`
T2: `.venv/bin/python -u sim/gcs_sim.py --alt 40 --mission-time 30`
Wait until `flight state TAKEOFF -> MISSION` shows in T3 (about 24 s), then in a 2nd T2 tab: `.venv/bin/python sim/attacker.py disarm`
See: attacker prints `expected: FORCED_ARM_DISARM` (no `detected:` line, the quarantine file is inside the VM); T3 prints `[BLOCKED] FORCED_ARM_DISARM msg=76 command=400 sys=255 from 10.0.2.2:<port>`. T1 shows no `command 400`, the drone flies on (waypoints, then `landed`).
Show the result afterwards in a 2nd VM shell: `cut -c1-100 q.csv` (1 row, FORCED_ARM_DISARM) and `grep -E 'blocked|flight_state' /dev/mavshield` (`blocked 1`).

## Scene C - the QNX parts, inside the VM (20 s, gateway running, ideally during B)
T3b (`scripts/qnx_vm.sh ssh`): `cat /dev/mavshield` (uptime, flight_state, gcs/drone counters, blocked, alerts)
`slog2info | grep mavshield | tail` (flight state changes and the FORCED_ARM_DISARM event)
`pidin | grep mavshield` (threads at priority 20/10: RECEIVE, SIGWAITINFO, CONDVAR)

## Scene D - detector as 2nd process, watchdog (50 s)
T3: `slay mavshield; ./mavshield -m -b normal_flight.csv -q q.csv` (first line: `[supervisor] detector started, pid N`)
T2: `.venv/bin/python -u sim/gcs_sim.py --alt 40 --mission-time 30`
When `flight state ... MISSION` appears: T3b: `pidin | grep mavshield` (2 processes), then `kill -STOP <N>` (N = detector pid from the first line, or the 2nd pid in pidin)
See in T3 within 0.1 s: `[supervisor] detector does not answer, killing pid N`, `died (signal 9), restarting`, `detector started, pid M` (new pid). `grep detector /dev/mavshield` shows `detector_restarts 1`. The flight continues and T2 ends with `land acknowledged`, T1 `command 21 ... accepted`: LAND from the real GCS passes.
Limit: the restart takes about 0.1 s, so LAND is not sent while the detector is down in this scene. That case is only claimed in the README, not shown here.

## Stop everything
T2/T1: Ctrl+C (drone simulator). T3: Ctrl+C, then `slay mavshield` (`pidin | grep -c mavshield` gives 0, `/dev/mavshield` is gone). VM off: `scripts/qnx_vm.sh stop` (it is left RUNNING now).

## Known problems seen during the test
- Starting a 2nd flight while the 1st operator is still "held" (under 30 s): `TIMEOUT waiting for: drone heartbeat`. Fix: restart the gateway (rule above).
- `pkill -f` on a pattern also kills your own shell if the pattern is in the command line; use `slay` in the VM.
- Scene D: `pidin` also lists the supervisor threads; the detector is the process with a single thread (RECEIVE).
