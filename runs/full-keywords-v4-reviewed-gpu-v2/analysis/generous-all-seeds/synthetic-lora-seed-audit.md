# Why synthetic HumanEval validity differed by seed

The published generous extractor recognizes a seed-0 function header (`zot`), inserts `zot` when repairing a missing definition keyword, and decodes the candidate with `Language(0)`. The generated dialect uses `toz` for seed 1 and `hih` for seed 2. Strictly valid rows bypass recovery, so they still appear in the published totals. [Extractor](rescore_all.py)

## Controlled replay

I matched all 1,476 LoRA synthetic HumanEval traces by result key to the generous scores. Each group contains the same 164 task IDs. I preserved strictly valid rows and replayed the original recovery logic on the rest, verifying agreement with every recorded validity flag. I then repeated recovery with the row's seed in header recognition, missing-keyword insertion and dialect decoding. Attempt order, thinking-tag handling, candidate selection and the required top-level function name were identical. This measures parse validity; newly recovered programs have not been execution-tested in this audit.

| N | Seed | Strict valid | Published generous valid | Seed-aware valid | Seed-aware rate | Additional valid |
|---:|---:|---:|---:|---:|---:|---:|
| 16 | 0 | 10 | 14 | 14 | 8.5% | 0 |
| 16 | 1 | 20 | 20 | 30 | 18.3% | 10 |
| 16 | 2 | 1 | 1 | 72 | 43.9% | 71 |
| 64 | 0 | 1 | 108 | 108 | 65.9% | 0 |
| 64 | 1 | 0 | 0 | 101 | 61.6% | 101 |
| 64 | 2 | 4 | 4 | 100 | 61.0% | 96 |
| 256 | 0 | 40 | 115 | 115 | 70.1% | 0 |
| 256 | 1 | 2 | 2 | 105 | 64.0% | 103 |
| 256 | 2 | 31 | 31 | 96 | 58.5% | 65 |

All 446 changes were gains. In 445 of these cases, the initial response stopped naturally without closing the thinking tag. This combination explains the disparity: strict scoring discarded the draft, then generous scoring looked for the wrong dialect when trying to recover it. Seed 1 N=64 task 1 begins with `toz separate_paren_groups(paren_string: str) -> List[str]:`. Seed 2 N=64 task 0 begins with `hih has_close_elements(numbers: List[float], threshold: float) -> bool:`. Both decode and define the required function under their own mappings. [Seed 1 trace](../../results.jsonl:9377) · [Seed 2 trace](../../results.jsonl:11135)

## What still fails with the right decoder

At N=16, repetition is a real seed-dependent generation failure. Among the remaining invalid rows, the last attempt repeats the dialect's word for `in` at least five times consecutively on 127 seed-0 tasks (`nu`), 126 seed-1 tasks (`pa`) and only two seed-2 tasks (`ki`). For example, seed 1 task 0 opens with the correct signature, then emits `res = pa pa pa ...`. Seed 2 now has the highest validity at this size. [Seed 1 repetition](../../results.jsonl:8791)

At N=64, the seed-aware extractor finds a candidate that fails validation on 37, 45 and 27 tasks for seeds 0, 1 and 2, respectively. It finds no recognizable header for the required function on another 19, 18 and 37. At N=256 these counts are 40, 43 and 32 failing candidates, plus 9, 16 and 36 without a recognized header. Missing-header counts describe the extractor's search, so they also include wrong names and unsupported formatting. Concrete code defects remain: seed 1 task 4 at N=64 has an extra closing parenthesis in the MAD calculation, and seed 2 task 10 writes an assignment immediately after `fugik` (return). [Seed 1 trace](../../results.jsonl:9382) · [Seed 2 trace](../../results.jsonl:11145)

These are descriptive differences across checkpoints, training selections, generation seeds and dialects that vary together. The controlled replay isolates the scoring error; it cannot attribute the remaining variation to a particular alias or training example.
