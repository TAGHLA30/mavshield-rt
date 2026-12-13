# MAVShield-RT

A MAVLink security gateway for drones, designed for QNX 8.0. It sits between the
ground station and the drone, finds attacks, and holds dangerous commands before
they reach the drone.

Built for the QNX Global Hackathon (category: Robotics & Medical).

> **Status:** the gateway builds with `qcc` and runs on **QNX 8.0** (x86_64, in a
> QEMU virtual machine) and on Linux. It has not run on real drone hardware.

## The problem

Plain MAVLink does not check who sends a command. MAVLink 2 signing exists, but
it must be enabled; MAVShield adds enforcement at the gateway. Anyone who can send packets on the link can try
to disarm a drone in flight, start a landing during takeoff, or flood the link.

## What the gateway does

```mermaid
flowchart LR
    GCS[Ground station] -- UDP 14550 --> P
    ATT[Attacker] -. UDP .-> P
    subgraph G[MAVShield-RT]
        P[MAVLink parser] --> R[Rate guard]
        R --> S[Flight-state rules<br>replay and source checks]
        S -- blocked --> Q[(Quarantine log)]
        B[Learned baseline] -. alert .-> Q
        J[GPS integrity<br>anomaly detector] -. alert .-> Q
    end
    S -- allowed --> D[Drone]
    D -- telemetry --> J
    D -- telemetry --> S
    D -- telemetry --> GCS
    R --> B
```

| Check | What it stops or reports | Action | Code |
|---|---|---|---|
| Parser | broken frames, bad CRC, unknown messages | drop | `handle_datagram()` in `src/proxy.c` |
| Rate guard | floods (token buckets per source and per message ID) | block | `rate_allow()` in `src/rate.c` |
| Flight-state rules | disarm in flight, manual mode in flight, takeoff in flight, parameter change in flight, flight termination, forced arm/disarm | block | `check_state_rules()` in `src/detect.c` |
| Replay check | an exact copy of a command, within 30 s | block | `is_replay()` in `src/detect.c` |
| Signature check (option `-k`) | unsigned, wrong key, old or repeated timestamp | block | `signing_attach()` in `src/signing.c` |
| Source check | commands from anyone but the main ground station | block | `detect_gcs_msg()` in `src/detect.c` |
| Spoofed ID | a message from the ground side that claims to be the drone | block | `detect_gcs_msg()` in `src/detect.c` |
| GPS integrity anomaly detector | reported position moves faster than 40 m/s | alert | `gps_check()` in `src/gps.c` |
| Learned baseline | unusual order of message IDs | alert | `src/baseline.c` |

## Safety policy

A safety gateway must never stop the pilot from saving the drone.

| Command | From the main ground station | From anyone else |
|---|---|---|
| LAND, RTL, Smart RTL, BRAKE, pause, parachute | **always forwarded**, no rate limit, no replay check (alert if sent during takeoff) | blocked |
| Disarm | blocked in flight and when the state is unknown | blocked |
| Forced arm; forced disarm in flight | blocked | blocked |
| Flight termination | blocked | blocked |
| Manual or acrobatic mode in flight; unexpected mode change during takeoff | blocked | blocked |
| Takeoff while already flying | blocked | blocked |
| Parameter change, mission clear, reboot, shell, signing setup, GPS input while flying | blocked | blocked |
| Other commands | forwarded (rate limited) | blocked |
| Telemetry, heartbeats, requests | forwarded (rate limited) | forwarded (rate limited) |

Every write command (not only the rows above) from an unknown source is blocked.

### Who is "us"? How LAND and RTL are trusted

The gateway does not know who a person is. It only knows where a packet came
from, or whether it is signed.

- **Without `-k` (default):** the *main ground station* is the first UDP address
  and port that sends a **valid MAVLink message** (good CRC) to the GCS port. It keeps that role until it is silent for
  30 s. Its LAND/RTL always pass. The same command from any other address or port
  is blocked (`UNKNOWN_SOURCE`). The MAVLink system ID is not used for this,
  because anyone can write any ID.
