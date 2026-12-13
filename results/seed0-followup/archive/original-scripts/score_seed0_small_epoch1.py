"""Evaluate a one-epoch small-N baseline on the two paired seed-0 HumanEval benchmarks."""

import argparse
import csv
import fcntl
import importlib.metadata
import json
import multiprocessing
import os
import re
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import low_lr_seed0 as tables
import score_seed0_selected as protocol
import seed0_lora_sweep as sweep
import seed0_small_n_epoch1 as training
from score_seed0_epoch1 import copy_verified

from final_project import experiment
from final_project.config import digest, resume_results
from final_project.data import tasks
from final_project.language import Language
from final_project.prompts import prefix, query
from final_project.scoring import score

REFERENCE = Path("runs/seed0-lora-n256-epoch1-humaneval/baseline/evaluation")
BENCHMARKS = protocol.BENCHMARKS


def paired_inputs(n, cfg, out, ref_manifest):
    tests = out / "inputs/humaneval.jsonl"
    checksum = ref_manifest["input_verification"]["humaneval_sha256"]
    copy_verified(REFERENCE / "inputs/humaneval.jsonl", tests, checksum)
    ref_trace = REFERENCE / "results.jsonl"
    assert sweep.sha(ref_trace) == sweep.read(REFERENCE / "complete.json")["results_sha256"]
    reference = {(r["benchmark"], r["task_id"]): r for r in sweep.read_jsonl(ref_trace)}
    lang = Language(0)
    expected = {}
    work = []
    sources = {}
    for bench in BENCHMARKS:
        source = sweep.ARCHIVE / "splits" / f"lora-n{n}-{bench}.jsonl"
        sources[bench] = sweep.sha(source)
        original = {r["task_id"]: r for r in sweep.read_jsonl(source) if r["seed"] == 0}
        batch = tasks(cfg, bench)
        assert len(batch) == len(original) == 164 and {t["id"] for t in batch} == set(original)
        header = prefix(lang, "lora", [], bench.endswith("synthetic"))
        for task in batch:
            task_id = task["id"]
            arch, paired = original[task_id], reference[bench, task_id]
            key = f"lora/{n}/0/{bench}/{task_id}"
            assert arch["key"] == key and not arch["example_ids"] and not paired["example_ids"]
            assert arch["messages"] == paired["messages"] == header + [query(task, bench, lang)]
            assert (
                arch["generation_seed"]
                == paired["generation_seed"]
                == int(digest([0, bench, task_id])[:8], 16)
            )
            assert arch["prompt_tokens"] == paired["prompt_tokens"]
            expected[key] = {k: arch[k] for k in ("messages", "generation_seed", "prompt_tokens")}
            work.append((bench, task))
    assert len(expected) == len(work) == len(reference) == 328
    sweep.write(
        out / "input-verification.json",
        {
            "humaneval_sha256": checksum,
            "archived_small_n_sha256": sources,
            "paired_n256_results_sha256": sweep.sha(ref_trace),
            "matched_prompts": len(expected),
            "matched_generation_seeds": len(expected),
            "unique_tasks": 164,
        },
        immutable=True,
    )
    return work, expected


