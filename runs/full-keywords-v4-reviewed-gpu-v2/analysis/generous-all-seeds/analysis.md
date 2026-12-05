# All seeds with a more permissive answer parser

All seven conditions cover the same 586 benchmark prompts in each of three seeds (12,306 evaluations). This is a sensitivity analysis on saved generations, including saved retries. Raw outputs and official scores are preserved. Main tables pool the three seeds and report Wilson 95% score intervals; per-seed tables follow. Paired comparisons use McNemar's test on pooled discordant task pairs (exact binomial when fewer than 25 discordant pairs, otherwise chi-squared with continuity correction). Significance stars: * p<0.05, ** p<0.01, *** p<0.001.

## Findings

**LoRA leads ICL on synthetic HumanEval at every size under permissive scoring, but the gap is only significant at N=64.** Pooled over three seeds, LoRA solves 21, 44 and 49 synthetic tasks at N=16/64/256 versus 22, 22 and 28 for ICL. The N=64 comparison is significant (McNemar p=0.002); at N=16 and N=256 the discordant counts are too small for a clear separation. Base solves 0.

**Ordinary Python retention remains decisively stronger for ICL.** Pooled Python HumanEval: base 325, ICL 266/270/282 at N=16/64/256, LoRA 24/15/1. Every ICL-vs-LoRA comparison at matched N is significant (all p<0.001, exact McNemar); the ICL 256 vs LoRA 256 discordant split is 281 / 0 (p=<0.001).

**GPQA format compliance recovers much of the apparent LoRA loss.** Pooled GPQA: base 264, ICL 228/217/232, LoRA 233/193/209. LoRA N=256 closes to within a few solves of ICL N=256, but base remains ahead on every benchmark.

**Across all 21 condition-seed groups**, 1315 formerly invalid submissions became readable and 187 became correct. Of 1108 recovered code submissions, 128 passed. The pooled ranking still favors base (601 solves), followed by the ICL configurations (525–547) and the LoRA configurations (260–284).

## Correct answers (pooled, 3 seeds)

| Condition | Synthetic HumanEval | Python HumanEval | AIME 2024 | AIME 2025 | GPQA | Pooled |
|---|---|---|---|---|---|---|
| Base | 0/492 · 0.0% [0.0–0.8] | 325/492 · 66.1% [61.8–70.1] | 4/90 · 4.4% [1.7–10.9] | 8/90 · 8.9% [4.6–16.6] | 264/594 · 44.4% [40.5–48.5] | 601/1758 · 34.2% [32.0–36.4] |
| ICL 16 | 22/492 · 4.5% [3.0–6.7] | 266/492 · 54.1% [49.6–58.4] | 4/90 · 4.4% [1.7–10.9] | 5/90 · 5.6% [2.4–12.4] | 228/594 · 38.4% [34.6–42.4] | 525/1758 · 29.9% [27.8–32.0] |
| ICL 64 | 22/492 · 4.5% [3.0–6.7] | 270/492 · 54.9% [50.5–59.2] | 4/90 · 4.4% [1.7–10.9] | 4/90 · 4.4% [1.7–10.9] | 217/594 · 36.5% [32.8–40.5] | 517/1758 · 29.4% [27.3–31.6] |
| ICL 256 | 28/492 · 5.7% [4.0–8.1] | 282/492 · 57.3% [52.9–61.6] | 2/90 · 2.2% [0.6–7.7] | 3/90 · 3.3% [1.1–9.3] | 232/594 · 39.1% [35.2–43.0] | 547/1758 · 31.1% [29.0–33.3] |
| LoRA 16 | 21/492 · 4.3% [2.8–6.4] | 24/492 · 4.9% [3.3–7.2] | 4/90 · 4.4% [1.7–10.9] | 2/90 · 2.2% [0.6–7.7] | 233/594 · 39.2% [35.4–43.2] | 284/1758 · 16.2% [14.5–17.9] |
| LoRA 64 | 44/492 · 8.9% [6.7–11.8] | 15/492 · 3.0% [1.9–5.0] | 4/90 · 4.4% [1.7–10.9] | 4/90 · 4.4% [1.7–10.9] | 193/594 · 32.5% [28.8–36.4] | 260/1758 · 14.8% [13.2–16.5] |
| LoRA 256 | 49/492 · 10.0% [7.6–12.9] | 1/492 · 0.2% [0.0–1.1] | 2/90 · 2.2% [0.6–7.7] | 1/90 · 1.1% [0.2–6.0] | 209/594 · 35.2% [31.5–39.1] | 262/1758 · 14.9% [13.3–16.6] |

