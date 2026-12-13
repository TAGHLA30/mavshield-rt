# Test results

Made by `sim/evaluate.py` and `sim/latency_test.py`. Gateway on **QNX 8.0 in QEMU/KVM, user networking**, with our own simulators and attack scripts.

## Detection

| Attack | Detector | Detected |
|---|---|---|
| Injected LAND during takeoff | `UNKNOWN_SOURCE` | 5/5 |
| Injected LAND mode during takeoff | `UNKNOWN_SOURCE` | 5/5 |
| Manual mode during takeoff | `UNSAFE_MODE_CHANGE` | 5/5 |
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
| **Total** | | **75/75 (100%)** |

- Drone crashes in 5 attacked flights: **0**
- Attack commands executed by the drone: **0**
- Operator's flight completed during the attacks: 5/5

## False positives

- Clean flights (not used for training): 5, completed: 5
- Operator messages checked: 442
- False alarms (blocks or alerts): **0**

## Latency per message inside the gateway (QNX 8.0 in QEMU/KVM, user networking)

| Run | Messages | min µs | avg µs | p99 µs | max µs |
|---|---|---|---|---|---|
| Normal flight | 85 | 8.9 | 53.6 | 151.5 | 151.5 |
| Under flood | 100,087 | 0.4 | 1.9 | 30.0 | 702.5 |

![latency under flood](latency_flood.svg)
