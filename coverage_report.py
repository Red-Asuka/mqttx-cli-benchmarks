"""Render paired scenario results without converting a partial measurement into a win."""
import json
from pathlib import Path
import sys

from summary import EDITIONS


def comparable(rows):
    if len(rows)!=2 or not all(r.get("success", True) and not r.get("error") for r in rows):
        return False
    rates = [r.get("offered_s", r.get("rate")) for r in rows]
    return (not any(v is None for v in rates) and rows[0]["target"] == rows[1]["target"]
            and min(rates) >= .95*rows[0]["target"] and max(rates) <= 1.05*min(rates))


def render(folder):
    rows = [json.loads(line) for line in (folder/"scenarios.jsonl").read_text().splitlines()]
    pairs = {}
    for r in rows:
        bucket = pairs.setdefault(r["test"], {})
        if r["edition"] in bucket:
            raise ValueError("Duplicate scenario")
        bucket[r["edition"]] = r
    lines = ["# Extended comparison", "",
             "Same runner and CLI binaries. MQTT 5 with EMQX 6.3.3. One paired run per workload. "
             "All CPU figures cover only the CLI process. TLS uses the disposable local broker with certificate checks disabled.", ""]
    def pair(name):
        return [pairs.get(name,{}).get(ed, {"error":"missing"}) for ed in EDITIONS]

    def table(heading, header, names, fields):
        lines.extend(["## "+heading,"", "| Scenario | Build | "+header+" |", "|---|---|"+"---:|"*(header.count('|')+1)])
        for name in names:
            samples = pair(name)
            for ed,r in zip(EDITIONS,samples):
                cells = []
                for key,fmt in fields:
                    value = r.get(key)
                    if key == "count" and name == "soak_q0_10k":
                        value = r.get("received")
                    if key=="cpu_per_million" and not comparable(samples):
                        value = None
                    cells.append(format(value,fmt) if value is not None else "—")
                label = ed.title()+(" (incomplete)" if "error" in r else " (failed)" if r.get("success") is False else "")
                lines.append("| "+name+" | "+label+" | "+" | ".join(cells)+" |")
        lines.append("")

    table("Latency", "N | P50 ms | P95 ms | P99 ms",
          ["e2e_tcp","e2e_tls","json_pipe","clean_reconnect","reconnect"],
          [("n",","), ("p50",".3f"), ("p95",".3f"), ("p99",".3f")])
    lines += ["Each fresh QoS 1 pub is timed through the complete JSON object on an already connected sub. "
              "The pipe test uses a connected Paho publisher. Recovery measures the cut through the first delivery, "
              "including the 500 ms reconnect interval. Clean sessions get a probe after SUBACK. Persistent sessions "
              "get ten offline messages per cycle. Five recovery events give only a small sample.", ""]
    table("Disconnects and recovery", "Cuts planned | First deliveries | Published | Broker sent | Read | Exit",
          ["clean_reconnect", "reconnect"],
          [("cycles",""), ("completed",""), ("submitted",""), ("delivered",""), ("count",""), ("exit","")])
    table("Connection ramp", "Target | Interval ms | CONNECT | Ready s | Clients/s | RSS MiB",
          [name for name in pairs if name.startswith(("tcp_1k","tls_1k","fast_","burst_"))],
          [("clients",","), ("interval_ms",""), ("connects",","), ("ready_s",".3f"), ("connects_s",",.1f"), ("rss",".2f")])
    lines += ["Ready time includes process launch and the configured intervals. The CONNECT count on a failed ramp includes attempts. "
              "A burst sets the interval to zero. Only successful ramps receive a rate.", ""]
    table("Benchmark subscriptions", "Expected | Broker sent | CLI counted | Offered/s | CPU s/M | RSS MiB",
          [k for k in pairs if k.startswith("fanout")],
          [("expected",","),("delivered",","),("count",","),("offered_s",",.0f"),("cpu_per_million",".2f"),("rss",".2f")])
    lines += ["Each of 100 clients subscribes to the same topic. Paho input times fanout gives offered rate. "
              "Counts compare the broker and CLI after draining. Aggregate counts cannot prove per-message uniqueness.", ""]
    table("Clean JSON and sustained load", "Target/s | Rate/s | Count | CPU s/M | RSS MiB",
          ["json_pipe","soak_q0_10k"],
          [("target",",.0f"),("rate",",.0f"),("count",","),("cpu_per_million",".2f"),("rss",".2f")])
    table("TLS and payload sizes", "Bytes | Target/s | Ingress/s | MiB/s | CPU s/M | RSS MiB | Host busy %",
          [k for k in pairs if k.startswith("size_") or k.endswith("_pub")],
          [("payload_bytes",","),("target",",.0f"),("rate",",.1f"),("mib_s",".2f"),
           ("cpu_per_million",".2f"),("rss",".2f"),("busy_pct",".1f")])
    lines += ["Payload MiB/s excludes headers. CPU comparisons require both rates to reach 95% of target, "
              "within a 1.05 ratio and with successful count checks. Missing comparisons are shown as a dash.", ""]
    table("Five-minute QoS 0 publishing", "Duration s | Ingress | Slowest 30 s rate | Start MiB | End MiB | Peak MiB",
          ["soak_q0_10k"], [("seconds",".1f"),("received",","),("low_rate",",.0f"),("rss_start",".2f"),
                             ("rss_end",".2f"),("peak",".2f")])
    lines += ["A short stability check cannot establish a long-term memory trend. Each window is in the raw JSONL.", ""]
    issues = [f"- {r['test']} / {r['edition']} — {r.get('error') or r.get('reason', 'target or count check failed')}"
              for r in rows if r.get("error") or r.get("success") is False]
    lines += ["## Incomplete or unsuccessful scenarios", "", *(issues or ["None."]), ""]
    (folder/"scenarios.md").write_text("\n".join(lines))


if __name__ == "__main__":
    render(Path(sys.argv[1]))
