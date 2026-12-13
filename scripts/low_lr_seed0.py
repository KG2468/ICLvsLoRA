"""Run the lower-rate seed-0 trials with the pinned three-epoch trainer."""

from __future__ import annotations

import argparse
import csv
import fcntl
import importlib.metadata
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import extend_seed0_lora_sweep as sweep
import seed0_lora_sweep as one

PREVIOUS = sweep.OUTPUT
OUT = Path("runs/seed0-lora-low-lr")
TRIALS = {
    "r8-a16-lr5e-5": ("baseline", 5e-5),
    "r16-a32-lr5e-5": ("higher-rank", 5e-5),
    "r8-a16-lr1e-5": ("baseline", 1e-5),
}
FIRST, SECOND, OPTIONAL = TRIALS


def prepare():
    source = one.read(PREVIOUS / "manifest.json")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if head != source["git_commit"] or one.sha(Path(sweep.__file__)) != source["runner_sha256"]:
        raise ValueError("Three-epoch implementation or Git revision changed")
    if one.sha(Path(one.__file__)) != source["one_epoch_runner_sha256"]:
        raise ValueError("Base protocol implementation changed")
    packages = {**source["packages"], "numpy": source["numpy"]}
    if any(importlib.metadata.version(k) != v for k, v in packages.items()):
        raise ValueError("Training library version changed")
    model = one.model_path(source)
    if any(one.sha(model / k) != v for k, v in source["model_sha256"].items()):
        raise ValueError("FP16 model or tokenizer differs from the earlier sweep")
    inputs = OUT / "inputs"
    inputs.mkdir(exist_ok=True)
    for filename, hexdigest in source["inputs_sha256"].items():
        src, dst = PREVIOUS / "inputs" / filename, inputs / filename
        if one.sha(src) != hexdigest or (dst.exists() and one.sha(dst) != hexdigest):
            raise ValueError(f"Input changed: {filename}")
        if not dst.exists():
            shutil.copyfile(src, dst)
    (OUT / "configs").mkdir(exist_ok=True)
    for name, (reference, rate) in TRIALS.items():
        cfg = one.read(PREVIOUS / "configs" / f"{reference}.json")
        assert (cfg["n"], cfg["seed"], cfg["epochs"], cfg["updates"]) == (256, 0, 3, 768)
        assert cfg["validation_updates"] == list(range(0, 769, 64))
        one.write(OUT / "configs" / f"{name}.json", {**cfg, "learning_rate": rate}, immutable=True)
    one.write(
        OUT / "manifest.json",
        {
            "git_commit": head,
            "reference_manifest": str(PREVIOUS / "manifest.json"),
            "reference_manifest_sha256": one.sha(PREVIOUS / "manifest.json"),
            "trainer_sha256": source["runner_sha256"],
            "driver_sha256": one.sha(Path(__file__)),
            "model": source["model"],
            "model_sha256": source["model_sha256"],
            "inputs_sha256": source["inputs_sha256"],
            "packages": packages,
            "backend": source["backend"],
            "metal_command_buffer_limits": source["metal_command_buffer_limits"],
            "loss_definition": source["loss_definition"],
            "training_order": source["training_order"],
            "required_trials": [FIRST, SECOND],
            "conditional_trial": OPTIONAL,
            "conditional_rule": "Run rank 8 at 1e-5 if rank 8 at 5e-5 beats the incumbent best held-out loss, reaches its earliest minimum by update 640, and the last two measured losses are above that minimum.",
            "selection": "Lowest positive-update MBPP validation loss across all completed prior and new trials. Prefer incumbent order on ties and the earliest within a trial.",
        },
        immutable=True,
    )
    print("Verified current revision, model, splits, targets and three-epoch configs.", flush=True)


def check_epoch_one_inputs(folder, name, adapter_sha):
    # These rates are new. Compare minibatch identity and the common starting model
    # against the earlier same-rank run, rather than comparing trained weights.
    reference, _ = TRIALS[name]
    old = one.read_jsonl(PREVIOUS / reference / "loss.jsonl")
    new = one.read_jsonl(folder / "loss.jsonl")

    def signature(rows):
        return [(r["kind"], r["step"], r["trained_tokens"]) for r in rows if r["step"] <= 256]

    if signature(old) != signature(new):
        raise ValueError("First-epoch order or checkpoint schedule changed")
    if (
        new[0]["validation_loss"] != old[0]["validation_loss"]
        or new[1]["train_loss"] != old[1]["train_loss"]
    ):
        raise ValueError("Fresh initialization or first minibatch changed")
    one.write(
        folder / "epoch1-input-check.json",
        {
            "reference": str(PREVIOUS / reference),
            "matched_train_updates": 256,
            "matched_validation_measurements": 5,
            "trained_tokens": 16629,
            "initial_validation_loss": new[0]["validation_loss"],
            "first_batch_loss": new[1]["train_loss"],
            "new_update_256_adapter_sha256": adapter_sha,
        },
    )


def power():
    if sys.platform != "darwin":
        return False, None
    raw = subprocess.check_output(["/usr/bin/pmset", "-g", "batt"], text=True)
    m = re.search(r"(\d+)%", raw)
    return "Battery Power" in raw, int(m[1]) if m else None


