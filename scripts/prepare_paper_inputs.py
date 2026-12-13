"""Project saved scores onto compact, prompt-free fields. No generated code runs."""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RUN = "runs/full-keywords-v4-reviewed-gpu-v2"
LANG = ("humaneval_synthetic", "humaneval_python")


def write(path, header, rows):
    data = io.StringIO()
    writer = csv.writer(data, lineterminator="\n")
    writer.writerow(header.split())
    writer.writerows(rows)
    blob = data.getvalue().encode()
    if path.suffix == ".gz":
        blob = gzip.compress(blob, mtime=0)
    path.write_bytes(blob)


def original(opener, out):
    """Read the original release from the ZIP or a full checkout."""
    tokens = {}
    for method in ("icl", "lora"):
        for lang in LANG:
            with opener(f"{RUN}/splits/{method}-n64-{lang}.jsonl") as f:
                for d in map(json.loads, f):
                    if d["seed"] == 0:
                        tokens[d["key"]] = (d["generation_tokens"],
                                            (d.get("followup") or {}).get("generation_tokens", 0))
    rows = []
    with opener(f"{RUN}/analysis/generous-all-seeds/scores.jsonl") as f:
        for d in map(json.loads, f):
            rows.append([d["condition"], d["n"], d["seed"], d["benchmark"], d["task_id"],
                         int(d["strict_passed"]), int(bool(d["strict_valid"])), d["strict_status"],
                         d["method"], int(d["passed"]), *tokens.get(d["key"], ("", ""))])
    write(out / "original.csv.gz",
          "model n seed benchmark task_id passed valid status recovery permissive initial followup",
          sorted(rows))
    losses = []
    for seed in range(3):
        with opener(f"{RUN}/adapters/seed{seed}-n256/loss.jsonl") as f:
            for d in map(json.loads, f):
                if d["kind"] == "train":
                    losses.append([seed, d["iteration"], d["train_loss"]])
    write(out / "training.csv", "seed update loss", losses)


def followups(args, opener, out):
    rows = []
    for lang, path in zip(LANG, (args.synthetic, args.python_log)):
        with path.open(encoding="utf-8-sig") as f:
            for d in map(json.loads, f):
                if d["benchmark"] != lang:
                    continue  # Ignore the five overlapping Python tasks in the mixed log.
                if (d["condition"], d["n"], d["seed"]) != ("lora", 16, 0):
                    raise ValueError(f"Unexpected record in {path}")
                rows.append([16, "0.0001", 0, lang, d["task_id"], d["generation_seed"],
                             int(d["passed"]), int(d["parse_valid"]), d["status"], "", ""])

    paths = [(64, "0.0001", None),
             (256, "0.0001", "seed0-lora-n256-epoch1-humaneval/baseline"),
             (256, "0.00005", "seed0-lora-low-lr")]
    for n, rate, path in paths:
        source = opener(f"runs/{path}/evaluation/per-task.csv") if path else args.small.open("rb")
        with io.TextIOWrapper(source, encoding="utf-8-sig") as f:
            for d in csv.DictReader(f):
                if int(d.get("n", n)) != n or int(d.get("seed", 0)) != 0:
                    raise ValueError("Unexpected size or seed")
                rows.append([n, rate, 0, d["benchmark"], d["task_id"], d["generation_seed"],
                             int(d["passed"] == "True"), int(d["parse_valid"] == "True"),
                             d["status"], d.get("initial_generation_tokens", d.get("generation_tokens")),
                             d["followup_tokens"]])
    write(out / "epoch1.csv", "n rate seed benchmark task_id generation_seed passed valid status initial followup",
          sorted(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--archive", type=Path, help="ICLvsLoRA-evaluations.zip")
    parser.add_argument("--synthetic", type=Path, help="N=16 mixed JSONL")
    parser.add_argument("--python-log", type=Path, help="N=16 full Python JSONL")
    parser.add_argument("--small", type=Path, help="N=64 task CSV")
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    files = [args.synthetic, args.python_log, args.small]
    if any(files) and not (args.archive and all(files)):
        parser.error("Supply the archive and all three follow-up files together")
    if args.archive:
        with ZipFile(args.archive) as archive:
            def member(name):
                return archive.open("ICLvsLoRA-evaluations/" + name)
            original(member, args.out)
            if all(files):
                followups(args, member, args.out)
    else:
        original(lambda name: (ROOT / name).open("rb"), args.out)
