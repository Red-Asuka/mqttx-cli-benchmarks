# MQTTX CLI benchmarks

Compare Node and Rust editions of MQTTX CLI on a single Linux x86-64 runner. Each job measures command latency, idle memory, broker ingress, CPU cost and executable size. EMQX runs locally with ephemeral ports bound to loopback.

## Node v1.14.1 and MQTTX PR #2277

[Run 51546738834](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/runs/51546738834) · [Workloads](#extended-comparison) · [Base data](reports/node-vs-rust-2277/summary.md) · [Extended data](reports/node-vs-rust-2277/scenarios.md)

Repeat the comparison from this branch using the same CLI revisions.

```sh
gh workflow run benchmark.yml --repo Red-Asuka/mqttx-cli-benchmarks \
  --ref bench/node-vs-rust-2277 -f profile=compare -f node=v1.14.1 \
  -f rust=2b9fc525cb9ece14002246eeb83b0dcca2879f16
```

The workflow runs both editions sequentially on the same VM. A rerun can land on a different CPU. Compare within a run and keep the archived pilot and any Rust-only runs separate.

## First complete pilot

[Workflow run](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/runs/51531297463) · [Results](reports/pilot/summary.md) · [Samples](reports/pilot/samples.csv) · [Environment](reports/pilot/environment.json) · [Earlier, incomplete calibration](reports/initial-stress/summary.md)

![Node v1.14.1 and Rust 0.1.0-preview-rs.1 on a two-vCPU Linux host](reports/pilot/overview.png)

Each edition passed the fixed-count check at QoS 0, 1 and 2. There were 50 measured launches per command and one pair per load on this Intel runner. The earlier calibration used a different AMD runner and a faster connection ramp. The two runs are archived separately.

- The median QoS 1 publish command took 200.04 ms for Node and 2.52 ms for Rust, including process startup and exit on loopback.
- Idle memory crossed over at the high end. At 10,000 verified connections, the five-second RSS medians were 257.09 MiB for Node and 317.31 MiB for Rust. The corresponding sampled peaks were 349.87 and 317.31 MiB. Check longer windows before drawing conclusions about per-client memory.
- At the 10k target Rust used less CLI CPU per million packets at each QoS. At 100k for QoS 0, Node used 4.65 CPU seconds per million and Rust used 7.02 with similar ingress. QoS 1 and 2 approached full host utilization at the top load.

Use `reports/pilot` as the input to the rendering command below to regenerate the figures from the archived measurements. The pilot is exploratory.

## Run a comparison

Open [Actions → MQTTX CLI benchmarks](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/workflows/benchmark.yml), choose **Run workflow** on `bench/node-vs-rust-2277`, then select the two builds and a profile. The command above passes all inputs explicitly.

| Input | Example | How it works |
| --- | --- | --- |
| Node | `v1.14.1` | Downloads `mqttx-cli-linux-x64` from an emqx/MQTTX release. |
| Rust release | `cli-rs-v0.1.0-preview-rs.1` | Uses `mqttx-cli-rs-linux-x64` once the release exists. |
| Rust CI | `ci:<artifact ID>:<binary SHA256>` | Uses the individual Linux artifact from a trusted emqx/MQTTX workflow run. The digest covers the unzipped executable. |
| Rust commit | Full trusted SHA from emqx/MQTTX | Builds the exact source for x86_64-unknown-linux-gnu with Rust 1.94.0, release mode and the locked dependencies. |
| Profile | `pilot`, `compare` or `full` | Pilot calibrates the load. Compare adds the extended scenarios. Full repeats the standard workloads over longer windows. |

Use only trusted builds. Fetching verifies the GitHub digest of the release asset or CI archive and the supplied SHA256 of the unpacked CI binary. Each edition is staged as `mqttx`. The download step alone receives the read-only GitHub token. Neither CLI receives it.

The [initial stress run](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/runs/51529884044) compares Node v1.14.1 and [Rust CI build 3916114f](https://github.com/emqx/MQTTX/actions/runs/51526130363/job/159241267856). GitHub expires CI artifacts. While that build is available, a new pilot can use the same inputs

```sh
gh workflow run benchmark.yml --repo Red-Asuka/mqttx-cli-benchmarks --ref main \
  -f profile=pilot -f node=v1.14.1 \
  -f rust=ci:17744740114:1dc670b8c212f378c22b49310f68700bdf52f7487672663353663f7b08abf46c
```

For a later CI build, find the artifact ID with `gh api repos/emqx/MQTTX/actions/runs/RUN_ID/artifacts`. Download the individual `mqttx-cli-rs-linux-x64` artifact from that trusted run and calculate the extracted file's SHA256. Record both the run and commit when sharing results.

## Read the results

The job summary shows packet checks, timings and rates. Download the run's `mqttx-benchmarks-*` artifact for the following outputs.

| Files | Contents |
| --- | --- |
| `overview`, `startup`, `memory`, `throughput`, `cpu` | PNG and SVG charts for the whole run and individual comparisons |
| `environment.json` | Sources, digests, image ID, runner, CPU, memory and test settings |
| `samples.csv`, `samples.jsonl`, `*.log` | Individual observations, failed attempts, counter deltas and CLI logs |
| `summary.md`, `summary.json` | Paired medians, ranges, matched CPU samples and excluded pairs |
| `scenarios.md`, `scenarios-env.json` | Comparison tables, runner details and the expanded workload list |
| `scenarios.csv`, `scenarios.jsonl`, `json_pipe-*.json` | Extended samples, delivery checks, time series and latency observations |

The workflow retains the artifact for 30 days. To render an extracted run again without rerunning MQTTX, point the report command at the folder containing `environment.json` and `samples.jsonl`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python report.py path/to/extracted/results
# For the compare profile
.venv/bin/python coverage_report.py path/to/extracted/results
```

## Runner calibration

The initial run also requested 200k and 500k packets/s. On its two-vCPU host, QoS 1 reached about 32k at a 100k target and the management API timed out at a 500k target. The 1 ms connection ramp also saw a peer reset on Rust at 8,981 of 10,000 clients. The comparison below uses the same 5 ms ramp and 100k ceiling for both editions. The initial run stays separate.

## Measurement protocol

Both clients run sequentially in the same job against EMQX 6.3.3. The first client alternates between successive timed workloads and between rounds. The harness waits for all clients to leave before the next workload. It disables retries except in explicit recovery tests and verifies live connection counts. Each `bench conn`, `bench pub` or `bench sub` uses one CLI process for all MQTT clients. CPU includes every thread in that process. The broker and external publisher run separately. The base summary excludes both sides of an incomplete pair.

| Setting | Pilot | Compare | Full |
| --- | ---: | ---: | ---: |
| Pairs per load | 1 | 1, or 3 at QoS 0 targets 50k and 100k | 5 |
| Warmup after all clients connect | 2 s | 2 s | 10 s |
| Idle RSS window | 5 s | 10 s | 30 s |
| Publish window | 6 s | 6 s | 60 s |
| Connection start interval for idle tests | 5 ms | 5 ms | 5 ms |

- **Correctness** runs first. Each edition sends exactly 10,003 messages across 16 publishers for each QoS. The CLI must exit successfully and confirm the total. Broker PUBLISH and applicable PUBACK or PUBCOMP deltas must agree.
- **Command time** includes launch through exit for `--version` and for one QoS 1 publish. Each command gets five discarded runs and 50 measured fresh processes per edition. The report shows the median and nearest-rank p95 with warmed file caches.
- **Memory** uses `bench conn` at 100, 500, 1,000, 5,000 and 10,000 simultaneous connections. The time series is sampled every 250 ms from Linux process RSS. The chart reports the median. Peak samples are kept in the raw rows.
- **Publish** uses MQTT 5 over TCP, one 256-byte payload, a per-client topic, no retained messages, no subscribers and at most 16 in flight per client. All four loads use 100 clients and 10, 5, 2 and 1 ms per send. Targets range from 10k to 100k messages/s.
- **Ingress** is the change in EMQX's `packets.publish.received` divided by monotonic elapsed time. This counts incoming packets. It cannot establish unique end-to-end deliveries. Receipt counters may straddle a timed window. Shutdown and final CLI logging are outside it.
- **CPU** divides process user and system time across all threads by actual incoming packets in millions. Both rates must reach 95% of target and the faster must be at most 1.05 times the slower. The figure uses the 10k target for all three QoS levels. Unmatched rates remain in the throughput table. Host busy, steal time and broker CPU are recorded separately.

Read high-load results as observations of this single-host setup. A busy broker, scheduler, port limits or the shared runner may cap throughput. The pilot has one observation per load and serves as a rehearsal. Use the full profile with final binaries and inspect variation and failures before publishing a comparison. Numbers describe these CLI packages as a whole and cannot isolate the effect of FlowSDK or the underlying languages.

## Extended comparison

The `compare` profile adds 21 workload pairs in the same job. A fresh EMQX container uses the same image digest and 2 MB packet limit. The harness checks the run, CPU and executable digests again. It records one pair per scenario. An observed CLI failure remains in the report. A measurement error fails the job after the remaining cases run.

After [a 4-vCPU run](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/runs/51553724359) encountered consecutive connection resets, each edition gets a fresh EMQX container before the 10k zero-interval burst and again before sustained publishing. The previous container stops first. These resets are outside the measured windows. The CLI arguments, sample order and time windows stay the same. The environment records which workloads use this isolation. The earlier run retains its original failed observations.

| Workload | Protocol and interpretation |
| --- | --- |
| One-shot end to end | 100 fresh QoS 1 publishers after 3 warmups per transport. The timer starts before launching each CLI pub and stops at the complete JSON record from a connected CLI sub. The two processes use the same edition. Exit time is stored separately. |
| Clean JSON output | A connected Paho producer sends 5,000 ordered QoS 1 messages. It waits for each 256 B payload to arrive on the CLI pipe and attempts a 1,000/s cadence. Each record must match the payload, topic and QoS. Report actual rate as well as latency. |
| Recovery | Up to 5 TCP disconnects with a 500 ms reconnect period. Clean sessions receive one probe after the next SUBACK. Persistent sessions use 60 s expiry and receive 10 messages queued offline per cut. A failed delivery stops that series. Times include the retry delay and the clean probe also includes SUBACK detection. |
| Bench subscriptions | 100 clients share a topic. Paho publishes 100 or 500 packets/s for 6 s. The client totals, broker sent count and applicable PUBACK or PUBCOMP receipts must agree. Offered load includes fanout. CPU includes drain time. |
| TLS | Paired TCP and TLS runs for command delivery, 1,000 connections at 5 ms intervals and 100 publishers at a 10k QoS 1 target. Only these loopback tests use the broker's test certificate with verification disabled. |
| Payload sweep | QoS 1 with `-S` and 1 KiB, 10 KiB, 100 KiB or 1 MiB per packet. The respective targets are 10,000, 5,000, 500 and 50/s with 10, 5, 1 and 1 clients. Compare editions at the same size. Broker byte deltas check the payload size. |
| Connection ramp | Time from process launch to the ready line, then validate live connections and broker CONNECT totals. 1,000 clients at 5 or 0 ms, 10,000 at 1 or 0 ms. Zero requests each CLI's fastest pacing. A failed ramp has no completed rate. |
| Sustained load | 100 QoS 0 publishers at a 10k/s aggregate target for 300 s. Ten consecutive 30 s windows contain counter and CPU deltas. RSS is sampled each second. This is a short stability check. |

Every rate comparison uses actual broker traffic or verified client deliveries. CPU per million is shown only for successful matched pairs meeting the same 95% and 1.05 thresholds as the standard tests. For idle clients, divide process CPU seconds by elapsed seconds to get average cores. Idle observations exclude connection setup. Varying publish rate at 100 clients cannot establish the cost of adding more active connections.

## Release comparison on Linux x64

Run the two published binaries on the same Ubuntu runner.

```sh
gh workflow run benchmark.yml -R Red-Asuka/mqttx-cli-benchmarks \
  --ref bench/preview-release-linux-x64 -f profile=release \
  -f node=v1.14.1 -f rust=cli-rs-v0.1.0-preview-rs.1
```

The release profile checks the executable digests, warms each command five times and measures 50 paired process launches. One-shot publishing uses QoS 1 with TCP or TLS on loopback. The TLS case skips verification of the broker's test certificate. Each of three rounds also captures 5,000 JSON subscription messages and runs 100 publishers for each QoS level at aggregate targets of 10,000 and 100,000 messages per second. The publishing window is six seconds after two seconds of warmup. See `environment.json` and `release.jsonl` in the workflow artifact for inputs and measurements.
