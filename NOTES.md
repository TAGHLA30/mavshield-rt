# MAVShield-RT: project report

## 1. Status

### Done and tested on QNX 8.0 (QEMU/KVM virtual machine, 13 Dec 2026)

| Item | How |
|---|---|
| `make qnx`, no warnings | clean build |
| VM built by mkqnximage, booted with user networking, no root | scripts/qnx_vm.sh start |
| All detectors used by the evaluation | 75/75 attacks, 0 false alarms; again 75/75 with -m |
| /dev/mavshield resource manager | cat during an attack; write refused |
| Separate detector process (-m), supervisor, watchdog | SIGSEGV and SIGSTOP during a flight |
| Operator LAND and RTL with a frozen detector | forwarded after about 0.1 s; disarm blocked |
| Thread priorities | pidin; benchmark idle and loaded |
| Signing (-k) | one signed flight; one unsigned command blocked |
| slog2, ClockCycles | slog2info, latency run |
| 4-test benchmark | results/COMPARISON.md |

### Done and tested on Linux only

Unit tests (43), including the policy cases, bad signatures and old timestamps.

### Not done

- secpol policy file, SCHED_SPORADIC.
- Measurements on real hardware. ArduPilot SITL or a real drone.
- GitHub repository, video, Devpost form.

## 2. Test results

