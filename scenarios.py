"""Paired application tests on the runner that measured the standard profile."""
from contextlib import ExitStack, contextmanager
import csv
import json
import math
import re
import signal
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
import time

from benchmark import (BINS, EDITIONS, OUT, Suite, check, clean, delta, info, now,
                       process_stats, snapshot)
from broker import ACK, Broker, CONNECT, PUBLISH
from endpoints import JsonStream, Relay, SubscriberExit, confirm, pace, producer, send

SENT = "packets.publish.sent"
SUBACK = "packets.suback.sent"
IN_BYTES = "bytes.received"
FRESH_BROKER = ("burst_10k", "soak_q0_10k")


def quantiles(values):
    ordered = sorted(values)
    return dict(n=len(values), p50=median(ordered), p95=ordered[math.ceil(.95*len(values))-1],
                p99=ordered[math.ceil(.99*len(values))-1])


def wait_for(test, proc, duration=15, delay=.025):
    deadline = now() + duration
    while not test():
        check(proc.poll() is None, f"Client exited {proc.returncode} before readiness")
        check(now() < deadline, "Readiness timeout")
        time.sleep(delay)


def logtext(path):
    return clean(path.read_text(errors="replace"))


def common(port, tls=False, retry=0):
    flags = ["-h", "127.0.0.1", "-p", port, "-V", "5.0", "-rp", str(retry)]
    return flags + (["-l", "mqtts", "--insecure"] if tls else [])


def ident(row):
    return f"{row['test']}-{row['edition']}-{row['pair']}"


