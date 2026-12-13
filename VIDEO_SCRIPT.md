# Demo video script (2:45)

Speak slowly. Short sentences. Record the screen with 3 terminals:
**Gateway**, **Drone**, **Ground station / Attacker**.

Before you record:

```sh
cd ~/mavshield && . ~/qnx800/qnxsdp-env.sh
scripts/qnx_vm.sh start && scripts/qnx_vm.sh deploy
rm -f logs/capture.txt
```

| Time | On screen | What you say |
|---|---|---|
| 0:00–0:15 | Title, then the diagram in the README | "Hi. A drone listens to commands. But MAVLink does not check who sends them. MAVShield-RT is a guard between the pilot and the drone." |
| 0:15–0:30 | Diagram | "It reads every message. It knows the flight state. Dangerous commands go to quarantine." |
| 0:30–0:50 | Start gateway and drone, then `gcs_sim.py --alt 40` | "This is a normal flight. Arm, takeoff, mission. Nothing is blocked." |
| 0:50–1:10 | While it climbs: `attacker.py land` | "Now an attacker sends LAND during takeoff. Blocked, because it is not the pilot. The pilot's own LAND is never blocked." |
| 1:10–1:30 | In mission: `attacker.py disarm` | "Now a forced disarm in the air. Without a guard, the drone falls. Here it is blocked." |
| 1:30–1:50 | `attacker.py replay --capture logs/capture.txt`, then `attacker.py gps` | "A replayed command is blocked. A sudden GPS jump raises an alert." |
| 1:50–2:10 | `attacker.py flood`, show the mission still running | "Thousands of messages per second. The rate guard stops them. The pilot can still land." |
| 2:10–2:25 | In a QNX shell: `cat /dev/mavshield`, then `kill -STOP <detector_pid>`, then `attacker.py disarm` | "The status is a QNX device file. Now I freeze the detector. The gateway stays safe and starts a new one." |
| 2:25–2:40 | `results/final/qnx/latency_flood.svg` and `results/final/qnx/RESULTS.md` | "On QNX in a virtual machine, 99 percent of messages take less than 32 microseconds inside the gateway, under flood." |
| 2:40–2:45 | GitHub link | "MAVShield-RT. Thank you." |

Attack commands (terminal 3 or 4, add `--qlog logs/quarantine.csv`):

```sh
scripts/qnx_vm.sh ssh      # terminal 1, then inside QNX:
#   cd /data/home/root/mavshield && ./mavshield -m -b normal_flight.csv -q q.csv
.venv/bin/python sim/drone_sim.py
.venv/bin/python sim/gcs_sim.py --alt 40 --mission-time 40 --capture logs/capture.txt
.venv/bin/python sim/attacker.py land
```

Timing tips:

- The climb to 40 m takes about 10 seconds. Send `land` in this time.
- Send `replay` less than 30 seconds after the arm command, or it shows as
  `UNKNOWN_SOURCE` (still blocked).
- Practice two times before you record.

The gateway terminal shows each `[BLOCKED]` line. For the `slog2` scene, open a
second QNX shell and run `slog2info | grep mavshield`.
