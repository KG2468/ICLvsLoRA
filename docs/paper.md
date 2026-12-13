# Reproducing the CS182 report

Run `python scripts/reproduce_paper.py` at the repository root with Python 3.10+.
Open `build/paper/index.html` locally. Use `--out DIRECTORY` to choose another output folder.
The script reads saved outcomes and does not execute generated programs. It needs no
network, packages, model weights, GPU, or local training runs. To run the regression checks,
use `python tests/test_paper_reproduction.py`.

## Small checkout

After these files are published, the following commands avoid downloading the model artifacts.

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/gsankar967/ICLvsLoRA.git
cd ICLvsLoRA
git sparse-checkout set results scripts docs tests
python scripts/reproduce_paper.py
```

## Reading the outputs

Numbered CSVs follow the report's table order. Percentages are on a 0–100 scale.
Tables 1, 2 and 6 use strict final answers. Table 2's last column counts tasks
solved in both languages by a single setting. Table 7's last column counts tasks
solved by both methods in one language. Figure files are standalone SVGs redrawn
from the same measurements, with the two method schematics drawn directly in code.
The HTML and SVG layout differs from the typeset paper.

| Tables | Figures | Experiment and source |
|---|---|---|
| 1, 8–11 | 3, 4 | Three epochs, three seeds. Figure 3 uses 10,000 paired task resamples with RNG seed 182. See three_seed_contrasts.csv for intervals, joint passes and removal of the first 32 tasks. |
| 2, 6, 7, 12, 13 | | Seed-0 follow-up and reference checkpoints. Table 7 uses one-epoch LoRA, including the lower learning rate at N=256. |
| 3–5 | 1, 2, 5–7 | Protocol, validation and training. Figures 5 and 6 omit update zero. Figure 7 uses ten-update intervals plus the final update. |

The additional CSVs give per-seed passes, paired tests, a pilot exclusion (remove
HumanEval/0 through /31), GPQA overlap, ordinary Python recovery and checkpoint IDs.
The script pairs by seed and task ID, checks completeness, and verifies the follow-up
counts against the checkpoint summaries. The strongest-setting comparison is descriptive.
Its exact two-sided McNemar test uses discordant pairs. Table 9 uses the paper's
continuity correction at 25 or more discordances and also reports an exact sign
randomization that swaps all seeds for a given task together. Wilson intervals describe
variation across problems, not seed uncertainty.

## Where the inputs came from

- `results/paper/original.csv.gz` contains 12,306 rows projected from
  `runs/full-keywords-v4-reviewed-gpu-v2/analysis/generous-all-seeds/scores.jsonl`.
  It uses strict outcomes, recovery method and permissive outcomes. Extraction-only
  accepts recovered code without keyword repair. Initial and follow-up lengths for
  the seed-0 N=64 comparison come from the matching files in `splits/`.
- `results/paper/training.csv` comes from the three original N=256 adapter
  `loss.jsonl` files. Both original files can be rebuilt in a **full** checkout
  with `python scripts/prepare_paper_inputs.py --out build/refresh`.
- `results/paper/epoch1.csv` contains 1,312 scored attempts. No prompts, hidden
  tests, generated programs, or reasoning text are required. N=16 combines all
  164 synthetic records from the mixed log and all 164 ordinary Python records from
  the complete log. Five overlapping Python records from the mixed log are excluded.
  The N=16 token columns are unused and blank. The checkpoint hash is from the
  step-16 manifest and summary. The N=64 CSV lacks a checkpoint hash and rate.
  Its identification as step 64 is inferred from the matching pass, validity and
  follow-up counts. N=256 uses the two primary per-task CSVs, excluding replay files.
- `results/seed0-followup/` holds original validation points, trial summaries
  and the expanded four-checkpoint HumanEval summary. No N=16 checkpoint loss is
  inferred from the separate validation sweep. The N=64 follow-up loss of 0.988
  and the separate sweep's 0.965 are distinct records. There is no step-128
  HumanEval score for N=64.
- Three small inputs are transcriptions, not new estimates. `small-validation.csv`
  records the rounded N=16 and N=64 sweep values from Table 4.
  `settings.csv` records the protocol in Table 5. `parse-subtypes.csv` records
  the two diagnostic subrows from the original analysis file
  `analysis/lora-humaneval-failures.tex`. Table 10's missing entry points, parse
  errors and rejection totals are recomputed from task outcomes.

The quick build reproduces the analysis from saved scores. For model training,
generation and grading, see [the MLX follow-up guide](seed0-followup.md) and the
[main README](../README.md). The MLX exporter covers N=64 and N=256 and does not
merge the separate N=16 evaluation. Do not overwrite the four-checkpoint summary
with its three-checkpoint output.

### Optional input refresh from author archives

These raw files are not required for the quick build. Given the original archive,
two N=16 logs and the N=64 task CSV, use the following command with your own paths.

```sh
python scripts/prepare_paper_inputs.py --archive ICLvsLoRA-evaluations.zip --synthetic mixed.jsonl --python-log python.jsonl --small per-task.csv --out build/refresh
```

This reads selected records from the ZIP without unpacking or running its contents.
Compare decompressed CSV rows, since gzip headers and checkout line endings can vary.
