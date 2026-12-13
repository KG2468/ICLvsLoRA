"""Prepare the pinned FP16 model and the two HumanEval variants used by the seed-0 runs."""

import fcntl
import hashlib
import json
import os
import tempfile
from pathlib import Path

from final_project.config import load_config, model_path, write_jsonl

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = Path("runs/full-keywords-v4-reviewed-gpu-v2")
MODEL_REVISION = "15852e8c16360a2fea060d615a32b45270f8a8fc"
HUMANEVAL_REVISION = "7dce6050a7d6d172f3cc5c32aa97f52fa1a2e544"
HUMANEVAL = Path("data/seed0-followup/humaneval.jsonl")


def pinned_model(model):
    return {**model, "revision": MODEL_REVISION, "directory": "models/seed0-followup-qwen3.5-2b"}


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def prepare_humaneval(expected):
    if not HUMANEVAL.is_file():
        import pyarrow.parquet as pq
        from huggingface_hub import hf_hub_download

        parquet = hf_hub_download(
            "openai/openai_humaneval",
            "openai_humaneval/test-00000-of-00001.parquet",
            repo_type="dataset",
            revision=HUMANEVAL_REVISION,
        )
        tasks = pq.read_table(parquet).to_pylist()
        if len(tasks) != 164 or len({r["task_id"] for r in tasks}) != 164:
            raise ValueError("Expected all 164 distinct HumanEval tasks")
        rows = [
            {
                "id": r["task_id"],
                "prompt": r["prompt"],
                "test": r["test"],
                "entry_point": r["entry_point"],
            }
            for r in tasks
        ]
        HUMANEVAL.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=HUMANEVAL.parent) as staging:
            normalized = Path(staging) / HUMANEVAL.name
            write_jsonl(normalized, rows)
            if sha256(normalized) != expected:
                raise ValueError("Normalized HumanEval tasks differ from the study archive")
            normalized.replace(HUMANEVAL)
    if sha256(HUMANEVAL) != expected:
        raise ValueError(f"HumanEval file differs from the study archive: {HUMANEVAL}")


def verify_files(directory, expected):
    for name, checksum in expected.items():
        path = directory / name
        if sha256(path) == checksum:
            continue
        # Transformers serializes its download mode in tokenizer_config.json.
        # Accept the offline conversion only if restoring that flag matches every archived byte.
        if name == "tokenizer_config.json":
            settings = json.loads(path.read_text())
            if settings.get("local_files_only") is True:
                settings["local_files_only"] = False
                encoded = (
                    json.dumps(settings, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
                ).encode()
                if hashlib.sha256(encoded).hexdigest() == checksum:
                    tmp = path.with_suffix(".tmp")
                    tmp.write_bytes(encoded)
                    tmp.replace(path)
                    continue
        raise ValueError(f"Converted model file differs from the study archive: {name}")


def prepare_model(cfg, expected):
    from final_project.backend import convert, verify_model

    dest = model_path(cfg)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with (dest.parent / ".prepare.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if dest.exists():
            verify_model(cfg)
            verify_files(dest, expected)
            return
        with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
            staged = {**cfg, "model": {**cfg["model"], "directory": staging}}
            convert(staged)
            path = model_path(staged)
            verify_files(path, expected)
            marker = path / "experiment_model.json"
            provenance = json.loads(marker.read_text())
            provenance["conversion"]["mlx_path"] = str(dest)
            marker.write_text(json.dumps(provenance, indent=2) + "\n")
            path.rename(dest)


def main():
    os.chdir(ROOT)
    archive = json.loads((ARCHIVE / "provenance/local-lora/manifest.json").read_text())
    prepare_humaneval(archive["datasets"]["humaneval"])
    cfg = load_config("configs/full.toml")
    cfg["model"] = pinned_model(cfg["model"])
    prepare_model(cfg, archive["weights"])
    print(f"Verified {len(archive['weights'])} model/tokenizer files and all 164 HumanEval tasks.")


if __name__ == "__main__":
    main()
