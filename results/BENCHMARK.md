# Latency benchmark

Made by `sim/benchmark.py`; gateway on **Linux (same computer)**; 20 s per test.
Latency is end to end (send to receive) for HEARTBEAT and GLOBAL_POSITION_INT, so it includes the network stack and the Python measuring program, not only the gateway.

| Test | Critical sent | Lost | min µs | avg µs | p95 µs | p99 µs | max µs | Forwarded | Blocked | Not read |
|---|---|---|---|---|---|---|---|---|---|---|
| normal | 1400 | 0 | 49.8 | 221.7 | 336.0 | 397.6 | 955.4 | 1405 | 0 | 0 |
| high_traffic | 1400 | 0 | 47.1 | 79.8 | 132.2 | 161.8 | 299.6 | 42405 | 0 | 0 |
| attack_only | 0 | – | – | – | – | – | – | 1056 | 198949 | 0 |
| attack_normal | 1400 | 0 | 32.2 | 102.0 | 204.0 | 259.5 | 1245.9 | 2451 | 198954 | 0 |

Attack rate: 10000 messages/s. High traffic: 2000 telemetry messages/s from the drone and 50/s from the ground station. "Not read" = packets lost in the operating system before the gateway read them.
`attack_only` has no legitimate traffic, so it has no latency.
A quiet system can show higher latency than a busy one, probably because a sleeping CPU must wake up first (not verified).

## Per message type

| Test | Message | Count | min µs | avg µs | p95 µs | p99 µs | max µs |
|---|---|---|---|---|---|---|---|
| normal | HEARTBEAT drone->GCS | 200 | 144.7 | 270.8 | 339.7 | 440.8 | 478.8 |
| normal | GLOBAL_POSITION_INT drone->GCS | 1000 | 49.8 | 230.1 | 337.0 | 391.0 | 955.4 |
| normal | HEARTBEAT GCS->drone | 200 | 55.1 | 131.1 | 191.4 | 231.4 | 330.4 |
| high_traffic | HEARTBEAT drone->GCS | 200 | 84.6 | 118.4 | 144.3 | 165.6 | 299.6 |
| high_traffic | GLOBAL_POSITION_INT drone->GCS | 1000 | 47.1 | 71.4 | 119.2 | 161.8 | 227.2 |
| high_traffic | HEARTBEAT GCS->drone | 200 | 58.5 | 82.9 | 100.6 | 124.0 | 239.1 |
| attack_normal | HEARTBEAT drone->GCS | 200 | 83.5 | 195.8 | 256.4 | 326.7 | 1245.9 |
| attack_normal | GLOBAL_POSITION_INT drone->GCS | 1000 | 32.2 | 82.9 | 124.8 | 228.5 | 1206.2 |
| attack_normal | HEARTBEAT GCS->drone | 200 | 39.8 | 103.3 | 143.9 | 222.8 | 1178.0 |
