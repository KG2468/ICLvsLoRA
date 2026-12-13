"""Plot the measured low-rate sweep and package its validation and HumanEval results."""

from __future__ import annotations

import argparse
import csv
import fcntl
import json
import os
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import extend_seed0_lora_sweep as sweep
import low_lr_seed0 as follow
import matplotlib as mpl
import seed0_lora_sweep as one

mpl.use("Agg")
import matplotlib.pyplot as plt

OUT = follow.OUT
EVAL = OUT / "evaluation"
STYLE = {
    "baseline": ("#254f78", "o"),
    "higher-rank": ("#2679a4", "o"),
    "lower-alpha": ("#a56a16", "^"),
    "higher-lr": ("#a6434d", "D"),
    follow.FIRST: ("#12806e", "s"),
    follow.SECOND: ("#12806e", "s"),
    follow.OPTIONAL: ("#814b8c", "P"),
}


def csv_rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def points_so_far():
    result = []
    for base, names in ((follow.PREVIOUS, one.TRIALS), (OUT, follow.TRIALS)):
        for n in names:
            p = base / n / "loss.jsonl"
            if not p.exists():
                continue
            cfg = one.read(base / "configs" / f"{n}.json")
            with p.open() as f:
                for line in f:
                    if not line.endswith("\n"):
                        continue
                    r = json.loads(line)
                    if r["kind"] == "validation":
                        result.append(
                            {
                                "trial": n,
                                "rank": cfg["rank"],
                                "alpha": cfg["alpha"],
                                "learning_rate": cfg["learning_rate"],
                                "update": r["step"],
                                "validation_loss": r["validation_loss"],
                                "validation_examples": 16,
                                "scored_targets": r["tokens"],
                            }
                        )
    return result


def learning_curve(points, summary):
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
    fig.savefig(OUT / "learning-curves.png", dpi=180)
    plt.close(fig)