## Valid outputs (pooled, 3 seeds)

| Condition | Synthetic HumanEval | Python HumanEval | AIME 2024 | AIME 2025 | GPQA | Pooled |
|---|---|---|---|---|---|---|
| Base | 72/492 · 14.6% [11.8–18.0] | 481/492 · 97.8% [96.0–98.7] | 73/90 · 81.1% [71.8–87.9] | 81/90 · 90.0% [82.1–94.6] | 594/594 · 100.0% [99.4–100.0] | 1301/1758 · 74.0% [71.9–76.0] |
| ICL 16 | 154/492 · 31.3% [27.4–35.5] | 466/492 · 94.7% [92.4–96.4] | 81/90 · 90.0% [82.1–94.6] | 81/90 · 90.0% [82.1–94.6] | 592/594 · 99.7% [98.8–99.9] | 1374/1758 · 78.2% [76.2–80.0] |
| ICL 64 | 167/492 · 33.9% [29.9–38.2] | 476/492 · 96.7% [94.8–98.0] | 81/90 · 90.0% [82.1–94.6] | 77/90 · 85.6% [76.8–91.4] | 591/594 · 99.5% [98.5–99.8] | 1392/1758 · 79.2% [77.2–81.0] |
| ICL 256 | 201/492 · 40.9% [36.6–45.3] | 478/492 · 97.2% [95.3–98.3] | 81/90 · 90.0% [82.1–94.6] | 81/90 · 90.0% [82.1–94.6] | 592/594 · 99.7% [98.8–99.9] | 1433/1758 · 81.5% [79.6–83.3] |
| LoRA 16 | 116/492 · 23.6% [20.0–27.5] | 142/492 · 28.9% [25.0–33.0] | 44/90 · 48.9% [38.8–59.0] | 41/90 · 45.6% [35.7–55.8] | 558/594 · 93.9% [91.7–95.6] | 901/1758 · 51.3% [48.9–53.6] |
| LoRA 64 | 309/492 · 62.8% [58.5–67.0] | 179/492 · 36.4% [32.3–40.7] | 33/90 · 36.7% [27.4–47.0] | 30/90 · 33.3% [24.5–43.6] | 527/594 · 88.7% [85.9–91.0] | 1078/1758 · 61.3% [59.0–63.6] |
| LoRA 256 | 316/492 · 64.2% [59.9–68.3] | 161/492 · 32.7% [28.7–37.0] | 41/90 · 45.6% [35.7–55.8] | 36/90 · 40.0% [30.5–50.3] | 547/594 · 92.1% [89.6–94.0] | 1101/1758 · 62.6% [60.3–64.9] |

For HumanEval, validity means a parsable top-level definition with the requested name; correctness requires passing the original tests. On synthetic HumanEval the program still has to decode under the seeded dialect. For GPQA and AIME, validity means a recoverable single choice or integer; correctness is exact match. The pooled rates count both HumanEval variants and weight benchmarks by their numbers of prompts.

## Correct answers by seed

