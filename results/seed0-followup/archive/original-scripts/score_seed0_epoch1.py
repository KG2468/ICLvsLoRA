"""Evaluate a saved seed-0, N=256 epoch-one adapter with the study's HumanEval protocol."""

import argparse
import fcntl
import importlib.metadata
import os
import subprocess
from pathlib import Path

import score_seed0_selected as evaluator
import seed0_lora_sweep as sweep

from final_project import experiment

TRAINING = Path("runs/seed0-lora-n256-sweep")
ORIGINAL_EVALUATION = Path("runs/seed0-lora-low-lr/evaluation")
OUTPUT = Path("runs/seed0-lora-n256-epoch1-humaneval")


def copy_verified(source, target, checksum):
    if sweep.sha(source) != checksum:
        raise ValueError(f"Input changed: {source}")
    if target.exists():
        if sweep.sha(target) != checksum:
            raise ValueError(f"Existing evaluation input differs: {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(source.read_bytes())
    tmp.replace(target)


def prepare(trial, run):
    cfg = sweep.read(TRAINING / "configs" / f"{trial}.json")
    if (cfg["n"], cfg["seed"], cfg["epochs"], cfg["updates"]) != (256, 0, 1, 256):
        raise ValueError("Expected the seed-0 N=256 one-epoch training configuration")
    adapter = TRAINING / trial / "final"
    meta = sweep.read(adapter / "checkpoint.json")
    reload = sweep.read(adapter.parent / "reload.json")["final"]
    if meta["step"] != 256 or sweep.sha(adapter / "adapters.safetensors") != meta["sha256"]:
        raise ValueError("Epoch-one checkpoint failed verification")
    if (
        reload["sha256"] != meta["sha256"]
        or abs(reload["reloaded_validation_loss"] - meta["validation_loss"]) > 1e-5
    ):
        raise ValueError("Epoch-one adapter differs from the reload-tested checkpoint")
    previous = sweep.read(ORIGINAL_EVALUATION / "manifest.json")
    training = sweep.read(TRAINING / "manifest.json")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if training["git_commit"] != head or previous["git_commit"] != head:
        raise ValueError("Training or comparison evaluation used a different project revision")
    if sweep.sha(Path(evaluator.__file__)) != previous["runner_sha256"]:
        raise ValueError("The HumanEval driver differs from the prior evaluation")
    for name, expected in previous["implementation_sha256"].items():
        if sweep.sha(Path(experiment.__file__).parent / name) != expected:
            raise ValueError(f"Project evaluation implementation changed: {name}")
    for name, expected in previous["packages"].items():
        if importlib.metadata.version(name) != expected:
            raise ValueError(f"Evaluation package differs: {name}")
    if training["model_sha256"] != previous["base_and_tokenizer_sha256"]:
        raise ValueError("Base model or tokenizer differs between training and the comparison")
    copy_verified(
        TRAINING / "inputs/keyword-map.json",
        run / "inputs/keyword-map.json",
        training["inputs_sha256"]["keyword-map.json"],
    )
    copy_verified(
        ORIGINAL_EVALUATION / "inputs/humaneval.jsonl",
        run / "evaluation/inputs/humaneval.jsonl",
        previous["input_verification"]["humaneval_sha256"],
    )
    # The shared evaluator reads its training manifest and checkpoint from this run directory.
    sweep.write(
        run / "manifest.json",
        {
            "git_commit": head,
            "source_training": str(TRAINING / "configs" / f"{trial}.json"),
            "reference_evaluation": str(ORIGINAL_EVALUATION),
            "model_sha256": training["model_sha256"],
            "packages": previous["packages"],
            "metal_command_buffer_limits": training["metal_command_buffer_limits"],
            "backend": training["backend"],
            "driver_sha256": sweep.sha(Path(__file__)),
        },
        immutable=True,
    )
    sweep.write(
        run / "selected-checkpoint.json",
        {
            "trial": trial,
            "n": 256,
            "seed": 0,
            "epoch": 1,
            "selection_rule": "Prespecified final checkpoint of one epoch",
            "rank": cfg["rank"],
            "alpha": cfg["alpha"],
            "learning_rate": cfg["learning_rate"],
            "best_checkpoint": str(adapter),
            "best_step": meta["step"],
            "best_sha256": meta["sha256"],
            "epoch1_validation_loss": meta["validation_loss"],
        },
        immutable=True,
    )
    evaluator.follow.OUT = run
    evaluator.OUT = run / "evaluation"
    evaluation_cfg, archived, work = evaluator.get_inputs()
    evaluation_cfg["experiment"]["name"] = f"seed0-n256-epoch1-{trial}-humaneval"
    evaluation_cfg["training"] = {k: cfg[k] for k in evaluation_cfg["training"]}
    if evaluation_cfg["generation"] != previous["configuration"]["generation"]:
        raise ValueError("Decoding configuration differs from the comparison")
    print(
        f"Verified {trial} update {meta['step']}, {len(work)} HumanEval prompts and seeds.",
        flush=True,
    )
    return evaluation_cfg, archived, work


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("--trial", choices=tuple(sweep.TRIALS), default="baseline")
    args = parser.parse_args()
    os.chdir(sweep.ROOT)
    run = OUTPUT / args.trial
    run.mkdir(parents=True, exist_ok=True)
    with (run / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        cfg, archived, work = prepare(args.trial, run)
        if args.action == "run":
            evaluator.sandbox_preflight()
            evaluator.evaluate(cfg, archived, work)


if __name__ == "__main__":
    main()