def power_event(action, trial, pct):
    log = OUT / trial / "loss.jsonl"
    lines = log.read_bytes().splitlines() if log.exists() else []
    row = json.loads(lines[-1]) if lines else {}
    data = {
        "event": action,
        "trial": trial,
        "step": row.get("step"),
        "battery_percent": pct,
        "utc": datetime.now(UTC).isoformat(),
    }
    with (OUT / "runtime-events.jsonl").open("a") as f:
        print(json.dumps(data), file=f, flush=True)
    print(data, flush=True)


def train_with_power_guard(name, cmd):
    with (
        (OUT / name / "console.log").open("a") as log,
        subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT) as proc,
    ):
        stopped = False
        while proc.poll() is None:
            battery, pct = power()
            if battery and pct is not None and pct <= 7 and not stopped:
                proc.send_signal(signal.SIGSTOP)
                stopped = True
                power_event("paused on low battery", name, pct)
            elif stopped and not battery:
                proc.send_signal(signal.SIGCONT)
                stopped = False
                power_event("resumed on external power", name, pct)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, cmd)


def run_trial(name):
    folder = OUT / name
    folder.mkdir(exist_ok=True)
    cmd = [sys.executable, "-u", str(Path(__file__).resolve())]
    if not (folder / "trained.json").exists():
        print("Training", name, flush=True)
        train_with_power_guard(name, cmd + ["train", name])
    if not (folder / "reload.json").exists():
        subprocess.run(cmd + ["verify", name], check=True)


def validation(folder):
    return [r for r in one.read_jsonl(folder / "loss.jsonl") if r["kind"] == "validation"]


def conditional_trial():
    points = validation(OUT / FIRST)[1:]
    best = min(points, key=lambda r: r["validation_loss"])
    threshold = min(
        one.read(PREVIOUS / n / "reload.json")["best"]["validation_loss"] for n in one.TRIALS
    )
    ok = (
        best["validation_loss"] < threshold
        and best["step"] <= 640
        and all(r["validation_loss"] > best["validation_loss"] for r in points[-2:])
    )
    one.write(
        OUT / "conditional-trial.json",
        {
            "trial": OPTIONAL,
            "run": ok,
            "rank8_5e5_best_step": best["step"],
            "rank8_5e5_best_validation_loss": best["validation_loss"],
            "incumbent_best_loss": threshold,
            "last_two_validation_losses": [r["validation_loss"] for r in points[-2:]],
        },
        immutable=True,
    )
    print("Optional trial", "included" if ok else "not triggered", flush=True)
    return ok


def write_csv(path, rows):
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    temp.replace(path)


def select(names):
    summary = []
    losses = []
    for base, trial_names in [(PREVIOUS, one.TRIALS), (OUT, names)]:
        for n in trial_names:
            folder = base / n
            cfg = one.read(base / "configs" / f"{n}.json")
            rows = validation(folder)
            assert [r["step"] for r in rows] == list(range(0, 769, 64)) and all(
                r["tokens"] == 1295 for r in rows
            )
            verified = one.read(folder / "reload.json")
            best = verified["best"]
            final = verified["final"]
            assert best["validation_loss"] == min(r["validation_loss"] for r in rows[1:])
            for role, point in verified.items():
                assert one.sha(folder / role / "adapters.safetensors") == point["sha256"]
            info = {
                "trial": n,
                "rank": cfg["rank"],
                "alpha": cfg["alpha"],
                "learning_rate": cfg["learning_rate"],
            }
            summary.append(
                {
                    **info,
                    "best_validation_loss": best["validation_loss"],
                    "best_step": best["step"],
                    "epoch1_loss": rows[4]["validation_loss"],
                    "epoch2_loss": rows[8]["validation_loss"],
                    "final_validation_loss": final["validation_loss"],
                    "best_checkpoint": str(folder / "best"),
                    "final_checkpoint": str(folder / "final"),
                    "best_sha256": best["sha256"],
                }
            )
            losses.extend(
                {
                    **info,
                    "update": r["step"],
                    "validation_loss": r["validation_loss"],
                    "validation_examples": 16,
                    "scored_targets": r["tokens"],
                }
                for r in rows
            )
    write_csv(OUT / "summary.csv", summary)
    write_csv(OUT / "validation-losses.csv", losses)
    winner = min(summary, key=lambda r: r["best_validation_loss"])
    one.write(OUT / "selected-checkpoint.json", winner, immutable=True)
    print("Validation selection", winner, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["run", "prepare", "train", "verify"], nargs="?", default="run"
    )
    parser.add_argument("trial", choices=list(TRIALS), nargs="?")
    args = parser.parse_args()
    os.chdir(one.ROOT)
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ.update(one.read(PREVIOUS / "manifest.json")["metal_command_buffer_limits"])
    if args.action in ("train", "verify"):
        cfg = one.read(OUT / "configs" / f"{args.trial}.json")
        if args.action == "train":
            # Substitute the first-epoch audit only inside this fresh worker process.
            # The archived trainer, numerical path, and all checkpoint routines stay pinned.
            sweep.replay_check = check_epoch_one_inputs
            sweep.train_trial(OUT, args.trial, cfg)
        else:
            sweep.verify_trial(OUT, args.trial, cfg)
        return
    with (OUT / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prepare()
        if args.action == "prepare":
            return
        run_trial(FIRST)
        run_trial(SECOND)
        names = [FIRST, SECOND]
        if conditional_trial():
            run_trial(OPTIONAL)
            names.append(OPTIONAL)
        select(names)


if __name__ == "__main__":
    main()
