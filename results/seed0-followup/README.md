# Measured seed-0 results


The full archive includes the 12 completed training runs, their adapter checkpoints, and task-level scores for every evaluated condition. [Browse the run archive](archive/) · [Download the result bundles](https://github.com/gsankar967/ICLvsLoRA/releases/tag/seed0-results-v1)

The four initial and three lower-rate N=256 trials each ran through update 768 (three epochs). The smallest held-out synthetic MBPP loss was 0.717253 at update 256 for rank 8, alpha 16 and LR 5e-5. HumanEval was run on that saved checkpoint and on three epoch-one baseline checkpoints. Every table below uses only seed 0.

| Training examples | Learning rate | Evaluated update | Checkpoint epoch | MBPP validation loss | Strict synthetic HumanEval | Ordinary Python HumanEval |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1e-4 | 16 | 1 | unavailable | 7/164 | 72/164 |
| 64 | 1e-4 | 64 | 1 | 0.987608 | 0/164 | 0/164 |
| 256 | 1e-4 | 256 | 1 | 0.728344 | 7/164 | 0/164 |
| 256 | 5e-5 | 256 | 1 | 0.717253 | 18/164 | 23/164 |

All four checkpoints have rank 8 and alpha 16. Each denominator counts distinct HumanEval tasks with one sampled attempt. Independent replay covered the 984 outcomes at N=64 and N=256. The 328 N=16 outcomes come from separate evaluation logs. The validation loss field is blank for this checkpoint because the separate validation sweep is not verified to use these exact weights.

- [HumanEval scores and checkpoint hashes](humaneval.csv)
- [Best and final validation losses for each N=256 trial](validation-summary.csv)
- [All 91 N=256 validation measurements for plotting](validation-losses.csv)

The N=64 and N=256 runs used Apple M4 Max Metal, Qwen3.5-2B FP16, and the protocol from upstream revision `2599985379d8b5ab405f0cbbd5dafa27baf40dc0`. The [reproduction guide](../../docs/seed0-followup.md) covers training, checkpoint selection, grading and verification. To plot these CSVs directly from the repository root, run the following.

```sh
uv run python scripts/plot_seed0_validation.py \
  --points results/seed0-followup/validation-losses.csv \
  --summary results/seed0-followup/validation-summary.csv \
  --output learning-curves.png
```

See [paper reproduction](../../docs/paper.md) for the compact task records and the N=16 merge. The original MLX exporter produces only the N=64 and N=256 rows. Keep its output separate from this four-checkpoint table.

## N=64 epoch-one HumanEval verification

Each row in the task-level CSV records the final grade, generation seed, first-turn token count and any code-only follow-up. The counts below cover all 164 tasks per language at update 64. [Per-task results](n64-epoch1/per-task.csv) · [Verification counts](n64-epoch1/verification.csv)

| Benchmark | Parse error | Required function missing | Failed during execution | Passed |
| --- | ---: | ---: | ---: | ---: |
| Strict synthetic | 127 | 32 | 5 | 0 |
| Ordinary Python | 91 | 55 | 18 | 0 |

Regrading the 328 saved answers reproduced every outcome. The same grader passed all 164 official reference solutions in ordinary Python and all 164 after conversion to the seed-0 synthetic language. Retraining reproduced the saved adapter byte for byte. Fresh generations for synthetic `HumanEval/45` and ordinary Python `HumanEval/13` matched the saved outputs and grades.
