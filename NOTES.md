# MAVShield-RT: project report

## 1. Status

### Done and tested on QNX 8.0 (QEMU/KVM virtual machine, 13 Dec 2026)

| Item | How |
|---|---|
| `make qnx` builds with qcc, no warnings | clean build |
| VM built by mkqnximage, booted with user networking, no root | scripts/qnx_vm.sh start |
| Gateway: all detectors used by the evaluation | 75/75 attacks, 0 false alarms |
| Signing (-k) | one signed flight; one unsigned command blocked |
| slog2 logging (start, state, block events) | read with slog2info |
| ClockCycles timer | latency run |
| 4-test benchmark | results/qnx/BENCHMARK.md |

### Done and tested on Linux only

Unit tests (41). This includes the safety-policy cases (operator LAND/RTL never
blocked), bad-signature cases and old timestamps. They were not run on QNX.

### Not done

- Detectors in a separate process with MsgSend/MsgReceive, and a supervisor.
- SCHED_SPORADIC, secpol policy.
- Measurements on real hardware. ArduPilot SITL or a real drone.
- GitHub repository, video, Devpost form.

## 2. Test results

QNX 8.0 VM, end to end, 1400 critical messages per test, none lost:

| Test | avg µs | p95 µs | p99 µs | max µs | Forwarded | Blocked |
|---|---|---|---|---|---|---|
| normal | 657.6 | 962.3 | 1354.3 | 2211.6 | 1405 | 0 |
| high_traffic | 199.5 | 316.5 | 468.8 | 1161.6 | 42405 | 0 |
| attack_only | - | - | - | - | 1086 | 198919 |
| attack_normal | 252.6 | 416.3 | 656.2 | 1119.0 | 2489 | 198916 |

QNX, inside the gateway: normal avg 53.6 µs, p99 151.5 µs (85 messages); flood
avg 1.9 µs, p99 30.0 µs, max 702.5 µs (100,087 messages).
QNX detection: 75/75; false alarms 0 in 5 clean flights (442 messages).

Linux: 41 tests pass; 75/75 attacks; 0 false alarms; details in results/.

### /dev/mavshield on QNX: real output (13 Dec 2026)

Attack during the mission: forced disarm, GPS jump, log request, flood of 3000.
Command in the VM: `ls -l /dev/mavshield; cat /dev/mavshield`, then a write.

```
nr--r--r--  1 root root 0 2026-12-13 15:52 /dev/mavshield
---
uptime_s 12
flight_state MISSION
gcs_received 3038
gcs_forwarded 186
gcs_bad 0
gcs_dropped 0
drone_received 237
drone_forwarded 213
drone_bad 0
drone_dropped 24
blocked 2852
alerts 2
block RATE_LIMIT 2832
block FORCED_ARM_DISARM 1
block DISARM_IN_FLIGHT 19
alert GPS_JUMP 1
alert ANOMALY 1
---
write refused
```

The gateway printed: `/dev/mavshield created with secpol_resmgr_attach (policy
permissions: no)`. No security policy is loaded on this VM, so the call behaves
like resmgr_attach(). Writing is refused by our own open handler, because file
modes do not stop root.

### Thread priorities on QNX (13 Dec 2026)

Final values: safety 20, status 10, logger 10 (network stack io-sock: 21; normal
programs: 10). `pidin` of the first version (logger 8, status 9):

```
     pid tid prio name               thread name         
 1228822   1  20r mavshield          safety              
 1228822   2   9r mavshield          status              
 1228822   3   8r mavshield          logger
```

`pidin` of the final version, under load: safety `20r`, status `10r`, logger `10r`.

**Bug found on QNX:** with the logger at priority 8 and 4 busy loops at 10, the
logger was `READY` but never ran: nothing reached slog2 and the gateway hung on
exit. Fixed (logger 10, lifted to the safety priority on shutdown) and checked
with the same test.

**Measurements** (median of 3 runs, QEMU VM, not hardware; full table in
results/COMPARISON.md):

- Idle VM: priorities made **no improvement** (attack_normal p99 790 us with,
  677 us without).
- VM with 4 busy loops: p99 430 us (normal) and 338 us (attack_normal) with
  priorities; 4.9 s and 8.9 s without, and real messages were lost.

## 3. NEEDS USER

Nothing needed sudo or a password. No bridge network was set up.

1. **GitHub:** make an empty public repository `mavshield-rt` on TAGHLA30 (no
   README, no license). Then tell Claude. Nothing has been pushed.
2. **Video:** record it with VIDEO_SCRIPT.md (the QNX commands are inside).
3. Read README.md and DEVPOST.md; fill the [brackets]. Keep "I fly drones with
   Pixhawk and ArduPilot" only if it is true.
4. Open the research links once (checked by search summaries, not full papers).
5. Deadline: Tuesday 15 Dec 2026, 19:00 GMT. Target: 12:00 GMT.

QNX commands:

    . ~/qnx800/qnxsdp-env.sh
    scripts/qnx_vm.sh start | deploy | bench | eval | ssh | stop

## 4. Known limitations

- Own simulators and own attacks only. QNX only in a virtual machine.
- 100% detection means "all our scripted attacks", not all real attacks.
- Without -k the source check trusts an IP address and port.
- With -k, a ground station clock more than 60 s behind gets every message
  rejected, also emergency commands.
- Signing protects GCS-to-drone only. Drone telemetry is trusted.
- A very heavy flood can fill the OS receive buffer and lose any packet.
- ArduCopter modes only. UDP and IPv4 only. One drone.
- The GPS detector only alerts, and only for sudden jumps.
- With -k, attacker.py sends unsigned frames, so the gateway reports
  BAD_SIGNATURE and not the reason the script expects.

## 5. Implementation notes and choices

- Commands are accepted only from the main ground station (the first address
  seen on the GCS side). A second real ground station would be read-only.
- Unknown commands that are not in the rule list are allowed from the main GCS.
- Flight modes are ArduCopter mode numbers. PX4 is not supported.
- Safety policy (update 1): LAND, RTL, Smart RTL, BRAKE, pause and parachute from
  the main ground station are never blocked. The same commands from a stranger
  are blocked (UNKNOWN_SOURCE): a stranger is not an emergency. Change this in
  detect_gcs_msg() if you want strangers to be able to land the drone.
- Flight termination and forced disarm in flight stay blocked, even for the
  operator: they make the drone fall.
- A GPS jump raises an alert only. Telemetry is never held.
- GPS spoofing happens over the air, so the drone simulator fakes it: the
  attacker sends "gps 500" to a local control port (14570).
- ArduPilot SITL is not used; the two simulators are enough for this demo.
- Replay check: an identical command frame within 30 s.
- Baseline: learns only from GCS-to-drone messages, on five simulated flights
  (logs/normal_flight.csv). It raises an alert and never blocks, because a
  learned model can be wrong.
- A real ground station sends more message types than our simulator. Record new
  training flights with your own ground station before using the baseline.
- Latency = time to parse, check, and send or quarantine one message from the
  GCS side. It does not include waiting time in the network stack.
- Under flood most messages end at the rate guard, so the average gets smaller.
  The normal-flight numbers show the cost of a message that is really forwarded.
- The latency chart is a plain SVG made by sim/plot_latency.py (no matplotlib).
- QNX networking: mkqnximage's own --run needs a bridge (root), so qnx_vm.sh
  starts QEMU itself with user networking.
- The main ground station keeps its lock for 30 s of silence. After that the next
  sender takes over. A restarted ground station must wait 30 s or the gateway
  must be restarted. With signing (-k) a correctly signed sender takes the role
  at once.
