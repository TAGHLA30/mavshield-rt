# Latency benchmark

Made by `sim/benchmark.py`; gateway on **QNX 8.0 in QEMU/KVM, user networking (not real hardware)**; 20 s per test.
Latency is end to end (send to receive) for HEARTBEAT and GLOBAL_POSITION_INT, so it includes the network stack and the Python measuring program, not only the gateway.

| Test | Critical sent | Lost | min µs | avg µs | p95 µs | p99 µs | max µs | Forwarded | Blocked | Not read |
|---|---|---|---|---|---|---|---|---|---|---|
| normal | 1400 | 0 | 238.0 | 657.6 | 962.3 | 1354.3 | 2211.6 | 1405 | 0 | 0 |
| high_traffic | 1400 | 0 | 77.3 | 199.5 | 316.5 | 468.8 | 1161.6 | 42405 | 0 | 0 |
| attack_only | 0 | – | – | – | – | – | – | 1086 | 198919 | 0 |
| attack_normal | 1400 | 0 | 90.2 | 252.6 | 416.3 | 656.2 | 1119.0 | 2489 | 198916 | 0 |

Attack rate: 10000 messages/s. High traffic: 2000 telemetry messages/s from the drone and 50/s from the ground station. "Not read" = packets lost in the operating system before the gateway read them.
`attack_only` has no legitimate traffic, so it has no latency.
A quiet system can show higher latency than a busy one, probably because a sleeping CPU must wake up first (not verified).

## Per message type

| Test | Message | Count | min µs | avg µs | p95 µs | p99 µs | max µs |
|---|---|---|---|---|---|---|---|
| normal | HEARTBEAT drone->GCS | 200 | 316.2 | 713.4 | 1006.4 | 1324.0 | 1647.7 |
| normal | GLOBAL_POSITION_INT drone->GCS | 1000 | 238.0 | 661.1 | 948.5 | 1354.3 | 2211.6 |
| normal | HEARTBEAT GCS->drone | 200 | 262.6 | 584.6 | 848.8 | 1227.8 | 1552.0 |
| high_traffic | HEARTBEAT drone->GCS | 200 | 121.2 | 218.9 | 301.5 | 540.6 | 681.1 |
| high_traffic | GLOBAL_POSITION_INT drone->GCS | 1000 | 92.5 | 202.8 | 325.5 | 468.8 | 1161.6 |
| high_traffic | HEARTBEAT GCS->drone | 200 | 77.3 | 163.6 | 237.6 | 398.8 | 575.1 |
| attack_normal | HEARTBEAT drone->GCS | 200 | 115.9 | 254.7 | 370.3 | 484.8 | 531.4 |
| attack_normal | GLOBAL_POSITION_INT drone->GCS | 1000 | 92.5 | 243.3 | 366.6 | 469.8 | 593.8 |
| attack_normal | HEARTBEAT GCS->drone | 200 | 90.2 | 297.1 | 723.2 | 903.1 | 1119.0 |
