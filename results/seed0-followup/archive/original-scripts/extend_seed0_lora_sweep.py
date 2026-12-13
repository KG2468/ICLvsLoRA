"""Extend the completed seed-0 sweep to the paper's three epochs with continuous Adam state."""

from __future__ import annotations

import argparse
import csv
import fcntl
import gc
import importlib.metadata
import itertools
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import seed0_lora_sweep as one

PRIOR = Path("runs/seed0-lora-n256-sweep")
OUTPUT = Path("runs/seed0-lora-n256-3epochs")
INTERVAL = 64


def prepare(out):
    old = one.read(PRIOR / "manifest.json")
    source = one.read(one.ARCHIVE / "provenance/local-lora/manifest.json")
    if one.sha(Path(one.__file__)) != old["runner_sha256"]:
        raise ValueError("The one-epoch runner differs from the completed sweep")
    if (
        subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        != old["git_commit"]
    ):
        raise ValueError("Use the same repository revision as the completed sweep")
    if any(
        importlib.metadata.version(k) != v
        for k, v in {**old["packages"], "numpy": old["numpy"]}.items()
    ):
        raise ValueError("The pinned training libraries differ from the one-epoch run")
    base = one.model_path({"model": old["model"]})
    if {k: one.sha(base / k) for k in old["model_sha256"]} != old["model_sha256"]:
        raise ValueError("The base model files differ from the completed run")
    inputs = out / "inputs"
    inputs.mkdir(exist_ok=True)
    for filename, checksum in old["inputs_sha256"].items():
        src, dst = PRIOR / "inputs" / filename, inputs / filename
        if one.sha(src) != checksum or (dst.exists() and one.sha(dst) != checksum):
            raise ValueError(f"Input changed: {filename}")
        if not dst.exists():
            shutil.copyfile(src, dst)
    epochs = source["config"]["training"]["epochs"]
    if epochs != 3:
        raise ValueError("Expected the three-epoch seed-0 main experiment")
    configs = out / "configs"
    configs.mkdir(exist_ok=True)
    for name in one.TRIALS:
        cfg = one.read(PRIOR / "configs" / f"{name}.json")
        updates = epochs * cfg["n"] // cfg["batch_size"]
        cfg.update(
            epochs=epochs, updates=updates, validation_updates=list(range(0, updates + 1, INTERVAL))
        )
        one.write(configs / f"{name}.json", cfg, immutable=True)
    one.write(
        out / "manifest.json",
        {
            **old,
            "runner_sha256": one.sha(Path(__file__)),
            "one_epoch_runner_sha256": old["runner_sha256"],
            "one_epoch_run": str(PRIOR),
            "epochs": epochs,
            "updates": updates,
            "validation_interval": INTERVAL,
            "training_order": "Pinned MLX-LM sampler, including the initial 16-example validation shuffle before the second training permutation.",
            "continuation": "Replay epoch 1 from the same base. Carry Adam moments and step through all 768 updates. Save adapter, Adam and MLX random state every 64 updates.",
        },
        immutable=True,
    )
    print(
        f"Verified inputs, model and packages. Four trials, {epochs} epochs, {updates} updates each.",
        flush=True,
    )


def original_batches(dataset, batch_size, max_seq_length, comm_group, cfg):
    import numpy as np
    from mlx_lm.tuner.trainer import iterate_batches

    np.random.seed(cfg["seed"])
    for epoch in range(cfg["epochs"]):
        yield from iterate_batches(dataset, batch_size, max_seq_length, comm_group=comm_group)
        if epoch == 0:
            # The repo's trainer evaluates after drawing the first epoch's order.
            # Reproduce its NumPy state for epoch 2. Extra validations preserve it.
            np.random.permutation(cfg["validation_examples"])


def save_step(cache, step, model, optimizer, log, metrics):
    import mlx.core as mx
    from mlx.utils import tree_flatten

    stage = Path(tempfile.mkdtemp(prefix=".writing-", dir=cache))
    weights, state = stage / "adapters.safetensors", stage / "adam.safetensors"
    mx.save_safetensors(str(weights), dict(tree_flatten(model.trainable_parameters())))
    saved_state = dict(tree_flatten(optimizer.state))
    for index, array in enumerate(mx.random.state):
        saved_state[f"__mlx_rng_{index}"] = array
    if optimizer.step.item() != step:
        raise ValueError("Optimizer step differs from the recorded update")
    mx.save_safetensors(str(state), saved_state)
    meta = {**metrics, "sha256": one.sha(weights), "adam_sha256": one.sha(state)}
    one.write(stage / "checkpoint.json", meta)
    shutil.copyfile(log, stage / "loss.jsonl")
    stage.rename(cache / f"step-{step:04d}")
    # Retain the two newest full training states and the selectable adapter at every measurement.
    older = cache / f"step-{step - 2 * INTERVAL:04d}" / "adam.safetensors"
    if older.is_file():
        older.unlink()
    return meta


