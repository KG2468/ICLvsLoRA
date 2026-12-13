# Measured seed-0 results

The four initial and three lower-rate N=256 trials each ran through update 768 (three epochs). The smallest held-out synthetic MBPP loss was 0.717253 at update 256 for rank 8, alpha 16 and LR 5e-5. HumanEval was run on that saved checkpoint and on the two epoch-one baseline checkpoints. Every table below uses only seed 0.

| Training examples | Learning rate | Evaluated update | Checkpoint epoch | MBPP validation loss | Strict synthetic HumanEval | Ordinary Python HumanEval |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 1e-4 | 64 | 1 | 0.987608 | 0/164 | 0/164 |
| 256 | 1e-4 | 256 | 1 | 0.728344 | 7/164 | 0/164 |
| 256 | 5e-5 | 256 | 1 | 0.717253 | 18/164 | 23/164 |

All three checkpoints have rank 8 and alpha 16. Each denominator counts distinct HumanEval tasks with one sampled attempt. Independent replay of all 984 saved task outcomes reproduced these counts.

- [HumanEval scores and checkpoint hashes](humaneval.csv)
- [Best and final validation losses for each N=256 trial](validation-summary.csv)
- [All 91 N=256 validation measurements for plotting](validation-losses.csv)

The runs used Apple M4 Max Metal, Qwen3.5-2B FP16, and the protocol from upstream revision `2599985379d8b5ab405f0cbbd5dafa27baf40dc0`. The [reproduction guide](../../docs/seed0-followup.md) covers training, checkpoint selection, grading and verification. To plot these CSVs directly from the repository root, run the following.

```sh
uv run python scripts/plot_seed0_validation.py \
  --points results/seed0-followup/validation-losses.csv \
  --summary results/seed0-followup/validation-summary.csv \
  --output learning-curves.png
```