def report(summary, selected, complete):
    fig = plt.figure(figsize=(8.5, 11))
    ink = "#173342"
    muted = "#46606c"

    def label(y, s, size=10, bold=False, color=ink, x=0.075, **kwargs):
        fig.text(x, y, s, fontsize=size, color=color, weight="bold" if bold else "normal", **kwargs)

    def table(y, height, headers, body, widths, bold_rows=()):
        ax = fig.add_axes([0.073, y, 0.854, height])
        ax.axis("off")
        tb = ax.table(
            cellText=body,
            colLabels=headers,
            colWidths=widths,
            bbox=[0, 0, 1, 1],
            cellLoc="right",
            colLoc="right",
        )
        tb.auto_set_font_size(False)
        tb.set_fontsize(9)
        for (i, j), cell in tb.get_celld().items():
            cell.set_linewidth(0)
            if i == 0:
                cell.set_facecolor("#e5edef")
            if i == 0 or i in bold_rows:
                cell.set_text_props(weight="bold")
            if j == 0:
                cell.get_text().set_ha("left")

    label(0.94, "Lower learning rates on synthetic MBPP", 24, True)
    label(
        0.906,
        "Qwen3.5-2B FP16  ·  Seed 0  ·  256 training examples  ·  16 validation examples",
        10,
        color=muted,
    )
    label(
        0.848,
        f"The lowest validation loss was {selected['best_validation_loss']:.5f} nats/token at update {selected['best_step']}.",
        13,
        True,
    )
    label(
        0.816,
        f"Selected adapter  ·  Rank {selected['rank']}, alpha {selected['alpha']}, LR {selected['learning_rate']:.0e}.",
        10.2,
    )
    endpoint = min(summary, key=lambda r: float(r["final_validation_loss"]))
    label(
        0.793,
        f"At update 768, rank {endpoint['rank']}, alpha {endpoint['alpha']}, LR {float(endpoint['learning_rate']):.0e} had the lowest loss ({float(endpoint['final_validation_loss']):.5f}).",
        10,
    )
    label(0.766, "Validation loss by training checkpoint", 13, True)
    body = []
    chosen = []
    for i, r in enumerate(summary, 1):
        lr = float(r["learning_rate"])
        body.append(
            [
                r["rank"],
                r["alpha"],
                f"{lr:.0e}",
                f"{float(r['epoch1_loss']):.5f}",
                f"{float(r['epoch2_loss']):.5f}",
                f"{float(r['final_validation_loss']):.5f}",
                f"{float(r['best_validation_loss']):.5f}",
                r["best_step"],
            ]
        )
        if r["trial"] == selected["trial"]:
            chosen.append(i)
    table(
        0.535,
        0.202,
        ["Rank", "Alpha", "LR", "Epoch 1", "Epoch 2", "Epoch 3", "Best loss", "Best step"],
        body,
        [0.081, 0.080, 0.126, 0.139, 0.142, 0.142, 0.15, 0.14],
        chosen,
    )
    decision = one.read(OUT / "conditional-trial.json")
    label(
        0.501,
        "All settings used Adam, batch size 1, and 124 LoRA targets across the last 16 layers.",
        9.3,
    )
    label(
        0.478,
        "Each loss averages 1,295 scored targets with the repository’s prompt mask. Validation ran every 64 updates.",
        9,
    )
    optional = (
        "The rank-8 result triggered the additional 1e-5 trial."
        if decision["run"]
        else "The rank-8 result did not meet the prespecified condition for an additional 1e-5 trial."
    )
    label(0.453, optional, 9.2)
    label(0.399, "HumanEval pass@1", 13, True)
    if complete:
        comp = csv_rows(EVAL / "main-study-comparison.csv")
        body = []
        names = {
            "selected LoRA": "Selected checkpoint",
            "archived lora": "Archived LoRA, 3 epochs",
            "archived icl": "Archived persistent ICL",
            "archived base": "Archived base model",
        }
        for key, title in names.items():
            row = [title]
            for b in ("humaneval_synthetic", "humaneval_python"):
                r = next(x for x in comp if x["condition"] == key and x["benchmark"] == b)
                row.append(f"{r['passed']}/{r['tasks']} ({float(r['pass_at_1']):.1%})")
            body.append(row)
        table(
            0.224,
            0.148,
            ["Seed-0 condition", "Strict synthetic", "Ordinary Python"],
            body,
            [0.44, 0.28, 0.28],
            [1],
        )
        label(
            0.193,
            "Every condition uses the same 164 tasks and generation seeds per benchmark. Archived ICL and LoRA use N = 256.",
            8.6,
        )
        label(
            0.172,
            "The archived LoRA result uses rank 8, alpha 16, LR 1e-4 and the adapter saved at update 768.",
            8.6,
        )
    else:
        progress = []
        log = EVAL / "results.jsonl"
        if log.exists():
            with log.open() as stream:
                progress = [json.loads(line) for line in stream if line.endswith("\n")]
        for i, (benchmark, title) in enumerate(
            (("humaneval_synthetic", "Strict synthetic"), ("humaneval_python", "Ordinary Python"))
        ):
            rows = [r for r in progress if r["benchmark"] == benchmark]
            assert len({r["task_id"] for r in rows}) == len(rows)
            assert all(r["checkpoint_sha256"] == selected["best_sha256"] for r in rows)
            if len(rows) == 164:
                passed = sum(r["passed"] for r in rows)
                status = f"{passed}/164 tasks passed ({passed / 164:.1%})."
            else:
                status = "Evaluation pending."
            label(0.351 - 0.029 * i, f"{title}  ·  {status}", 10.2)
    label(0.15, "Evaluation protocol", 10.5, True)
    label(
        0.125,
        "The original prompts and test files match the main study. First turns enable thinking with a 2,048-token limit.",
        8.9,
    )
    label(
        0.103,
        "Length-limited first turns receive the repo’s 750-token code-only follow-up. Both benchmarks use its sandboxed tests.",
        8.7,
    )
    label(
        0.074,
        "MBPP validation alone determined the checkpoint. Training and generation used MLX/Metal on the Apple M4 Max.",
        8.7,
    )
    label(
        0.038,
        "KG2468/ICLvsLoRA  ·  " + one.read(OUT / "manifest.json")["git_commit"][:7],
        8.6,
        color=muted,
    )
    tmp = OUT / ".report-writing.pdf"
    fig.savefig(tmp, metadata={"Title": "Lower learning rates on synthetic MBPP"})
    plt.close(fig)
    tmp.replace(OUT / "report.pdf")


def bundle(summary):
    keep = {
        p
        for p in OUT.rglob("*")
        if p.is_file() and all(not k.startswith(".") for k in p.relative_to(OUT).parts)
    }
    # Include every compared checkpoint without copying the base model or Adam states.
    for n in one.TRIALS:
        folder = follow.PREVIOUS / n
        keep.update(
            folder / p for p in ("loss.jsonl", "backend.json", "reload.json", "epoch1-replay.json")
        )
        keep.add(follow.PREVIOUS / "configs" / f"{n}.json")
        for role in ("best", "final"):
            keep.update((folder / role).glob("*"))
    keep.update((follow.PREVIOUS / "inputs").glob("*.json*"))
    keep.update(
        {
            follow.PREVIOUS / "manifest.json",
            follow.PREVIOUS / "validation-losses.csv",
            follow.PREVIOUS / "summary.csv",
            Path(one.__file__),
            Path(sweep.__file__),
            Path(follow.__file__),
            Path(__file__),
            Path("scripts/score_seed0_selected.py"),
        }
    )
    dst = one.ROOT.parent / "seed0-lora-low-lr-and-humaneval.zip"
    temp = dst.with_suffix(".partial.zip")
    with ZipFile(temp, "w", compression=ZIP_DEFLATED, compresslevel=3) as z:
        for p in sorted(keep):
            z.write(p, p.resolve().relative_to(one.ROOT))
    with ZipFile(temp) as z:
        assert z.testzip() is None and len(z.namelist()) == len(keep)
        assert sum(n.endswith("/adapters.safetensors") for n in z.namelist()) == 2 * len(summary)
        for f in (
            "report.pdf",
            "validation-losses.csv",
            "evaluation/scores.csv",
            "evaluation/results.jsonl",
        ):
            assert z.read(str(OUT / f)) == (OUT / f).read_bytes()
    temp.replace(dst)
    print("Verified full archive", dst, dst.stat().st_size, flush=True)


