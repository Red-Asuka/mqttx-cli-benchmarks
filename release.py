"""Paired Linux x64 measurements for the standalone MQTTX CLI release post."""
import json
from tempfile import TemporaryDirectory

from benchmark import BINS, EDITIONS, OUT, PAYLOAD, Suite, check, info
from broker import ACK, CONNECT, PUBLISH, Broker
from scenarios import Extended, common


def commands(suite):
    """Warm each command separately, then alternate which edition runs first."""
    for name in ("version", "help", "pub", "pub-tls"):
        publish = name.startswith("pub")
        if publish:
            tls = name == "pub-tls"
            port = suite.b.tls if tls else suite.b.port
            args = ["pub", *common(port, tls), "-q", "1", "-t", "perf/start", "-m", PAYLOAD]
        else:
            args = ["--" + name]
        suite.b.wait_live(0)
        before = suite.b.metrics()
        for index in range(-5, 50):
            for edition in EDITIONS[::(-1 if index % 2 else 1)]:
                ms, text = suite.oneshot(BINS / edition / "mqttx", args)
                if name == "help":
                    check("pub" in text and "sub" in text, "Missing commands in help")
                if index >= 0:
                    yield dict(case=name, edition=edition, pair=index + 1, ms=ms)
        suite.b.wait_live(0)
        if publish:
            after = suite.b.metrics()
            check(all(after[k] - before[k] == 110 for k in (CONNECT, PUBLISH, ACK)),
                  f"Invalid one-shot totals for {name}")
        print(f"{name}: 55 pairs passed", flush=True)


def sample(suite):
    yield from commands(suite)
    extended = Extended(suite)
    for index in range(3):
        for edition in EDITIONS[::(-1 if index % 2 else 1)]:
            suite.b.wait_live(0)
            row = dict(case="sub-json", test="json", pair=index + 1, edition=edition)
            extended.stream(row)
            suite.b.wait_live(0)
            yield row
        for qos in range(3):
            for interval in (10, 1):
                for edition in EDITIONS[::(-1 if (index + qos + interval) % 2 else 1)]:
                    row = dict(case="publish", edition=edition, pair=index + 1,
                               qos=qos, clients=100, interval_ms=interval, target=100000 // interval)
                    suite.sample(row)
                    yield row


def main():
    OUT.mkdir(exist_ok=False)
    env = info()
    with TemporaryDirectory() as home, Broker() as broker:
        suite = Suite(broker, "pilot", home)
        for edition in EDITIONS:
            _, version = suite.oneshot(BINS / edition / "mqttx", ["--version"])
            env["sources"][edition]["version"] = version.strip().splitlines()[0]
        env.update(image=broker.image, rounds=3, warmup=suite.cfg["warmup"],
                   seconds=suite.cfg["publish"], bytes=len(PAYLOAD))
        (OUT / "environment.json").write_text(json.dumps(env, indent=2) + "\n")
        with (OUT / "release.jsonl").open("w") as fp:
            total = 0
            for row in sample(suite):
                print(json.dumps(row), file=fp, flush=True)
                total += 1
                if "rate" in row:
                    print(row["case"], row["edition"], row["pair"], row.get("qos"),
                          round(row["rate"]), flush=True)
            check(total == 442, f"Expected 442 observations, got {total}")


if __name__ == "__main__":
    main()
