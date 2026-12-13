# Reproduce the seed-0 LoRA follow-up

These runs use Qwen3.5-2B in FP16, seed 0, and the synthetic MBPP examples and prompts archived in upstream commit `2599985379d8b5ab405f0cbbd5dafa27baf40dc0`. N counts training examples. With batch size 1, one epoch takes 64 updates at N=64 and 256 updates at N=256. The follow-up runs used MLX on an Apple M4 Max, with Metal command buffers limited to 12 operations and 128 MB.

## Prepare a checkout

Run the commands from the repository root on an Apple silicon Mac with Git and uv installed. Use the same checkout revision throughout a run so training and evaluation manifests agree.

```sh
uv sync --frozen --python 3.12.12
uv run python scripts/seed0_assets.py
uv run python scripts/seed0_lora_sweep.py prepare --backend metal
```

The first script downloads the pinned Qwen and HumanEval revisions and verifies all five archived model/tokenizer hashes and the normalized HumanEval task file. The second checks the archived MBPP prompts, split IDs, keyword map and training configuration. It writes four one-epoch configs. Both steps can be run again.

## N=64 baseline, one epoch

This is the shortest path to the small-N result. It trains the rank-8, alpha-16 adapter at LR 1e-4 for 64 updates, reloads the epoch-end adapter in a fresh process, then evaluates it on 164 strict synthetic and 164 ordinary Python HumanEval prompts. The evaluator also regrades the saved answers.

```sh
uv run python scripts/seed0_small_n_epoch1.py run --trial baseline --n 64
uv run python scripts/score_seed0_small_epoch1.py run --n 64
```

The checkpoint is in `runs/seed0-lora-n16-n64-epoch1/n64/baseline/final/`. The sibling `evaluation/` directory contains `scores.csv`, `per-task.csv`, `results.jsonl` and `complete.json`. An epoch-two measurement at this size would require a checkpoint at update 128. The small-N trainer also accepts `--n 16`.

## N=256 sweep and HumanEval

Run the stages in order. The first command trains the baseline and verifies that its final and best adapters reload before starting the rank-16 trials. The second command evaluates the baseline saved at update 256. The other three commands reproduce the three-epoch sweep, checkpoint selection and evaluation of the selected adapter.

```sh
uv run python scripts/seed0_lora_sweep.py run --backend metal
uv run python scripts/score_seed0_epoch1.py run --trial baseline
uv run python scripts/extend_seed0_lora_sweep.py run
uv run python scripts/low_lr_seed0.py run
uv run python scripts/score_seed0_selected.py run
```

To reproduce just the one-epoch N=256 baseline, use `uv run python scripts/seed0_lora_sweep.py run --backend metal --trial baseline` followed by `uv run python scripts/score_seed0_epoch1.py run --trial baseline`.

| Trial | Rank | Alpha | Constant learning rate |
| --- | ---: | ---: | ---: |
| Paper baseline | 8 | 16 | 1e-4 |
| Higher rank | 16 | 32 | 1e-4 |
| Lower alpha | 16 | 16 | 1e-4 |
| Higher LR | 16 | 32 | 2e-4 |
| Lower LR, rank 8 | 8 | 16 | 5e-5 |
| Lower LR, rank 16 | 16 | 32 | 5e-5 |
| Lowest LR, rank 8 | 8 | 16 | 1e-5 |

The first four trials have an initial one-epoch run. Their three-epoch extensions replay epoch one from the same seed, check it against the saved trajectory and continue Adam through update 768. The lower rates start fresh and use the same three-epoch schedule. The 1e-5 run is conditional on the rank-8, 5e-5 run improving on the preceding trials, reaching its minimum by update 640, and having its last two losses above that minimum. The driver records the decision.

All trials use Adam, batch size 1, the last 16 layers and the same 124 target modules as the archived adapter. The loss is the token-weighted mean cross-entropy on 16 fixed held-out synthetic MBPP prompts. The pinned trainer masks the prompt and scores assistant text, EOS and one padding target after EOS, totaling 1,295 targets per measurement. Validation runs at update 0 and every 64 updates through 768 for N=256. At N=64 it runs every 16 updates through 64. The lowest measured loss after the first update determines the best trained checkpoint, with ties going to the earlier update. Both `best/` and `final/` contain reloadable LoRA adapters.

HumanEval uses the same archived prompts and task-specific generation seeds for both training sizes. Each task gets one sampled attempt under the study protocol. The first turn has thinking enabled and a 2,048-token budget. A length-limited first turn receives the stock 750-token code-only follow-up. Both benchmark variants use the repository's strict scorer and sandboxed tests.

## Export and verify

After the three evaluations finish, export the scores and learning-curve data.

```sh
uv run python scripts/export_seed0_results.py
uv run python scripts/plot_seed0_validation.py
```

`runs/seed0-lora-tables/` contains `validation-losses.csv` (one row per update and trial), `validation-summary.csv` (best step and loss per trial), and `humaneval.csv` (pass counts, denominators, checkpoint epoch, step and SHA-256). The exporter checks the training logs, the saved adapter hashes and the 164 distinct task records per benchmark. The plot is written to `runs/seed0-lora-low-lr/learning-curves.png`. To plot other copies of the tables, pass `--points`, `--summary` and `--output` to the plot script.

To independently regrade any completed evaluation from saved generations, pass its directory to the replay script. For example, run the following for N=64.

```sh
uv run python scripts/replay_seed0_humaneval.py runs/seed0-lora-n16-n64-epoch1/n64/baseline/evaluation
```

The other evaluation directories are `runs/seed0-lora-n256-epoch1-humaneval/baseline/evaluation` and `runs/seed0-lora-low-lr/evaluation`. Replay checks both grader controls and verifies the initial and final outcome for every saved task.
