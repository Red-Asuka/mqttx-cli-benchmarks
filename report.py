"""Render an overview and four standalone figures from a downloaded artifact."""
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from summary import aggregate, cpu_rows, markdown, EDITIONS

INK, SUB, GRID, PAPER = "#142C40", "#4E6877", "#DAE5E9", "#FAFCFC"
COLORS = {"node": "#00846B", "rust": "#D35A25"}
MARKS = {"node": "o", "rust": "D"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
                     "xtick.color": SUB, "ytick.color": SUB, "axes.labelcolor": SUB,
                     "svg.hashsalt": "mqttx", "svg.fonttype": "path"})


def frame(fig, box, title, sub, bars=False):
    x, y, w, h = box
    inch = 1 / fig.get_figheight()
    fig.text(x, y+h+.45*inch, title, fontsize=13, fontweight="bold")
    fig.text(x, y+h+.18*inch, sub, fontsize=9, color=SUB)
    ax = fig.add_axes(box, facecolor="none")
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6, labelsize=9)
    ax.grid(axis="x" if bars else "y", color=GRID, linewidth=.85)
    return ax


def bars(ax, labels, series):
    maximum = max((v for pair in series for v in pair if v is not None), default=1)
    for i, pair in enumerate(series):
        y = len(series) - 1 - i
        if pair[0] is None:
            ax.text(0, y, "No matched pair", color=SUB, va="center")
            continue
        for ed, dy, value in zip(EDITIONS, [.17, -.17], pair):
            ax.barh(y+dy, value, height=.245, color=COLORS[ed])
            ax.text(value+.018*maximum, y+dy, f"{value:,.2f}", fontsize=9, va="center", weight="bold")
    ax.set_yticks(range(len(labels)), labels[::-1])
    ax.set_ylim(-.52, len(labels)-.48)
    ax.set_xlim(0, maximum*1.34)
    ax.xaxis.set_major_locator(MaxNLocator(4))


def paired_lines(ax, entries, divisor):
    xs = range(len(entries))
    for ed in EDITIONS:
        ys = [e[ed]["value"]/divisor for e in entries]
        lows = [e[ed]["low"]/divisor for e in entries]
        highs = [e[ed]["high"]/divisor for e in entries]
        ax.fill_between(xs, lows, highs, color=COLORS[ed], alpha=.13, linewidth=0)
        ax.plot(xs, ys, linewidth=2.2, color=COLORS[ed], marker=MARKS[ed], ms=6,
                markeredgecolor=PAPER, markeredgewidth=1)
    ax.set_xticks(list(xs), [f"{e['x']/1000:g}k" if e["x"] >= 1000 else str(e["x"]) for e in entries])
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.set_ylim(bottom=0)
    ax.margins(x=.048)


def startup(fig, box, items):
    ax = frame(fig, box, "Command time", "Median ms  /  lower is better", True)
    data = [next(r for r in items if r["case"] == case) for case in ("version", "pub")]
    bars(ax, ["--version", "Pub QoS 1"], [[r[ed]["value"] for ed in EDITIONS] for r in data])


def memory(fig, box, items):
    ax = frame(fig, box, "Idle memory", "RSS (MiB) by connected clients")
    data = [r for r in items if r["case"] == "idle"]
    paired_lines(ax, data, 1)
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))


def cpu(fig, box, items):
    ax = frame(fig, box, "CLI CPU time", "CPU s / million  ·  10k target/s  ·  lower is better", True)
    bars(ax, ["QoS 0", "QoS 1", "QoS 2"],
         [[r[ed]["cpu"] for ed in EDITIONS] if r else [None, None] for r in cpu_rows(items)])


def throughput(fig, boxes, items):
    loads = [r for r in items if r["case"] == "publish"]
    top = max([r[ed]["high"] / 1000 for r in loads for ed in EDITIONS] + [1])
    for q, box in enumerate(boxes):
        data = [r for r in loads if r["qos"] == q]
        ax = frame(fig, box, f"Publish  /  QoS {q}", "Broker ingress (k/s) by target rate")
        paired_lines(ax, data, 1000)
        # The reference is clipped at the common scale so high targets don't flatten the curves.
        ax.plot(range(len(data)), [r["x"]/1000 for r in data], color="#8499A2", lw=1.5,
                linestyle=(0, (4, 3)), zorder=1)
        ax.set_ylim(0, top*1.18)


def draw(folder, meta, items, kind):
    overview = kind == "overview"
    wide = kind in ("overview", "throughput")
    fig = plt.figure(figsize=(15.4 if wide else 8.6, 9.4 if overview else 5.7), facecolor=PAPER)
    src = meta["sources"]
    labels = [(ed.title() + "  " + src[ed]["version"].replace("mqttx ", "")) for ed in EDITIONS]
    handles = [Line2D([], [], color=COLORS[ed], lw=2.4, marker=MARKS[ed], label=labels[i])
               for i, ed in enumerate(EDITIONS)]
    if wide:
        handles.append(Line2D([], [], color="#8499A2", lw=1.5, ls="--", label="Target"))
    left = .05 if wide else .065
    fig.text(left, .94 if overview else .91, "MQTTX  /  CLI BENCHMARKS", fontsize=15, weight="bold")
    fig.text(1-left, .94 if overview else .91, meta["profile"].upper() + "    •    LINUX  x64",
             ha="right", fontsize=11, color=SUB, weight="bold")
    fig.legend(handles=handles, loc="center left", bbox_to_anchor=(left, .893 if overview else .83),
               ncol=3, borderaxespad=0, frameon=False, handlelength=2.3, fontsize=10)
    if wide:
        xs = [.074, .402, .73]
        if overview:
            for plot, x in zip((startup, memory, cpu), xs):
                plot(fig, (x, .548, .235, .226), items)
        throughput(fig, [(x, .138 if overview else .19, .235, .236 if overview else .454) for x in xs], items)
    else:
        {"startup": startup, "memory": memory, "cpu": cpu}[kind](fig, (.143, .19, .78, .454), items)
    cfg = meta["config"]
    rounds = f"{cfg['rounds']} load pair" + ("s" if cfg['rounds'] > 1 else "")
    if 'high_qos0_rounds' in cfg:
        rounds = f"{cfg['rounds']} pair ({cfg['high_qos0_rounds']} for QoS 0 at 50k/100k)"
    note = (f"EMQX 6.3.3  /  same host  ·  {meta['cpus']} vCPU  ·  {rounds}"
            f"  ·  {cfg['idle']} s idle  ·  {cfg['publish']} s publish")
    fig.text(left, .045 if overview else .054, note, color=SUB, fontsize=9)
    if wide:
        fig.text(1-left, .045 if overview else .054, "MQTT 5  /  TCP  ·  256 B  ·  discrete load steps",
                 ha="right", color=SUB, fontsize=9)
    for ext in ("png", "svg"):
        fig.savefig(folder / f"{kind}.{ext}", dpi=160)
    plt.close(fig)


def render(folder):
    meta = json.loads((folder / "environment.json").read_text())
    rows = [json.loads(s) for s in (folder / "samples.jsonl").read_text().splitlines()]
    items, skipped = aggregate(rows)
    (folder / "summary.json").write_text(json.dumps(dict(items=items, skipped=skipped), indent=2) + "\n")
    (folder / "summary.md").write_text(markdown(meta, rows, items, skipped))
    if {r["case"] for r in items} == {"version", "pub", "idle", "publish"}:
        for kind in ("overview", "startup", "memory", "throughput", "cpu"):
            draw(folder, meta, items, kind)


if __name__ == "__main__":
    render(Path(sys.argv[1]))