- **With `-k`:** only a message with a valid signature and a new timestamp counts
  as ours, from any address. Unsigned messages are blocked, also LAND and RTL.

**Limits you should know:**

- A UDP source address **can be spoofed**. Without `-k`, an attacker who can
  forge the operator's address and port is treated as the operator. Their
  LAND/RTL then pass, with no rate limit and no replay check. We did not test a
  spoofing attack; this follows from how the check works.
- Whoever sends the first valid message wins. An attacker who sends a correct
  MAVLink message before the operator, or after 30 s of operator silence, takes
  the role. Junk packets do not take it (`sim/junk_first.py` tests this), but
  valid MAVLink messages are easy to make.
- Checking the message does **not** stop address spoofing.
- With `-k`, a stolen key defeats the check. Just after a gateway restart, a
  recorded signed message less than 60 s old can be accepted once more.
- So on a shared or radio network, use `-k`.

The flight state (DISARMED, ARMED, TAKEOFF, MISSION, LANDING) comes only from
the drone's own telemetry (`src/flight.c`). With no recent telemetry, dangerous
commands are blocked, but emergency commands still pass.

The learned baseline is a small message-ID transition table. It is easy to
explain and runs in plain C. It only raises alerts, because a learned model can
be wrong.

## Message signing (optional)

MAVLink 2 signing exists but must be enabled; MAVShield adds enforcement. With
`-k keyfile`, every message from the ground side must be signed with the shared
key. Unsigned messages, wrong keys, repeated timestamps and, for a new sender,
timestamps more than 60 s old are quarantined. This also applies to emergency
commands. Only a correctly signed message can take the ground station role.
Telemetry from the drone is not checked.

```sh
python3 -c "import secrets; print(secrets.token_hex(32))" > secret.key   # never commit it
./build/linux/mavshield -k secret.key
.venv/bin/python sim/gcs_sim.py --key secret.key
```

The clocks matter: if the ground station's clock is more than 60 s behind the
gateway's, all its messages are rejected.

## Security log

Blocks, alerts and flight-state changes go to **slog2** on QNX (read them with
`slog2info | grep mavshield`) and to `mavshield-events.log` on Linux (option `-s`). Blocked messages also go to the quarantine CSV (option `-q`).
Each kind of event is limited to 5 lines per second, so a flood cannot slow the
gateway down; the totals are written when the gateway stops.

## Results

All numbers below were measured on 13 Dec 2026 with the same build of the code.
They are in [results/final/](results/final/).

### On QNX 8.0 (QEMU/KVM virtual machine, not real hardware)

- 75 of 75 scripted attacks detected (15 attack types, 5 flights each), 0 false
  alarms in 5 clean flights (444 ground station messages)
  ([table](results/final/qnx/RESULTS.md)).
- With the detector in a separate process (`-m`): 75/75, 0 false alarms (442
  messages) ([table](results/final/qnx_isolated/RESULTS.md)).
- The drone executed 0 attack commands, and all attacked flights still finished.
- Flood of 10,000 messages/s: no real HEARTBEAT or position message lost;
  end-to-end p99 0.74 ms (median of 3 runs), worst 1.4 ms. With `-m`: p99
  1.04 ms, worst 1.6 ms ([table](results/final/COMPARISON.md)).
- Inside the gateway, under a flood of 100,000 messages: 99% within 31 µs, worst
  0.25 ms. With `-m`: 58 µs and 0.24 ms.

![Latency under flood on QNX](results/final/qnx/latency_flood.svg)

These are **virtual machine** numbers with QEMU user networking. They are not a
timing guarantee, and we do **not** claim constant processing time. We measure
timing predictability on QNX 8.0; real hardware is still to be measured.

### On Linux (same PC, no virtual machine)

