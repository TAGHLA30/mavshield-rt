# Benchmark comparison

Median of repeated 20 s runs of `sim/benchmark.py` (end-to-end latency of HEARTBEAT and GLOBAL_POSITION_INT). The QNX numbers include QEMU and its user-mode network, so they must **not** be used to say which system is faster.

"4 busy loops" are four shell loops at the default priority inside the 2-CPU VM: a synthetic load, to see what the thread priorities do.

| Test | Setup | Runs | avg µs | p95 µs | p99 µs (lowest–highest) | max µs (worst run) | Lost | Blocked |
|---|---|---|---|---|---|---|---|---|
| normal | QNX, priorities on (QEMU VM, not hardware) | 3 | 744 | 948 | 1212 (1072–1236) | 2577 | 0 | 0 |
| normal | QNX, -P 0: all threads equal (QEMU VM, not hardware) | 3 | 659 | 1019 | 1661 (1267–2053) | 2792 | 0 | 0 |
| normal | QNX + 4 busy loops in the VM, priorities on | 3 | 245 | 333 | 398 (349–426) | 865 | 0 | 0 |
| normal | QNX + 4 busy loops in the VM, -P 0 | 3 | 2275228 | 5297700 | 5358767 (4576607–5361674) | 5418725 | 737 | 0 |
| normal | QNX, -m: detectors in a separate process (QEMU VM) | 3 | 788 | 1013 | 1182 (1171–2180) | 2838 | 0 | 0 |
| normal | Linux (same PC, no VM) | 3 | 212 | 334 | 518 (368–596) | 2241 | 0 | 0 |
| high_traffic | QNX, priorities on (QEMU VM, not hardware) | 3 | 185 | 308 | 416 (341–437) | 870 | 0 | 0 |
| high_traffic | QNX, -P 0: all threads equal (QEMU VM, not hardware) | 3 | 189 | 291 | 376 (334–380) | 731 | 0 | 0 |
| high_traffic | QNX, -m: detectors in a separate process (QEMU VM) | 3 | 194 | 309 | 398 (387–469) | 1222 | 0 | 0 |
| high_traffic | Linux (same PC, no VM) | 3 | 76 | 122 | 170 (146–213) | 396 | 0 | 0 |
| attack_only | QNX, priorities on (QEMU VM, not hardware) | 3 | – | – | – | – | – | 198908 |
| attack_only | QNX, -P 0: all threads equal (QEMU VM, not hardware) | 3 | – | – | – | – | – | 198920 |
| attack_only | QNX, -m: detectors in a separate process (QEMU VM) | 3 | – | – | – | – | – | 198922 |
| attack_only | Linux (same PC, no VM) | 3 | – | – | – | – | – | 198938 |
| attack_normal | QNX, priorities on (QEMU VM, not hardware) | 3 | 252 | 417 | 742 (711–823) | 1438 | 0 | 198908 |
| attack_normal | QNX, -P 0: all threads equal (QEMU VM, not hardware) | 3 | 255 | 418 | 760 (710–817) | 1265 | 0 | 198921 |
| attack_normal | QNX + 4 busy loops in the VM, priorities on | 3 | 147 | 229 | 256 (247–350) | 973 | 0 | 198913 |
| attack_normal | QNX + 4 busy loops in the VM, -P 0 | 3 | 4493606 | 8491484 | 8774462 (8617922–8882168) | 13212021 | 1986 | 373 |
| attack_normal | QNX, -m: detectors in a separate process (QEMU VM) | 3 | 258 | 490 | 1038 (945–1140) | 1572 | 0 | 198921 |
| attack_normal | Linux (same PC, no VM) | 3 | 92 | 184 | 213 (210–224) | 1524 | 0 | 198947 |
