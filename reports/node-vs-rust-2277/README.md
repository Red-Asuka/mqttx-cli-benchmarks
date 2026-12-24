# MQTTX CLI on one Linux runner

[GitHub run 51546738834](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/runs/51546738834) · [Benchmark revision](https://github.com/Red-Asuka/mqttx-cli-benchmarks/tree/ac33a331ab2af77656804c903713c497dff93cf5) · [Run instructions](../../README.md#node-v1141-and-mqttx-pr-2277)

[Standard results](summary.md) · [Extended results](scenarios.md) · [Base samples](samples.csv) · [Scenario samples](scenarios.csv) · [Environment](environment.json) · [Full scenario settings](scenarios-env.json)

Node [v1.14.1](https://github.com/emqx/MQTTX/releases/tag/v1.14.1) and the optimized Rust CLI from [PR #2277](https://github.com/emqx/MQTTX/pull/2277) at [2b9fc525](https://github.com/emqx/MQTTX/commit/2b9fc525cb9ece14002246eeb83b0dcca2879f16) ran on the same Intel Xeon 6975P-C VM with 2 vCPUs and 7.6 GiB RAM. Both the base and extended stages used EMQX 6.3.3 over loopback. Each benchmark command ran in one process with all its clients. CPU time covers all threads in the CLI process.

![Command times, idle RSS, CLI CPU at 10k/s and actual publish rates](overview.png)

## What stood out

- The Linux x64 executable measured 79.23 MiB for Node and 3.07 MiB for Rust. The median one-shot QoS 1 publish command took 204.65 and 2.68 ms respectively, including process startup and exit.
- At an aggregate target of 10k/s, Rust used 19%, 43% and 45% less CLI CPU per million incoming packets at QoS 0, 1 and 2. All four subscription workloads reached the expected counts in both editions. The Rust subscriber used less CPU in each.
- Across five minutes of QoS 0 publishing, Node averaged 9,719 packets/s and Rust averaged 10,000. Median RSS was 222.64 and 9.16 MiB respectively. This is a short observation.
- At the 10k connection target, both editions completed every ramp. With the connection interval set to zero they took 12.25 s and 7.41 s respectively, including process startup. The interval setting allows each CLI's own pacing.

## Where Rust still costs more

| Idle connections | Node median / peak MiB | Rust median / peak MiB | Node / Rust average CPU, % of one core |
| ---: | ---: | ---: | ---: |
| 100 | 118.63 / 129.84 | 7.95 / 7.95 | 0.8 / 0.0 |
| 500 | 123.63 / 147.38 | 19.32 / 19.32 | 1.0 / 0.0 |
| 1,000 | 138.85 / 164.39 | 33.68 / 33.68 | 0.6 / 0.0 |
| 5,000 | 286.23 / 286.36 | 146.91 / 146.91 | 3.7 / 0.9 |
| 10,000 | 255.63 / 357.61 | 289.82 / 289.82 | 5.5 / 1.3 |

At 10,000 connections the Rust median was **13.4% higher**, while the sampled peak was **19.0% lower**. Values cover a 10 s idle window after a 2 s warmup. Each connection count had one pair. Near-zero CPU samples have limited clock resolution. Longer traces are needed to understand the dip in Node median RSS between 5,000 and 10,000 connections.

| QoS 0 target | Node CPU s/M, rounds 1–3 | Rust CPU s/M, rounds 1–3 | Rust vs Node median | Host busy, Node / Rust |
| ---: | ---: | ---: | ---: | ---: |
| 50k/s | 6.96, 7.25, 7.00 | 8.16, 8.13, 8.09 | +16.2% | 52.0% / 67.2% |
| 100k/s | 4.89, 4.92, 4.88 | 7.04, 7.10, 7.00 | +43.8% | 66.4% / 98.0% |

All six pairs passed the rate match. At the 100k target, median ingress was 99,357/s for Node and 98,949/s for Rust. The CLI used roughly 0.49 and 0.70 CPU cores respectively. EMQX used about 0.69 and 0.83 cores. The VM was close to saturation with Rust. Repeat with an isolated broker and fixed aggregate load before attributing this to a library or recommending more processes.

## Correctness and limits

Both editions passed all 10,003-message checks. All 248 standard observations and 42 extended observations are present. Two extended observations recorded application failures. The Node subscriber reconnected at the transport level but exited with code 1 before the first post-cut message reached the JSON pipe. This occurred in both clean and persistent sessions. The harness stopped each failed series at the first cut. Rust completed five cuts in each mode and returned all 50 queued messages in the persistent test. A local reproduction with Node exit tracing reached the [empty successful subscription result check](https://github.com/emqx/MQTTX/blob/v1.14.1/cli/src/lib/sub.ts#L181-L193). No recovery latency ratio is available for these cases.

Only the high-rate QoS 0 publishing cases have repeated load pairs. Command and pipe timings have their own sample counts. Treat these measurements as exploratory, particularly when the VM is saturated. This run compares complete products and does not isolate the SDK.

The archive preserves the original measurements, with CSV line endings normalized to LF. The tables and charts were regenerated from those samples to show the repeated pair count and the sustained ingress totals. [Sample details](samples.jsonl) · [Recovery, latency and window data](scenarios.jsonl) · [Node JSON latency](json_pipe-node-1.json) · [Rust JSON latency](json_pipe-rust-1.json)