75/75 attacks, 0 false alarms in 5 clean flights (436 messages)
([table](results/final/linux/RESULTS.md)). Latency is in the
[comparison table](results/final/COMPARISON.md). Do not use it to say which
system is faster: the QNX numbers include the virtual machine and its network.

The attacks were written by the same team as the detectors, on a simulator. A
high detection rate here does **not** mean the gateway stops every real attack.

## Build and run (Linux)

Needs `gcc`, `make` and Python 3.

```sh
git clone --recurse-submodules https://github.com/TAGHLA30/mavshield-rt
cd mavshield-rt
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
make test
```

Demo in four terminals:

```sh
./build/linux/mavshield -b logs/normal_flight.csv -q logs/quarantine.csv   # 1 gateway
.venv/bin/python sim/drone_sim.py                                          # 2 fake drone
.venv/bin/python sim/gcs_sim.py --alt 40 --capture logs/capture.txt        # 3 ground station
.venv/bin/python sim/attacker.py land --qlog logs/quarantine.csv           # 4 attack
```

Attacks: `flood`, `land` (during takeoff), `disarm` (in flight), `gps`,
`replay` (add `--capture logs/capture.txt`), `recon`.

Gateway options: `-g` GCS port, `-d` drone port, `-b` training log,
`-k` signing key, `-S` status file, `-P` QNX
safety priority (0 = none), `-m` QNX separate detector process, `-q` quarantine CSV, `-l` latency histogram CSV, `-s` security
log, `-v` print every message.

Measure again:

```sh
.venv/bin/python sim/record_baseline.py   # training flights (about 4 minutes)
.venv/bin/python sim/latency_test.py && .venv/bin/python sim/plot_latency.py
.venv/bin/python sim/evaluate.py          # about 9 minutes
.venv/bin/python sim/benchmark.py         # 4 load tests, about 2 minutes
```

## Why QNX?

A gateway in the command path of a drone must stay predictable under attack and
must keep working when one part of it fails. QNX 8.0 is a microkernel real-time
OS with priority-based scheduling, message passing between isolated processes,
resource managers and a system logger. That matches this job.

**QNX features that MAVShield-RT uses.** Each one was built and run on QNX 8.0.

| Feature | Where | How we checked it |
|---|---|---|
| **Resource manager** `/dev/mavshield`: `secpol_resmgr_attach()` (falls back to `resmgr_attach()`), `iofunc_func_init()`, `dispatch_block()` | `status_resmgr_start()`, `io_read()`, `io_open()` in [`src/resmgr_qnx.c`](src/resmgr_qnx.c) | `cat /dev/mavshield` during an attack; a write is refused |
| **Message passing** between forwarder and detector: `name_attach()`, `MsgReceive()`, `MsgReply()`, `name_open()`, `MsgSend()`, `TimerTimeout()` | `detector_main()` and `ipc_call()` in [`src/ipc_qnx.c`](src/ipc_qnx.c) (option `-m`) | attack evaluation with `-m` |
| **Supervisor and watchdog**: `posix_spawn()`, `waitpid()` | `supervise()` and `watch()` in [`src/ipc_qnx.c`](src/ipc_qnx.c) | crashed (`SIGSEGV`) and froze (`SIGSTOP`) the detector during a flight |
| **Real-time priorities**: `pthread_setschedparam()`, `pthread_setname_np()` | `rt_set_self()` in [`src/rt.c`](src/rt.c), values in [`src/rt.h`](src/rt.h) | `pidin`; benchmark with and without (`-P 0`) |
| **slog2** system logger: `slog2_register()`, `slog2c()` | `eventlog_open()`, `write_line()` in [`src/eventlog.c`](src/eventlog.c) | `slog2info` |
| **ClockCycles()** timer | `latency_now()`, `latency_ns()` in [`src/latency.c`](src/latency.c) | the latency numbers above |

No security policy file is loaded on our test VM, so `secpol_resmgr_attach()`
behaves like `resmgr_attach()` there. Everything else is portable POSIX C.

### Status page

```
# cat /dev/mavshield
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
```

