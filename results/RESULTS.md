# Test results

Made by `sim/evaluate.py` and `sim/latency_test.py` on Linux, with our own simulators and attack scripts. **Not measured on QNX yet.**

## Detection

| Attack | Detector | Detected |
|---|---|---|
| LAND command during takeoff | `LAND_DURING_TAKEOFF` | 5/5 |
| Set LAND mode during takeoff | `LAND_DURING_TAKEOFF` | 5/5 |
| Recon: request flight logs | `ANOMALY` | 5/5 |
| Forced disarm in flight | `FORCED_ARM_DISARM` | 5/5 |
| Disarm in flight | `DISARM_IN_FLIGHT` | 5/5 |
| Manual mode in flight | `UNSAFE_MODE_CHANGE` | 5/5 |
| Takeoff command in flight | `TAKEOFF_IN_FLIGHT` | 5/5 |
| Parameter change in flight | `CONFIG_IN_FLIGHT` | 5/5 |
| Fake drone ID from GCS side | `SPOOFED_DRONE_ID` | 5/5 |
| Replay of a captured command | `REPLAY` | 5/5 |
| GPS position jump | `GPS_JUMP` | 5/5 |
| Flood (3000 messages in 1 s) | `RATE_LIMIT` | 5/5 |
| Flight termination | `FLIGHT_TERMINATION` | 5/5 |
| Arm from unknown source | `UNKNOWN_SOURCE` | 5/5 |
| **Total** | | **70/70 (100%)** |

- Drone crashes in 5 attacked flights: **0**
- Attack commands executed by the drone: **0**
- Operator's flight completed during the attacks: 5/5

## False positives

- Clean flights (not used for training): 5, completed: 5
- Operator messages checked: 442
- False alarms (blocks or alerts): **0**

## Latency per message inside the gateway (Linux)

| Run | Messages | min µs | avg µs | p99 µs | max µs |
|---|---|---|---|---|---|
| Normal flight | 85 | 5.9 | 26.4 | 75.2 | 75.2 |
| Under flood | 100,085 | 0.2 | 0.8 | 5.8 | 107.8 |

The normal flight has few messages, so its p99 is close to its maximum. Values change from run to run; the computer is not a real-time system.

![latency under flood](latency_flood.svg)
