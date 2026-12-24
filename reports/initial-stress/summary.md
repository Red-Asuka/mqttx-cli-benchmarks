> **Incomplete calibration run.** A peer reset interrupted Rust at 8,981 of 10,000 clients. The EMQX management request timed out during the 500k QoS 1 step. No timed QoS 2 samples were collected.

# MQTTX CLI benchmarks

PILOT · 2026-12-24T06:48:43Z · EMQX 6.3.3 on the same Linux host · 2 vCPU · AMD EPYC 9V74 80-Core Processor · 7.7 GiB RAM

1 planned pair(s) per load · 2 s warmup · 5 s idle · 6 s publish · MQTT 5 · TCP · 256 B · 16 in flight

**Short pilot.** Throughput and RSS are single observations per edition and load.

| Source | Reported version | File size | SHA256 |
|---|---|---:|---|
| [Node](https://github.com/emqx/MQTTX/releases/tag/v1.14.1) | 1.14.1 | 79.23 MiB | `37700f62bef8393e830f64904975bbd5b51875cd9f922ad02c6012dee01586cd` |
| [Rust](https://github.com/emqx/MQTTX/actions/runs/51526130363) | 0.1.0-preview-rs.1 | 3.03 MiB | `1dc670b8c212f378c22b49310f68700bdf52f7487672663353663f7b08abf46c` |

## Packet checks

| CLI | QoS | CLI confirmed | PUBLISH | PUBACK | PUBCOMP |
|---|---:|---|---:|---:|---:|
| node | 0 | True | 10003 | 0 | 0 |
| rust | 0 | True | 10003 | 0 | 0 |
| node | 1 | True | 10003 | 10003 | 0 |
| rust | 1 | True | 10003 | 10003 | 0 |
| node | 2 | True | 10003 | 0 | 10003 |
| rust | 2 | True | 10003 | 0 | 10003 |

## Command time and idle RSS

| Case | Node | Rust | Pairs |
|---|---:|---:|---:|
| version (median / p95 ms) | 97.47 / 101.89 | 1.81 / 2.95 | 50 |
| pub (median / p95 ms) | 231.61 / 252.02 | 3.50 / 4.52 | 50 |
| 100 connections (MiB) | 130.57 | 7.63 | 1 |
| 500 connections (MiB) | 149.44 | 20.05 | 1 |
| 1,000 connections (MiB) | 170.27 | 35.43 | 1 |
| 5,000 connections (MiB) | 284.61 | 159.94 | 1 |

## Broker ingress

Values show PUBLISH packets per second. CPU seconds per million use matched pairs only. Host busy includes both processes and VM steal time.

| QoS | Target | Node | Rust | Host busy N/R | CPU s/M N/R | Matched / pairs |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 10,000 | 9,679 | 10,000 | 33.6% / 31.8% | 20.65 / 19.49 | 1 / 1 |
| 0 | 20,000 | 18,996 | 20,002 | 56.6% / 51.5% | — | 0 / 1 |
| 0 | 50,000 | 50,010 | 49,529 | 64.2% / 98.1% | 8.76 / 12.84 | 1 / 1 |
| 0 | 100,000 | 76,335 | 67,149 | 93.6% / 99.7% | — | 0 / 1 |
| 0 | 200,000 | 82,473 | 56,367 | 91.3% / 99.9% | — | 0 / 1 |
| 0 | 500,000 | 62,781 | 42,450 | 95.1% / 100.0% | — | 0 / 1 |
| 1 | 10,000 | 9,803 | 10,002 | 57.3% / 49.9% | 37.04 / 24.48 | 1 / 1 |
| 1 | 20,000 | 19,289 | 19,996 | 86.4% / 83.4% | 27.54 / 19.48 | 1 / 1 |
| 1 | 50,000 | 31,712 | 33,704 | 99.3% / 100.0% | — | 0 / 1 |
| 1 | 100,000 | 32,348 | 33,422 | 99.1% / 99.9% | — | 0 / 1 |
| 1 | 200,000 | 30,175 | 29,263 | 98.3% / 100.0% | — | 0 / 1 |

CPU matching requires both rates ≥95% of target and a ratio ≤1.05. The chart fixes the target at 10,000 packets/s. High host load can mask client limits.

Excluded pairs due to errors or missing samples: 2.
[['idle', None, 10000, 1], ['publish', 1, 500000, 1]]
