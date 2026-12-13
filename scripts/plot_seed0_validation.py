"""Plot the seed-0 N=256 sweep from its two numeric CSVs."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

RUN = Path("runs/seed0-lora-low-lr")
STYLE = {
    "baseline": ("#254f78", "o"),
    "higher-rank": ("#2679a4", "o"),
    "lower-alpha": ("#a56a16", "^"),
    "higher-lr": ("#a6434d", "D"),
    "r8-a16-lr5e-5": ("#12806e", "s"),
    "r16-a32-lr5e-5": ("#12806e", "s"),
    "r8-a16-lr1e-5": ("#814b8c", "P"),
}


def learning_curve(points, summary, output):
    fig, axes = plt.subplots(
        2, 2, figsize=(10.5, 7.7), layout="constrained", sharex="row", sharey="row"
    )
    for column, rank in enumerate((8, 16)):
        for i, after in enumerate((0, 256)):
            ax = axes[i, column]
            for r in summary:
                if int(r["rank"]) != rank:
                    continue
                name = r["trial"]
                color, marker = STYLE[name]
                series = [p for p in points if p["trial"] == name and int(p["update"]) >= after]
                ax.plot(
                    [int(p["update"]) for p in series],
                    [float(p["validation_loss"]) for p in series],
                    color=color,
                    marker=marker,
                    ms=4,
                    lw=1.5,
                    label=f"α={r['alpha']}, LR={float(r['learning_rate']):.0e}",
                )
                if int(r["best_step"]) >= after:
                    ax.plot(
                        int(r["best_step"]),
                        float(r["best_validation_loss"]),
                        "*",
                        ms=13,
                        color=color,
                        markeredgecolor="white",
                        markeredgewidth=0.55,
                    )
            for step in (256, 512):
                ax.axvline(step, ls="--", lw=0.8, color="#b1bdc4", zorder=0)
            ax.set_xticks(list(range(after, 769, 128)))
            ax.grid(axis="y", color="#dbe2e6", lw=0.65)
            ax.spines[["top", "right"]].set_visible(False)
            if not column:
                ax.set_ylabel("Synthetic MBPP loss (nats/token)")
            if not i:
                ax.set_title(f"Rank {rank}")
                ax.legend(frameon=False, fontsize=8.5, loc="upper right")
            else:
                ax.set_title("Updates 256–768, expanded scale", fontsize=10)
                ax.set_xlabel("Completed Adam updates")
    fig.suptitle(
        "Seed 0 · Three epochs on 256 synthetic MBPP training examples\n"
        "Stars mark the lowest observed loss after training began",
        fontsize=15,
    )
    fig.savefig(output, dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--points", type=Path, default=RUN / "validation-losses.csv")
    parser.add_argument("--summary", type=Path, default=RUN / "summary.csv")
    parser.add_argument("--output", type=Path, default=RUN / "learning-curves.png")
    args = parser.parse_args()
    with args.points.open() as points, args.summary.open() as summary:
        learning_curve(list(csv.DictReader(points)), list(csv.DictReader(summary)), args.output)
    print(args.output)


if __name__ == "__main__":
    main()
