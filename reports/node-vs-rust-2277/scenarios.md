# Extended comparison

Same runner and CLI binaries. MQTT 5 with EMQX 6.3.3. One paired run per workload. All CPU figures cover only the CLI process. TLS uses the disposable local broker with certificate checks disabled.

## Latency

| Scenario | Build | N | P50 ms | P95 ms | P99 ms |
|---|---|---:|---:|---:|---:|
| e2e_tcp | Node | 100 | 189.370 | 203.560 | 206.794 |
| e2e_tcp | Rust | 100 | 1.764 | 1.973 | 2.023 |
| e2e_tls | Node | 100 | 197.853 | 211.196 | 222.673 |
| e2e_tls | Rust | 100 | 4.793 | 5.102 | 6.050 |
| json_pipe | Node | 5,000 | 0.273 | 0.443 | 0.786 |
| json_pipe | Rust | 5,000 | 0.243 | 0.274 | 0.322 |
| clean_reconnect | Node (failed) | — | — | — | — |
| clean_reconnect | Rust | 5 | 543.029 | 544.818 | 544.818 |
| reconnect | Node (failed) | — | — | — | — |
| reconnect | Rust | 5 | 503.246 | 503.599 | 503.599 |

Each fresh QoS 1 pub is timed through the complete JSON object on an already connected sub. The pipe test uses a connected Paho publisher. Recovery measures the cut through the first delivery, including the 500 ms reconnect interval. Clean sessions get a probe after SUBACK. Persistent sessions get ten offline messages per cycle. Five recovery events give only a small sample.

## Disconnects and recovery

| Scenario | Build | Cuts planned | First deliveries | Published | Broker sent | Read | Exit |
|---|---|---:|---:|---:|---:|---:|---:|
| clean_reconnect | Node (failed) | 5 | 0 | 1 | 1 | 0 | 1 |
| clean_reconnect | Rust | 5 | 5 | 5 | 5 | 5 | -2 |
| reconnect | Node (failed) | 5 | 0 | 10 | 10 | 0 | 1 |
| reconnect | Rust | 5 | 5 | 50 | 50 | 50 | -2 |

## Connection ramp

| Scenario | Build | Target | Interval ms | CONNECT | Ready s | Clients/s | RSS MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| tcp_1k | Node | 1,000 | 5 | 1,000 | 5.385 | 185.7 | 165.26 |
| tcp_1k | Rust | 1,000 | 5 | 1,000 | 5.008 | 199.7 | 33.02 |
| tls_1k | Node | 1,000 | 5 | 1,000 | 5.632 | 177.6 | 244.31 |
| tls_1k | Rust | 1,000 | 5 | 1,000 | 5.009 | 199.6 | 52.96 |
| burst_1k | Node | 1,000 | 0 | 1,000 | 1.423 | 702.6 | 171.48 |
| burst_1k | Rust | 1,000 | 0 | 1,000 | 0.166 | 6,020.0 | 33.99 |
| fast_10k | Node | 10,000 | 1 | 10,000 | 12.421 | 805.1 | 377.86 |
| fast_10k | Rust | 10,000 | 1 | 10,000 | 10.016 | 998.4 | 289.66 |
| burst_10k | Node | 10,000 | 0 | 10,000 | 12.247 | 816.5 | 362.52 |
| burst_10k | Rust | 10,000 | 0 | 10,000 | 7.410 | 1,349.6 | 297.32 |

Ready time includes process launch and the configured intervals. The CONNECT count on a failed ramp includes attempts. A burst sets the interval to zero. Only successful ramps receive a rate.

## Benchmark subscriptions