def restore_step(cache, folder, model, optimizer, rank):
    import mlx.core as mx
    from mlx.utils import tree_unflatten

    log = folder / "loss.jsonl"
    states = sorted(cache.glob("step-*"))
    if log.is_file():
        shutil.copyfile(log, cache / f"previous-attempt-{time.time_ns()}.jsonl")
    if not states:
        log.write_text("")
        return 0, 0
    current = states[-1]
    meta = one.read(current / "checkpoint.json")
    weights, state = current / "adapters.safetensors", current / "adam.safetensors"
    if one.sha(weights) != meta["sha256"] or one.sha(state) != meta["adam_sha256"]:
        raise ValueError(f"Training checkpoint failed checksum verification: {current}")
    params = mx.load(str(weights))
    one.target_check(params, rank)
    model.load_weights(list(params.items()), strict=False)
    arrays = mx.load(str(state))
    # MLX 0.32 exposes a read-only key. seed() reconstructs it from its two uint32 words.
    key = arrays.pop("__mlx_rng_0").tolist()
    mx.random.seed((key[0] << 32) | key[1])
    if mx.random.state[0].tolist() != key:
        raise ValueError("Restored MLX random key differs from the checkpoint")
    optimizer.state = tree_unflatten(arrays)
    if optimizer.step.item() != meta["step"]:
        raise ValueError("Incorrect restored Adam step")
    shutil.copyfile(current / "loss.jsonl", log)
    print(f"Restored adapter and Adam at update {meta['step']}", flush=True)
    return meta["step"], meta["trained_tokens"]


def replay_check(folder, name, current_sha):
    previous = one.read_jsonl(PRIOR / name / "loss.jsonl")
    current = [r for r in one.read_jsonl(folder / "loss.jsonl") if r["step"] <= 256]
    if [(r["kind"], r["step"]) for r in current] != [(r["kind"], r["step"]) for r in previous]:
        raise ValueError("The replay does not have the original first-epoch measurements")
    deltas = {}
    for kind, key in (("train", "train_loss"), ("validation", "validation_loss")):
        deltas[kind] = max(
            abs(a[key] - b[key]) for a, b in zip(previous, current) if a["kind"] == kind
        )
    reference_sha = one.read(PRIOR / name / "final/checkpoint.json")["sha256"]
    one.write(
        folder / "epoch1-replay.json",
        {
            "step": 256,
            "max_abs_loss_difference": deltas,
            "one_epoch_sha256": reference_sha,
            "replayed_sha256": current_sha,
            "identical_adapter": current_sha == reference_sha,
        },
    )
    if deltas["validation"] > 1e-5 or deltas["train"] > 1e-5:
        raise ValueError(f"First-epoch replay differs from the saved run: {deltas}")


