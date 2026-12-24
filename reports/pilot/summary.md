# MQTTX CLI benchmarks

PILOT · 2026-12-24T06:58:01Z · EMQX 6.3.3 on the same Linux host · 2 vCPU · Intel(R) Xeon(R) 6975P-C · 7.6 GiB RAM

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
| version (median / p95 ms) | 76.55 / 80.38 | 2.21 / 2.48 | 50 |
| pub (median / p95 ms) | 200.04 / 208.37 | 2.52 / 3.60 | 50 |
| 100 connections (MiB) | 129.61 | 7.69 | 1 |
| 500 connections (MiB) | 147.86 | 20.27 | 1 |
| 1,000 connections (MiB) | 164.66 | 35.97 | 1 |
| 5,000 connections (MiB) | 280.48 | 161.21 | 1 |
| 10,000 connections (MiB) | 257.09 | 317.31 | 1 |

## Broker ingress

Values show PUBLISH packets per second. CPU seconds per million use matched pairs only. Host busy includes both processes and VM steal time.

| QoS | Target | Node | Rust | Host busy N/R | CPU s/M N/R | Matched / pairs |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 10,000 | 9,751 | 10,000 | 17.3% / 13.1% | 11.79 / 9.66 | 1 / 1 |
| 0 | 20,000 | 18,807 | 20,002 | 31.6% / 29.6% | — | 0 / 1 |
| 0 | 50,000 | 50,002 | 49,994 | 48.8% / 67.2% | 6.73 / 8.16 | 1 / 1 |
| 0 | 100,000 | 99,898 | 99,572 | 62.9% / 97.4% | 4.65 / 7.02 | 1 / 1 |
| 1 | 10,000 | 9,760 | 10,000 | 29.7% / 27.2% | 22.70 / 14.16 | 1 / 1 |
| 1 | 20,000 | 19,107 | 19,998 | 53.5% / 48.3% | 20.31 / 12.83 | 1 / 1 |
| 1 | 50,000 | 49,443 | 49,927 | 94.3% / 99.1% | 12.03 / 11.17 | 1 / 1 |
| 1 | 100,000 | 58,771 | 56,510 | 96.0% / 99.9% | — | 0 / 1 |
| 2 | 10,000 | 9,811 | 10,000 | 52.4% / 42.6% | 38.20 / 20.82 | 1 / 1 |
| 2 | 20,000 | 19,349 | 20,000 | 90.6% / 76.6% | 32.00 / 18.82 | 1 / 1 |
| 2 | 50,000 | 32,997 | 37,132 | 97.0% / 100.0% | — | 0 / 1 |
| 2 | 100,000 | 32,991 | 35,495 | 98.0% / 99.9% | — | 0 / 1 |

CPU matching requires both rates ≥95% of target and a ratio ≤1.05. The chart fixes the target at 10,000 packets/s. High host load can mask client limits.

Excluded pairs due to errors or missing samples: 0.