### Threads and priorities

| Thread | Priority | Job |
|---|---|---|
| safety | 20 | sockets, parsing, detectors |
| supervisor (`-m` only) | 21 | restarts and watches the detector |
| status | 10 | serves `/dev/mavshield` |
| logger | 10 | screen, CSV file, slog2 |

The network stack (`io-sock`) runs at 21 and normal programs at 10. The safety
thread never writes logs itself: it puts a record in a queue and goes on.

#### How the CPU-load test was made

This is a **synthetic test in a QEMU virtual machine, not real hardware**.

- **VM:** QNX 8.0 x86_64, 2 virtual CPUs, 1 GB RAM, KVM, QEMU user networking.
- **Load:** 4 shell processes inside the VM, one thread each, running an empty
  loop: `sh -c "while :; do :; done"`. They use all CPU time they can get.
- **Priorities:** the 4 loops run at 10 (the default, round robin). Gateway with
  priorities: safety 20, status 10, logger 10. With `-P 0`: all at 10, the same
  as the loops. The network stack runs at 21 in both cases.
- **Traffic, sent from the PC:** HEARTBEAT at 10 Hz in both directions and
  GLOBAL_POSITION_INT at 50 Hz. In "attack + normal", also a flood of 10,000
  messages per second.
- **Runs:** 3 runs of 20 s for each case, switching between priorities on and
  off. The table shows the median of the 3 runs. The time is measured on the PC,
  from sending a message to receiving it.

Four loops on two CPUs is a much harder load than a normal drone computer should
have. The test shows that the priorities do their job, not how fast a real
system will be.

p99 end-to-end latency (median of 3 runs):

| Load inside the VM | Test | Priorities on | All equal (`-P 0`) |
|---|---|---|---|
| idle | attack + normal | 742 µs | 760 µs |
| 4 busy loops | normal | 398 µs | 5.4 s; 737 of 4,200 messages lost |
| 4 busy loops | attack + normal | 256 µs | 8.8 s; 1,986 of 4,200 messages lost |

With priorities on, no real message was lost in any case. On an idle system we
see **no clear difference**: which setup was faster changed between our test
sessions. Priorities matter when other programs want the CPU. Full table, with
the Linux numbers: [results/final/COMPARISON.md](results/final/COMPARISON.md).

We found one bug this way: with the logger below priority 10, busy programs kept
it from ever running, so events were not written. It now runs at 10.

### Separate detector process (`-m`)

```mermaid
flowchart LR
    F[forwarder process<br>sockets, parser, signing] -- MsgSend --> D[detector process<br>all safety rules]
    D -- MsgReply verdict --> F
    S[supervisor thread] -- restarts, kills if frozen --> D
```

If the detector crashes or does not answer within 100 ms, it is killed if needed
and started again. Meanwhile the gateway **fails closed**: commands are blocked
(`DETECTOR_DOWN`), but your own LAND and RTL still pass, and telemetry still
reaches you. A new detector learns the flight state from the next heartbeat (up
to 1 s) and has forgotten recent commands, so the replay check starts again.

## Build and run on QNX 8.0

Needs QNX SDP 8.0 (with `mkqnximage`), QEMU and KVM on a Linux PC. No root is
needed: QEMU uses user networking, with ports open on `127.0.0.1` only.

```sh
source ~/qnx800/qnxsdp-env.sh
scripts/qnx_check.sh          # is everything there?
make qnx                      # qcc -> build/qnx-x86_64/mavshield
scripts/qnx_vm.sh start       # build the image with mkqnximage and boot it
scripts/qnx_vm.sh deploy      # copy the gateway and the training log
scripts/qnx_vm.sh bench       # 4 latency tests -> results/qnx/
scripts/qnx_vm.sh eval        # attack evaluation -> results/qnx/ (new files)
```

Try it by hand: open a shell with `scripts/qnx_vm.sh ssh`, then