**Current numbers: results/final/** (13 Dec 2026, 17:32-18:23 GMT, final code:
all detectors, -m, priorities, junk fix). QNX is a QEMU VM, not hardware.

- Build clean; 43 Linux tests pass.
- QNX attack evaluation: 75/75, 0 false alarms in 5 clean flights (444
  messages). With -m: 75/75, 0 (442). Linux: 75/75, 0 (436).
- Inside the gateway under flood: QNX p99 31.2 us, max 249.2; -m p99 57.7, max
  239.7; Linux p99 5.3, max 114.5.
- End to end, 3 runs each, attack_normal p99: QNX 742 us, -m 1038 us, Linux
  213 us. See results/final/COMPARISON.md.
- Signed flight, junk-first flight, crash, freeze and emergency tests: passed.

The other folders in results/ come from earlier builds (see results/README.md).

### /dev/mavshield on QNX: real output (final code, -m)

Attack during the mission: forced disarm, GPS jump, log request, flood of 3000.

```
nr--r--r--  1 root root 0 2026-12-13 18:21 /dev/mavshield
---
uptime_s 11
flight_state MISSION
detector_pid 16068630
detector_restarts 0
gcs_received 3036
gcs_forwarded 180
gcs_bad 0
gcs_dropped 0
drone_received 218
drone_forwarded 199
drone_bad 0
drone_dropped 19
blocked 2856
alerts 2
block RATE_LIMIT 2836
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

### Separate detector process: real output (final code)

```
[supervisor] detector started, pid 16162838
[BLOCKED] FORCED_ARM_DISARM msg=76 command=400 sys=255 from 10.0.2.2:58690
[supervisor] detector pid 16162838 died (signal 11), restarting
[supervisor] detector started, pid 16302102
[BLOCKED] FORCED_ARM_DISARM msg=76 command=400 sys=255 from 10.0.2.2:58690
[supervisor] detector does not answer, killing pid 16302102
[BLOCKED] DETECTOR_DOWN msg=76 command=400 sys=255 from 10.0.2.2:58690
[supervisor] detector pid 16302102 died (signal 9), restarting
[supervisor] detector started, pid 16396310
[BLOCKED] FORCED_ARM_DISARM msg=76 command=400 sys=255 from 10.0.2.2:58690
[quarantine] blocked=4 alerts=0
[quarantine] FORCED_ARM_DISARM=3
[quarantine] DETECTOR_DOWN=1
```

The first restart followed `kill -SEGV`, the second `kill -STOP`.

```
LAND with frozen detector: FORWARDED after 123 ms
RTL with frozen detector: FORWARDED after 121 ms
DISARM with frozen detector: blocked
```

Found while testing: TimerTimeout() did not free the forwarder from a frozen
detector that had already received the message (REPLY blocked). The supervisor
now watches each call and kills the detector after 100 ms.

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

**Measurements** (final code, median of 3 runs, QEMU VM, not hardware; full
table in results/final/COMPARISON.md):

- Idle VM: **no clear difference** (attack_normal p99 742 us with priorities,
  760 us without; an earlier session had 790 and 677).
- VM with 4 busy loops: p99 398 us (normal) and 256 us (attack_normal) with
  priorities; 5.4 s and 8.8 s without, with 737 and 1986 of 4200 critical
  messages lost.

### Fixed: junk packets could take the operator role

The address was recorded before the packet was checked. Junk sent first to both
ports took both roles: the real ground station got no telemetry and the flight
could not start (reproduced on Linux and QNX with sim/junk_first.py). Now a role
is given only for a valid frame. The drone link had the same flaw and the same
fix.

QNX, old binary:

```
gateway on QNX 8.0 in QEMU/KVM, user networking
operator flight ok: False
bytes sent back to the junk sender: 21
[proxy] GCS peer is 10.0.2.2:33111
[proxy] DRONE peer is 10.0.2.2:33111
[proxy] DRONE peer is 10.0.2.2:35932
[proxy] GCS: forwarded=22 bad=1 dropped=0
[proxy] DRONE: forwarded=165 bad=1 dropped=49
[quarantine] blocked=0 alerts=0
[gcs] TIMEOUT waiting for: drone heartbeat
```

QNX, fixed binary (run again with the final build):

```
gateway on QNX 8.0 in QEMU/KVM, user networking
operator flight ok: True
bytes sent back to the junk sender: 0
[proxy] DRONE peer is 10.0.2.2:58267
[proxy] GCS peer is 10.0.2.2:54533
[proxy] GCS: forwarded=30 bad=1 dropped=0
[proxy] DRONE: forwarded=208 bad=1 dropped=19
[quarantine] blocked=0 alerts=0
```

This does **not** stop UDP address spoofing.

## 3. NEEDS USER

Nothing needed sudo or a password. No bridge network was set up.

1. **GitHub:** follow PUSH STEPS below. Nothing has been pushed.
2. **Video:** record it with VIDEO_SCRIPT.md (the QNX commands are inside).
3. Read README.md and DEVPOST.md; fill the [brackets]. Keep "I fly drones with
   Pixhawk and ArduPilot" only if it is true.
4. Open the research links once (checked by search summaries, not full papers).
5. Deadline: Tuesday 15 Dec 2026, 19:00 GMT. Target: 12:00 GMT.

QNX commands:

    . ~/qnx800/qnxsdp-env.sh
    scripts/qnx_vm.sh start | deploy | bench | eval | ssh | stop

## PUSH STEPS

Run these yourself, in your own terminal. Never paste a password or token into
the chat. Push from `~/mavshield` only, **never** from `~/mavshield-backup` (the
backup still has your Gmail address in its history).

1. Install the GitHub tool (asks for your password in the terminal):

       sudo apt install gh

2. Log in (choose: GitHub.com, HTTPS, "Yes" for Git, "Login with a web browser"):

       gh auth login

3. Check before you push. The first command must show only the noreply address:

       cd ~/mavshield
       git log --all --format='%an <%ae> %cn <%ce>' | sort -u
       git status --short

4a. If the repository does **not** exist yet, this creates it and pushes:

       gh repo create TAGHLA30/mavshield-rt --public --source=. --remote=origin --push

4b. If you **already** made an empty repository on github.com:

       git remote add origin https://github.com/TAGHLA30/mavshield-rt.git
       git push -u origin main

5. Check that a fresh copy builds (this is what a judge does):

       git clone --recurse-submodules https://github.com/TAGHLA30/mavshield-rt /tmp/check
       make -C /tmp/check

If GitHub says the push would publish a private email address (GH007), stop and
tell Claude. If step 4b says the repository is not empty, stop and tell Claude;
do not use `--force`.

## 4. Known limitations

- Own simulators and own attacks only. QNX only in a virtual machine.
- 100% detection means "all our scripted attacks", not all real attacks.
- Without -k the source check trusts an IP address and port. A role is given
  only for a valid MAVLink frame (and valid signature with -k), but valid frames
  are easy to make, and this does **not** stop address spoofing.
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
