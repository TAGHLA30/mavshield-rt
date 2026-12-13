# MAVShield-RT

A real-time MAVLink security gateway for drones. It sits between the ground
station and the drone, finds attacks, and holds dangerous commands before they
reach the drone.

Built for the QNX Global Hackathon (category: Robotics & Medical).

> **Status:** the gateway runs and is tested on **Linux**. The QNX 8.0 build and
> the QNX-specific features are **not done yet** (see [QNX](#qnx-80)).

## The problem

Plain MAVLink does not check who sends a command. MAVLink 2 can sign messages,
but many setups do not use it. Anyone who can send packets on the link can try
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
        J[GPS jump check] -. alert .-> Q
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
| Source check | commands from anyone but the main ground station | block | `detect_gcs_msg()` in `src/detect.c` |
| Spoofed ID | a message from the ground side that claims to be the drone | block | `detect_gcs_msg()` in `src/detect.c` |
| GPS jump | position moves faster than 40 m/s | alert | `gps_check()` in `src/gps.c` |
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

The flight state (DISARMED, ARMED, TAKEOFF, MISSION, LANDING) comes only from
the drone's own telemetry (`src/flight.c`). With no recent telemetry, dangerous
commands are blocked, but emergency commands still pass.

The learned baseline is a small message-ID transition table. It is easy to
explain and runs in plain C. It only raises alerts, because a learned model can
be wrong.

## Results (Linux, our own simulators)

Full table: [results/RESULTS.md](results/RESULTS.md).

- 70 of 70 scripted attacks detected (14 attack types, 5 flights each).
- 0 false alarms in 5 clean flights (442 ground station messages).
- The drone executed 0 attack commands, and all 5 attacked flights still finished.
- Under a flood of 100,000 messages: 99% handled within 6 microseconds inside the gateway.

![Latency under flood](results/latency_flood.svg)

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
`-q` quarantine CSV, `-l` latency histogram CSV, `-v` print every message.

Measure again:

```sh
.venv/bin/python sim/record_baseline.py   # training flights (about 4 minutes)
.venv/bin/python sim/latency_test.py && .venv/bin/python sim/plot_latency.py
.venv/bin/python sim/evaluate.py          # about 9 minutes
```

## QNX 8.0

**Ready in the code (not yet compiled with `qcc`):**

- Plain POSIX C, so the same sources are used on Linux and QNX.
- `make qnx` target in the `Makefile` (`qcc -Vgcc_ntox86_64`, links `-lsocket`).
- `latency_now()` and `latency_ns()` in `src/latency.c` use `ClockCycles()`
  when `__QNX__` is defined.
- The detectors in `src/detect.c` use no sockets and no files, so they can move
  into their own process.

**Planned, not implemented:**

- Resource manager at `/dev/mavshield` (counters, alerts, flight state), using
  `secpol_resmgr_attach()`.
- Detectors in a separate process with `MsgSend`/`MsgReceive` and a supervisor.
- Real-time priority / `SCHED_SPORADIC` for the safety thread. (Adaptive
  Partitioning is not available in QNX 8.0, so we do not use it.)
- A `secpol` policy so only the gateway may talk to the drone link.

**Build and run on the QEMU target** (these steps are not tested yet):

```sh
source ~/qnx800/qnxsdp-env.sh
make qnx                                  # -> build/qnx-x86_64/mavshield
mkdir ~/qnxvm && cd ~/qnxvm
mkqnximage --type=qemu
mkqnximage --run
```

Copy the binary and `logs/normal_flight.csv` to the VM, start the gateway there,
then give the simulators the VM address:

```sh
.venv/bin/python sim/drone_sim.py --url udpout:VM_IP:14560
.venv/bin/python sim/gcs_sim.py   --url udpout:VM_IP:14550
.venv/bin/python sim/attacker.py disarm --host VM_IP
```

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

- No MAVLink 2 signing check. "Main ground station" means the first address
  seen; it keeps that role until it is silent for 30 s. An attacker who speaks
  first, or who can forge the operator's IP address and port, gets through the
  source check.
- The drone link is trusted. A fake drone could lie about the flight state.
- Only ArduCopter flight modes. No PX4.
- Commands not listed in the rules are allowed from the main ground station.
- The GPS check only reports. It does not catch a slow GPS drift.
- The baseline learned from simulated flights. Train it again with your own
  ground station before use.
- Tested with our simulators only: no ArduPilot SITL and no real drone.
- UDP only, IPv4 only, one drone.

Design choices are listed in [NOTES.md](NOTES.md).

## License

MIT, see [LICENSE](LICENSE). MAVLink headers:
[mavlink/c_library_v2](https://github.com/mavlink/c_library_v2) (submodule).