```sh
cd /data/home/root/mavshield
./mavshield -b normal_flight.csv -q quarantine.csv        # add -m for two processes
```

In a second shell: `cat /dev/mavshield` and `slog2info | grep mavshield`.

and start the simulators on the PC as in the Linux demo (the same
`127.0.0.1` ports lead into the VM). `scripts/qnx_vm.sh stop` ends the VM.

The test VM uses the default QNX user passwords. Never put it on a real network.

## Challenges

**A frozen detector froze the whole gateway.** With the detector in its own
process (`-m`), we expected `TimerTimeout()` to free the forwarder if the
detector did not answer. We tested it by stopping the detector (`kill -STOP`).
The forwarder stayed blocked: `pidin` showed it in `REPLY` state, waiting for a
`STOPPED` process. The timeout works while a message is still waiting to be
received. Once the server has received it, QNX asks the server to release the
client, and a stopped server cannot answer.

**Our fix: a watchdog.** The supervisor thread checks every 20 ms how long the
current call has been waiting. After 100 ms it kills the detector with
`SIGKILL`. This releases the forwarder, which blocks the command
(`DETECTOR_DOWN`, but your own LAND/RTL still pass), and a new detector starts.
See `watch()` in [`src/ipc_qnx.c`](src/ipc_qnx.c). We tested it with `SIGSTOP`
and `SIGSEGV`. `TimerTimeout()` is still used for a message that the detector has
not received yet.

## Research that inspired this

- DUDE-IDS, in *Context-Aware Operational Security for Autonomous Drones*,
  [arXiv:2609.19021](https://arxiv.org/pdf/2609.19021): detection that knows the
  drone's state.
- *MAVLink Proxy Defense with Intrusion Detection, Safety Quarantine, and
  Dual-View Deception for UAV Command-and-Control*, RSSR '26,
  [doi:10.1145/3843780.3844539](https://dl.acm.org/doi/10.1145/3843780.3844539):
  a proxy in the command path with quarantine.
- *UAV Intrusion Detection Based on iTransformer for MAVLink Message ID
  Sequence*, ACM 2026,
  [doi:10.1145/3789456.3789458](https://dl.acm.org/doi/10.1145/3789456.3789458):
  message-ID order carries a useful signal.
- *PAVE-MAVLink: Formal Verification of MAVLink 2 for Secure UAV
  Communications*, [NSF PAR](https://par.nsf.gov/servlets/purl/10707167):
  MAVLink 2 without cryptography is open to command injection.

Our own angle: a small gateway in C, aimed at a hard real-time OS, with the
latency measured. We did not reproduce these papers or compare against them.

## Limitations

- Signing is off unless you give `-k`. Without it, "main ground station" means
  the first address that sends a valid MAVLink message (kept until 30 s of
  silence). An attacker who speaks
  first, or who forges the operator's IP address and port, passes the source
  check.
- The drone link is trusted. A fake drone could lie about the flight state.
- Only ArduCopter flight modes. No PX4.
- Commands not listed in the rules are allowed from the main ground station.
- The GPS integrity anomaly detector only reports sudden jumps. It is **not** full
  protection against GPS spoofing: a slow drift is not seen.
- A heavy enough flood can fill the operating system's receive buffer and lose
  any packet, including an emergency command.
- The baseline learned from simulated flights. Train it again with your own
  ground station before use.
- Tested with our simulators only: no ArduPilot SITL, no real drone, and QNX
  only in a virtual machine.
- The unit tests run on Linux. On QNX we ran the benchmark, the attack
  evaluation and a signed flight.
- Without `-m` the detectors run in the same process as the parser. With `-m`,
  a crash in the parser (forwarder) still stops the gateway: only the detector is
  restarted.
- UDP only, IPv4 only, one drone.

Design choices are listed in [NOTES.md](NOTES.md).

## License

MIT, see [LICENSE](LICENSE). MAVLink headers:
[mavlink/c_library_v2](https://github.com/mavlink/c_library_v2) (submodule).