| Condition | Seed | Synthetic HumanEval | Python HumanEval | AIME 2024 | AIME 2025 | GPQA | Pooled |
|---|---|---|---|---|---|---|---|
| Base | 0 | 0/164 · 0.0% | 111/164 · 67.7% | 1/30 · 3.3% | 2/30 · 6.7% | 102/198 · 51.5% | 216/586 · 36.9% |
| Base | 1 | 0/164 · 0.0% | 106/164 · 64.6% | 2/30 · 6.7% | 4/30 · 13.3% | 81/198 · 40.9% | 193/586 · 32.9% |
| Base | 2 | 0/164 · 0.0% | 108/164 · 65.9% | 1/30 · 3.3% | 2/30 · 6.7% | 81/198 · 40.9% | 192/586 · 32.8% |
| ICL 16 | 0 | 12/164 · 7.3% | 86/164 · 52.4% | 0/30 · 0.0% | 3/30 · 10.0% | 80/198 · 40.4% | 181/586 · 30.9% |
| ICL 16 | 1 | 5/164 · 3.0% | 85/164 · 51.8% | 2/30 · 6.7% | 2/30 · 6.7% | 84/198 · 42.4% | 178/586 · 30.4% |
| ICL 16 | 2 | 5/164 · 3.0% | 95/164 · 57.9% | 2/30 · 6.7% | 0/30 · 0.0% | 64/198 · 32.3% | 166/586 · 28.3% |
| ICL 64 | 0 | 7/164 · 4.3% | 90/164 · 54.9% | 1/30 · 3.3% | 1/30 · 3.3% | 79/198 · 39.9% | 178/586 · 30.4% |
| ICL 64 | 1 | 6/164 · 3.7% | 95/164 · 57.9% | 1/30 · 3.3% | 1/30 · 3.3% | 76/198 · 38.4% | 179/586 · 30.5% |
| ICL 64 | 2 | 9/164 · 5.5% | 85/164 · 51.8% | 2/30 · 6.7% | 2/30 · 6.7% | 62/198 · 31.3% | 160/586 · 27.3% |
| ICL 256 | 0 | 11/164 · 6.7% | 92/164 · 56.1% | 0/30 · 0.0% | 2/30 · 6.7% | 77/198 · 38.9% | 182/586 · 31.1% |
| ICL 256 | 1 | 11/164 · 6.7% | 93/164 · 56.7% | 2/30 · 6.7% | 1/30 · 3.3% | 83/198 · 41.9% | 190/586 · 32.4% |
| ICL 256 | 2 | 6/164 · 3.7% | 97/164 · 59.1% | 0/30 · 0.0% | 0/30 · 0.0% | 72/198 · 36.4% | 175/586 · 29.9% |
| LoRA 16 | 0 | 7/164 · 4.3% | 18/164 · 11.0% | 1/30 · 3.3% | 2/30 · 6.7% | 75/198 · 37.9% | 103/586 · 17.6% |
| LoRA 16 | 1 | 7/164 · 4.3% | 6/164 · 3.7% | 0/30 · 0.0% | 0/30 · 0.0% | 83/198 · 41.9% | 96/586 · 16.4% |
| LoRA 16 | 2 | 7/164 · 4.3% | 0/164 · 0.0% | 3/30 · 10.0% | 0/30 · 0.0% | 75/198 · 37.9% | 85/586 · 14.5% |
| LoRA 64 | 0 | 16/164 · 9.8% | 3/164 · 1.8% | 0/30 · 0.0% | 1/30 · 3.3% | 54/198 · 27.3% | 74/586 · 12.6% |
| LoRA 64 | 1 | 14/164 · 8.5% | 5/164 · 3.0% | 2/30 · 6.7% | 1/30 · 3.3% | 68/198 · 34.3% | 90/586 · 15.4% |
| LoRA 64 | 2 | 14/164 · 8.5% | 7/164 · 4.3% | 2/30 · 6.7% | 2/30 · 6.7% | 71/198 · 35.9% | 96/586 · 16.4% |
| LoRA 256 | 0 | 20/164 · 12.2% | 1/164 · 0.6% | 0/30 · 0.0% | 0/30 · 0.0% | 81/198 · 40.9% | 102/586 · 17.4% |
| LoRA 256 | 1 | 16/164 · 9.8% | 0/164 · 0.0% | 2/30 · 6.7% | 1/30 · 3.3% | 69/198 · 34.8% | 88/586 · 15.0% |
| LoRA 256 | 2 | 13/164 · 7.9% | 0/164 · 0.0% | 0/30 · 0.0% | 0/30 · 0.0% | 59/198 · 29.8% | 72/586 · 12.3% |

## Valid outputs by seed