class Extended:
    def __init__(self, suite):
        self.s = suite
        self.rows = []

    @property
    def b(self):
        return self.s.b

    @contextmanager
    def cli(self, r, args, pipe=False):
        r["log"] = ident(r) + ".log"
        with (OUT / r["log"]).open("wb") as fp:
            before = now()
            proc = subprocess.Popen([BINS/r["edition"]/"mqttx", *args], env=self.s.env,
                                    stdout=subprocess.PIPE if pipe else fp, stderr=fp)
            try:
                yield proc, before
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGINT)
                try:
                    r["exit"] = proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
                finally:
                    if proc.stdout:
                        proc.stdout.close()
        expected = (130, -signal.SIGINT, 0)
        if r.get("success") is False:
            expected += (1,)
        check(r["exit"] in expected, f"Unexpected exit {r['exit']}")

    def ramp(self, r, clients, interval, tls=False):
        """Measure the ready line while the broker independently confirms count."""
        r.update(clients=clients, interval_ms=interval, tls=tls)
        args = common(self.b.tls if tls else self.b.port, tls)
        before = self.b.metrics()
        with self.cli(r, ["bench", "conn", *args, "-c", str(clients), "-i", str(interval)]) as (proc, start):
            path = OUT / r["log"]
            line = f"Created {clients} connections"
            def ready():
                with path.open("rb") as fp:
                    fp.seek(max(0, path.stat().st_size-1024))
                    return line.encode() in fp.read()
            try:
                wait_for(ready, proc, 65, .01)
                duration = now()-start
                self.b.wait_live(clients, proc)
                time.sleep(.75)
                actual = self.b.metrics()[CONNECT]-before[CONNECT]
                check(proc.poll() is None and self.b.live() == actual == clients,
                      "Connection count did not stay stable")
            except RuntimeError as exc:
                r.update(success=False, reason=str(exc), elapsed_s=now()-start,
                         connects=self.b.metrics()[CONNECT]-before[CONNECT],
                         last=logtext(path)[-260:])
                return
            r.update(success=True, connects=actual, ready_s=duration, connects_s=clients/duration,
                     rss=process_stats(proc.pid)[1])
        check(r["exit"] == 130, "Connection benchmark exited early")

    def publish(self, r, size, clients, ms, tls=False, seconds=6):
        """Publish a fixed size using -S, and verify bytes/packet with broker deltas."""
        r.update(payload_bytes=size, clients=clients, target=1000*clients/ms, tls=tls, qos=1)
        args = ["bench", "pub", *common(self.b.tls if tls else self.b.port, tls),
                "-q", "1", "-t", "perf/size/%i", "-S", f"{size}B", "-c", str(clients),
                "-i", "1", "-im", str(ms), "--max-inflight", "16"]
        with self.cli(r, args) as (proc, _):
            self.b.wait_live(clients, proc)
            time.sleep(2)
            before = self.b.metrics([IN_BYTES, PUBLISH])
            a = snapshot(self.b, proc)
            check(self.b.live() == clients, "Missing publisher after warmup")
            rss = [a["rss"]]
            while now() < a["at"] + seconds:
                time.sleep(max(0, min(.25, a["at"] + seconds - now())))
                rss.append(process_stats(proc.pid)[1])
            change = delta(a, snapshot(self.b, proc))
            after = self.b.metrics([IN_BYTES, PUBLISH])
            check(self.b.live() == clients and change["connects"] == 0, "Connection churn")
            check(change["received"] > 0 and abs(change["received"]-change["puback"]) <= 16*clients,
                  "Unexpected QoS 1 acknowledgment count")
            bpp = (after[IN_BYTES]-before[IN_BYTES])/(after[PUBLISH]-before[PUBLISH])
            check(size*.95 <= bpp <= size*1.05+128, f"Unexpected bytes/packet {bpp}")
            r.update(**change, rss=median(rss), peak=max(rss), bytes_per_packet=bpp,
                     mib_s=change["rate"]*size/2**20,
                     cpu_per_million=change["cpu_seconds"]*1e6/change["received"])
        check(not re.search(r"(?:failed|unknown): [1-9]", logtext(OUT/r["log"])), "Publish errors")

    def subscribe(self, r, qos, rate, clients=100, seconds=6):
        topic = "perf/" + ident(r)
        n = round(seconds*rate/clients)
        r.update(qos=qos, clients=clients, target=rate, expected=n*clients)
        args = ["bench", "sub", *self.s.common, "-t", topic, "-q", str(qos),
                "-i", "1", "-c", str(clients), "-v"]
        with producer(self.b.port) as pub, self.cli(r, args) as (proc, _):
            path = OUT/r["log"]
            wait_for(lambda: "All connections subscribed" in logtext(path), proc)
            self.b.wait_live(clients+1, proc)
            fields = [CONNECT, PUBLISH, SENT, "packets.puback.received", "packets.pubcomp.received"]
            before = self.b.metrics(fields)
            cpu, rss = process_stats(proc.pid)
            t = now()
            for i in range(n):
                pace(t, i, rate/clients)
                token = send(pub, topic, b"x"*256, qos)
                if (i+1) % 100 == 0 or i == n-1:
                    confirm(token)
            active = now()-t
            def totals():
                return re.findall(r"Received total: (\d+)", logtext(path))
            deadline = now()+4
            while now()<deadline and (not totals() or int(totals()[-1]) < r["expected"]):
                check(proc.poll() is None, "Subscriber stopped")
                time.sleep(.05)
            cpu_end, rss_end = process_stats(proc.pid)
            after = self.b.metrics(fields)
            diff = {k:after[k]-before[k] for k in fields}
            check(diff[CONNECT] == 0 and diff[PUBLISH] == n, "Unexpected input or reconnect")
            check(self.b.live() == clients+1, "Subscriber connection lost")
            r.update(delivered=diff[SENT], offered_s=r["expected"]/active, rss=max(rss,rss_end),
                     cpu_seconds=cpu_end-cpu, acks=diff[fields[2+qos]] if qos else None)
        seen = totals()
        check(seen, "Missing subscriber summary")
        count = int(seen[-1])
        r.update(count=count, missing=r["expected"]-count, cpu_per_million=(cpu_end-cpu)*1e6/max(count,1),
                 success=count == diff[SENT] == r["expected"] and (not qos or r["acks"] == count))

    @contextmanager
    def reader(self, r, topic, tls=False, relay=None, persistent=False):
        port = relay.port if relay else self.b.tls if tls else self.b.port
        args = ["sub", *common(port, tls, 500 if relay else 0), "-t", topic,
                "-q", "1", "--output-mode", "clean"]
        if persistent:
            args.extend(["-i", f"rc-{time.monotonic_ns()}", "--no-clean", "-se", "60"])
        before = self.b.metrics([SUBACK])[SUBACK]
        with self.cli(r, args, pipe=True) as (proc, _):
            wait_for(lambda: self.b.metrics([SUBACK])[SUBACK] == before+1, proc)
            yield proc, JsonStream(proc.stdout, topic)

    def e2e(self, r, tls=False, n=100):
        """A fresh CLI pub for each sample, with a warm CLI clean-output sub."""
        topic = "perf/" + ident(r)
        exe = BINS/r["edition"]/"mqttx"
        args = [exe, "pub", *common(self.b.tls if tls else self.b.port, tls), "-t", topic, "-q", "1"]
        times, elapsed = [], []
        with self.reader(r, topic, tls) as (_, stream):
            before = self.b.metrics([PUBLISH, ACK, SENT])
            for i in range(n+3):
                payload = str(i).ljust(256, "a")
                start = now()
                proc = subprocess.Popen([*args, "-m", payload], env=self.s.env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    msg, arrival = stream.receive()
                    check(proc.wait(timeout=10) == 0 and msg == payload, "QoS 1 delivery mismatch")
                    if i>=3:
                        elapsed.append(1000*(now()-start))
                        times.append(1000*(arrival-start))
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
            after = self.b.metrics([PUBLISH, ACK, SENT])
            check(all(after[k]-before[k] == n+3 for k in after), "Unexpected one-shot delivery totals")
        r.update(tls=tls, samples_ms=times, exit_ms=elapsed, **quantiles(times))

    def stream(self, r, n=5000, rate=1000):
        """End-to-end clean JSON reads, with fixed cadence and sequence validation."""
        topic = "perf/" + ident(r)
        times = []
        with producer(self.b.port) as pub, self.reader(r, topic) as (proc, stream):
            for _ in range(10):
                confirm(send(pub, topic, "warm"))
                check(stream.receive()[0]=="warm", "Bad warmup message")
            cpu, rss = process_stats(proc.pid)
            started = now()
            for i in range(n):
                pace(started, i, rate)
                payload = str(i).ljust(256,"x")
                stamp = now()
                token = send(pub, topic, payload)
                msg, arrival = stream.receive()
                check(msg == payload, f"Unexpected message at {i}")
                times.append(1000*(arrival-stamp))
            confirm(token)
            elapsed = now()-started
            cpu_end, rss_end = process_stats(proc.pid)
            check(not stream.buf, "Unexpected extra JSON output")
        (OUT/(ident(r)+".json")).write_text(json.dumps(times))
        r.update(target=rate, rate=n/elapsed, count=n, rss=max(rss,rss_end),
                 cpu_per_million=(cpu_end-cpu)*1e6/n, **quantiles(times))

    def reconnect(self, r, cycles=5, persistent=True):
        topic = "perf/"+ident(r)
        recover = []
        r.update(retry_ms=500, cycles=cycles, persistent=persistent, count=0, submitted=0)
        with Relay(self.b.port) as relay, producer(self.b.port) as pub, self.reader(
                r, topic, relay=relay, persistent=persistent) as (proc, stream):
            confirm(send(pub, topic, "warm"))
            check(stream.receive()[0] == "warm", "Missing warmup on persistent session")
            time.sleep(.15)
            initial = self.b.metrics([SENT])
            for i in range(cycles):
                before = self.b.metrics([SUBACK])[SUBACK]
                start = relay.cut()
                if persistent:
                    time.sleep(.08)
                else:
                    while self.b.metrics([SUBACK])[SUBACK] <= before and proc.poll() is None and now()-start < 5:
                        time.sleep(.01)
                    if self.b.metrics([SUBACK])[SUBACK] <= before:
                        r.update(success=False, reason="No new SUBACK after disconnect")
                        break
                payloads = [f"{i}-{j}" for j in range(10 if persistent else 1)]
                for value in payloads:
                    confirm(send(pub, topic, value))
                    r["submitted"] += 1
                if persistent:
                    check(now()-start < .5, "Missed offline publish window")
                    check(self.b.metrics([SENT])[SENT] == initial[SENT]+10*i, "Expected offline buffering")
                try:
                    for j, value in enumerate(payloads):
                        msg, arrival = stream.receive(5)
                        check(msg == value, f"Recovery gap or duplicate, expected {value}")
                        r["count"] += 1
                        if j == 0:
                            recover.append(1000*(arrival-start))
                except (SubscriberExit, TimeoutError) as exc:
                    r.update(success=False, reason=str(exc))
                    break
                time.sleep(.15)
            r.update(delivered=self.b.metrics([SENT])[SENT]-initial[SENT], connections=relay.count,
                     samples_ms=recover, completed=len(recover))
            if r.get("success") is False:
                return
            check(relay.count == cycles+1, "Unexpected number of broker connections")
            check(r["delivered"] == r["count"], "Extra broker delivery")
        r.update(success=True, **quantiles(recover))

    def soak(self, r, seconds=300, window=30):
        """Every slice uses its actual elapsed time and verifies live counts."""
        slices = []
        with self.cli(r, self.s.publish_args(100, 10, 0)) as (proc, _):
            self.b.wait_live(100,proc)
            time.sleep(3)
            a = snapshot(self.b,proc)
            first = a
            points = [a["rss"]]
            for k in range(seconds//window):
                until = a["at"] + window
                while now()<until:
                    time.sleep(max(0, min(1,until-now())))
                    points.append(process_stats(proc.pid)[1])
                b = snapshot(self.b,proc)
                change = delta(a,b)
                check(change["received"]>0 and not change["connects"] and self.b.live()==100, "Unstable soak")
                slices.append(dict(**change, rss=b["rss"]))
                a = b
            total = delta(first,a)
        check(not re.search(r"(?:failed|unknown): [1-9]", logtext(OUT/r["log"])), "Publish errors")
        r.update(**total, windows=slices, rss_start=points[0], rss_end=points[-1], peak=max(points),
                 rss=median(points), low_rate=min(s["rate"] for s in slices),
                 cpu_per_million=total["cpu_seconds"]*1e6/total["received"], target=10000)

    def run(self, fresh_suite):
        for i, (name, method, args) in enumerate(CASES):
            for pos, ed in enumerate(EDITIONS[::(-1 if i%2 else 1)]):
                row = dict(test=name, edition=ed, pair=1, position=pos+1)
                print("Starting", name, ed, flush=True)
                try:
                    # An empty live gauge does not imply that the previous burst drained.
                    if name in FRESH_BROKER:
                        self.s = fresh_suite()
                        row["fresh_broker"] = True
                    self.b.wait_live(0)
                    getattr(self, method)(row, *args)
                except Exception as exc:
                    row["error"] = type(exc).__name__ + " " + str(exc)[:300]
                self.rows.append(row)
                with (OUT/"scenarios.jsonl").open("a") as fp:
                    print(json.dumps(row), file=fp)
                print(json.dumps({k:v for k,v in row.items() if not isinstance(v,list)}), flush=True)
        with (OUT/"scenarios.csv").open("w", newline="") as fp:
            fields = list(dict.fromkeys(k for row in self.rows for k,v in row.items() if not isinstance(v,list)))
            writer = csv.DictWriter(fp, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(self.rows)
        check(not any("error" in row for row in self.rows), "See incomplete cases in scenarios.jsonl")


CASES = [
    ("e2e_tcp", "e2e", (False, 100)),
    ("e2e_tls", "e2e", (True, 100)),
    ("json_pipe", "stream", (5000, 1000)),
    ("clean_reconnect", "reconnect", (5, False)),
    ("reconnect", "reconnect", (5,)),
    ("fanout_q0_10k", "subscribe", (0, 10000)),
    ("fanout_q0_50k", "subscribe", (0, 50000)),
    ("fanout_q1_10k", "subscribe", (1, 10000)),
    ("fanout_q2_10k", "subscribe", (2, 10000)),
    ("tcp_pub", "publish", (256, 100, 10)),
    ("tls_pub", "publish", (256, 100, 10, True)),
    ("size_1k", "publish", (1024, 10, 1)),
    ("size_10k", "publish", (10*1024, 5, 1)),
    ("size_100k", "publish", (100*1024, 1, 2)),
    ("size_1m", "publish", (1024*1024, 1, 20)),
    ("tcp_1k", "ramp", (1000, 5)),
    ("tls_1k", "ramp", (1000, 5, True)),
    ("burst_1k", "ramp", (1000, 0)),
    ("fast_10k", "ramp", (10000, 1)),
    ("burst_10k", "ramp", (10000, 0)),
    ("soak_q0_10k", "soak", (300, 30)),
]


def main():
    meta = info()
    base = json.loads((OUT/"environment.json").read_text())
    check(meta["run"] == base["run"] and meta["cpu"] == base["cpu"] and
          all(meta["sources"][ed]["sha256"] == base["sources"][ed]["sha256"] for ed in EDITIONS),
          "Harness or executables changed")
    with TemporaryDirectory() as home, ExitStack() as brokers:
        def fresh_suite():
            brokers.close()
            broker = brokers.enter_context(Broker())
            check(broker.image == base["image"], "Broker image changed")
            return Suite(broker, "compare", home)

        suite = fresh_suite()
        (OUT/"scenarios-env.json").write_text(json.dumps(dict(**meta, cases=CASES,
            image=suite.b.image, max_packet="2MB", fresh_per_edition=FRESH_BROKER), indent=2) + "\n")
        Extended(suite).run(fresh_suite)


if __name__ == "__main__":
    main()