| Scenario | Build | Expected | Broker sent | CLI counted | Offered/s | CPU s/M | RSS MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| fanout_q0_10k | Node | 60,000 | 60,000 | 60,000 | 10,016 | 12.50 | 148.44 |
| fanout_q0_10k | Rust | 60,000 | 60,000 | 60,000 | 10,016 | 6.67 | 9.14 |
| fanout_q0_50k | Node | 300,000 | 300,000 | 300,000 | 50,015 | 9.13 | 153.03 |
| fanout_q0_50k | Rust | 300,000 | 300,000 | 300,000 | 50,015 | 5.40 | 9.93 |
| fanout_q1_10k | Node | 60,000 | 60,000 | 60,000 | 10,015 | 17.83 | 149.56 |
| fanout_q1_10k | Rust | 60,000 | 60,000 | 60,000 | 10,013 | 7.67 | 9.25 |
| fanout_q2_10k | Node | 60,000 | 60,000 | 60,000 | 10,012 | 27.50 | 179.24 |
| fanout_q2_10k | Rust | 60,000 | 60,000 | 60,000 | 10,010 | 14.00 | 9.44 |

Each of 100 clients subscribes to the same topic. Paho input times fanout gives offered rate. Counts compare the broker and CLI after draining. Aggregate counts cannot prove per-message uniqueness.

## Clean JSON and sustained load

| Scenario | Build | Target/s | Rate/s | Count | CPU s/M | RSS MiB |
|---|---|---:|---:|---:|---:|---:|
| json_pipe | Node | 1,000 | 1,000 | 5,000 | 114.00 | 147.19 |
| json_pipe | Rust | 1,000 | 1,000 | 5,000 | 80.00 | 5.42 |
| soak_q0_10k | Node | 10,000 | 9,719 | 2,916,341 | 13.26 | 222.64 |
| soak_q0_10k | Rust | 10,000 | 10,000 | 3,000,119 | 10.28 | 9.16 |

## TLS and payload sizes

| Scenario | Build | Bytes | Target/s | Ingress/s | MiB/s | CPU s/M | RSS MiB | Host busy % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| tcp_pub | Node | 256 | 10,000 | 9,831.6 | 2.40 | 23.39 | 173.98 | 31.5 |
| tcp_pub | Rust | 256 | 10,000 | 9,999.5 | 2.44 | 13.66 | 9.66 | 30.0 |
| tls_pub | Node | 256 | 10,000 | 9,781.6 | 2.39 | 28.11 | 181.68 | 46.1 |
| tls_pub | Rust | 256 | 10,000 | 10,000.0 | 2.44 | 17.16 | 12.01 | 44.3 |
| size_1k | Node | 1,024 | 10,000 | 10,001.9 | 9.77 | 18.16 | 157.87 | 26.9 |
| size_1k | Rust | 1,024 | 10,000 | 9,999.9 | 9.77 | 13.16 | 5.60 | 25.4 |
| size_10k | Node | 10,240 | 5,000 | 5,001.4 | 48.84 | 26.65 | 154.47 | 18.1 |
| size_10k | Rust | 10,240 | 5,000 | 4,998.9 | 48.82 | 16.67 | 5.45 | 13.4 |
| size_100k | Node | 102,400 | 500 | 499.7 | 48.80 | 363.45 | 144.68 | 12.2 |
| size_100k | Rust | 102,400 | 500 | 499.9 | 48.82 | 60.00 | 5.76 | 4.0 |
| size_1m | Node | 1,048,576 | 50 | 49.3 | 49.32 | 2466.22 | 143.57 | 8.4 |
| size_1m | Rust | 1,048,576 | 50 | 50.0 | 49.99 | 533.33 | 7.97 | 3.4 |

Payload MiB/s excludes headers. CPU comparisons require both rates to reach 95% of target, within a 1.05 ratio and with successful count checks. Missing comparisons are shown as a dash.

## Five-minute QoS 0 publishing

| Scenario | Build | Duration s | Ingress | Slowest 30 s rate | Start MiB | End MiB | Peak MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| soak_q0_10k | Node | 300.1 | 2,916,341 | 9,673 | 163.21 | 236.01 | 236.01 |
| soak_q0_10k | Rust | 300.0 | 3,000,119 | 10,000 | 9.03 | 9.16 | 9.16 |

A short stability check cannot establish a long-term memory trend. Each window is in the raw JSONL.

## Incomplete or unsuccessful scenarios

- clean_reconnect / node — Subscriber closed stdout before the expected delivery
- reconnect / node — Subscriber closed stdout before the expected delivery