| Condition | Seed | Synthetic HumanEval | Python HumanEval | AIME 2024 | AIME 2025 | GPQA | Pooled |
|---|---|---|---|---|---|---|---|
| Base | 0 | 22/164 · 13.4% | 159/164 · 97.0% | 24/30 · 80.0% | 27/30 · 90.0% | 198/198 · 100.0% | 430/586 · 73.4% |
| Base | 1 | 21/164 · 12.8% | 162/164 · 98.8% | 26/30 · 86.7% | 28/30 · 93.3% | 198/198 · 100.0% | 435/586 · 74.2% |
| Base | 2 | 29/164 · 17.7% | 160/164 · 97.6% | 23/30 · 76.7% | 26/30 · 86.7% | 198/198 · 100.0% | 436/586 · 74.4% |
| ICL 16 | 0 | 67/164 · 40.9% | 154/164 · 93.9% | 24/30 · 80.0% | 29/30 · 96.7% | 197/198 · 99.5% | 471/586 · 80.4% |
| ICL 16 | 1 | 47/164 · 28.7% | 151/164 · 92.1% | 29/30 · 96.7% | 28/30 · 93.3% | 197/198 · 99.5% | 452/586 · 77.1% |
| ICL 16 | 2 | 40/164 · 24.4% | 161/164 · 98.2% | 28/30 · 93.3% | 24/30 · 80.0% | 198/198 · 100.0% | 451/586 · 77.0% |
| ICL 64 | 0 | 55/164 · 33.5% | 160/164 · 97.6% | 27/30 · 90.0% | 29/30 · 96.7% | 197/198 · 99.5% | 468/586 · 79.9% |
| ICL 64 | 1 | 44/164 · 26.8% | 158/164 · 96.3% | 26/30 · 86.7% | 22/30 · 73.3% | 198/198 · 100.0% | 448/586 · 76.5% |
| ICL 64 | 2 | 68/164 · 41.5% | 158/164 · 96.3% | 28/30 · 93.3% | 26/30 · 86.7% | 196/198 · 99.0% | 476/586 · 81.2% |
| ICL 256 | 0 | 67/164 · 40.9% | 161/164 · 98.2% | 25/30 · 83.3% | 30/30 · 100.0% | 197/198 · 99.5% | 480/586 · 81.9% |
| ICL 256 | 1 | 68/164 · 41.5% | 158/164 · 96.3% | 28/30 · 93.3% | 26/30 · 86.7% | 198/198 · 100.0% | 478/586 · 81.6% |
| ICL 256 | 2 | 66/164 · 40.2% | 159/164 · 97.0% | 28/30 · 93.3% | 25/30 · 83.3% | 197/198 · 99.5% | 475/586 · 81.1% |
| LoRA 16 | 0 | 14/164 · 8.5% | 89/164 · 54.3% | 9/30 · 30.0% | 8/30 · 26.7% | 173/198 · 87.4% | 293/586 · 50.0% |
| LoRA 16 | 1 | 30/164 · 18.3% | 52/164 · 31.7% | 12/30 · 40.0% | 14/30 · 46.7% | 188/198 · 94.9% | 296/586 · 50.5% |
| LoRA 16 | 2 | 72/164 · 43.9% | 1/164 · 0.6% | 23/30 · 76.7% | 19/30 · 63.3% | 197/198 · 99.5% | 312/586 · 53.2% |
| LoRA 64 | 0 | 108/164 · 65.9% | 57/164 · 34.8% | 6/30 · 20.0% | 8/30 · 26.7% | 147/198 · 74.2% | 326/586 · 55.6% |
| LoRA 64 | 1 | 101/164 · 61.6% | 66/164 · 40.2% | 9/30 · 30.0% | 11/30 · 36.7% | 187/198 · 94.4% | 374/586 · 63.8% |
| LoRA 64 | 2 | 100/164 · 61.0% | 56/164 · 34.1% | 18/30 · 60.0% | 11/30 · 36.7% | 193/198 · 97.5% | 378/586 · 64.5% |
| LoRA 256 | 0 | 115/164 · 70.1% | 54/164 · 32.9% | 18/30 · 60.0% | 15/30 · 50.0% | 197/198 · 99.5% | 399/586 · 68.1% |
| LoRA 256 | 1 | 105/164 · 64.0% | 41/164 · 25.0% | 8/30 · 26.7% | 7/30 · 23.3% | 170/198 · 85.9% | 331/586 · 56.5% |
| LoRA 256 | 2 | 96/164 · 58.5% | 66/164 · 40.2% | 15/30 · 50.0% | 14/30 · 46.7% | 180/198 · 90.9% | 371/586 · 63.3% |

