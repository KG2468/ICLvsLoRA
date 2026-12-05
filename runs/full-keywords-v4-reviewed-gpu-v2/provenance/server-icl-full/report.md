# Experiment: full-keywords-v4-reviewed-gpu-v2

PARTIAL: 5274/12306 evaluations.

One sampled completion per task (pass@1 for code; exact-match accuracy otherwise).
Seed standard deviations describe repeat variability, not confidence intervals.
Positive delta means better than base; negative delta means interference.

| Benchmark | Condition | N | Seeds | Accuracy | Parse validity | Delta vs base |
|---|---|---:|---:|---:|---:|---:|
| aime2024 | icl | 16 | 3 | 4.4% | — | — |
| aime2024 | icl | 64 | 3 | 4.4% | — | — |
| aime2024 | icl | 256 | 3 | 2.2% | — | — |
| aime2025 | icl | 16 | 3 | 5.6% | — | — |
| aime2025 | icl | 64 | 3 | 4.4% | — | — |
| aime2025 | icl | 256 | 3 | 3.3% | — | — |
| gpqa | icl | 16 | 3 | 38.2% | — | — |
| gpqa | icl | 64 | 3 | 35.9% | — | — |
| gpqa | icl | 256 | 3 | 38.6% | — | — |
| humaneval_python | icl | 16 | 3 | 53.3% | 91.7% | — |
| humaneval_python | icl | 64 | 3 | 54.9% | 94.5% | — |
| humaneval_python | icl | 256 | 3 | 57.3% | 95.5% | — |
| humaneval_synthetic | icl | 16 | 3 | 4.5% | 30.7% | — |
| humaneval_synthetic | icl | 64 | 3 | 4.5% | 33.5% | — |
| humaneval_synthetic | icl | 256 | 3 | 5.7% | 40.2% | — |

Small smoke runs verify plumbing only; they do not establish the research hypotheses.
