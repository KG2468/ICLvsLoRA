"""Audit and package the completed three-epoch seed-0 LoRA sweep."""

from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import extend_seed0_lora_sweep as sweep
import matplotlib as mpl
import numpy as np
import seed0_lora_sweep as one
from safetensors import safe_open

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

STYLES = {
    "baseline": ("Baseline", "#1d638d", "o"),
    "higher-rank": ("Higher rank", "#ba671b", "s"),
    "lower-alpha": ("Lower alpha", "#25816c", "^"),
    "higher-lr": ("Higher LR", "#a34754", "D"),
}


def csv_rows(path):
    with path.open() as handle:
        return list(csv.DictReader(handle))


def archive_scores(out):
    result = []
    for condition in ("icl", "lora"):
        for benchmark in ("humaneval_synthetic", "humaneval_python"):
            filename = one.ARCHIVE / "splits" / f"{condition}-n256-{benchmark}.jsonl"
            with filename.open() as handle:
                rows = [json.loads(s) for s in handle]
            for label, group in (("0", [r for r in rows if r["seed"] == 0]), ("0/1/2", rows)):
                assert len(group) == len({(r["seed"], r["task_id"]) for r in group})
                assert len(group) == (164 if label == "0" else 492)
                correct = sum(r["passed"] for r in group)
                result.append(
                    {
                        "source": "main study",
                        "condition": condition,
                        "n": 256,
                        "epochs": 3 if condition == "lora" else "",
                        "seeds": label,
                        "benchmark": benchmark,
                        "scoring": "strict",
                        "correct": correct,
                        "total": len(group),
                        "pass_at_1": correct / len(group),
                    }
                )
    with (out / "main-study-HumanEval-reference.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=result[0])
        writer.writeheader()
        writer.writerows(result)
    return {(r["condition"], r["benchmark"]): r for r in result if r["seeds"] == "0"}


def audit(out, summary):
    manifest = one.read(out / "manifest.json")
    assert one.sha(Path(sweep.__file__)) == manifest["runner_sha256"]
    assert one.sha(Path(one.__file__)) == manifest["one_epoch_runner_sha256"]
    original = {
        r["iteration"]: r["trained_tokens"]
        for r in one.read_jsonl(one.PAPER / "loss.jsonl")
        if r["kind"] == "train"
    }
    for split in ("train", "valid"):
        assert one.sha(out / "inputs" / f"{split}.jsonl") == one.sha(one.PAPER / f"{split}.jsonl")
    for name, args in one.TRIALS.items():
        cfg = one.read(out / "configs" / f"{name}.json")
        oldcfg = one.read(sweep.PRIOR / "configs" / f"{name}.json")
        assert all(
            v == oldcfg[k]
            for k, v in cfg.items()
            if k not in ("epochs", "updates", "validation_updates")
        )
        assert (cfg["epochs"], cfg["updates"], cfg["seed"], cfg["n"]) == (3, 768, 0, 256)
        assert (cfg["rank"], cfg["alpha"], cfg["learning_rate"]) == args
        path = out / name
        data = one.read_jsonl(path / "loss.jsonl")
        train = [r for r in data if r["kind"] == "train"]
        vals = [r for r in data if r["kind"] == "validation"]
        assert [r["step"] for r in train] == list(range(1, 769))
        assert [r["step"] for r in vals] == list(range(0, 769, 64))
        assert all(math.isfinite(r["train_loss"]) for r in train)
        assert all(math.isfinite(r["validation_loss"]) and r["tokens"] == 1295 for r in vals)
        assert all(train[k - 1]["trained_tokens"] == v for k, v in original.items())
        assert train[-1]["trained_tokens"] == 49887
        best = min(vals[1:], key=lambda r: r["validation_loss"])
        assert int(summary[name]["best_step"]) == best["step"]
        assert float(summary[name]["best_validation_loss"]) == best["validation_loss"]
        checks = one.read(path / "reload.json")
        for key, point in (("best", best), ("final", vals[-1])):
            weights = path / key / "adapters.safetensors"
            assert one.sha(weights) == checks[key]["sha256"]
            assert (checks[key]["step"], checks[key]["validation_loss"]) == (
                point["step"],
                point["validation_loss"],
            )
            assert math.isclose(
                checks[key]["reloaded_validation_loss"],
                point["validation_loss"],
                rel_tol=1e-5,
                abs_tol=1e-6,
            )
            with safe_open(str(weights), framework="numpy") as f:
                keys = f.keys()
                assert len(keys) == 248
                for k in keys:
                    t = f.get_tensor(k)
                    assert (
                        t.shape[1 if k.endswith(".lora_a") else 0] == cfg["rank"]
                        and np.isfinite(t).all()
                    )
        replay = one.read(path / "epoch1-replay.json")
        previous = one.read_jsonl(sweep.PRIOR / name / "loss.jsonl")
        first_epoch = [r for r in data if r["step"] <= cfg["n"]]
        assert [(r["kind"], r["step"]) for r in first_epoch] == [
            (r["kind"], r["step"]) for r in previous
        ]
        for kind, metric in (("train", "train_loss"), ("validation", "validation_loss")):
            difference = max(
                abs(a[metric] - b[metric])
                for a, b in zip(first_epoch, previous)
                if a["kind"] == kind
            )
            assert difference == replay["max_abs_loss_difference"][kind] and difference <= 1e-5
        prior_sha = one.read(sweep.PRIOR / name / "final/checkpoint.json")["sha256"]
        assert replay["one_epoch_sha256"] == prior_sha
        assert replay["identical_adapter"] == (replay["replayed_sha256"] == prior_sha)
        if name != "baseline":
            assert (out / "baseline/reload.json").stat().st_mtime_ns < (
                path / "backend.json"
            ).stat().st_mtime_ns


def curves(ax, points, summary, after=0, stars=True):
    for name, (label, color, marker) in STYLES.items():
        series = [r for r in points if r["trial"] == name and int(r["update"]) >= after]
        ax.plot(
            [int(r["update"]) for r in series],
            [float(r["validation_loss"]) for r in series],
            label=label,
            color=color,
            marker=marker,
            markersize=4,
            linewidth=1.6,
        )
        chosen = summary[name]
        if stars and int(chosen["best_step"]) >= after:
            ax.plot(
                int(chosen["best_step"]),
                float(chosen["best_validation_loss"]),
                "*",
                color=color,
                markersize=10,
                markeredgecolor="white",
                markeredgewidth=0.4,
            )
    for boundary in (256, 512):
        if boundary >= after:
            ax.axvline(boundary, color="#bcc8ce", linewidth=0.7, linestyle="--", zorder=0)
    ax.set_axisbelow(True)
    ax.grid(axis="y", linewidth=0.7, color="#e0e6e9")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#acbcc4")
    ax.set_xticks(range(after, 769, 128))
    ax.set_xlabel("Completed Adam updates")


def make_figures(out, points, summary, reference, archived_loss):
    mpl.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "font.size": 10})
    fig, (full, detail) = plt.subplots(1, 2, figsize=(10.4, 5.2), layout="constrained")
    curves(full, points, summary)
    curves(detail, points, summary, after=256)
    full.set(title="Full training run", ylabel="Held-out synthetic MBPP loss (nats/token)")
    detail.set(title="Updates 256–768, expanded scale")
    fig.suptitle("Qwen3.5-2B FP16 · Seed 0 · Three epochs on 256 MBPP examples")
    handles, _ = full.get_legend_handles_labels()
    labels = [
        f"{STYLES[name][0]} (r={r['rank']}, α={r['alpha']}, LR={float(r['learning_rate']):.0e})"
        for name, r in summary.items()
    ]
    fig.legend(
        handles,
        labels,
        loc="outside lower center",
        ncols=2,
        frameon=False,
        fontsize=9,
        title="Stars mark each trial’s lowest measured loss after training began",
        title_fontsize=9,
    )
    fig.savefig(out / "learning-curves.png", dpi=180)
    plt.close(fig)

    best_name = min(summary, key=lambda n: float(summary[n]["best_validation_loss"]))
    final_name = min(summary, key=lambda n: float(summary[n]["final_validation_loss"]))
    winner = summary[best_name]
    fig = plt.figure(figsize=(8.5, 11), facecolor="white")
    left, right = 0.08, 0.935

    def label(x, y, text, size=10, bold=False, color="#192f3e", **kw):
        fig.text(
            x,
            y,
            text,
            va="center",
            fontsize=size,
            weight="bold" if bold else "normal",
            color=color,
            **kw,
        )

    def rule(y):
        fig.add_artist(
            Line2D([left, right], [y, y], transform=fig.transFigure, color="#d3dce1", linewidth=0.8)
        )

    label(left, 0.945, "Three-epoch LoRA sweep", 26, True)
    label(
        left,
        0.907,
        "Qwen3.5-2B FP16  ·  Seed 0  ·  256 synthetic MBPP training examples",
        11,
        color="#506673",
    )
    rule(0.883)
    label(
        left,
        0.851,
        f"The lowest held-out loss was {float(winner['best_validation_loss']):.5f} nats/token at update {winner['best_step']}.",
        13.8,
        True,
    )
    label(
        left,
        0.82,
        f"Selected setting  ·  rank {winner['rank']}, alpha {winner['alpha']}, LR {float(winner['learning_rate']):g}.",
        10.1,
    )
    label(
        left,
        0.796,
        f"At update 768, {STYLES[final_name][0].lower()} had the lowest epoch-end loss ({float(summary[final_name]['final_validation_loss']):.5f}).",
        10.1,
    )
    ax = fig.add_axes([0.15, 0.513, 0.77, 0.232])
    curves(ax, points, summary)
    ax.set_ylabel("Validation loss (nats/token)")
    ax.tick_params(labelsize=8)
    ax.legend(ncols=2, loc="upper right", frameon=False, fontsize=8)
    xs = [left + 0.008, 0.249, 0.312, 0.400, 0.508, 0.615, 0.722, 0.833, right - 0.008]
    header = [
        "Trial",
        "Rank",
        "Alpha",
        "LR",
        "Epoch 1",
        "Epoch 2",
        "Epoch 3",
        "Best loss",
        "Best step",
    ]
    for i, (x, s) in enumerate(zip(xs, header)):
        label(x, 0.434, s, 8.8, True, ha="left" if i == 0 else "right")
    rule(0.42)
    for i, (name, r) in enumerate(summary.items()):
        values = [
            STYLES[name][0],
            r["rank"],
            r["alpha"],
            f"{float(r['learning_rate']):g}",
            f"{float(r['epoch1_loss']):.5f}",
            f"{float(r['epoch2_loss']):.5f}",
            f"{float(r['final_validation_loss']):.5f}",
            f"{float(r['best_validation_loss']):.5f}",
            r["best_step"],
        ]
        for j, (x, s) in enumerate(zip(xs, values)):
            label(x, 0.403 - 0.029 * i, s, 9.3, name == best_name, ha="left" if j == 0 else "right")
    rule(0.297)
    label(
        left,
        0.274,
        "Stars mark each trial’s best trained checkpoint among the 64-update measurements.",
        9.1,
        color="#506673",
    )
    label(left, 0.235, "Protocol and relation to the main experiment", 12, True)
    lo = reference["lora", "humaneval_synthetic"]
    py = reference["lora", "humaneval_python"]
    lines = [
        "The main study trained LoRA for three epochs and pooled seeds 0, 1 and 2 at N = 16, 64 and 256.",
        "This follow-up uses its seed-0 mapping, prompts, 256/16 MBPP split and training order. Adam used",
        "batch size 1 and 124 LoRA targets in the last 16 layers. Each trial ran 768 updates on an M4 Max (MLX).",
        "Validation averages 1,295 targets over 16 held-out solutions. The repo scores assistant code, EOS",
        "and one post-EOS padding target per example. All best and final adapters were reloaded and scored.",
        f"At update 768 the archived baseline scored {archived_loss:.5f} on MBPP. This baseline rerun scored {float(summary['baseline']['final_validation_loss']):.5f}.",
        f"The archived seed-0, N = 256 LoRA run passed {lo['correct']}/{lo['total']} strict synthetic HumanEval tasks and {py['correct']}/{py['total']} ordinary",
        "Python tasks. HumanEval scores for the newly selected checkpoint are pending.",
    ]
    for i, s in enumerate(lines):
        label(
            left, 0.212 - 0.0168 * i - (0.004 if i >= 3 else 0) - (0.004 if i >= 6 else 0), s, 9.1
        )
    rule(0.072)
    commit = one.read(out / "manifest.json")["git_commit"]
    label(
        left,
        0.048,
        "KG2468/ICLvsLoRA  ·  " + commit[:7],
        8.6,
        color="#1d638d",
        url=f"https://github.com/KG2468/ICLvsLoRA/commit/{commit}",
    )
    label(
        right,
        0.048,
        "Selected adapter  ·  " + winner["best_checkpoint"],
        8.6,
        ha="right",
        color="#506673",
    )
    fig.savefig(
        out / "report.pdf", metadata={"Title": "Three-epoch seed-0 LoRA sweep on synthetic MBPP"}
    )
    plt.close(fig)


