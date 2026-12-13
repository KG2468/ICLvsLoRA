"""Score the validation-selected adapter on both complete seed-0 HumanEval benchmarks."""

from __future__ import annotations

import argparse
import fcntl
import importlib.metadata
import json
import multiprocessing
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import low_lr_seed0 as follow
import seed0_lora_sweep as one
from seed0_assets import HUMANEVAL, pinned_model

from final_project import experiment
from final_project.config import digest, resume_results
from final_project.data import tasks
from final_project.language import Language
from final_project.prompts import prefix, query
from final_project.scoring import execute

OUT = follow.OUT / "evaluation"
BENCHMARKS = ("humaneval_synthetic", "humaneval_python")
WORKERS = 2


def get_inputs():
    archive = one.read(one.ARCHIVE / "provenance/local-lora/manifest.json")
    cfg = archive["config"]
    cfg["model"] = pinned_model(cfg["model"])
    cfg["experiment"] = {
        **cfg["experiment"],
        "name": "seed0-lora-low-lr-evaluation",
        "data_dir": str(HUMANEVAL.parent),
        "sizes": [256],
        "seeds": [0],
        "benchmarks": list(BENCHMARKS),
    }
    cfg["evaluation"]["limit"] = 0
    data = Path(cfg["experiment"]["data_dir"]) / "humaneval.jsonl"
    sha = one.sha(data)
    if sha != archive["datasets"]["humaneval"]:
        raise ValueError("HumanEval tasks or tests differ from the archived dataset")
    archived = {}
    work = []
    sources = {}
    lang = Language(0)
    assert lang.mapping == one.read(follow.OUT / "inputs/keyword-map.json")
    for bench in BENCHMARKS:
        logfile = one.ARCHIVE / "splits" / f"lora-n256-{bench}.jsonl"
        sources[bench] = one.sha(logfile)
        records = {r["task_id"]: r for r in one.read_jsonl(logfile) if r["seed"] == 0}
        batch = tasks(cfg, bench)
        assert len(batch) == len(records) == 164
        assert {r["id"] for r in batch} == set(records)
        messages = prefix(lang, "lora", [], bench.endswith("synthetic"))
        for task in batch:
            ref = records[task["id"]]
            assert ref["key"] == f"lora/256/0/{bench}/{task['id']}"
            assert (
                ref["messages"] == messages + [query(task, bench, lang)]
                and ref["example_ids"] == []
            )
            assert ref["generation_seed"] == int(digest([0, bench, task["id"]])[:8], 16)
            assert (
                ref["thinking"]
                and ref["decode_block_size"] == 1
                and ref["generation_workers"] == WORKERS
            )
            archived[ref["key"]] = {
                "prompt_tokens": ref["prompt_tokens"],
                "generation_seed": ref["generation_seed"],
            }
            work.append((bench, task))
    one.write(
        OUT / "input-verification.json",
        {
            "humaneval_sha256": sha,
            "archive_files_sha256": sources,
            "matched_prompts": len(work),
            "matched_generation_seeds": len(work),
            "unique_tasks": 164,
            "first_turn_thinking": True,
            "max_output_tokens": cfg["generation"]["max_tokens"],
            "length_limited_followup_tokens": experiment.CODE_FINAL_TOKENS,
            "followup_thinking": False,
            "decode_block_size": 1,
            "generation_workers": WORKERS,
        },
        immutable=True,
    )
    return cfg, archived, work


def sandbox_preflight():
    test = "def check(candidate):\n    assert candidate(3) == 3"
    good = execute("def keep(x): return x", test, "keep", 10)
    bad = execute("def keep(x): return 0", test, "keep", 10)
    if not good["passed"] or bad["passed"]:
        raise RuntimeError("HumanEval sandbox failed its positive or negative control")


def when_powered(item):
    # Wait between tasks so the scorer's external test timeout cannot expire during a pause.
    battery, pct = follow.power()
    if battery and pct is not None and pct <= 7:
        print(f"Evaluation worker {os.getpid()} waiting for power between tasks.", flush=True)
        while battery:
            time.sleep(15)
            battery, _ = follow.power()
        print(f"Evaluation worker {os.getpid()} continuing on external power.", flush=True)
    return experiment.group_task(item)


def summarize(rows, selected):
    assert len(rows) == 328 and len({r["key"] for r in rows}) == 328
    overview = []
    comparison = []
    per_task = []
    for bench in BENCHMARKS:
        group = sorted(
            [r for r in rows if r["benchmark"] == bench],
            key=lambda r: int(r["task_id"].split("/")[-1]),
        )
        assert len(group) == 164
        passed = sum(r["passed"] for r in group)
        overview.append(
            {
                "benchmark": bench,
                "seed": 0,
                "passed": passed,
                "tasks": len(group),
                "pass_at_1": passed / len(group),
                "parse_valid": sum(r["parse_valid"] for r in group),
                "followups": sum(bool(r.get("followup")) for r in group),
                "trial": selected["trial"],
                "checkpoint_step": selected["best_step"],
                "checkpoint_sha256": selected["best_sha256"],
            }
        )
        comparison.append(
            {
                "condition": "selected LoRA",
                "seed": 0,
                "n": 256,
                "benchmark": bench,
                "passed": passed,
                "tasks": len(group),
                "pass_at_1": passed / len(group),
            }
        )
        for kind, n in (("base", 0), ("icl", 256), ("lora", 256)):
            src = one.ARCHIVE / "splits" / f"{kind}-n{n}-{bench}.jsonl"
            old = {r["task_id"]: r for r in one.read_jsonl(src) if r["seed"] == 0}
            assert set(old) == {r["task_id"] for r in group}
            assert all(old[r["task_id"]]["generation_seed"] == r["generation_seed"] for r in group)
            count = sum(r["passed"] for r in old.values())
            comparison.append(
                {
                    "condition": f"archived {kind}",
                    "seed": 0,
                    "n": n,
                    "benchmark": bench,
                    "passed": count,
                    "tasks": len(old),
                    "pass_at_1": count / len(old),
                }
            )
        for r in group:
            per_task.append(
                {
                    "benchmark": bench,
                    "task_id": r["task_id"],
                    "generation_seed": r["generation_seed"],
                    "passed": r["passed"],
                    "parse_valid": r["parse_valid"],
                    "status": r["status"],
                    "initial_generation_tokens": r["generation_tokens"],
                    "followup": bool(r.get("followup")),
                    "followup_tokens": r.get("followup", {}).get("generation_tokens", 0),
                }
            )
    follow.write_csv(OUT / "scores.csv", overview)
    follow.write_csv(OUT / "main-study-comparison.csv", comparison)
    follow.write_csv(OUT / "per-task.csv", per_task)
    one.write(
        OUT / "complete.json",
        {
            "adapter_sha256": selected["best_sha256"],
            "rows": len(rows),
            "results_sha256": one.sha(OUT / "results.jsonl"),
            "scores": overview,
        },
    )
    print("Verified both 164-task evaluations", overview, flush=True)


