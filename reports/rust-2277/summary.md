# MQTTX CLI benchmarks

PILOT · 2026-12-24T08:07:10Z · EMQX 6.3.3 on the same Linux host
 · 2 vCPU · AMD EPYC 9V45 96-Core Processor · 7.7 GiB RAM

1 planned pair(s) per load · 2 s warmup · 5 s idle · 6 s publish · MQTT 5 · TCP · 256 B · 16 in flight

**Short pilot.** Three pairs at 50k and 100k for QoS 0, one pair at other loads.

| Source | Reported version | File size | SHA256 |
|---|---|---:|---|
| [Before 70a5d9e9](https://github.com/emqx/MQTTX/commit/70a5d9e9a5ab0b5c90f55f021d650f6000ff1bba) | 0.1.0-preview-rs.1 | 3.03 MiB | `7a85a5271f4e922aae711bf9c7097058063a531750fa44617937248b939def9e` |
| [After 2b9fc525](https://github.com/emqx/MQTTX/commit/2b9fc525cb9ece14002246eeb83b0dcca2879f16) | 0.1.0-preview-rs.1 | 3.07 MiB | `b8a83afb7dc30ea67c611c104e95ee9c810c91ba391ce1b3ac467cefe596cb91` |

## Packet checks

| CLI | QoS | CLI confirmed | PUBLISH | PUBACK | PUBCOMP |
|---|---:|---|---:|---:|---:|
| before | 0 | True | 10003 | 0 | 0 |
| after | 0 | True | 10003 | 0 | 0 |
| before | 1 | True | 10003 | 10003 | 0 |
| after | 1 | True | 10003 | 10003 | 0 |
| before | 2 | True | 10003 | 0 | 10003 |
| after | 2 | True | 10003 | 0 | 10003 |

## Command time and idle RSS

| Case | Before | After | Pairs |
|---|---:|---:|---:|
| version (median / p95 ms) | 2.18 / 2.23 | 2.18 / 2.23 | 50 |
| pub (median / p95 ms) | 2.02 / 3.04 | 2.06 / 3.16 | 50 |
| 100 connections (MiB) | 7.97 | 7.46 | 1 |
| 500 connections (MiB) | 20.26 | 18.76 | 1 |
| 1,000 connections (MiB) | 36.05 | 33.02 | 1 |
| 5,000 connections (MiB) | 160.88 | 147.08 | 1 |
| 10,000 connections (MiB) | 316.36 | 289.46 | 1 |

## Broker ingress

Values show PUBLISH packets per second. CPU seconds per million use matched pairs only. Host busy includes both processes and VM steal time.

| QoS | Target | Before | After | Host busy B/A | CPU s/M B/A | Matched / pairs |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 10,000 | 10,001 | 10,000 | 19.7% / 24.7% | 15.16 / 15.99 | 1 / 1 |
| 0 | 20,000 | 19,971 | 19,951 | 33.5% / 44.2% | 13.01 / 12.53 | 1 / 1 |
| 0 | 50,000 | 49,928 | 49,964 | 81.1% / 76.4% | 10.46 / 10.23 | 3 / 3 |
| 0 | 100,000 | 87,482 | 91,769 | 99.0% / 98.9% | — | 0 / 3 |
| 1 | 10,000 | 10,002 | 10,001 | 33.2% / 32.9% | 16.66 / 16.49 | 1 / 1 |
| 1 | 20,000 | 19,991 | 20,005 | 58.5% / 56.2% | 14.08 / 13.24 | 1 / 1 |
| 1 | 50,000 | 48,868 | 49,154 | 99.5% / 99.2% | 11.47 / 11.04 | 1 / 1 |
| 1 | 100,000 | 52,466 | 52,741 | 99.9% / 100.0% | — | 0 / 1 |
| 2 | 10,000 | 10,001 | 10,000 | 57.2% / 59.9% | 26.15 / 25.98 | 1 / 1 |
| 2 | 20,000 | 19,994 | 20,000 | 97.1% / 96.9% | 22.39 / 22.06 | 1 / 1 |
| 2 | 50,000 | 31,804 | 31,902 | 100.0% / 99.9% | — | 0 / 1 |
| 2 | 100,000 | 31,294 | 32,183 | 99.9% / 99.9% | — | 0 / 1 |

CPU matching requires both rates ≥95% of target and a ratio ≤1.05. The chart shows QoS 0 only. High host load can mask client limits.

Excluded pairs due to errors or missing samples: 0.
