# MAVShield-RT: project report

## 1. Status

### Done and tested (Linux only)

| Item | How it was tested |
|---|---|
| UDP proxy with MAVLink parsing | tests/test_proxy.py |
| Rate guard, flight-state rules, replay, source and spoofed-ID checks, quarantine | tests/test_detectors.py, sim/evaluate.py |
| Safety policy: operator LAND/RTL/emergency commands never blocked | tests/test_detectors.py |
| GPS integrity anomaly detector | tests/test_detectors.py, sim/evaluate.py |
| Learned message-ID baseline | tests/test_baseline.py, sim/evaluate.py |
| MAVLink 2 signing enforcement (-k) | tests/test_signing.py, one signed flight |
| Latency inside the gateway, chart | sim/latency_test.py, sim/plot_latency.py |
| 4-test benchmark of critical messages | tests/test_benchmark.py, sim/benchmark.py |
| Security event log to a file (Linux) | tests/test_proxy.py (EventLogTest) |
| Simulators and attack scripts | used by all of the above |

### Partly done: written but NOT compiled or tested (no QNX SDP yet)

| Item | What is missing |
|---|---|
| slog2 logging, src/eventlog.c (`#ifdef __QNX__`) | build with qcc, run, read with `slog2info` |
| ClockCycles() timer, src/latency.c | build with qcc and run |
| `make qnx` target | never run |

### Not started

- QNX 8.0 build and run in QEMU (top priority).
- Resource manager /dev/mavshield.
- Detectors in a separate process with MsgSend/MsgReceive, and a supervisor.
- Real-time priority / SCHED_SPORADIC, secpol policy.
- Timing measurements on QNX.
- ArduPilot SITL test, real drone test.
- GitHub repository (needs your account), video, Devpost form.

## 2. Test results

All measured on Linux (same computer), 13 Dec 2026. Nothing measured on QNX.

- Unit and end-to-end tests: 40, all pass (`make test`).
- Detection: 75/75 scripted attacks (results/RESULTS.md).
- False alarms: 0 in 5 clean flights, 444 operator messages.
- Latency inside the gateway: normal avg 25.8 µs, p99 57.7 µs (85 messages);
  flood avg 0.8 µs, p99 5.2 µs, max 101.2 µs (100,087 messages).
- Benchmark, end to end, 1400 critical messages per test, none lost
  (results/BENCHMARK.md):

| Test | avg µs | p95 µs | p99 µs | max µs | Forwarded | Blocked |
|---|---|---|---|---|---|---|
| normal | 221.7 | 336.0 | 397.6 | 955.4 | 1405 | 0 |
| high_traffic | 79.8 | 132.2 | 161.8 | 299.6 | 42405 | 0 |
| attack_only | - | - | - | - | 1056 | 198949 |
| attack_normal | 102.0 | 204.0 | 259.5 | 1245.9 | 2451 | 198954 |

## 3. What YOU need to do

### A. Install QNX SDP 8.0 (license deployed 13 Dec; you are installing)

1. Wait until the download is complete (no `.part` file left in Downloads).
2. In your own terminal:
   `cd ~/Downloads && chmod +x qnx-setup-2.0.4-*-linux.run && ./qnx-setup-2.0.4-*-linux.run`
3. Open QNX Software Center, log in there, and install **QNX Software
   Development Platform 8.0** into `~/qnx800`.
4. Check: `cd ~/mavshield && . ~/qnx800/qnxsdp-env.sh && scripts/qnx_check.sh`
5. Tell Claude the output.

Never paste a password or license key into the chat. We build our own VM image
with `mkqnximage`, so the Quick Start Target Image is probably not needed.
If `mkqnximage` is MISSING, search for it in Software Center and install it.

### B. After the check says Ready (not tested yet)

1. `make qnx` and fix build errors.
2. `scripts/qnx_vm.sh start` (builds and boots the VM in `qnxvm/`). VM networking
   may need a one-time setup with sudo; you would type the password yourself.
3. `scripts/qnx_vm.sh deploy`
4. Flight and attacks: `.venv/bin/python sim/drone_sim.py --url udpout:VM_IP:14560`
   and the other simulators with the same address.
5. `scripts/qnx_vm.sh bench` writes results/qnx/BENCHMARK.md.
6. Write the resource manager, then message passing.
7. Add the tested QNX features to "Why QNX?" in README.md.

The official mkqnximage page says VM users have a password equal to the user
name. That is only for a local test VM. Never put such a VM on a real network.

### C. GitHub

Make an empty public repository `mavshield-rt` on your account TAGHLA30, without
README or license. Then tell Claude. The code is only on your PC now.

### D. Check before you submit

- Read README.md, DEVPOST.md and VIDEO_SCRIPT.md. Fill the [brackets].
- "I fly drones with Pixhawk and ArduPilot" in DEVPOST.md: keep only if true.
- Open the research links once. They were checked by web search summaries, not by
  reading the full papers.
- Deadline: Tuesday 15 Dec 2026, 19:00 GMT. Target: 12:00 GMT.

## 4. Known limitations

- Everything is measured on Linux with our own simulators and our own attacks.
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
- The QNX timer code (ClockCycles) is written but not compiled or tested yet.
- The main ground station keeps its lock for 30 s of silence. After that the next
  sender takes over. A restarted ground station must wait 30 s or the gateway
  must be restarted. With signing (-k) a correctly signed sender takes the role
  at once.