def prepare(n, out):
    group = training.OUT / f"n{n}"
    cfg_train = sweep.read(group / "baseline.json")
    checkpoint = group / "baseline/final"
    meta = sweep.read(checkpoint / "checkpoint.json")
    reload = sweep.read(group / "baseline/reload.json")
    source = sweep.read(training.OUT / "manifest.json")
    ref = sweep.read(REFERENCE / "manifest.json")
    cfg = ref["configuration"]
    assert (
        cfg_train["n"],
        cfg_train["seed"],
        cfg_train["epochs"],
        cfg_train["updates"],
        meta["step"],
    ) == (n, 0, 1, n, n)
    assert cfg["training"] == {k: cfg_train[k] for k in cfg["training"]}
    assert cfg["model"] == cfg_train["model"] and cfg["model"]["precision"] == "fp16"
    assert meta["sha256"] == reload["sha256"] == sweep.sha(checkpoint / "adapters.safetensors")
    assert (
        reload["verified_updates"] == n
        and abs(reload["reloaded_validation_loss"] - meta["validation_loss"]) < 1e-5
    )
    assert (
        source["git_commit"]
        == ref["git_commit"]
        == subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    )
    assert (
        source["packages"] == ref["packages"]
        and source["model_sha256"] == ref["base_and_tokenizer_sha256"]
    )
    for package, version in ref["packages"].items():
        assert importlib.metadata.version(package) == version, package
    for name, expected in ref["implementation_sha256"].items():
        assert sweep.sha(Path(experiment.__file__).parent / name) == expected, name
    for name, expected in source["model_sha256"].items():
        assert sweep.sha(sweep.model_path(cfg) / name) == expected, name
    for name, expected in source["inputs_sha256"][str(n)].items():
        assert sweep.sha(group / "inputs" / name) == expected, name
    assert sweep.read(group / "inputs/keyword-map.json") == Language(0).mapping
    cfg["experiment"].update(
        name=f"seed0-n{n}-epoch1-baseline-humaneval", data_dir=str(out / "inputs"), sizes=[n]
    )
    assert cfg["experiment"]["benchmarks"] == list(BENCHMARKS) and cfg["experiment"]["seeds"] == [0]
    assert cfg["evaluation"]["limit"] == 0 and cfg["generation"]["max_workers"] == 2
    work, expected = paired_inputs(n, cfg, out, ref)
    selection = {
        "trial": "baseline",
        "n": n,
        "seed": 0,
        "epoch": 1,
        "step": n,
        "rank": cfg_train["rank"],
        "alpha": cfg_train["alpha"],
        "learning_rate": cfg_train["learning_rate"],
        "checkpoint": str(checkpoint),
        "adapter_sha256": meta["sha256"],
        "validation_loss": meta["validation_loss"],
    }
    sweep.write(
        out / "manifest.json",
        {
            "git_commit": source["git_commit"],
            "configuration": cfg,
            "checkpoint": selection,
            "backend": source["backend"],
            "device": sweep.read(group / "baseline/backend.json")["device_info"],
            "training_config": str(group / "baseline.json"),
            "packages": ref["packages"],
            "base_and_tokenizer_sha256": source["model_sha256"],
            "implementation_sha256": ref["implementation_sha256"],
            "metal_command_buffer_limits": ref["metal_command_buffer_limits"],
            "generation_workers": protocol.WORKERS,
            "decode_block_size": 1,
            "first_turn_thinking": True,
            "length_limited_final_tokens": experiment.CODE_FINAL_TOKENS,
            "scorer": "final_project.experiment.group_task and score_with_followup with macOS sandbox-exec",
            "runner_sha256": sweep.sha(Path(__file__)),
            "input_verification": sweep.read(out / "input-verification.json"),
        },
        immutable=True,
    )
    os.environ.update(ref["metal_command_buffer_limits"])
    os.environ["CS182_DECODE_BLOCK"] = "1"
    return cfg, selection, work, expected


def powered_task(item):
    waiting = False
    while True:
        report = subprocess.check_output(["/usr/bin/pmset", "-g", "batt"], text=True)
        battery = re.search(r"(\d+)%;\s*([^;\n]+)", report)
        if not battery or int(battery[1]) > 10 or battery[2].strip().lower() != "discharging":
            break
        if not waiting:
            print(
                f"Worker {os.getpid()} waiting between tasks at {battery[1]}% battery.", flush=True
            )
        waiting = True
        time.sleep(20)
    if waiting:
        print(f"Worker {os.getpid()} continuing after power recovery.", flush=True)
    return experiment.group_task(item)


def validate(row, selected, expected, done):
    key = row["key"]
    assert (
        key not in done and key in expected and all(row[k] == v for k, v in expected[key].items())
    ), key
    assert (
        row["n"] == selected["n"]
        and row["seed"] == 0
        and row["condition"] == "lora"
        and row["example_ids"] == []
    )
    assert key == f"lora/{row['n']}/0/{row['benchmark']}/{row['task_id']}"
    assert (
        row["thinking"] is True
        and row["decode_block_size"] == 1
        and row["generation_workers"] == protocol.WORKERS
    )
    assert row["checkpoint_sha256"] == selected["adapter_sha256"]
    assert (row["finish_reason"] == "length") == bool(row.get("followup"))
    if row.get("followup"):
        assert (
            row["followup"]["thinking"] is False
            and row["followup"]["budget"] == experiment.CODE_FINAL_TOKENS
        )
    done.add(key)


