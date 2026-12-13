# Full experiment results

The seed-0 follow-up has 12 completed training runs, 6,464 logged optimizer updates, 116 validation measurements, and 984 HumanEval task outcomes. The four original N=256 configurations each have a one-epoch run and a three-epoch run. The three-epoch runs replayed the first epoch before continuing Adam, so the update count includes the replays.

| Run | Training | Results |
| --- | --- | --- |
| Initial N=256 sweep | Four configurations through update 256 | [Run data and adapters](runs/seed0-lora-n256-sweep/) · [Learning curves](runs/seed0-lora-n256-sweep/learning-curves.png) · [Report](runs/seed0-lora-n256-sweep/report.pdf) |
| Three-epoch N=256 sweep | Same four configurations through update 768 | [Run data and adapters](runs/seed0-lora-n256-3epochs/) · [Learning curves](runs/seed0-lora-n256-3epochs/learning-curves.png) · [Report](runs/seed0-lora-n256-3epochs/report.pdf) |
| Lower-rate N=256 sweep | Three additional configurations through update 768 | [Run data, selection and adapters](runs/seed0-lora-low-lr/) · [Seven-trial learning curves](runs/seed0-lora-low-lr/learning-curves.png) · [Report](runs/seed0-lora-low-lr/report.pdf) |
| N=64 baseline | One epoch through update 64 | [Training loss, adapters and evaluation](runs/seed0-lora-n16-n64-epoch1/n64/baseline/) |
| N=16 follow-up | Input preparation and base-model validation only | [Inputs](runs/seed0-lora-n16-n64-epoch1/n16/inputs/) · [Base validation](runs/seed0-lora-n16-n64-epoch1/base-validation.json) |

The CSVs give one row per completed training run, optimizer update, validation measurement, or evaluated task. [Training runs](../all-training-runs.csv) · [Training losses](../all-training-losses.csv) · [Validation losses](../all-validation-losses.csv) · [HumanEval task scores](../all-humaneval-tasks.csv)

## Adapter checkpoints

Each completed run has a `best/` and `final/` adapter directory in Git with weights, LoRA configuration and checkpoint metadata. The index identifies each role by run, step, validation loss and SHA-256. It also lists the 84 intermediate adapters saved every 64 updates across the seven three-epoch runs. [Checkpoint index](../checkpoint-index.csv)

For a best or final adapter, `adapter_path` is relative to the repository root. For an intermediate adapter, download the ZIP named in `release_asset` and use the path inside it. Each intermediate checkpoint has its trial's adapter configuration. Updates 704 and 768 also retain the Adam and MLX random state. [Downloadable checkpoint archives](https://github.com/gsankar967/ICLvsLoRA/releases/tag/seed0-results-v1) · [ZIP checksums](../release-SHA256SUMS)

## HumanEval

Each directory includes the per-task grades, scoring configuration, benchmark inputs, generation seeds, token counts and verification records. All three evaluated checkpoints are from the end of epoch one.

The `results_sha256` in each completion record identifies the original generation log that was regraded. The task tables record those grades. Running the evaluation from the reproduction guide writes full responses in the local run directory.

| Checkpoint | Strict synthetic | Ordinary Python | Evaluation |
| --- | ---: | ---: | --- |
| N=64, LR 1e-4, update 64 | 0/164 | 0/164 | [N=64 baseline](runs/seed0-lora-n16-n64-epoch1/n64/baseline/evaluation/) |
| N=256, LR 1e-4, update 256 | 7/164 | 0/164 | [N=256 baseline](runs/seed0-lora-n256-epoch1-humaneval/baseline/evaluation/) |
| N=256, LR 5e-5, update 256 | 18/164 | 23/164 | [N=256 validation-selected checkpoint](runs/seed0-lora-low-lr/evaluation/) |

The combined download includes all 984 task outcomes, the three evaluated adapters, and the scoring and verification tables. [Combined HumanEval ZIP](https://github.com/gsankar967/ICLvsLoRA/releases/download/seed0-results-v1/seed0-humaneval-outcomes-and-adapters.zip)

## Reproduction and original study

The independent N=64 training run reproduced the epoch-one adapter byte for byte. Fresh generations on synthetic `HumanEval/45` and ordinary Python `HumanEval/13` reproduced the original texts and grades. The spot-check table records their matching output hashes. [Reproduction run](reproduction/runs/seed0-lora-n16-n64-epoch1/n64/baseline/) · [Spot checks](reproduction/spot-check/matches.csv)

The interrupted lower-alpha attempt stopped at update 37, and the subsequent official run restarted from the base. An earlier baseline pilot used a different loss mask and stopped at update 121. The official comparisons above use the pinned trainer. [Interrupted run](diagnostics/interrupted-seed0-lower-alpha-through-37/) · [Earlier loss-mask pilot](diagnostics/superseded-assistant-eos-seed0-sweep/) · [Original run scripts](original-scripts/)

The original main study has 12,306 strict-scored task records across seeds 0, 1 and 2, including the N=16, N=64 and N=256 conditions. All 35 benchmark splits and the nine main-study adapters were already in the repository. [Main-study task scores CSV](../main-study-task-scores.csv) · [Original summary](../../../runs/full-keywords-v4-reviewed-gpu-v2/summary.csv) · [Original benchmark splits](../../../runs/full-keywords-v4-reviewed-gpu-v2/splits/) · [Main-study adapters](../../../runs/full-keywords-v4-reviewed-gpu-v2/adapters/) · [Additional analyses](../../../runs/full-keywords-v4-reviewed-gpu-v2/analysis/)

To verify the files in this directory, run `shasum -a 256 -c SHA256SUMS` here. The reproduction guide covers training and evaluation from a fresh checkout. [Archive checksums](SHA256SUMS) · [Reproduction guide](../../../docs/seed0-followup.md)