![Official and generous accuracy for each benchmark](accuracy.png)

![Official and generous accuracy for the non-AIME benchmarks](accuracy-no-aime.png)

![Generous accuracy trends across training or in-context example counts](accuracy-trends.png)

![Generous accuracy trends for the non-AIME benchmarks](accuracy-trends-no-aime.png)

## Paired task comparisons (McNemar)

Each cell is gains / losses going from the first condition to the second under the generous parser, pooled over the three seeds on identical seed, benchmark and task IDs, with the McNemar p-value and the test used.

| Comparison | Synthetic HumanEval | Python HumanEval | AIME 2024 | AIME 2025 | GPQA |
|---|---|---|---|---|---|
| Base → ICL 16 | 22 / 0 (p=<0.001***, exact) | 36 / 95 (p=<0.001***, chi2) | 2 / 2 (p=1.000, exact) | 3 / 6 (p=0.508, exact) | 82 / 118 (p=0.013*, chi2) |
| Base → ICL 64 | 22 / 0 (p=<0.001***, exact) | 42 / 97 (p=<0.001***, chi2) | 1 / 1 (p=1.000, exact) | 1 / 5 (p=0.219, exact) | 77 / 124 (p=0.001**, chi2) |
| Base → ICL 256 | 28 / 0 (p=<0.001***, chi2) | 47 / 90 (p=<0.001***, chi2) | 1 / 3 (p=0.625, exact) | 1 / 6 (p=0.125, exact) | 88 / 120 (p=0.032*, chi2) |
| Base → LoRA 16 | 21 / 0 (p=<0.001***, exact) | 5 / 306 (p=<0.001***, chi2) | 3 / 3 (p=1.000, exact) | 1 / 7 (p=0.070, exact) | 91 / 122 (p=0.040*, chi2) |
| Base → LoRA 64 | 44 / 0 (p=<0.001***, chi2) | 3 / 313 (p=<0.001***, chi2) | 1 / 1 (p=1.000, exact) | 0 / 4 (p=0.125, exact) | 75 / 146 (p=<0.001***, chi2) |
| Base → LoRA 256 | 49 / 0 (p=<0.001***, chi2) | 0 / 324 (p=<0.001***, chi2) | 1 / 3 (p=0.625, exact) | 0 / 7 (p=0.016*, exact) | 76 / 131 (p=<0.001***, chi2) |
| ICL 16 → LoRA 16 | 17 / 18 (p=1.000, chi2) | 8 / 250 (p=<0.001***, chi2) | 3 / 3 (p=1.000, exact) | 2 / 5 (p=0.453, exact) | 108 / 103 (p=0.783, chi2) |
| ICL 64 → LoRA 64 | 34 / 12 (p=0.002**, chi2) | 4 / 259 (p=<0.001***, chi2) | 2 / 2 (p=1.000, exact) | 2 / 2 (p=1.000, exact) | 86 / 110 (p=0.100, chi2) |
| ICL 256 → LoRA 256 | 41 / 20 (p=0.010*, chi2) | 0 / 281 (p=<0.001***, chi2) | 1 / 1 (p=1.000, exact) | 0 / 2 (p=0.500, exact) | 92 / 115 (p=0.126, chi2) |
| ICL 16 → ICL 64 | 19 / 19 (p=0.871, chi2) | 74 / 70 (p=0.803, chi2) | 2 / 2 (p=1.000, exact) | 3 / 4 (p=1.000, exact) | 87 / 98 (p=0.462, chi2) |
| ICL 64 → ICL 256 | 21 / 15 (p=0.405, chi2) | 82 / 70 (p=0.372, chi2) | 1 / 3 (p=0.625, exact) | 2 / 3 (p=1.000, exact) | 106 / 91 (p=0.319, chi2) |
| ICL 16 → ICL 256 | 22 / 16 (p=0.417, chi2) | 77 / 61 (p=0.202, chi2) | 1 / 3 (p=0.625, exact) | 1 / 3 (p=0.625, exact) | 98 / 94 (p=0.829, chi2) |
| LoRA 16 → LoRA 64 | 31 / 8 (p=<0.001***, chi2) | 11 / 20 (p=0.151, chi2) | 2 / 2 (p=1.000, exact) | 4 / 2 (p=0.688, exact) | 88 / 128 (p=0.008**, chi2) |
| LoRA 64 → LoRA 256 | 26 / 21 (p=0.560, chi2) | 1 / 15 (p=<0.001***, exact) | 1 / 3 (p=0.625, exact) | 0 / 3 (p=0.250, exact) | 111 / 95 (p=0.296, chi2) |
| LoRA 16 → LoRA 256 | 39 / 11 (p=<0.001***, chi2) | 0 / 23 (p=<0.001***, exact) | 2 / 4 (p=0.688, exact) | 1 / 2 (p=1.000, exact) | 94 / 118 (p=0.114, chi2) |

