"""Summaries only compare complete pairs. Keep rejected observations in raw data."""
from collections import defaultdict
import math
from statistics import median

EDITIONS = ("node", "rust")


def case_key(r):
    return r["case"], r.get("qos"), r.get("target", r.get("clients", 0))


def aggregate(rows):
    pairs = defaultdict(dict)
    for row in rows:
        if row["case"] == "check":
            continue
        key = case_key(row), row["pair"]
        if row["edition"] in pairs[key]:
            raise ValueError("Duplicate measurement in pair")
        pairs[key][row["edition"]] = row

    grouped = defaultdict(list)
    skipped = []
    for (key, pair), members in pairs.items():
        if set(members) != set(EDITIONS) or any("error" in row for row in members.values()):
            skipped.append([*key, pair])
        else:
            grouped[key].append(members)

    result = []
    for (case, qos, x), batch in grouped.items():
        field = {"version": "ms", "pub": "ms", "idle": "rss_mib", "publish": "rate"}[case]
        entry = dict(case=case, qos=qos, x=x, n=len(batch))
        # Never compare CPU for mismatched actual rates. Apply this to each pair, before aggregating.
        matched = []
        if case == "publish":
            for pair in batch:
                rates = [pair[e]["rate"] for e in EDITIONS]
                if min(rates) >= 0.95 * x and max(rates) <= 1.05 * min(rates):
                    matched.append(pair)
            entry["matched"] = len(matched)
        for ed in EDITIONS:
            values = sorted(pair[ed][field] for pair in batch)
            stats = dict(value=median(values), low=values[0], high=values[-1])
            if case in ("pub", "version"):
                stats["p95"] = values[math.ceil(.95 * len(values)) - 1]
            if case == "publish":
                stats["busy"] = median(pair[ed]["busy_pct"] for pair in batch)
                stats["broker_cores"] = median(pair[ed]["broker_cores"] for pair in batch)
                stats["cpu"] = median(p[ed]["cpu_per_million"] for p in matched) if matched else None
            entry[ed] = stats
        result.append(entry)
    return result, skipped


def cpu_rows(items):
    """Hold the target constant across QoS. Do not replace missing cells with other loads."""
    return [next((r for r in items if r["case"] == "publish" and r["x"] == 10000
                  and r["qos"] == q and r["matched"] and r["matched"] == r["n"]), None)
            for q in range(3)]


def markdown(meta, rows, items, skipped):
    cfg = meta["config"]
    lines = ["# MQTTX CLI benchmarks", "",
             f"{meta['profile'].upper()} · {meta['utc']} · EMQX 6.3.3 on the same Linux host",
             f" · {meta['cpus']} vCPU · {meta['cpu']} · {meta['memory_mib']/1024:.1f} GiB RAM", "",
             f"{cfg['rounds']} planned pair(s) per load · {cfg['warmup']} s warmup · "
             f"{cfg['idle']} s idle · {cfg['publish']} s publish · MQTT 5 · TCP · 256 B · 16 in flight", ""]
    if meta["profile"] == "pilot":
        lines += ["**Short pilot.** Throughput and RSS are single observations per edition and load.", ""]
    if meta["profile"] == "compare":
        lines += ["Three alternating pairs at 50k and 100k QoS 0. Other loads have one pair.", ""]
    lines += ["| Source | Reported version | File size | SHA256 |", "|---|---|---:|---|"]
    for ed, src in meta["sources"].items():
        lines.append(f"| [{ed.title()}]({src['source']}) | {src['version']} | "
                     f"{src['size']/2**20:.2f} MiB | \x60{src['sha256']}\x60 |")
    lines += ["", "## Packet checks", "", "| CLI | QoS | CLI confirmed | PUBLISH | PUBACK | PUBCOMP |",
              "|---|---:|---|---:|---:|---:|"]
    for r in rows:
        if r["case"] == "check":
            lines.append(f"| {r['edition']} | {r['qos']} | {r['cli_confirmed']} | {r['received']} | "
                         f"{r['puback']} | {r['pubcomp']} |")
    lines += ["", "## Command time and idle RSS", "",
              "| Case | Node | Rust | Pairs |", "|---|---:|---:|---:|"]
    for r in items:
        if r["case"] == "idle":
            label = f"{r['x']:,} connections (MiB)"
            values = [f"{r[e]['value']:.2f}" for e in EDITIONS]
        elif r["case"] in ("version", "pub"):
            label = r["case"] + " (median / p95 ms)"
            values = [f"{r[e]['value']:.2f} / {r[e]['p95']:.2f}" for e in EDITIONS]
        else:
            continue
        lines.append(f"| {label} | {values[0]} | {values[1]} | {r['n']} |")
    lines += ["", "## Broker ingress", "",
              "Values show PUBLISH packets per second. CPU seconds per million use matched pairs only. "
              "Host busy includes both processes and VM steal time.", "",
              "| QoS | Target | Node | Rust | Host busy N/R | CPU s/M N/R | Matched / pairs |",
              "|---:|---:|---:|---:|---:|---:|---:|"]
    for r in items:
        if r["case"] == "publish":
            n, s = r["node"], r["rust"]
            cpu = f"{n['cpu']:.2f} / {s['cpu']:.2f}" if r["matched"] else "—"
            lines.append(f"| {r['qos']} | {r['x']:,} | {n['value']:,.0f} | {s['value']:,.0f} | "
                         f"{n['busy']:.1f}% / {s['busy']:.1f}% | {cpu} | {r['matched']} / {r['n']} |")
    lines += ["", "CPU matching requires both rates ≥95% of target and a ratio ≤1.05. "
              "The chart fixes the target at 10,000 packets/s. High host load can mask client limits.", "",
              f"Excluded pairs due to errors or missing samples: {len(skipped)}."]
    if skipped:
        lines.append(str(skipped))
    return "\n".join(lines) + "\n"
