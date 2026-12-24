# MQTTX CLI benchmarks

**Rust comparison branch.** Run `benchmark.yml` on `bench/rust-cli-comparison` with two trusted
full emqx/MQTTX commit IDs in `before` and `after`. The job builds both with Rust 1.94.0 and
the locked release profile on one runner. Pilot repeats QoS 0 at 50k and 100k three times,
alternating order. The CPU chart displays matched QoS 0 samples across rates. See the summary
for all QoS levels and the number of matched pairs.

## Rust CLI PR #2277

[Job](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/runs/51541857537) · [Results](reports/rust-2277/summary.md) · [Raw observations](reports/rust-2277/samples.csv) · [Environment](reports/rust-2277/environment.json)

This pilot compares [main at 70a5d9e9](https://github.com/emqx/MQTTX/commit/70a5d9e9a5ab0b5c90f55f021d650f6000ff1bba)
and [PR #2277 at 2b9fc525](https://github.com/emqx/MQTTX/commit/2b9fc525cb9ece14002246eeb83b0dcca2879f16)
on one two-vCPU AMD Linux runner. All six fixed-count checks passed. The two builds share the same preview version.

- With 10,000 idle connections, five-second median RSS fell from 316.36 to 289.46 MiB in the single pair.
- At 50k QoS 0 packets/s, median CLI CPU time per million packets fell from 10.46 to 10.23 seconds. All three pairs matched. The 10k single pair went in the opposite direction.
- At a 100k target, median ingress rose from 87,482 to 91,769 packets/s. Host utilization was about 99%. None of the three pairs met the rate criteria for a CPU comparison.

![Idle memory, CPU cost and measured ingress before and after PR #2277](reports/rust-2277/overview.png)

## Original Node and Rust pilot

The Node and Rust release comparison below runs on [main](https://github.com/Red-Asuka/mqttx-cli-benchmarks/tree/main).

Compare packaged Node and Rust editions of MQTTX CLI on a single Linux x86-64 runner. Each job measures command latency, idle memory, broker ingress, CPU cost and executable size. EMQX runs locally with ephemeral ports bound to loopback.

## First complete pilot

[Workflow run](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/runs/51531297463) · [Results](reports/pilot/summary.md) · [Samples](reports/pilot/samples.csv) · [Environment](reports/pilot/environment.json) · [Earlier, incomplete calibration](reports/initial-stress/summary.md)

![Node v1.14.1 and Rust 0.1.0-preview-rs.1 on a two-vCPU Linux host](reports/pilot/overview.png)

Each edition passed the fixed-count check at QoS 0, 1 and 2. There were 50 measured launches per command and one pair per load on this Intel runner. The earlier calibration used a different AMD runner and a faster connection ramp. The two runs are archived separately.

- The median QoS 1 publish command took 200.04 ms for Node and 2.52 ms for Rust, including process startup and exit on loopback.
- Idle memory crossed over at the high end. At 10,000 verified connections, the five-second RSS medians were 257.09 MiB for Node and 317.31 MiB for Rust. The corresponding sampled peaks were 349.87 and 317.31 MiB. Check longer windows before drawing conclusions about per-client memory.
- At the 10k target Rust used less CLI CPU per million packets at each QoS. At 100k for QoS 0, Node used 4.65 CPU seconds per million and Rust used 7.02 with similar ingress. QoS 1 and 2 approached full host utilization at the top load.

Use `reports/pilot` as the input to the rendering command below to regenerate the figures from the archived measurements. The pilot is exploratory.

## Run a comparison

Open [Actions → MQTTX CLI benchmarks](https://github.com/Red-Asuka/mqttx-cli-benchmarks/actions/workflows/benchmark.yml), choose **Run workflow** on `main`, then select the two builds and a profile.

| Input | Example | How it works |
| --- | --- | --- |
| Node | `v1.14.1` | Downloads `mqttx-cli-linux-x64` from an emqx/MQTTX release. |
| Rust release | `cli-rs-v0.1.0-preview-rs.1` | Uses `mqttx-cli-rs-linux-x64` once the release exists. |
| Rust CI | `ci:<artifact ID>:<binary SHA256>` | Uses the individual Linux artifact from a trusted emqx/MQTTX workflow run. The digest covers the unzipped executable. |
| Profile | `pilot` or `full` | Start with a pilot to review the curves and check for host saturation. |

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

The workflow retains the artifact for 30 days. To render an extracted run again without rerunning MQTTX, point the report command at the folder containing `environment.json` and `samples.jsonl`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python report.py path/to/extracted/results
```

## Runner calibration

The initial run also requested 200k and 500k packets/s. On its two-vCPU host, QoS 1 reached about 32k at a 100k target and the management API timed out at a 500k target. The 1 ms connection ramp also saw a peer reset on Rust at 8,981 of 10,000 clients. The comparison below uses the same 5 ms ramp and 100k ceiling for both editions. The initial run stays separate.

## Measurement protocol

Both clients run sequentially in the same job against a single EMQX 6.3.3 instance. The first client alternates between successive workloads and between rounds. The harness checks that the previous client is disconnected, disables retries and verifies live connection counts around each measurement. CLI output goes to files. The paired summary excludes both sides when either sample fails, and the job reports a failure.

| Setting | Pilot | Full |
| --- | ---: | ---: |
| Pairs per load | 1 | 5 |
| Warmup after all clients connect | 2 s | 10 s |
| Idle RSS window | 5 s | 30 s |
| Publish window | 6 s | 60 s |
| Connection start interval for idle tests | 5 ms | 5 ms |

- **Correctness** runs first. Each edition sends exactly 10,003 messages across 16 publishers for each QoS. The CLI must exit successfully and confirm the total. Broker PUBLISH and applicable PUBACK or PUBCOMP deltas must agree.
- **Command time** includes launch through exit for `--version` and for one QoS 1 publish. Each command gets five discarded runs and 50 measured fresh processes per edition. The report shows the median and nearest-rank p95 with warmed file caches.
- **Memory** uses `bench conn` at 100, 500, 1,000, 5,000 and 10,000 simultaneous connections. The time series is sampled every 250 ms from Linux process RSS. The chart reports the median. Peak samples are kept in the raw rows.
- **Publish** uses MQTT 5 over TCP, one 256-byte payload, a per-client topic, no retained messages, no subscribers and at most 16 in flight per client. All four loads use 100 clients and 10, 5, 2 and 1 ms per send. Targets range from 10k to 100k messages/s.
- **Ingress** is the change in EMQX's `packets.publish.received` divided by monotonic elapsed time. This counts incoming packets. It cannot establish unique end-to-end deliveries. Receipt counters may straddle a timed window. Shutdown and final CLI logging are outside it.
- **CPU** divides process user and system time across all threads by actual incoming packets in millions. Both rates must reach 95% of target and the faster must be at most 1.05 times the slower. The figure uses the 10k target for all three QoS levels. Unmatched rates remain in the throughput table. Host busy, steal time and broker CPU are recorded separately.

Read high-load results as observations of this single-host setup. A busy broker, scheduler, port limits or the shared runner may cap throughput. The pilot has one observation per load and serves as a rehearsal. Use the full profile with final binaries and inspect variation and failures before publishing a comparison. Numbers describe these CLI packages as a whole and cannot isolate the effect of FlowSDK or the underlying languages.
