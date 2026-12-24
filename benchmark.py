"""Run sequential pairs of MQTTX executables on one Linux host."""
import csv
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import platform
import re
import resource
import signal
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from broker import Broker, IMAGE, CONNECT, PUBLISH, ACK, COMP

OUT = Path("results")
BINS = Path("bin")
EDITIONS = ("node", "rust")
PAYLOAD = "x" * 256
LIMIT = 10003
CLIENTS = [100, 500, 1000, 5000, 10000]
LOADS = [(100, 10), (100, 5), (100, 2), (100, 1)]
PROFILES = {
    "pilot": dict(rounds=1, warmup=2, idle=5, publish=6, interval=5),
    "compare": dict(rounds=1, high_qos0_rounds=3, warmup=2, idle=10, publish=6, interval=5),
    "full": dict(rounds=5, warmup=10, idle=30, publish=60, interval=5),
}
CLOCK = os.sysconf("SC_CLK_TCK")
PAGE = os.sysconf("SC_PAGE_SIZE")
now = time.monotonic


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def process_stats(pid):
    # /proc/pid/stat includes all threads. Split after comm (which may contain spaces).
    parts = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(parts[11]) + int(parts[12])) / CLOCK, int(parts[21]) * PAGE / 2**20


def cpu_snapshot():
    values = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(values), values[3] + values[4], values[7]


def snapshot(broker, proc):
    start = now()
    counters = broker.metrics()
    done = now()
    cpu, rss = process_stats(proc.pid)
    return dict(at=(start + done) / 2, scrape_ms=(done - start) * 1000, counters=counters,
                cpu=cpu, rss=rss, host=cpu_snapshot(), broker=broker.cpu())


def delta(a, b):
    t = b["at"] - a["at"]
    total, idle, steal = [y - x for x, y in zip(a["host"], b["host"])]
    counts = {key: b["counters"][key] - value for key, value in a["counters"].items()}
    check(t > 0 and total > 0 and min(counts.values()) >= 0, "Clock or counter reset")
    return dict(seconds=t, received=counts[PUBLISH], puback=counts[ACK], pubcomp=counts[COMP],
                connects=counts[CONNECT], rate=counts[PUBLISH] / t,
                cpu_seconds=b["cpu"] - a["cpu"], broker_cores=(b["broker"] - a["broker"]) / t,
                busy_pct=100 * (1 - idle / total), steal_pct=100 * steal / total,
                max_scrape_ms=max(a["scrape_ms"], b["scrape_ms"]))


def clean(text):
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)


def info():
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft < 65536:
        resource.setrlimit(resource.RLIMIT_NOFILE, (65536 if hard == -1 else min(hard, 65536), hard))
    sources = json.loads((BINS / "sources.json").read_text())
    for edition in EDITIONS:
        binary = BINS / edition / "mqttx"
        check(hashlib.sha256(binary.read_bytes()).hexdigest() == sources[edition]["sha256"],
              "Binary changed after download")
    return dict(sources=sources, broker=IMAGE, cpus=len(os.sched_getaffinity(0)),
                cpu=next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                         if s.startswith("model name")),
                memory_mib=int(Path("/proc/meminfo").read_text().split()[1]) / 1024,
                platform=platform.platform(), runner_image=os.getenv("ImageVersion"),
                commit=os.getenv("GITHUB_SHA"), run=os.getenv("GITHUB_RUN_ID"),
                nofile=resource.getrlimit(resource.RLIMIT_NOFILE)[0], utc=time.strftime("%FT%TZ", time.gmtime()))


