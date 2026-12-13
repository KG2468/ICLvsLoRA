"""Run the one-epoch seed-0 MBPP sweep from the archived prompts and FP16 base."""

from __future__ import annotations

import argparse
import csv
import fcntl
import gc
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

from final_project.config import load_config, model_path, read_jsonl
from final_project.language import Language
from final_project.prompts import training_messages
from final_project.training import SupervisedDataset

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = Path("runs/full-keywords-v4-reviewed-gpu-v2")
PAPER = ARCHIVE / "adapters/seed0-n256"
STEPS = [0, 64, 128, 192, 256]
TRIALS = {
    "baseline": (8, 16, 1e-4),
    "higher-rank": (16, 32, 1e-4),
    "lower-alpha": (16, 16, 1e-4),
    "higher-lr": (16, 32, 2e-4),
}


def read(path):
    return json.loads(path.read_text())


def write(path, data, *, immutable=False):
    if immutable and path.exists() and read(path) != data:
        raise ValueError(f"Configuration changed. Choose a new output directory: {path}")
    tmp = path.with_suffix(".tmp.json")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def archived_rows(path, ids, lang):
    # Recover the input to SupervisedDataset and verify its messages byte for byte.
    prefix = training_messages(lang, {"prompt": "", "synthetic": ""})[1]["content"]
    rows = []
    for item in read_jsonl(path):
        messages = item["messages"]
        row = {
            "id": item["id"],
            "prompt": messages[1]["content"].removeprefix(prefix),
            "synthetic": messages[2]["content"],
        }
        if training_messages(lang, row) != messages:
            raise ValueError(f"Archived messages differ for {row['id']}")
        rows.append(row)
    if [row["id"] for row in rows] != ids:
        raise ValueError(f"Archived row IDs/order differ: {path}")
    return rows


