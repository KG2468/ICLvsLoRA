"""Rerun the repository's HumanEval grader on the selected adapter's recorded generations."""

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from final_project import experiment
from final_project.config import digest
from final_project.language import Language
from final_project.scoring import execute


DEST = Path(__file__).resolve().parent
EVAL = DEST.parent
REPO = EVAL.parents[2]
BENCHMARKS = ("humaneval_synthetic", "humaneval_python")
OUTCOME_FIELDS = ("passed", "parse_valid", "status")


def read_json(path):
    return json.loads(path.read_text())


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def save_csv(name, rows):
    path = DEST / name
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


class RecordedFollowup:
    """Supply only the saved continuation and its token count to the stock grader."""

    def __init__(self, row):
        self.row = row
        self.reply = row.get("followup")
        self.used = False

    def tokens(self, turns, *, thinking):
        assert self.reply and self.reply["includes_draft_turn"] and not thinking
        assert turns == self.row["messages"] + [
            {"role": "assistant", "content": self.row["text"]},
            {"role": "user", "content": self.reply["instruction"]},
        ]
        return range(self.reply["prompt_tokens"])

    def generate(self, turns, seed, *, max_tokens, thinking):
        assert self.reply and not self.used and thinking is self.reply["thinking"] is False
        assert seed == self.row["generation_seed"] and max_tokens == self.reply["budget"]
        self.used = True
        return {"text": self.reply["text"]}


def main():
    started = datetime.now(timezone.utc).isoformat()
    manifest = read_json(EVAL / "manifest.json")
    complete = read_json(EVAL / "complete.json")
    selected = manifest["validation_selection"]
    cfg = manifest["configuration"]
    trace_path = EVAL / "results.jsonl"
    tasks_path = EVAL / "inputs/humaneval.jsonl"
    assert sha256(trace_path) == complete["results_sha256"]
    assert sha256(tasks_path) == read_json(EVAL / "input-verification.json")["humaneval_sha256"]
    adapter = REPO / selected["best_checkpoint"] / "adapters.safetensors"
    assert sha256(adapter) == selected["best_sha256"] == complete["adapter_sha256"]
    source_dir = Path(experiment.__file__).resolve().parent
    for name, expected in manifest["implementation_sha256"].items():
        assert sha256(source_dir / name) == expected, name
    lang = Language(0)
    assert lang.mapping == read_json(EVAL.parent / "inputs/keyword-map.json")

    tasks = {t["id"]: t for t in map(json.loads, tasks_path.read_text().splitlines())}
    records = list(map(json.loads, trace_path.read_text().splitlines()))
    expected_keys = {(bench, task_id) for bench in BENCHMARKS for task_id in tasks}
    assert len(tasks) == 164 and len(records) == complete["rows"] == len(expected_keys)
    assert {(r["benchmark"], r["task_id"]) for r in records} == expected_keys
    control = "def check(candidate):\n    assert candidate(3) == 3"
    for source, expected in (("def keep(x): return x", "passed"), ("def keep(x): return 0", "failed")):
        assert execute(source, control, "keep", cfg["evaluation"]["timeout"])["status"] == expected

    details = []
    for r in records:
        bench, task_id = r["benchmark"], r["task_id"]
        assert r["seed"] == 0 and r["condition"] == "lora" and r["n"] == 256
        assert r["checkpoint_sha256"] == selected["best_sha256"]
        assert r["generation_seed"] == int(digest([0, bench, task_id])[:8], 16)
        replay = RecordedFollowup(r)
        first = {k: r[k] for k in ("text", "thinking", "finish_reason")}
        fresh = experiment.score_with_followup(
            replay, r["messages"], first, tasks[task_id], bench, lang, r["generation_seed"], cfg
        )
        assert replay.used == bool(r.get("followup")) == (r["finish_reason"] == "length")
        initial = fresh.get("initial_score", fresh)
        original_initial = r.get("initial_score", r)
        detail = {"benchmark": bench, "task_id": task_id, "generation_seed": r["generation_seed"],
                  "used_followup": replay.used}
        for k in OUTCOME_FIELDS:
            detail[k] = fresh[k]
            detail["original_" + k] = r[k]
        detail["initial_status"] = initial["status"]
        detail["original_initial_status"] = original_initial["status"]
        detail["initial_outcome_matches"] = all(initial[k] == original_initial[k] for k in OUTCOME_FIELDS)
        detail["final_outcome_matches"] = all(fresh[k] == r[k] for k in OUTCOME_FIELDS)
        details.append(detail)
        if len(details) % 64 == 0:
            print(f"Rescored {len(details)}/{len(records)}", flush=True)

    details.sort(key=lambda r: (BENCHMARKS.index(r["benchmark"]), int(r["task_id"].split("/")[-1])))
    summary = []
    for bench in BENCHMARKS:
        group = [r for r in details if r["benchmark"] == bench]
        passed = sum(r["passed"] for r in group)
        summary.append({
            "benchmark": bench, "seed": 0, "trial": selected["trial"], "checkpoint_step": selected["best_step"],
            "passed": passed, "tasks": len(group), "pass_at_1": passed / len(group),
            "parse_valid": sum(r["parse_valid"] for r in group), "followups": sum(r["used_followup"] for r in group),
            "initial_outcome_matches": sum(r["initial_outcome_matches"] for r in group),
            "final_outcome_matches": sum(r["final_outcome_matches"] for r in group),
        })
    save_csv("per-task.csv", details)
    save_csv("scores.csv", summary)
    audit = {
        "started_utc": started, "completed_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "Saved generations rescored with the repository's score_with_followup and macOS sandbox-exec",
        "new_generations": 0, "git_commit_at_generation": manifest["git_commit"],
        "results_sha256": complete["results_sha256"], "adapter_sha256": selected["best_sha256"],
        "tasks_sha256": sha256(tasks_path), "grader_sha256": sha256(source_dir / "scoring.py"),
        "timeout_seconds": cfg["evaluation"]["timeout"], "rows": len(details), "scores": summary,
    }
    tmp = DEST / "complete.tmp"
    tmp.write_text(json.dumps(audit, indent=2) + "\n")
    tmp.replace(DEST / "complete.json")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