def generate(out, cfg, selected, work, expected):
    logfile = out / "results.jsonl"
    done = set()
    for row in resume_results(logfile):
        validate(row, selected, expected, done)
    n = selected["n"]
    remaining = [(b, t) for b, t in work if f"lora/{n}/0/{b}/{t['id']}" not in done]
    if remaining:
        with ProcessPoolExecutor(
            max_workers=protocol.WORKERS,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=experiment.init_group_replica,
            initargs=(cfg, Path(selected["checkpoint"]), "lora", n, 0, []),
        ) as pool:
            for row in experiment.pool_rows(pool, powered_task, remaining, protocol.WORKERS):
                row.update(
                    checkpoint_sha256=selected["adapter_sha256"],
                    generation_workers=protocol.WORKERS,
                )
                validate(row, selected, expected, done)
                with logfile.open("a") as stream:
                    print(json.dumps(row, allow_nan=False), file=stream, flush=True)
                    os.fsync(stream.fileno())
                if len(done) % 10 == 0 or len(done) == len(expected):
                    print(f"Committed {len(done)}/{len(expected)}", flush=True)
    assert done == set(expected)


def report(out, cfg, selected, work, expected):
    logfile = out / "results.jsonl"
    rows = resume_results(logfile)
    problems = {(b, t["id"]): t for b, t in work}
    done = set()
    details = []
    lang = Language(0)
    for row in sorted(
        rows, key=lambda r: (BENCHMARKS.index(r["benchmark"]), int(r["task_id"].split("/")[-1]))
    ):
        validate(row, selected, expected, done)
        b, task_id = row["benchmark"], row["task_id"]
        # Calculate the effective final answer exactly as score_with_followup does for HumanEval.
        if row.get("followup"):
            answer = row["followup"]["text"]
        else:
            answer = row["text"] if "</think>" in row["text"] else ""
        checked = score(answer, problems[b, task_id], b, lang, cfg["evaluation"]["timeout"])
        for key in ("passed", "parse_valid", "status"):
            if row[key] != checked[key]:
                raise ValueError(
                    f"Independent grading changed {key} for {row['key']}: {row[key]} vs {checked[key]}"
                )
        details.append(
            {
                k: row[k]
                for k in (
                    "n",
                    "seed",
                    "benchmark",
                    "task_id",
                    "generation_seed",
                    "passed",
                    "parse_valid",
                    "status",
                    "generation_tokens",
                )
            }
            | {
                "followup": bool(row.get("followup")),
                "followup_tokens": row.get("followup", {}).get("generation_tokens", 0),
            }
        )
    assert done == set(expected) and len(details) == 328
    scores = []
    for b in BENCHMARKS:
        group = [r for r in details if r["benchmark"] == b]
        assert len(group) == 164
        passed = sum(r["passed"] for r in group)
        scores.append(
            {
                **selected,
                "benchmark": b,
                "passed": passed,
                "tasks": len(group),
                "pass_at_1": passed / len(group),
                "parse_valid": sum(r["parse_valid"] for r in group),
                "followups": sum(r["followup"] for r in group),
            }
        )
    tables.write_csv(out / "per-task.csv", details)
    tables.write_csv(out / "scores.csv", scores)
    comparison = []
    with (REFERENCE / "epoch1-comparison.csv").open() as stream:
        larger = [
            r
            for r in csv.DictReader(stream)
            if float(r["learning_rate"]) == selected["learning_rate"]
        ]
    for a in scores:
        (other,) = [r for r in larger if r["benchmark"] == a["benchmark"]]
        comparison.append(
            {
                "benchmark": a["benchmark"],
                "seed": 0,
                "rank": a["rank"],
                "alpha": a["alpha"],
                "learning_rate": a["learning_rate"],
                "epochs": 1,
                "small_n": selected["n"],
                "small_n_passed": a["passed"],
                "small_n_pass_at_1": a["pass_at_1"],
                "comparison_n": 256,
                "comparison_passed": int(other["passed"]),
                "comparison_pass_at_1": float(other["pass_at_1"]),
                "tasks_per_size": a["tasks"],
            }
        )
    tables.write_csv(out / "size-comparison.csv", comparison)
    sweep.write(
        out / "complete.json",
        {
            "rows": len(details),
            "independent_rescore_matches": len(details),
            "results_sha256": sweep.sha(logfile),
            "adapter_sha256": selected["adapter_sha256"],
            "scores": scores,
        },
    )
    print([(s["benchmark"], s["passed"], s["tasks"]) for s in scores], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("--n", type=int, required=True, choices=training.SIZES)
    args = parser.parse_args()
    os.chdir(sweep.ROOT)
    out = training.OUT / f"n{args.n}" / "baseline/evaluation"
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        cfg, selected, work, expected = prepare(args.n, out)
        print(f"Verified update {args.n} and all {len(work)} paired prompts and seeds.", flush=True)
        if args.action == "run":
            protocol.sandbox_preflight()
            generate(out, cfg, selected, work, expected)
            report(out, cfg, selected, work, expected)


if __name__ == "__main__":
    main()
