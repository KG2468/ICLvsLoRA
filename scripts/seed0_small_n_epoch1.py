"""Train and reload one-epoch N=16 and N=64 adapters using a saved N=256 sweep configuration."""

import argparse
import csv
import fcntl
import importlib.metadata
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import seed0_lora_sweep as sweep

from final_project.language import Language

OUT = Path("runs/seed0-lora-n16-n64-epoch1")
REFERENCE = Path("runs/seed0-lora-low-lr")
FIRST_SWEEP = Path("runs/seed0-lora-n256-sweep")
SIZES = (16, 64)


def keep_bytes(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing input differs: {path}")
        return
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def prepare():
    manifest = sweep.read(FIRST_SWEEP / "manifest.json")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    assert (
        head == manifest["git_commit"]
        and sweep.sha(Path(sweep.__file__)) == manifest["runner_sha256"]
    )
    packages = {**manifest["packages"], "numpy": manifest["numpy"]}
    for package, version in packages.items():
        assert importlib.metadata.version(package) == version, package
    for filename, expected in manifest["model_sha256"].items():
        assert sweep.sha(sweep.model_path(manifest) / filename) == expected, filename
    lang = Language(0)
    keyword_file = FIRST_SWEEP / "inputs/keyword-map.json"
    assert lang.mapping == sweep.read(keyword_file)
    selection256 = sweep.read(sweep.ARCHIVE / "selection-seed0-n256.json")
    input_info = {}
    for n in SIZES:
        inputs = OUT / f"n{n}" / "inputs"
        inputs.mkdir(parents=True, exist_ok=True)
        source = sweep.ARCHIVE / f"selection-seed0-n{n}.json"
        ids = sweep.read(source)
        assert ids["train_ids"] == selection256["train_ids"][:n]
        assert ids["valid_ids"] == selection256["valid_ids"] and len(set(ids["valid_ids"])) == 16
        assert len(set(ids["train_ids"])) == n and set(ids["train_ids"]).isdisjoint(
            ids["valid_ids"]
        )
        keep_bytes(inputs / "selection.json", source.read_bytes())
        keep_bytes(inputs / "keyword-map.json", keyword_file.read_bytes())
        for split in ("train", "valid"):
            name = f"{split}.jsonl"
            full = sweep.PAPER / name
            assert sweep.sha(full) == manifest["inputs_sha256"][name]
            lines = {
                json.loads(line)["id"]: line for line in full.read_bytes().splitlines(keepends=True)
            }
            ordered = ids[f"{split}_ids"]
            data = b"".join(lines[key] for key in ordered)
            archived = sweep.ARCHIVE / "adapters" / f"seed0-n{n}" / name
            if archived.exists():
                assert data == archived.read_bytes(), archived
            keep_bytes(inputs / name, data)
            sweep.archived_rows(inputs / name, ordered, lang)
        input_info[str(n)] = {p.name: sweep.sha(p) for p in sorted(inputs.iterdir())}
    sweep.write(
        OUT / "manifest.json",
        {
            "git_commit": head,
            "seed": 0,
            "model": manifest["model"],
            "model_sha256": manifest["model_sha256"],
            "packages": packages,
            "backend": manifest["backend"],
            "metal_command_buffer_limits": manifest["metal_command_buffer_limits"],
            "loss_definition": manifest["loss_definition"],
            "reference_trainer_sha256": manifest["runner_sha256"],
            "source": str(sweep.ARCHIVE),
            "inputs_sha256": input_info,
            "input_selection": "Each size uses its archived ordered selection of seed-0 examples and the same 16 held-out problems. Prompt bytes come from the archived N=256 run.",
            "initialization": "Fresh FP16 base model and seed-0 LoRA initialization for each training size",
            "checkpoint_selection": "Final update of epoch one for each size",
        },
        immutable=True,
    )
    print(
        "Verified FP16 model, pinned packages, keyword map, archived messages and both selections.",
        flush=True,
    )


def trial_config(trial, n):
    refs = [root / "configs" / f"{trial}.json" for root in (REFERENCE, FIRST_SWEEP)]
    (source,) = [path for path in refs if path.is_file()]
    cfg = sweep.read(source)
    assert cfg["n"] == 256 and cfg["seed"] == 0 and cfg["batch_size"] == 1
    run = OUT / f"n{n}"
    config = {
        **cfg,
        "n": n,
        "epochs": 1,
        "updates": n,
        "validation_updates": list(range(0, n + 1, n // 4)),
        "reference_config": str(source),
        "reference_config_sha256": sweep.sha(source),
    }
    sweep.write(run / f"{trial}.json", config, immutable=True)
    return run, config


def train(trial, n):
    group, cfg = trial_config(trial, n)
    target = group / trial
    if (target / "final/checkpoint.json").exists():
        return
    staging = Path(tempfile.mkdtemp(prefix=f".{trial}-", dir=group))
    sweep.train_trial(group, staging.name, cfg)
    staging.rename(target)


def verify(trial, n):
    import mlx.core as mx
    from mlx_lm import load

    group, cfg = trial_config(trial, n)
    folder = group / trial
    checkpoint = folder / "final"
    meta = sweep.read(checkpoint / "checkpoint.json")
    weights = checkpoint / "adapters.safetensors"
    logs = sweep.read_jsonl(folder / "loss.jsonl")
    training = [row for row in logs if row["kind"] == "train"]
    validation = [row for row in logs if row["kind"] == "validation"]
    assert [r["step"] for r in training] == list(range(1, n + 1))
    assert [r["step"] for r in validation] == cfg["validation_updates"]
    assert (
        training[-1]["trained_tokens"] == sweep.read(folder / "backend.json")["train_loss_tokens"]
    )
    assert meta["step"] == n and meta["sha256"] == sweep.sha(weights)
    assert meta["validation_loss"] == validation[-1]["validation_loss"]
    sweep.device(cfg["backend"])
    sweep.target_check(mx.load(str(weights)), cfg["rank"])
    model, tokenizer = load(str(sweep.model_path(cfg)), adapter_path=str(checkpoint))
    valid, ntokens = sweep.dataset(group, "valid", tokenizer, cfg)
    value = sweep.validation(model, valid, cfg)
    assert ntokens == meta["tokens"] and math.isclose(
        value, meta["validation_loss"], rel_tol=1e-5, abs_tol=1e-6
    )
    sweep.write(
        folder / "reload.json",
        {
            **meta,
            "reloaded_validation_loss": value,
            "train_scored_targets": training[-1]["trained_tokens"],
            "verified_updates": n,
        },
    )
    print(f"N={n}: epoch-one adapter reloaded, validation loss {value:.8f}", flush=True)


def package(trial):
    rows = []
    files = [OUT / "manifest.json"]
    for n in SIZES:
        group, cfg = trial_config(trial, n)
        folder = group / trial
        meta = sweep.read(folder / "reload.json")
        initial = sweep.read_jsonl(folder / "loss.jsonl")[0]["validation_loss"]
        rows.append(
            {
                "n": n,
                "seed": cfg["seed"],
                "rank": cfg["rank"],
                "alpha": cfg["alpha"],
                "learning_rate": cfg["learning_rate"],
                "epoch": 1,
                "update": meta["step"],
                "base_validation_loss": initial,
                "epoch1_validation_loss": meta["validation_loss"],
                "reloaded_validation_loss": meta["reloaded_validation_loss"],
                "checkpoint": str(folder / "final"),
                "adapter_sha256": meta["sha256"],
            }
        )
        files.extend(
            [
                group / f"{trial}.json",
                folder / "reload.json",
                folder / "loss.jsonl",
                folder / "backend.json",
            ]
        )
        files.extend(sorted((group / "inputs").iterdir()))
        files.extend(sorted((folder / "final").iterdir()))
    summary = OUT / f"{trial}-summary.csv"
    with summary.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    files.append(summary)
    bundle = OUT / f"{trial}-epoch1.zip"
    tmp = bundle.with_suffix(".tmp.zip")
    with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=1) as archive:
        for path in files:
            archive.write(path, path.relative_to(OUT))
    with ZipFile(tmp) as archive:
        assert archive.testzip() is None
    tmp.replace(bundle)
    print(summary, bundle, sep="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "train", "verify"))
    parser.add_argument("--trial")
    parser.add_argument("--n", type=int, choices=SIZES)
    args = parser.parse_args()
    os.chdir(sweep.ROOT)
    OUT.mkdir(exist_ok=True)
    if args.action == "prepare":
        prepare()
        return
    if not args.trial or (args.action in ("train", "verify") and args.n is None):
        parser.error("A trial is required. A single training or verification pass also needs --n.")
    for key, value in sweep.read(FIRST_SWEEP / "manifest.json")[
        "metal_command_buffer_limits"
    ].items():
        os.environ[key] = value
    if args.action in ("train", "verify"):
        (train if args.action == "train" else verify)(args.trial, args.n)
        return
    with (OUT / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prepare()
        for n in SIZES if args.n is None else (args.n,):
            for action in ("train", "verify"):
                subprocess.run(
                    [sys.executable, "-u", __file__, action, "--trial", args.trial, "--n", str(n)],
                    check=True,
                )
        if args.n is None:
            package(args.trial)


if __name__ == "__main__":
    main()