class Suite:
    def __init__(self, broker, profile, home):
        self.b = broker
        self.cfg = PROFILES[profile]
        self.common = ["-h", "127.0.0.1", "-p", broker.port, "-V", "5.0", "-rp", "0"]
        self.env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL") if k in os.environ}
        self.env.update(HOME=home, NO_COLOR="1")
        self.rows = []

    def record(self, row):
        self.rows.append(row)
        with (OUT / "samples.jsonl").open("a") as fp:
            print(json.dumps(row), file=fp)
        if row["case"] not in ("version", "pub") or "error" in row:
            print(json.dumps(row), flush=True)

    def oneshot(self, exe, args):
        start = now()
        result = subprocess.run([exe, *args], env=self.env, text=True, capture_output=True, timeout=30)
        elapsed = (now() - start) * 1000
        output = clean(result.stdout + result.stderr)
        check(result.returncode == 0, output[-500:])
        return elapsed, output

    def publish_args(self, count, ms, qos):
        return ["bench", "pub", *self.common, "-c", str(count), "-i", "1", "-im", str(ms),
                "-q", str(qos), "--max-inflight", "16", "-t", "perf/%i", "-m", PAYLOAD]

    def correctness(self, edition, qos):
        self.b.wait_live(0)
        before = self.b.metrics()
        args = [*self.publish_args(16, 1, qos), "-L", str(LIMIT)]
        _, output = self.oneshot(BINS / edition / "mqttx", args)
        (OUT / f"check-{edition}-{qos}.log").write_text(output)
        self.b.wait_live(0)
        after = self.b.metrics()
        counts = {k: after[k] - before[k] for k in before}
        success = f"All {LIMIT} messages have been sent" in output
        self.record(dict(case="check", edition=edition, qos=qos, received=counts[PUBLISH],
                         puback=counts[ACK], pubcomp=counts[COMP], cli_confirmed=success))
        check(success and counts[PUBLISH] == LIMIT and counts[CONNECT] == 16 and
              counts[ACK] == (LIMIT if qos == 1 else 0) and counts[COMP] == (LIMIT if qos == 2 else 0),
              f"Incorrect {edition} QoS {qos} totals: {counts} {output[-300:]}")

    def startup(self):
        for case, args in [("version", ["--version"]),
                           ("pub", ["pub", *self.common, "-q", "1", "-t", "perf/start", "-m", PAYLOAD])]:
            print(f"Measuring {case}", flush=True)
            before = self.b.metrics()
            for i in range(-5, 50):
                for ed in EDITIONS[::(-1 if i % 2 else 1)]:
                    ms, _ = self.oneshot(BINS / ed / "mqttx", args)
                    if i >= 0:
                        self.record(dict(case=case, edition=ed, pair=i + 1, ms=ms))
            if case == "pub":
                self.b.wait_live(0)
                after = self.b.metrics()
                check(all(after[key] - before[key] == 110 for key in (PUBLISH, ACK)),
                      "Single publish count mismatch")

    def sample(self, row):
        count, ed, case = row["clients"], row["edition"], row["case"]
        log = OUT / f"{case}-{row['pair']}-{ed}-{count}-{row.get('qos','')}-{row.get('interval_ms','')}.log"
        self.b.wait_live(0)
        if case == "idle":
            args = ["bench", "conn", *self.common, "-c", str(count), "-i", str(self.cfg["interval"])]
        else:
            args = self.publish_args(count, row["interval_ms"], row["qos"])
        row["log"] = log.name
        with log.open("w") as fp:
            proc = subprocess.Popen([BINS / ed / "mqttx", *args], stdout=fp, stderr=subprocess.STDOUT,
                                    env=self.env)
            try:
                self.b.wait_live(count, proc, timeout=30 + count * .008)
                time.sleep(self.cfg["warmup"])
                check(self.b.live() == count, "Connections changed during warmup")
                start = snapshot(self.b, proc)
                rss = [start["rss"]]
                deadline = now() + self.cfg[case]
                while now() < deadline:
                    time.sleep(max(0, min(.25, deadline - now())))
                    check(proc.poll() is None, "Process exited during measurement")
                    rss.append(process_stats(proc.pid)[1])
                end = snapshot(self.b, proc)
                row.update(delta(start, end), rss_mib=median(rss), peak_mib=max(rss))
                check(row["connects"] == 0 and self.b.live() == count, "Connection count changed")
                if case == "publish":
                    check(row["received"] > 0, "No ingress")
                    row["cpu_per_million"] = row["cpu_seconds"] * 1e6 / row["received"]
                    ack = [None, "puback", "pubcomp"][row["qos"]]
                    if ack:
                        check(abs(row[ack] - row["received"]) <= count * 16,
                              "Receipt count outside in-flight allowance")
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGINT)
                try:
                    row["exit"] = proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
        self.b.wait_live(0)
        text = clean(log.read_text(errors="replace"))
        check(row["exit"] in (130, -signal.SIGINT), f"Unexpected exit: {text[-300:]}")
        check(not re.search(r"(?:failed|unknown): [1-9]", text), f"Publish errors: {text[-300:]}")

    def run(self):
        for q in range(3):
            for ed in EDITIONS:
                self.correctness(ed, q)
        self.startup()
        scenarios = [dict(case="idle", clients=c) for c in CLIENTS]
        scenarios += [dict(case="publish", qos=q, clients=c, interval_ms=ms, target=c * 1000 // ms)
                      for q in range(3) for c, ms in LOADS]
        for r in range(self.cfg.get("high_qos0_rounds", self.cfg["rounds"])):
            for j, params in enumerate(scenarios):
                if r >= self.cfg["rounds"] and not (params.get("qos") == 0 and params["target"] >= 50000):
                    continue
                for position, ed in enumerate(EDITIONS[::(-1 if (r+j) % 2 else 1)]):
                    row = dict(params, edition=ed, pair=r+1, position=position+1)
                    try:
                        self.sample(row)
                    except (RuntimeError, subprocess.TimeoutExpired, OSError, HTTPException) as err:
                        row["error"] = f"{type(err).__name__}: {err}"
                    self.record(row)
                    time.sleep(.5)
        check(all("error" not in r for r in self.rows), "See failed rows in samples.jsonl")


def main(profile):
    OUT.mkdir(exist_ok=False)
    meta = info()
    with TemporaryDirectory() as home, Broker() as broker:
        suite = Suite(broker, profile, home)
        for ed in EDITIONS:
            _, version = suite.oneshot(BINS / ed / "mqttx", ["--version"])
            meta["sources"][ed]["version"] = version.strip().splitlines()[0]
        meta.update(profile=profile, config=suite.cfg, image=broker.image, clients=CLIENTS, loads=LOADS)
        (OUT / "environment.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(json.dumps(meta), flush=True)
        try:
            suite.run()
        finally:
            with (OUT / "samples.csv").open("w", newline="") as fp:
                writer = csv.DictWriter(fp, fieldnames=list(dict.fromkeys(k for r in suite.rows for k in r)))
                writer.writeheader()
                writer.writerows(suite.rows)


if __name__ == "__main__":
    main(sys.argv[1])