## What the parser recovered

| Extraction rule | Additional valid | Additional correct | Per seed |
|---|---|---|---|
| extract code | 803 | 104 | s0:227, s1:265, s2:311 |
| final standalone | 12 | 0 | s0:2, s1:6, s2:4 |
| insert definition keyword | 305 | 24 | s0:164, s1:117, s2:24 |
| leading integer | 15 | 0 | s0:6, s1:3, s2:6 |
| leading option | 121 | 41 | s0:69, s1:36, s2:16 |
| marked answer | 59 | 18 | s0:16, s1:33, s2:10 |

## Retry and draft sensitivity

When a retry was present, it received priority. The rightmost column isolates gains from revisiting the initial draft after the retry supplied no identifiable submission. All columns count additional correct answers, pooled over the three seeds.

| Condition | Single attempt | From retry | From earlier draft |
|---|---|---|---|
| Base | 0 | 0 | 0 |
| ICL 16 | 4 | 0 | 1 |
| ICL 64 | 4 | 0 | 0 |
| ICL 256 | 3 | 0 | 0 |
| LoRA 16 | 26 | 18 | 5 |
| LoRA 64 | 60 | 18 | 0 |
| LoRA 256 | 37 | 11 | 0 |

## Scoring rules and limits

- This is an additive rescoring. Originally valid responses keep their score, including valid but incorrect answers. Extraction rules only operate on previously invalid responses. The same rules apply to base, ICL and LoRA.
- The parser can use text with missing thinking boundaries, ignores common boundary tokens and searches final segments first. Extra reasoning can surround a submission. If a retry has no identifiable submission, it can use the initial draft. A recognized but malformed code candidate blocks fallback; a failed test never triggers a second candidate.
- GPQA accepts explicit choice phrases, boxed choices, a final standalone letter, a leading choice with commentary, or exactly one matching option text. Guards on the leading-choice rule exclude competing option labels and reconsideration language. AIME also accepts a leading standalone integer. A bare intermediate equation cannot supply an answer. Earlier text segments and superseded drafts can supply a short answer only with a final marked answer line.
- For code, the parser favors the last identified submission with the requested signature, tolerates prose or Markdown around it, and can restore an omitted definition keyword on a signature matching the required name. It does not fix an algorithm, synthesize imports, close arbitrary brackets, or convert plain Python into synthetic code. Extraction uses neither the answer key nor the unit tests to choose a candidate.
- Recovered code is executed locally using the project's isolated HumanEval scorer and 10-second timeout. Original executions retain their original platform. Base ran locally, ICL on the server, and LoRA N=16 combines Colab and local rows. Server and local FP16 model files have different checksums. Wilson intervals treat tasks as independent within a benchmark; they do not model seed-level correlation. McNemar tests pool discordant pairs across seeds, pairing on seed, benchmark and task ID, which assumes no seed-by-task interaction.

## Reproduction

From the repository root, run the project Python on [rescore_all.py](rescore_all.py) and then [report_all.py](report_all.py). [scores.jsonl](scores.jsonl) records the strict and generous outcomes per original key, the extraction rule and attempt, and the recovered code or answer where applicable. [Official analysis](../seed-0.md). [Seed-0-only generous analysis](../generous-seed-0/analysis.md).
