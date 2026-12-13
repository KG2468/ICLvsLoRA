"""Regrade a complete pair of HumanEval traces with the stock scorer and saved replies."""

import argparse
import json
from collections import Counter
from pathlib import Path

from seed0_assets import HUMANEVAL, sha256

from final_project import experiment
from final_project.config import digest, read_jsonl
from final_project.language import Language
from final_project.scoring import execute

BENCHMARKS = ("humaneval_synthetic", "humaneval_python")


class RecordedReply:
    def __init__(self, row):
        self.row = row
        self.reply = row.get("followup")
        self.used = False

    def tokens(self, turns, *, thinking):
        assert self.reply["includes_draft_turn"] and thinking is False
        assert turns == self.row["messages"] + [
            {"role": "assistant", "content": self.row["text"]},
            {"role": "user", "content": self.reply["instruction"]},
        ]
        return range(self.reply["prompt_tokens"])

    def generate(self, turns, seed, *, max_tokens, thinking):
        assert not self.used and self.reply["thinking"] is thinking is False
        assert seed == self.row["generation_seed"] and max_tokens == self.reply["budget"]
        self.used = True
        return {"text": self.reply["text"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "evaluation", type=Path, help="Directory containing complete.json and results.jsonl"
    )
    parser.add_argument("--tasks", type=Path, default=HUMANEVAL)
    args = parser.parse_args()
    folder = args.evaluation
    complete = json.loads((folder / "complete.json").read_text())
    manifest = json.loads((folder / "manifest.json").read_text())
    cfg = manifest["configuration"]
    (n,) = cfg["experiment"]["sizes"]
    assert cfg["experiment"]["seeds"] == [0]
    assert sha256(folder / "results.jsonl") == complete["results_sha256"]
    assert sha256(args.tasks) == manifest["input_verification"]["humaneval_sha256"]
    for name, expected in manifest["implementation_sha256"].items():
        assert sha256(Path(experiment.__file__).parent / name) == expected, name
    check = "def check(candidate):\n    assert candidate(3) == 3"
    for body, status in (("return x", "passed"), ("return 0", "failed")):
        assert (
            execute("def keep(x): " + body, check, "keep", cfg["evaluation"]["timeout"])["status"]
            == status
        )

    tasks = {t["id"]: t for t in read_jsonl(args.tasks)}
    assert len(tasks) == 164
    remaining = {(bench, task) for bench in BENCHMARKS for task in tasks}
    passed = Counter()
    lang = Language(0)
    for r in read_jsonl(folder / "results.jsonl"):
        bench, task = r["benchmark"], r["task_id"]
        remaining.remove((bench, task))
        assert (r["seed"], r["n"], r["checkpoint_sha256"]) == (0, n, complete["adapter_sha256"])
        assert r["key"] == f"lora/{n}/0/{bench}/{task}"
        assert r["generation_seed"] == int(digest([0, bench, task])[:8], 16)
        reply = RecordedReply(r)
        result = experiment.score_with_followup(
            reply, r["messages"], r, tasks[task], bench, lang, r["generation_seed"], cfg
        )
        assert reply.used == bool(r.get("followup")) == (r["finish_reason"] == "length")
        for actual, logged in (
            (result, r),
            (result.get("initial_score", result), r.get("initial_score", r)),
        ):
            assert all(actual[k] == logged[k] for k in ("passed", "status", "parse_valid")), r[
                "key"
            ]
        passed[bench] += result["passed"]
    assert not remaining and complete["rows"] == 328
    for entry in complete["scores"]:
        assert entry["tasks"] == 164 and entry["passed"] == passed[entry["benchmark"]]
    for bench in BENCHMARKS:
        print(f"{bench}: {passed[bench]}/164")


if __name__ == "__main__":
    main()
