"""Generate the README's static speedup figure from measured results."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter


def save_figure(figure, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, facecolor=figure.get_facecolor(), metadata={"Date": None})
    plt.close(figure)
    if output.suffix.lower() == ".svg":
        svg = output.read_text(encoding="utf-8")
        output.write_text(
            "\n".join(line.rstrip() for line in svg.splitlines()) + "\n",
            encoding="utf-8",
        )


def simplify_figure(data, output):
    rows = data["results"]
    previous = [row["previous_rust_ms"] for row in rows]
    current = [row["rust_ms"] for row in rows]
    figure, axis = plt.subplots(figsize=(8.9, 3.35), facecolor="#fbfcfe")
    figure.subplots_adjust(left=0.20, right=0.91, bottom=0.22, top=0.68)
    axis.set_facecolor("#fbfcfe")
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#dce3ec", linewidth=0.8)
    axis.set_xlim(0, max(previous + current) * 1.20)
    keys = range(len(rows))
    before = axis.barh([key - 0.16 for key in keys], previous, 0.25, color="#63718a", label="Previous pydot-rs")
    after = axis.barh([key + 0.16 for key in keys], current, 0.25, color="#087f72", label="Native deduplication")
    for bars in (before, after):
        labels = [f"{bar.get_width():.2f}" for bar in bars]
        axis.bar_label(bars, labels=labels, padding=4, fontsize=10, color="#14243b")
    axis.set_yticks(list(keys), [row["graph_type"].capitalize() for row in rows])
    axis.invert_yaxis()
    axis.set_xlabel("DOT serialization time (ms)", color="#4c5f77", labelpad=10)
    axis.tick_params(axis="both", length=0, labelcolor="#243650", labelsize=10)
    for spine in axis.spines.values():
        spine.set_visible(False)
    figure.text(0.048, 0.92, "Simplifying graphs during DOT serialization", fontsize=17, weight="bold", color="#14243b")
    figure.text(0.048, 0.82, f"12,000 edges per graph, 3,000 retained  ·  Median of {data['samples']} runs", fontsize=10, color="#4c5f77")
    axis.legend(loc="lower right", bbox_to_anchor=(1, 1.025), ncol=2, frameon=False, fontsize=9)
    save_figure(figure, output)


def render_many_figure(data, output):
    rows = data["results"]
    separate = [row["times_ms"]["separate"]["median"] for row in rows]
    combined = [row["times_ms"]["combined"]["median"] for row in rows]
    positions = list(range(len(rows)))
    figure, axis = plt.subplots(figsize=(9.8, 4.5), facecolor="#fbfcfe")
    figure.subplots_adjust(left=0.27, right=0.90, bottom=0.20, top=0.73)
    axis.set_facecolor("#fbfcfe")
    axis.set_xscale("log")
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#dce3ec", linewidth=0.8)
    low, high = min(separate + combined) / 1.5, max(separate + combined) * 1.5
    axis.set_xlim(low, high)
    ticks = [5, 10, 20, 50, 100, 200, 500, 1000, 2000]
    axis.set_xticks([tick for tick in ticks if low <= tick <= high])
    axis.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
    axis.minorticks_off()
    axis.hlines(positions, combined, separate, color="#b5c0d0", linewidth=2)
    for values, color, label, offset in (
        (separate, "#63718a", "Two launches", 10),
        (combined, "#087f72", "One launch", -12),
    ):
        axis.scatter(values, positions, s=45, color=color, label=label, zorder=3)
        for position, value in zip(positions, values):
            axis.annotate(
                f"{value:,.1f}", (value, position), xytext=(0, offset),
                textcoords="offset points", ha="center", va="center",
                fontsize=9, color="#14243b",
            )
    axis.set_yticks(positions, [row["file"] for row in rows])
    axis.set_ylim(len(rows) - 0.45, -0.55)
    axis.set_xlabel("Time for both outputs (ms, log scale)", labelpad=10, color="#4c5f77")
    axis.tick_params(axis="both", length=0, labelcolor="#243650", labelsize=10)
    for spine in axis.spines.values():
        spine.set_visible(False)
    figure.text(0.048, 0.93, "Rendering SVG and Plain with Graphviz", fontsize=17, weight="bold", color="#14243b")
    figure.text(0.048, 0.85, f"Identical outputs on five DOT files  ·  Median of {data['samples']} paired runs", fontsize=10, color="#4c5f77")
    axis.legend(loc="lower right", bbox_to_anchor=(1, 1.04), ncol=2, frameon=False, fontsize=9)
    save_figure(figure, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurements", type=Path)
    parser.add_argument("output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--simplify", action="store_true", help="Plot the simplify before-and-after comparison.")
    modes.add_argument("--render-many", action="store_true", help="Plot separate and combined Graphviz renders.")
    args = parser.parse_args()
    data = json.loads(args.measurements.read_text(encoding="utf-8"))

    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "svg.hashsalt": "pydot-rs-operation-speedup",
            "svg.fonttype": "none",
        }
    )
    if args.simplify:
        simplify_figure(data, args.output)
        return
    if args.render_many:
        render_many_figure(data, args.output)
        return

    rows = data["results"]
    height = max(4.1, 1.65 + 0.30 * len(rows))
    figure, axis = plt.subplots(figsize=(10.2, height), facecolor="#fbfcfe")
    figure.subplots_adjust(left=0.32, right=0.91, bottom=0.74 / height, top=1 - 0.90 / height)
    axis.set_facecolor("#fbfcfe")
    axis.set_xscale("log")
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#dce3ec", linewidth=0.8)
    axis.axvline(1, color="#5c6980", linewidth=1)
    axis.minorticks_off()

    ratios = [row["speedup"] for row in rows]
    for pos, ratio in enumerate(ratios):
        ahead = ratio >= 1
        axis.barh(pos, ratio - 1, left=1, height=0.53, color="#087f72" if ahead else "#b65d23")
        axis.annotate(
            f"{ratio:.2f}×",
            xy=(max(1, ratio), pos),
            xytext=(7, 0),
            textcoords="offset points",
            va="center",
            ha="left",
            fontsize=10,
            color="#14243b",
        )

    axis.set_yticks(range(len(rows)), [row["operation"] for row in rows])
    axis.invert_yaxis()
    axis.set_xlim(min(0.75, min(ratios) / 1.65), max(2, max(ratios) * 1.75))
    ticks = [0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]
    low, high = axis.get_xlim()
    axis.set_xticks([tick for tick in ticks if low <= tick <= high])
    axis.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}×"))
    axis.tick_params(axis="both", length=0, labelcolor="#243650", labelsize=10)
    axis.set_xlabel("PyDOT time ÷ pydot-rs time  ·  log scale", color="#4c5f77", labelpad=10)
    for spine in axis.spines.values():
        spine.set_visible(False)

    figure.text(0.045, 1 - 0.27 / height, "PyDOT operations on the Rust backend", fontsize=18, weight="bold", color="#14243b")
    figure.text(
        0.045,
        1 - 0.58 / height,
        f"Median of {data['samples']} paired runs per operation  ·  1× is the PyDOT 4.0.1 baseline",
        fontsize=10,
        color="#4c5f77",
    )
    save_figure(figure, args.output)


if __name__ == "__main__":
    main()