def train_trial(out, name, cfg):
    import mlx.core as mx
    import mlx.optimizers as optim
    import numpy as np
    from mlx.utils import tree_flatten
    from mlx_lm import load
    from mlx_lm.tuner.trainer import TrainingArgs, train
    from mlx_lm.tuner.utils import linear_to_lora_layers

    folder = out / name
    cache = out / ".resume" / name
    cache.mkdir(parents=True, exist_ok=True)
    info = one.device(cfg["backend"])
    np.random.seed(cfg["seed"])
    mx.random.seed(cfg["seed"])
    model, tokenizer = load(str(one.model_path(cfg)))
    train_set, train_tokens = one.dataset(out, "train", tokenizer, cfg)
    valid_set, valid_tokens = one.dataset(out, "valid", tokenizer, cfg)
    model.freeze()
    mx.random.seed(cfg["seed"])
    params = {"rank": cfg["rank"], "scale": cfg["scale"], "dropout": cfg["dropout"]}
    linear_to_lora_layers(model, cfg["num_layers"], params)
    tunable = dict(tree_flatten(model.trainable_parameters()))
    one.target_check(tunable, cfg["rank"])
    one.write(
        folder / "backend.json",
        {
            "backend": cfg["backend"],
            "device_info": info,
            "trainable_parameters": sum(p.size for p in tunable.values()),
            "target_modules": sorted({k.rsplit(".", 1)[0] for k in tunable}),
            "adapter_dtypes": sorted({str(p.dtype) for p in tunable.values()}),
            "train_loss_tokens_per_epoch": train_tokens,
            "validation_loss_tokens": valid_tokens,
        },
    )
    optimizer = optim.Adam(cfg["learning_rate"], **cfg["optimizer_config"])
    start, token_offset = restore_step(cache, folder, model, optimizer, cfg["rank"])
    log = folder / "loss.jsonl"
    archive_counts = {
        r["iteration"]: r["trained_tokens"]
        for r in one.read_jsonl(one.PAPER / "loss.jsonl")
        if r["kind"] == "train"
    }

    def record(row):
        with log.open("a") as stream:
            stream.write(json.dumps(row, allow_nan=False) + "\n")

    def measure(step, tokens):
        value = one.validation(model, valid_set, cfg)
        model.train()
        metrics = {
            "step": step,
            "validation_loss": value,
            "tokens": valid_tokens,
            "trained_tokens": tokens,
        }
        record({"kind": "validation", **metrics})
        print(f"{name} validation after {step} updates: {value:.8f}", flush=True)
        if step:
            saved = save_step(cache, step, model, optimizer, log, metrics)
            if step == cfg["n"]:
                replay_check(folder, name, saved["sha256"])

    class Monitor:
        def on_train_loss_report(self, data):
            step = start + data["iteration"]
            tokens = token_offset + data["trained_tokens"]
            if step in archive_counts and tokens != archive_counts[step]:
                raise ValueError(f"Training token order differs from the paper at update {step}")
            record(
                {"kind": "train", **data, "iteration": step, "step": step, "trained_tokens": tokens}
            )
            if step in cfg["validation_updates"]:
                measure(step, tokens)

    def batches(dataset, batch_size, max_seq_length, loop, comm_group):
        return itertools.islice(
            original_batches(dataset, batch_size, max_seq_length, comm_group, cfg), start, None
        )

    if not start:
        measure(0, 0)
    if start >= cfg["n"]:
        replay_check(folder, name, one.read(cache / "step-0256/checkpoint.json")["sha256"])
    remaining = cfg["updates"] - start
    if remaining:
        args = TrainingArgs(
            batch_size=cfg["batch_size"],
            iters=remaining,
            max_seq_length=cfg["max_seq_length"],
            grad_checkpoint=cfg["grad_checkpoint"],
            grad_accumulation_steps=cfg["grad_accumulation_steps"],
            steps_per_report=1,
            steps_per_save=remaining + 1,
            adapter_file=str(cache / "trainer-final.safetensors"),
        )
        train(
            model,
            optimizer,
            train_set,
            args=args,
            iterate_batches=batches,
            training_callback=Monitor(),
        )
    positive = [r for r in one.read_jsonl(log) if r["kind"] == "validation" and r["step"]]
    best = min(positive, key=lambda r: r["validation_loss"])
    for role, step in (("best", best["step"]), ("final", cfg["updates"])):
        checkpoint = folder / role
        checkpoint.mkdir(exist_ok=True)
        src = cache / f"step-{step:04d}"
        meta = one.read(src / "checkpoint.json")
        meta.pop("adam_sha256")
        shutil.copyfile(src / "adapters.safetensors", checkpoint / "adapters.safetensors")
        one.write(
            checkpoint / "adapter_config.json",
            {"fine_tune_type": "lora", "num_layers": cfg["num_layers"], "lora_parameters": params},
        )
        one.write(checkpoint / "checkpoint.json", meta)
    one.write(
        folder / "trained.json",
        {"updates": cfg["updates"], "final_trained_tokens": positive[-1]["trained_tokens"]},
    )