def evaluate(cfg, archived, work):
    selected = one.read(follow.OUT / "selected-checkpoint.json")
    path = Path(selected["best_checkpoint"])
    sha = one.sha(path / "adapters.safetensors")
    if sha != selected["best_sha256"] or sha != one.read(path / "checkpoint.json")["sha256"]:
        raise ValueError("Evaluation adapter differs from the validation-selected checkpoint")
    cfg["training"].update({k: selected[k] for k in ("rank", "alpha", "learning_rate")})
    train_manifest = one.read(follow.OUT / "manifest.json")
    for package, version in train_manifest["packages"].items():
        if importlib.metadata.version(package) != version:
            raise ValueError(f"Evaluation package differs from training: {package}")
    os.environ.update(train_manifest["metal_command_buffer_limits"])
    os.environ["CS182_DECODE_BLOCK"] = "1"
    base = one.model_path(cfg)
    if any(one.sha(base / f) != v for f, v in train_manifest["model_sha256"].items()):
        raise ValueError("Evaluation base weights or tokenizer differ from training")
    one.write(
        OUT / "manifest.json",
        {
            "git_commit": train_manifest["git_commit"],
            "configuration": cfg,
            "validation_selection": selected,
            "base_and_tokenizer_sha256": train_manifest["model_sha256"],
            "packages": train_manifest["packages"],
            "metal_command_buffer_limits": train_manifest["metal_command_buffer_limits"],
            "scorer": f"final_project.experiment.score_with_followup ({sys.platform})",
            "generation_workers": WORKERS,
            "decode_block_size": 1,
            "runner_sha256": one.sha(Path(__file__)),
            "implementation_sha256": {
                p.name: one.sha(p) for p in sorted(Path(experiment.__file__).parent.glob("*.py"))
            },
            "input_verification": one.read(OUT / "input-verification.json"),
        },
        immutable=True,
    )
    logfile = OUT / "results.jsonl"
    rows = resume_results(logfile)
    done = set()

    def validate(row):
        k = row["key"]
        if k in done or k not in archived or any(row[f] != v for f, v in archived[k].items()):
            raise ValueError(f"Duplicate or mismatched benchmark row {k}")
        if row["checkpoint_sha256"] != sha or not row["thinking"] or row["decode_block_size"] != 1:
            raise ValueError(f"Incompatible generation or checkpoint for {k}")
        if row["finish_reason"] == "length":
            fu = row.get("followup", {})
            if fu.get("thinking") is not False or fu.get("budget") != experiment.CODE_FINAL_TOKENS:
                raise ValueError(f"Missing stock length-limited final turn for {k}")
        done.add(k)

    for r in rows:
        validate(r)
    remaining = [(b, t) for b, t in work if f"lora/256/0/{b}/{t['id']}" not in done]
    count = Counter(r["benchmark"] for r in rows)
    if remaining:
        with ProcessPoolExecutor(
            max_workers=WORKERS,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=experiment.init_group_replica,
            initargs=(cfg, path, "lora", 256, 0, []),
        ) as pool:
            for r in experiment.pool_rows(pool, when_powered, remaining, WORKERS):
                r.update(checkpoint_sha256=sha, generation_workers=WORKERS)
                validate(r)
                with logfile.open("a") as log:
                    print(json.dumps(r, allow_nan=False), file=log, flush=True)
                    os.fsync(log.fileno())
                count[r["benchmark"]] += 1
                if len(done) % 10 == 0 or count[r["benchmark"]] == 164:
                    print("Committed", len(done), "of 328", dict(count), flush=True)
    summarize(resume_results(logfile), selected)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("preflight", "run", "wait"), nargs="?", default="run")
    args = ap.parse_args()
    os.chdir(one.ROOT)
    OUT.mkdir(exist_ok=True)
    if args.action == "wait":
        with (follow.OUT / ".lock").open() as training_lock:
            fcntl.flock(training_lock, fcntl.LOCK_SH)
            if not (follow.OUT / "selected-checkpoint.json").exists():
                sys.exit("Training driver ended before validation selection")
    with (OUT / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        cfg, archived, work = get_inputs()
        sandbox_preflight()
        print("Matched 328 archived prompts and seeds. Both sandbox controls passed.", flush=True)
        if args.action != "preflight":
            evaluate(cfg, archived, work)


if __name__ == "__main__":
    main()
