"""Create a Markdown table and four figures from completed benchmark runs."""
import argparse
import json
from pathlib import Path
from statistics import mean

import matplotlib.pyplot as plt


def load(path, mode):
    run = json.loads(path.read_text(encoding="utf8"))
    if run["mode"] != mode or not run["complete"] or not all(r["ok"] for r in run["rows"]):
        raise ValueError(f"Expected a complete {mode} run: {path}")
    return run


def samples(run, metric):
    rows = [r for r in run["rows"] if r["phase"] == "sample" and r["metric"] == metric]
    if len(rows) != run["count"]:
        raise ValueError("Incomplete " + metric)
    return rows


def average(run, metric):
    return mean(r["ms"] for r in samples(run, metric))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("off", "on", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    off, on = load(args.off, "off"), load(args.on, "on")
    if any(off[k] != on[k] for k in ("book", "count", "warmup")) or (
            off["rows"][1]["response"] != on["rows"][1]["response"]):
        raise ValueError("Use matching workloads and initial books")
    args.output.mkdir(exist_ok=False)
    lines = [f"Book {on['book']}, {on['count']} samples per metric after {on['warmup']} warm-ups.",
             "", "| Metric | Mean (ms) |", "|---|---:|"]
    notes = []

    def chart(name, title, values):
        fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
        bars = ax.bar(list(values), list(values.values()), color=["#176585", "#d37828", "#36836c", "#614c89"])
        ax.bar_label(bars, fmt="%.4f", padding=3)
        ax.margins(y=0.2)
        ax.set(title=title, ylabel="Mean latency (ms)", xlabel="Measurement")
        fig.savefig(args.output / (name + ".png"), dpi=160)
        plt.close(fig)
        for label, value in values.items():
            lines.append(f"| {name} / {label} | {value:.5f} |")

    for metric in ("query", "purchase"):
        a, b = average(off, metric), average(on, metric)
        chart(metric, metric.title() + " response time", {"Cache off": a, "Cache on": b})
        notes.append(f"{metric.title()} time reduction with caching = {100*(a-b)/a:.2f}%.")
    chart("lookup", "Cached lookup and first read after release",
          {"Hit": average(on, "hit"), "Miss after release": average(on, "post_release"),
           "Miss after purchase": average(on, "after_purchase")})
    times = {}
    for metric in ("invalidate", "release"):
        times[metric.title()+" RTT"] = average(on, metric)
        times[metric.title()+" handler"] = mean(
            r["response"]["processing_ms"] for r in samples(on, metric))
    chart("consistency", "Consistency protocol without database writes", times)
    total = average(on, "invalidate") + average(on, "release")
    notes.append(f"Mean combined notification round trips = {total:.5f} ms. Handler times are included.")
    notes.append("Negative reductions indicate slower requests. Purchases always reach Order.")
    (args.output / "summary.md").write_text("\n".join(lines+[""]+notes)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
