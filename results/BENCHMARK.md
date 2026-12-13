# Latency benchmark

Made by `sim/benchmark.py`; gateway on **Linux (same computer)**; 20 s per test.
Latency is end to end (send to receive) for HEARTBEAT and GLOBAL_POSITION_INT, so it includes the network stack and the Python measuring program, not only the gateway.

| Test | Critical sent | Lost | min µs | avg µs | p95 µs | p99 µs | max µs | Forwarded | Blocked | Not read |
|---|---|---|---|---|---|---|---|---|---|---|
| normal | 1400 | 0 | 38.7 | 157.2 | 284.5 | 413.5 | 965.5 | 1405 | 0 | 0 |
| high_traffic | 1400 | 0 | 38.3 | 89.6 | 166.2 | 267.0 | 466.0 | 42405 | 0 | 0 |
| attack_only | 0 | – | – | – | – | – | – | 1049 | 198956 | 0 |
| attack_normal | 1400 | 0 | 28.3 | 92.3 | 188.5 | 228.9 | 534.0 | 2491 | 198914 | 0 |

Attack rate: 10000 messages/s. High traffic: 2000 telemetry messages/s from the drone and 50/s from the ground station. "Not read" = packets lost in the operating system before the gateway read them.
`attack_only` has no legitimate traffic, so it has no latency.

## Per message type

| Test | Message | Count | min µs | avg µs | p95 µs | p99 µs | max µs |
|---|---|---|---|---|---|---|---|
| normal | HEARTBEAT drone->GCS | 200 | 83.5 | 205.4 | 330.2 | 447.9 | 538.6 |
| normal | GLOBAL_POSITION_INT drone->GCS | 1000 | 38.7 | 155.7 | 281.7 | 409.9 | 965.5 |
| normal | HEARTBEAT GCS->drone | 200 | 42.3 | 116.8 | 180.4 | 298.6 | 383.6 |
| high_traffic | HEARTBEAT drone->GCS | 200 | 70.6 | 137.4 | 260.1 | 384.5 | 466.0 |
| high_traffic | GLOBAL_POSITION_INT drone->GCS | 1000 | 38.3 | 79.1 | 148.5 | 224.9 | 305.3 |
| high_traffic | HEARTBEAT GCS->drone | 200 | 48.3 | 94.4 | 164.8 | 271.0 | 299.9 |
| attack_normal | HEARTBEAT drone->GCS | 200 | 75.3 | 163.1 | 226.9 | 248.8 | 305.8 |
| attack_normal | GLOBAL_POSITION_INT drone->GCS | 1000 | 28.3 | 79.5 | 127.7 | 222.2 | 534.0 |
| attack_normal | HEARTBEAT GCS->drone | 200 | 37.2 | 85.3 | 124.8 | 148.4 | 211.5 |