def prepare(out, backend):
    from final_project.backend import verify_model

    cfg = load_config("configs/full.toml")
    original = read(ARCHIVE / "provenance/local-lora/manifest.json")
    verify_model(cfg)
    base = model_path(cfg)
    weights = {name: sha(base / name) for name in original["weights"]}
    if weights != original["weights"]:
        raise ValueError("Base weights, config or tokenizer differ from the original seed-0 run")
    if cfg["model"]["precision"] != "fp16" or cfg["generation"]["enable_thinking"]:
        raise ValueError("Expected FP16 and thinking disabled")
    ids = read(ARCHIVE / "selection-seed0-n256.json")
    train, valid = set(ids["train_ids"]), set(ids["valid_ids"])
    if len(train) != 256 or len(valid) != 16 or train & valid:
        raise ValueError("Expected disjoint 256/16 train/validation IDs")
    lang = Language(0)
    if lang.mapping != original["language_mappings_by_seed"]["0"]:
        raise ValueError("Seed-0 language mapping changed")
    inputs = out / "inputs"
    inputs.mkdir(exist_ok=True)
    for split in ("train", "valid"):
        src = PAPER / f"{split}.jsonl"
        archived_rows(src, ids[f"{split}_ids"], lang)
        shutil.copyfile(src, inputs / src.name)
    write(inputs / "selection.json", ids, immutable=True)
    write(inputs / "keyword-map.json", lang.mapping, immutable=True)
    packages = {name: importlib.metadata.version(name) for name in original["packages"]}
    if packages != original["packages"]:
        raise ValueError(f"Use the pinned training packages: {original['packages']}")
    paper_config = read(PAPER / "adapter_config.json")
    if paper_config["optimizer"] != "adam" or cfg["training"] != original["config"]["training"]:
        raise ValueError("The full configuration differs from the archived training setup")
    caps = {
        k: os.environ[k]
        for k in ("MLX_MAX_OPS_PER_BUFFER", "MLX_MAX_MB_PER_BUFFER")
        if k in os.environ
    }
    revision = Path(".cache/huggingface/hub/models--Qwen--Qwen3.5-2B/refs/main")
    manifest = {
        "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "source": str(ARCHIVE),
        "model": cfg["model"],
        "model_sha256": weights,
        "hugging_face_revision": revision.read_text().strip() if revision.exists() else None,
        "inputs_sha256": {p.name: sha(p) for p in sorted(inputs.iterdir())},
        "original_training": cfg["training"],
        "original_adapter_config": paper_config,
        "packages": packages,
        "numpy": importlib.metadata.version("numpy"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "backend": backend,
        "metal_command_buffer_limits": caps,
        "loss_mask": "mlx_lm.tuner.trainer.default_loss",
        "runner_sha256": sha(Path(__file__)),
        "loss_definition": (
            "Token-weighted cross-entropy using the repo's pinned trainer. It masks the prompt "
            "and scores the assistant text, EOS, and one padding target after EOS."
        ),
        "validation_order": "All 16 held-out examples, in the archived step-0 validation order at every measurement.",
        "checkpoint_selection": "Minimum validation loss at a positive measured update; earliest on ties.",
    }
    write(out / "manifest.json", manifest, immutable=True)
    configs = out / "configs"
    configs.mkdir(exist_ok=True)
    for name, (rank, alpha, lr) in TRIALS.items():
        trial = {
            **cfg["training"],
            "epochs": 1,
            "rank": rank,
            "alpha": alpha,
            "learning_rate": lr,
            "seed": 0,
            "n": 256,
            "updates": 256,
            "validation_updates": STEPS,
            "scale": alpha / rank,
            "dropout": paper_config["lora_parameters"]["dropout"],
            "optimizer": paper_config["optimizer"],
            "optimizer_config": paper_config["optimizer_config"]["adam"],
            "grad_accumulation_steps": paper_config["grad_accumulation_steps"],
            "lr_schedule": paper_config["lr_schedule"],
            "mask_prompt": True,
            "loss_mask": manifest["loss_mask"],
            "enable_thinking": False,
            "backend": backend,
            "model": cfg["model"],
            "target_modules_reference": str(PAPER / "adapters.safetensors"),
        }
        if trial["epochs"] * trial["n"] // trial["batch_size"] != trial["updates"]:
            raise ValueError("One epoch must be exactly 256 optimizer updates")
        write(configs / f"{name}.json", trial, immutable=True)
    print(f"Prepared four one-epoch configs; verified all {len(weights)} base files.", flush=True)


def device(backend):
    import mlx.core as mx

    mx.set_default_device(mx.cpu if backend == "cpu" else mx.gpu)
    info = mx.device_info()
    if backend == "metal" and not mx.metal.is_available():
        raise RuntimeError("Metal unavailable")
    if backend == "cuda" and "nvidia" not in str(info).lower():
        raise RuntimeError(f"NVIDIA device unavailable: {info}")
    mx.eval(mx.ones(1))
    return info


def dataset(out, split, tokenizer, cfg):
    from mlx_lm.tuner.datasets import CacheDataset

    lang = Language(0)
    ids = read(out / "inputs/selection.json")[f"{split}_ids"]
    rows = archived_rows(out / "inputs" / f"{split}.jsonl", ids, lang)
    data_cfg = {"training": cfg, "generation": cfg}
    data = SupervisedDataset(rows, tokenizer, lang, data_cfg)
    # The locked trainer uses inclusive upper bounds and pads to one past a multiple of 32.
    token_count = sum(
        min(len(tokens) + 1, cfg["max_seq_length"]) - offset for tokens, offset in data.rows
    )
    return CacheDataset(data), token_count


def validation(model, valid, cfg):
    import numpy as np
    from mlx_lm.tuner.trainer import evaluate

    state = np.random.get_state()
    try:
        np.random.seed(cfg["seed"])
        np.random.permutation(cfg["n"])  # The original loop first draws the training permutation.
        value = evaluate(model, valid, cfg["batch_size"], -1, cfg["max_seq_length"])
    finally:
        np.random.set_state(state)
    if not math.isfinite(value):
        raise FloatingPointError("Nonfinite validation loss")
    return value


def target_check(parameters, rank):
    from safetensors import safe_open

    with safe_open(str(PAPER / "adapters.safetensors"), framework="numpy") as original:
        if set(original.keys()) != set(parameters):
            raise ValueError("LoRA target modules differ from the archived adapter")
        for name, param in parameters.items():
            shape = original.get_slice(name).get_shape()
            shape[1 if name.endswith(".lora_a") else 0] = rank
            if tuple(shape) != tuple(param.shape):
                raise ValueError(f"Wrong rank or shape for {name}")


def train_trial(out, name, cfg):
    import mlx.core as mx
    import mlx.optimizers as optim
    import numpy as np
    from mlx.utils import tree_flatten
    from mlx_lm import load
    from mlx_lm.tuner.trainer import TrainingArgs, train
    from mlx_lm.tuner.utils import linear_to_lora_layers

    folder = out / name
    info = device(cfg["backend"])
    np.random.seed(cfg["seed"])
    mx.random.seed(cfg["seed"])
    model, tokenizer = load(str(model_path(cfg)))
    train_set, train_tokens = dataset(out, "train", tokenizer, cfg)
    valid_set, valid_tokens = dataset(out, "valid", tokenizer, cfg)
    model.freeze()
    mx.random.seed(cfg["seed"])  # MLX-LM train_model resets the seed before LoRA initialization.
    params = {"rank": cfg["rank"], "scale": cfg["scale"], "dropout": cfg["dropout"]}
    linear_to_lora_layers(model, cfg["num_layers"], params)
    tunable = dict(tree_flatten(model.trainable_parameters()))
    target_check(tunable, cfg["rank"])
    write(
        folder / "backend.json",
        {
            "backend": cfg["backend"],
            "device_info": info,
            "trainable_parameters": sum(p.size for p in tunable.values()),
            "target_modules": sorted({p.rsplit(".", 1)[0] for p in tunable}),
            "adapter_dtypes": sorted({str(p.dtype) for p in tunable.values()}),
            "train_loss_tokens": train_tokens,
            "validation_loss_tokens": valid_tokens,
        },
    )
    adapter_config = {
        "fine_tune_type": "lora",
        "num_layers": cfg["num_layers"],
        "lora_parameters": params,
    }
    for checkpoint in ("best", "final"):
        (folder / checkpoint).mkdir()
        write(folder / checkpoint / "adapter_config.json", adapter_config)

    def log(data):
        with (folder / "loss.jsonl").open("a") as stream:
            stream.write(json.dumps(data, allow_nan=False) + "\n")

    class Monitor:
        best = math.inf
        last = None

        def measure(self, step):
            value = validation(model, valid_set, cfg)
            model.train()
            self.last = {"step": step, "validation_loss": value, "tokens": valid_tokens}
            log({"kind": "validation", **self.last})
            print(f"{name} validation after {step} updates: {value:.8f}", flush=True)
            if step > 0 and value < self.best:
                self.best = value
                best = folder / "best"
                mx.save_safetensors(
                    str(best / "adapters.safetensors"),
                    dict(tree_flatten(model.trainable_parameters())),
                )
                write(
                    best / "checkpoint.json",
                    {**self.last, "sha256": sha(best / "adapters.safetensors")},
                )

        def on_train_loss_report(self, data):
            log({"kind": "train", "step": data["iteration"], **data})
            if data["iteration"] in cfg["validation_updates"]:
                self.measure(data["iteration"])

    monitor = Monitor()
    monitor.measure(0)
    final = folder / "final"
    args = TrainingArgs(
        batch_size=cfg["batch_size"],
        iters=cfg["updates"],
        max_seq_length=cfg["max_seq_length"],
        grad_checkpoint=cfg["grad_checkpoint"],
        grad_accumulation_steps=cfg["grad_accumulation_steps"],
        steps_per_report=1,
        steps_per_save=cfg["updates"] + 1,
        adapter_file=str(final / "adapters.safetensors"),
    )
    train(
        model,
        optim.Adam(cfg["learning_rate"], **cfg["optimizer_config"]),
        train_set,
        args=args,
        training_callback=monitor,
    )
    if monitor.last["step"] != cfg["updates"]:
        raise ValueError("Missing final validation measurement")
    write(
        final / "checkpoint.json", {**monitor.last, "sha256": sha(final / "adapters.safetensors")}
    )


def verify_trial(out, name, cfg):
    import mlx.core as mx
    from mlx_lm import load

    device(cfg["backend"])
    folder = out / name
    records = read_jsonl(folder / "loss.jsonl")
    values = {r["step"]: r["validation_loss"] for r in records if r["kind"] == "validation"}
    if list(values) != STEPS or [r["step"] for r in records if r["kind"] == "train"] != list(
        range(1, 257)
    ):
        raise ValueError(f"Incomplete training or validation log: {name}")
    best_step = min(STEPS[1:], key=values.get)
    checked = {}
    for key, step in (("final", 256), ("best", best_step)):
        path = folder / key
        meta = read(path / "checkpoint.json")
        if (meta["step"], meta["validation_loss"], meta["sha256"]) != (
            step,
            values[step],
            sha(path / "adapters.safetensors"),
        ):
            raise ValueError(f"Checkpoint metadata mismatch: {path}")
        weights = mx.load(str(path / "adapters.safetensors"))
        target_check(weights, cfg["rank"])
        del weights
        model, tokenizer = load(str(model_path(cfg)), adapter_path=str(path))
        valid, _ = dataset(out, "valid", tokenizer, cfg)
        value = validation(model, valid, cfg)
        if not math.isclose(value, values[step], rel_tol=1e-5, abs_tol=1e-6):
            raise ValueError(f"Reload changed validation loss from {values[step]} to {value}")
        checked[key] = {**meta, "reloaded_validation_loss": value}
        del model, tokenizer
        gc.collect()
        mx.clear_cache()
    write(folder / "reload.json", checked)
    print(f"{name}: verified final and best adapters in a fresh process.", flush=True)


def report(out):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = []
    fig, (full, trained) = plt.subplots(1, 2, figsize=(10, 4.8), layout="constrained")
    for (name, (rank, alpha, lr)), marker in zip(TRIALS.items(), ["o", "s", "^", "D"]):
        checked = read(out / name / "reload.json")
        best, final = checked["best"], checked["final"]
        rows.append(
            {
                "trial": name,
                "rank": rank,
                "alpha": alpha,
                "learning_rate": lr,
                "best_validation_loss": best["validation_loss"],
                "best_step": best["step"],
                "final_validation_loss": final["validation_loss"],
                "final_step": final["step"],
                "best_checkpoint": f"{name}/best",
                "final_checkpoint": f"{name}/final",
            }
        )
        records = [r for r in read_jsonl(out / name / "loss.jsonl") if r["kind"] == "validation"]
        for ax, samples in ((full, records), (trained, records[1:])):
            ax.plot(
                [r["step"] for r in samples],
                [r["validation_loss"] for r in samples],
                marker=marker,
                markersize=5,
                label=f"{name}  (r={rank}, α={alpha}, LR={lr:g})",
            )
    full.set(title="Full epoch", ylabel="Held-out MBPP loss (nats/token)", xticks=STEPS)
    trained.set(title="Trained checkpoints, expanded scale", xticks=STEPS[1:])
    for ax in (full, trained):
        ax.set_xlabel("Completed Adam updates")
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle("Synthetic MBPP validation · Qwen3.5-2B FP16 · Seed 0 · N=256")
    fig.legend(*full.get_legend_handles_labels(), loc="outside lower center", ncols=2, fontsize=9)
    fig.savefig(out / "learning-curves.png", dpi=180)
    plt.close(fig)
    with (out / "summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["run", "prepare", "train", "verify", "report"], nargs="?", default="run"
    )
    parser.add_argument("--trial", choices=TRIALS)
    parser.add_argument("--out", type=Path, default=Path("runs/seed0-lora-n256-sweep"))
    parser.add_argument(
        "--backend",
        choices=["cuda", "metal", "cpu"],
        default="metal" if sys.platform == "darwin" else "cuda",
    )
    args = parser.parse_args()
    os.chdir(ROOT)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.backend == "metal":
        os.environ.setdefault("MLX_MAX_OPS_PER_BUFFER", "12")
        os.environ.setdefault("MLX_MAX_MB_PER_BUFFER", "128")
    if args.action in ("train", "verify"):
        if not args.trial:
            parser.error("--trial is required for train and verify")
        cfg = read(out / "configs" / f"{args.trial}.json")
        if (
            args.action == "train"
            and args.trial != "baseline"
            and not (out / "baseline/reload.json").exists()
        ):
            raise ValueError("Reload the baseline final adapter before starting another trial")
        (train_trial if args.action == "train" else verify_trial)(out, args.trial, cfg)
        return
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "report":
            report(out)
            return
        prepare(out, args.backend)
        if args.action == "prepare":
            return
        for name in TRIALS:
            folder = out / name
            cmd = [sys.executable, "-u", str(Path(__file__).resolve())]
            flags = ["--out", str(out), "--backend", args.backend, "--trial", name]
            if not (folder / "final/checkpoint.json").exists():
                if folder.exists():
                    folder.rename(out / f"interrupted-{name}-{time.time_ns()}")
                folder.mkdir()
                print(f"Training {name} on {args.backend}", flush=True)
                with (folder / "console.log").open("w") as stream:
                    subprocess.run(
                        cmd + ["train"] + flags, stdout=stream, stderr=subprocess.STDOUT, check=True
                    )
            subprocess.run(cmd + ["verify"] + flags, check=True)
        report(out)


if __name__ == "__main__":
    main()
