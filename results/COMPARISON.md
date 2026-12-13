# Benchmark comparison

Median of repeated 20 s runs of `sim/benchmark.py` (end-to-end latency of HEARTBEAT and GLOBAL_POSITION_INT). The QNX numbers include QEMU and its user-mode network, so they must **not** be used to say which system is faster.

"4 busy loops" are four shell loops at the default priority inside the 2-CPU VM: artificial load, to see what the thread priorities do. The other QNX rows were measured with the logger thread at priority 8, the loaded rows after it was raised to 10.

| Test | Setup | Runs | avg µs | p95 µs | p99 µs (lowest–highest) | max µs (worst run) | Lost | Blocked |
|---|---|---|---|---|---|---|---|---|
| normal | QNX, priorities on (QEMU VM, not hardware) | 3 | 682 | 997 | 1325 (1285–1355) | 3074 | 0 | 0 |
| normal | QNX, -P 0: all threads equal (QEMU VM, not hardware) | 3 | 668 | 964 | 1246 (1221–1271) | 2528 | 0 | 0 |
| normal | QNX + 4 busy loops in the VM, priorities on | 3 | 281 | 382 | 430 (418–449) | 762 | 0 | 0 |
| normal | QNX + 4 busy loops in the VM, -P 0 | 3 | 2251424 | 4813865 | 4877953 (4845164–5328285) | 5347310 | 720 | 0 |
| normal | QNX, -m: detectors in a separate process (QEMU VM) | 3 | 674 | 977 | 1134 (1130–1250) | 2649 | 0 | 0 |
| normal | Linux (same PC, no VM) | 3 | 224 | 385 | 649 (477–738) | 2464 | 0 | 0 |
| high_traffic | QNX, priorities on (QEMU VM, not hardware) | 3 | 203 | 315 | 406 (374–434) | 818 | 0 | 0 |
| high_traffic | QNX, -P 0: all threads equal (QEMU VM, not hardware) | 3 | 200 | 308 | 418 (410–456) | 1256 | 0 | 0 |
| high_traffic | QNX, -m: detectors in a separate process (QEMU VM) | 3 | 209 | 328 | 409 (390–416) | 689 | 0 | 0 |
| high_traffic | Linux (same PC, no VM) | 3 | 87 | 150 | 205 (176–326) | 862 | 0 | 0 |
| attack_only | QNX, priorities on (QEMU VM, not hardware) | 3 | – | – | – | – | – | 198932 |
| attack_only | QNX, -P 0: all threads equal (QEMU VM, not hardware) | 3 | – | – | – | – | – | 198909 |
| attack_only | QNX, -m: detectors in a separate process (QEMU VM) | 3 | – | – | – | – | – | 198923 |
| attack_only | Linux (same PC, no VM) | 3 | – | – | – | – | – | 198934 |
| attack_normal | QNX, priorities on (QEMU VM, not hardware) | 3 | 250 | 430 | 790 (737–887) | 1628 | 0 | 198911 |
| attack_normal | QNX, -P 0: all threads equal (QEMU VM, not hardware) | 3 | 256 | 417 | 677 (664–753) | 1726 | 0 | 198915 |
| attack_normal | QNX + 4 busy loops in the VM, priorities on | 3 | 162 | 258 | 338 (315–354) | 1342 | 0 | 198950 |
| attack_normal | QNX + 4 busy loops in the VM, -P 0 | 3 | 4599438 | 8658790 | 8941830 (8876963–8985730) | 13425432 | 2019 | 372 |
| attack_normal | QNX, -m: detectors in a separate process (QEMU VM) | 3 | 275 | 514 | 994 (970–995) | 2315 | 0 | 198917 |
| attack_normal | Linux (same PC, no VM) | 3 | 91 | 191 | 227 (216–284) | 788 | 0 | 198932 |