def verify_trial(out, name, cfg):
    import mlx.core as mx
    from mlx_lm import load

    one.device(cfg["backend"])
    folder = out / name
    rows = one.read_jsonl(folder / "loss.jsonl")
    train_rows = [r for r in rows if r["kind"] == "train"]
    val_rows = [r for r in rows if r["kind"] == "validation"]
    if [r["step"] for r in train_rows] != list(range(1, cfg["updates"] + 1)):
        raise ValueError("Incomplete training log")
    if [r["step"] for r in val_rows] != cfg["validation_updates"]:
        raise ValueError("Incomplete validation log")
    best = min(val_rows[1:], key=lambda r: r["validation_loss"])
    checked = {}
    for role, row in (("final", val_rows[-1]), ("best", best)):
        path = folder / role
        meta = one.read(path / "checkpoint.json")
        if meta["sha256"] != one.sha(path / "adapters.safetensors") or (
            meta["step"],
            meta["validation_loss"],
        ) != (row["step"], row["validation_loss"]):
            raise ValueError(f"Checkpoint does not match the loss log: {path}")
        one.target_check(mx.load(str(path / "adapters.safetensors")), cfg["rank"])
        model, tokenizer = load(str(one.model_path(cfg)), adapter_path=str(path))
        valid, _ = one.dataset(out, "valid", tokenizer, cfg)
        value = one.validation(model, valid, cfg)
        if not math.isclose(value, row["validation_loss"], rel_tol=1e-5, abs_tol=1e-6):
            raise ValueError(
                f"Reload changed {role} validation loss from {row['validation_loss']} to {value}"
            )
        checked[role] = {**meta, "reloaded_validation_loss": value}
        del model, tokenizer
        gc.collect()
        mx.clear_cache()
    one.write(folder / "reload.json", checked)
    print(f"{name}: final and best reloaded in a fresh process.", flush=True)


def write_csvs(out):
    checkpoints, losses = [], []
    for name in one.TRIALS:
        cfg = one.read(out / "configs" / f"{name}.json")
        checked = one.read(out / name / "reload.json")
        points = {
            r["step"]: r
            for r in one.read_jsonl(out / name / "loss.jsonl")
            if r["kind"] == "validation"
        }
        common = {
            "trial": name,
            "rank": cfg["rank"],
            "alpha": cfg["alpha"],
            "learning_rate": cfg["learning_rate"],
        }
        checkpoints.append(
            {
                **common,
                "best_validation_loss": checked["best"]["validation_loss"],
                "best_step": checked["best"]["step"],
                "epoch1_loss": points[256]["validation_loss"],
                "epoch2_loss": points[512]["validation_loss"],
                "final_validation_loss": checked["final"]["validation_loss"],
                "final_step": cfg["updates"],
                "best_checkpoint": f"{name}/best",
                "final_checkpoint": f"{name}/final",
            }
        )
        losses.extend(
            {
                **common,
                "update": k,
                "validation_loss": v["validation_loss"],
                "validation_examples": cfg["validation_examples"],
                "scored_targets": v["tokens"],
            }
            for k, v in points.items()
        )
    for filename, data in (("summary.csv", checkpoints), ("validation-losses.csv", losses)):
        with (out / filename).open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=data[0])
            writer.writeheader()
            writer.writerows(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", nargs="?", default="run", choices=["run", "prepare", "train", "verify", "csv"]
    )
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--trial", choices=one.TRIALS)
    args = parser.parse_args()
    os.chdir(one.ROOT)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for key, value in one.read(PRIOR / "manifest.json")["metal_command_buffer_limits"].items():
        os.environ[key] = value
    if args.action in ("train", "verify"):
        if not args.trial:
            parser.error("Specify --trial")
        if (
            args.action == "train"
            and args.trial != "baseline"
            and not (out / "baseline/reload.json").is_file()
        ):
            raise RuntimeError("Baseline final/best reload must pass before the rank-16 trials")
        cfg = one.read(out / "configs" / f"{args.trial}.json")
        (train_trial if args.action == "train" else verify_trial)(out, args.trial, cfg)
        return
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action != "csv":
            prepare(out)
        if args.action == "prepare":
            return
        if args.action == "run":
            for name in one.TRIALS:
                folder = out / name
                folder.mkdir(exist_ok=True)
                cmd = [sys.executable, "-u", str(Path(__file__).resolve())]
                flags = ["--out", str(out), "--trial", name]
                if not (folder / "trained.json").exists():
                    print(f"Training {name} through update 768", flush=True)
                    with (folder / "console.log").open("a") as stream:
                        subprocess.run(
                            cmd + ["train"] + flags,
                            stdout=stream,
                            stderr=subprocess.STDOUT,
                            check=True,
                        )
                if not (folder / "reload.json").is_file():
                    subprocess.run(cmd + ["verify"] + flags, check=True)
        write_csvs(out)


if __name__ == "__main__":
    main()