def create(complete):
    summary = csv_rows(OUT / "summary.csv")
    points = csv_rows(OUT / "validation-losses.csv")
    selected = one.read(OUT / "selected-checkpoint.json")
    assert (
        min(summary, key=lambda r: float(r["best_validation_loss"]))["trial"] == selected["trial"]
    )
    assert len(points) == len(summary) * 13
    for name in follow.TRIALS:
        if not (OUT / name / "reload.json").exists():
            continue
        log = one.read_jsonl(OUT / name / "loss.jsonl")
        old = one.read_jsonl(follow.PREVIOUS / follow.TRIALS[name][0] / "loss.jsonl")
        assert [(r["kind"], r["step"], r["trained_tokens"]) for r in log] == [
            (r["kind"], r["step"], r["trained_tokens"]) for r in old
        ]
        assert one.read(OUT / name / "trained.json")["final_trained_tokens"] == 49887
    mpl.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "font.size": 10})
    learning_curve(points, summary)
    if complete:
        final = one.read(EVAL / "complete.json")
        assert final["adapter_sha256"] == selected["best_sha256"] and final["rows"] == 328
        assert final["results_sha256"] == one.sha(EVAL / "results.jsonl")
        assert sum(int(r["tasks"]) for r in csv_rows(EVAL / "scores.csv")) == 328
    report(summary, selected, complete)
    manifest = one.read(OUT / "manifest.json")
    notes = [
        "Seed-0 lower-learning-rate follow-up",
        f"Current upstream revision {manifest['git_commit']}. Qwen3.5-2B FP16 with Adam, batch size 1, and the original target modules in the last 16 layers. MLX/Metal ran on the Apple M4 Max.",
        "Each new rank-8 or rank-16 run used exactly the previous same-rank configuration with a lower constant learning rate. All started from the same base. Absolute updates, cumulative target counts, MBPP splits, prompts and keyword mapping were checked against the earlier runs.",
        "All training runs used 768 updates. Validation was measured at 0 and every 64 updates on 16 fixed held-out examples. The repo averages over 1,295 scored assistant, EOS and post-EOS padding targets. The best trained checkpoint and final checkpoint were saved and reloaded for each new run.",
        manifest["conditional_rule"],
        "The 1e-5 trial was "
        + ("included." if one.read(OUT / "conditional-trial.json")["run"] else "not triggered."),
        f"Selected {selected['trial']} at update {selected['best_step']} using MBPP validation loss alone. SHA-256 {selected['best_sha256']}.",
        "Metal command buffers were limited to 12 operations and 128 MB. GPU training could pause on critical battery and resume in memory. Full recovery checkpoints include Adam and MLX random state. Power events are in runtime-events.jsonl when present.",
        "The evaluation covers the same 164 official HumanEval tasks in both languages. The input file, every prompt and every per-task generation seed match the archived seed-0 condition. The main study used an M3 Max for these archived generations. The follow-up uses an M4 Max, the same two-worker decode protocol, thinking on for first turns and the stock code-only follow-up after length-limited first turns.",
        "Full-precision numeric results are in validation-losses.csv and summary.csv. The evaluation directory contains task-level output and aggregate scores when complete.",
    ]
    recovery = EVAL / "recovery.jsonl"
    if recovery.exists():
        for event in one.read_jsonl(recovery):
            committed = sum(event["durably_committed_at_restart"].values())
            notes.append(
                f"HumanEval resumed after {event['exception']} with {committed} distinct results already saved. "
                "The evaluation manifest, per-task seeds, selected adapter and sandboxed scoring protocol were revalidated."
            )
    (OUT / "run-notes.txt").write_text("\n\n".join(notes) + "\n")
    if complete:
        bundle(summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["wait", "training", "complete"], nargs="?", default="wait"
    )
    action = parser.parse_args().action
    os.chdir(one.ROOT)
    if action != "wait":
        create(action == "complete")
        return
    last = None
    with (OUT / ".lock").open() as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                break
            points = points_so_far()
            versions = [(r["trial"], r["update"], r["validation_loss"]) for r in points]
            if last != versions and not (OUT / "selected-checkpoint.json").exists():
                live = OUT / ".validation-live.csv"
                follow.write_csv(live, points)
                if not (OUT / "selected-checkpoint.json").exists():
                    live.replace(OUT / "validation-losses.csv")
                last = versions
            time.sleep(15)
    if not (OUT / "selected-checkpoint.json").exists():
        raise RuntimeError("Training ended before selection")
    create(False)
    while not (EVAL / "complete.json").exists():
        time.sleep(15)
    create(True)


if __name__ == "__main__":
    main()