def main():
    os.chdir(one.ROOT)
    out = sweep.OUTPUT
    summary = {r["trial"]: r for r in csv_rows(out / "summary.csv")}
    points = csv_rows(out / "validation-losses.csv")
    assert list(summary) == list(one.TRIALS) and len(points) == 52
    audit(out, summary)
    reference = archive_scores(out)
    archive = one.read(out / "archived-baseline.json")
    make_figures(out, points, summary, reference, archive["rescored_validation_loss"])
    cfg = one.read(out / "manifest.json")
    replays = {k: one.read(out / k / "epoch1-replay.json") for k in summary}
    notes = [
        "Three-epoch LoRA sweep on synthetic MBPP",
        "",
        f"GitHub revision {cfg['git_commit']}. Qwen3.5-2B FP16. The five model and tokenizer files match the archived seed-0 SHA-256 digests.",
        "All four trials used seed 0 and the archived 256 training and 16 held-out conversations. Each validation is a token-weighted mean over 1,295 scored targets, including the repo's padding target after EOS. Each training epoch scores 16,629 targets.",
        "The optimizer, batch size, training order, module list, dropout, base precision and loss follow the archived seed-0 experiment. The pinned NumPy sampler reproduces all 77 archived cumulative token counts through update 768.",
        "Thirteen validation measurements per trial cover update 0 and every 64 completed updates to 768. The best adapter is the minimum among the 12 positive readings, with ties going to the earliest update. The final adapter is always update 768.",
        "The earlier one-epoch runs saved weights without the Adam moments. Each three-epoch run replayed epoch 1 and then carried Adam's full state forward. Fresh-process validation verified the baseline final and best before the rank-16 trials. Reload results are recorded for all eight adapters.",
        f"The update-256 adapter SHA-256 digests matched the one-epoch runs in {sum(r['identical_adapter'] for r in replays.values())} of 4 trials. Per-trial losses and digests are in epoch1-replay.json.",
        f"MLX {cfg['packages']['mlx']} and MLX-LM {cfg['packages']['mlx-lm']} ran on the Apple M4 Max using the original sweep's Metal command-buffer limits (12 operations and 128 MB). Adapter tensors and optimizer moments use the repo's FP32 setup on the FP16 base.",
        f"The original paper baseline last logged validation before update 768 (step {archive['last_original_log_validation']['iteration']}, loss {archive['last_original_log_validation']['val_loss']:.8f}). Its saved update-768 adapter, rescored on the same 16 examples, gave {archive['rescored_validation_loss']:.8f}. The new baseline at 768 gave {float(summary['baseline']['final_validation_loss']):.8f}. Historical strict HumanEval values in main-study-HumanEval-reference.csv apply to the original evaluated conditions.",
        "The plot and summary use measured MBPP validation loss. HumanEval evaluation of the selected sweep adapter is a separate experiment.",
        "",
        "Paths in this ZIP are relative to the repository root. The package includes the earlier run inputs, configs, hashes and losses needed to replay epoch 1. Download/convert the pinned FP16 model as in the repo and use the locked Python environment.",
        "Local Mac training command\ncaffeinate -s env HF_HUB_OFFLINE=1 MPLCONFIGDIR=.cache/matplotlib .venv/bin/python -u scripts/extend_seed0_lora_sweep.py run",
        "In the workspace, .resume holds training checkpoints including recent Adam state. The bundle contains inference-ready best and final adapter directories.",
    ]
    events = out / "runtime-events.jsonl"
    if events.exists():
        pauses = [
            f"{event['trial']} at update {event['at_completed_update']}"
            for event in one.read_jsonl(events)
            if event["event"].startswith("suspended")
        ]
        if pauses:
            notes.append(
                "Low battery paused GPU work on " + " and ".join(pauses) + ". "
                "The workers resumed in memory on external power. Details are in runtime-events.jsonl."
            )
    (out / "run-notes.txt").write_text("\n\n".join(notes) + "\n")
    files = [
        p
        for p in out.rglob("*")
        if p.is_file() and all(not x.startswith(".") for x in p.relative_to(out).parts)
    ]
    prior = sweep.PRIOR
    files += [
        prior / "manifest.json",
        prior / "summary.csv",
        *sorted((prior / "inputs").glob("*.json*")),
        *sorted((prior / "configs").glob("*.json")),
    ]
    for k in summary:
        files += [prior / k / "loss.jsonl", prior / k / "final/checkpoint.json"]
    files += [Path(one.__file__), Path(sweep.__file__), Path(__file__)]
    dst = one.ROOT.parent / "seed0-lora-n256-3epochs.zip"
    tmp = dst.with_suffix(".partial.zip")
    with ZipFile(tmp, "w", compression=ZIP_DEFLATED, compresslevel=3) as z:
        for p in sorted(files):
            z.write(p, p.resolve().relative_to(one.ROOT))
    with ZipFile(tmp) as z:
        assert len(z.namelist()) == len(files) and z.testzip() is None
        assert sum(n.endswith("/adapters.safetensors") for n in z.namelist()) == 8
        assert z.read(str(out / "report.pdf")) == (out / "report.pdf").read_bytes()
    tmp.replace(dst)
    print((out / "summary.csv").read_text())
    print(
        f"Verified 3,072 updates, 52 validation measurements, 8 adapter directories and {len(files)} ZIP entries."
    )


if __name__ == "__main__":
    main()
