"""Verify completed seed-0 runs and export compact, plot-ready tables."""

import argparse
import csv
import json
from pathlib import Path

from seed0_assets import sha256

BENCHMARKS = ("humaneval_synthetic", "humaneval_python")


def read(path):
    return json.loads(path.read_text())


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def write_csv(path, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def training_tables(runs):
    low = runs / "seed0-lora-low-lr"
    extended = runs / "seed0-lora-n256-3epochs"
    with (low / "summary.csv").open() as source:
        trials = list(csv.DictReader(source))
    summaries, curves = [], []
    for trial in trials:
        name = trial["trial"]
        root = extended if (extended / name).is_dir() else low
        cfg = read(root / "configs" / f"{name}.json")
        folder = root / name
        values = [r for r in read_rows(folder / "loss.jsonl") if r["kind"] == "validation"]
        assert [v["step"] for v in values] == cfg["validation_updates"] == list(range(0, 769, 64))
        assert (cfg["n"], cfg["seed"], cfg["epochs"]) == (256, 0, 3)
        assert all(v["tokens"] == 1295 for v in values)
        best = min(values[1:], key=lambda v: v["validation_loss"])
        checks = read(folder / "reload.json")
        for role, point in (("best", best), ("final", values[-1])):
            saved = checks[role]
            assert (
                point["step"] == saved["step"]
                and point["validation_loss"] == saved["validation_loss"]
            )
            assert saved["sha256"] == sha256(folder / role / "adapters.safetensors")
        assert (best["step"], best["validation_loss"], checks["best"]["sha256"]) == (
            int(trial["best_step"]),
            float(trial["best_validation_loss"]),
            trial["best_sha256"],
        )
        shared = {
            "trial": name,
            **{k: cfg[k] for k in ("n", "seed", "rank", "alpha", "learning_rate")},
        }
        summaries.append(
            {
                **shared,
                "epochs_trained": cfg["epochs"],
                "best_step": best["step"],
                "best_validation_loss": best["validation_loss"],
                "final_step": values[-1]["step"],
                "final_validation_loss": values[-1]["validation_loss"],
                "best_adapter_sha256": checks["best"]["sha256"],
            }
        )
        curves.extend(
            {
                **shared,
                "update": v["step"],
                "validation_loss": v["validation_loss"],
                "validation_examples": cfg["validation_examples"],
                "scored_targets": v["tokens"],
            }
            for v in values
        )
    winner = min(summaries, key=lambda row: row["best_validation_loss"])
    assert read(low / "selected-checkpoint.json")["best_sha256"] == winner["best_adapter_sha256"]
    return summaries, curves


def evaluation_table(runs):
    low = runs / "seed0-lora-low-lr"
    baseline = runs / "seed0-lora-n256-epoch1-humaneval/baseline"
    small = runs / "seed0-lora-n16-n64-epoch1/n64/baseline/evaluation"
    table = []
    for folder in (small, baseline / "evaluation", low / "evaluation"):
        manifest = read(folder / "manifest.json")
        if folder == small:
            selection = manifest["checkpoint"]
            step = selection["step"]
            checkpoint = selection["checkpoint"]
            n = selection["n"]
        else:
            selection = manifest["validation_selection"]
            step = selection["best_step"]
            checkpoint = selection["best_checkpoint"]
            (n,) = manifest["configuration"]["experiment"]["sizes"]
        adapter = Path(checkpoint).relative_to("runs")
        meta = read(runs / adapter / "checkpoint.json")
        complete = read(folder / "complete.json")
        trace = folder / "results.jsonl"
        assert sha256(trace) == complete["results_sha256"]
        assert (
            sha256(runs / adapter / "adapters.safetensors")
            == complete["adapter_sha256"]
            == meta["sha256"]
        )
        assert meta["step"] == step
        records = read_rows(trace)
        assert len(records) == complete["rows"] == 328
        for benchmark in BENCHMARKS:
            group = [r for r in records if r["benchmark"] == benchmark]
            assert len(group) == 164 and {r["task_id"] for r in group} == {
                f"HumanEval/{i}" for i in range(164)
            }
            assert all(
                r["seed"] == 0 and r["n"] == n and r["checkpoint_sha256"] == meta["sha256"]
                for r in group
            )
            passed = sum(r["passed"] for r in group)
            (summary,) = [r for r in complete["scores"] if r["benchmark"] == benchmark]
            assert (passed, len(group)) == (summary["passed"], summary["tasks"])
            table.append(
                {
                    "trial": selection["trial"],
                    "n": n,
                    "seed": 0,
                    "checkpoint_epoch": step / n,
                    "checkpoint_step": step,
                    **{k: selection[k] for k in ("rank", "alpha", "learning_rate")},
                    "validation_loss": meta["validation_loss"],
                    "benchmark": benchmark,
                    "passed": passed,
                    "tasks": len(group),
                    "pass_at_1": passed / len(group),
                    "adapter_sha256": meta["sha256"],
                }
            )
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--output", type=Path, default=Path("runs/seed0-lora-tables"))
    args = parser.parse_args()
    summaries, curves = training_tables(args.runs)
    scores = evaluation_table(args.runs)
    args.output.mkdir(parents=True, exist_ok=True)
    for name, rows in (
        ("validation-summary", summaries),
        ("validation-losses", curves),
        ("humaneval", scores),
    ):
        write_csv(args.output / f"{name}.csv", rows)
        print(f"{name}.csv: {len(rows)} rows")


if __name__ == "__main__":
    main()
