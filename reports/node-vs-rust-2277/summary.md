# MQTTX CLI benchmarks

COMPARE · 2026-12-24T08:36:22Z · EMQX 6.3.3 on the same Linux host
 · 2 vCPU · Intel(R) Xeon(R) 6975P-C · 7.6 GiB RAM

1 base pair(s) per load · 2 s warmup · 10 s idle · 6 s publish · MQTT 5 · TCP · 256 B · 16 in flight

Three alternating pairs at 50k and 100k QoS 0. Other loads have one pair.

| Source | Reported version | File size | SHA256 |
|---|---|---:|---|
| [Node](https://github.com/emqx/MQTTX/releases/tag/v1.14.1) | 1.14.1 | 79.23 MiB | `37700f62bef8393e830f64904975bbd5b51875cd9f922ad02c6012dee01586cd` |
| [Rust](https://github.com/emqx/MQTTX/commit/2b9fc525cb9ece14002246eeb83b0dcca2879f16) | 0.1.0-preview-rs.1 | 3.07 MiB | `b8a83afb7dc30ea67c611c104e95ee9c810c91ba391ce1b3ac467cefe596cb91` |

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
| version (median / p95 ms) | 77.87 / 83.57 | 2.26 / 2.47 | 50 |
| pub (median / p95 ms) | 204.65 / 211.07 | 2.68 / 3.75 | 50 |
| 100 connections (MiB) | 118.63 | 7.95 | 1 |
| 500 connections (MiB) | 123.63 | 19.32 | 1 |
| 1,000 connections (MiB) | 138.85 | 33.68 | 1 |
| 5,000 connections (MiB) | 286.23 | 146.91 | 1 |
| 10,000 connections (MiB) | 255.63 | 289.82 | 1 |

## Broker ingress

Values show PUBLISH packets per second. CPU seconds per million use matched pairs only. Host busy includes both processes and VM steal time.

| QoS | Target | Node | Rust | Host busy N/R | CPU s/M N/R | Matched / pairs |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 10,000 | 9,771 | 10,001 | 17.9% / 15.1% | 12.11 / 9.83 | 1 / 1 |
| 0 | 20,000 | 18,629 | 19,998 | 33.4% / 27.1% | — | 0 / 1 |
| 0 | 50,000 | 50,018 | 49,998 | 52.0% / 67.2% | 7.00 / 8.13 | 3 / 3 |
| 0 | 100,000 | 99,357 | 98,949 | 66.4% / 98.0% | 4.89 / 7.04 | 3 / 3 |
| 1 | 10,000 | 9,827 | 10,001 | 31.8% / 26.4% | 23.22 / 13.33 | 1 / 1 |
| 1 | 20,000 | 19,086 | 20,003 | 54.9% / 49.1% | 20.68 / 12.16 | 1 / 1 |
| 1 | 50,000 | 42,139 | 49,856 | 98.7% / 99.2% | — | 0 / 1 |
| 1 | 100,000 | 54,623 | 55,791 | 97.2% / 99.9% | — | 0 / 1 |
| 2 | 10,000 | 9,824 | 10,001 | 53.1% / 43.5% | 38.15 / 20.99 | 1 / 1 |
| 2 | 20,000 | 19,269 | 20,007 | 91.1% / 78.2% | 32.66 / 18.40 | 1 / 1 |
| 2 | 50,000 | 31,756 | 35,374 | 96.7% / 99.9% | — | 0 / 1 |
| 2 | 100,000 | 31,697 | 35,666 | 96.9% / 100.0% | — | 0 / 1 |

CPU matching requires both rates ≥95% of target and a ratio ≤1.05. The chart fixes the target at 10,000 packets/s. High host load can mask client limits.

Excluded pairs due to errors or missing samples: 0.
