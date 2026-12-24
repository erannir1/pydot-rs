"""Generate the README's static speedup figure from measured results."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurements", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = json.loads(args.measurements.read_text(encoding="utf-8"))
    rows = data["results"]

    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "svg.hashsalt": "pydot-rs-operation-speedup",
            "svg.fonttype": "none",
        }
    )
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
    args.output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.output, facecolor=figure.get_facecolor(), metadata={"Date": None})
    plt.close(figure)
    if args.output.suffix.lower() == ".svg":
        svg = args.output.read_text(encoding="utf-8")
        args.output.write_text(
            "\n".join(line.rstrip() for line in svg.splitlines()) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
