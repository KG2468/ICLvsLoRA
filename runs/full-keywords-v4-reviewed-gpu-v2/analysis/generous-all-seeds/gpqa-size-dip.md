# Why GPQA accuracy dipped at 64 examples

All counts use the generous GPQA scores joined to the saved generations by result key. Each comparison pairs the same 198 questions within each of three seeds. “Missing” means the generous extractor could not identify a choice. This audit covers GPQA only.

| Method | Seed | N=16 correct / missing | N=64 correct / missing | N=256 correct / missing |
|---|---:|---:|---:|---:|
| LoRA | 0 | 75 / 25 | 54 / 51 | 81 / 1 |
| LoRA | 1 | 83 / 10 | 68 / 11 | 69 / 28 |
| LoRA | 2 | 75 / 1 | 71 / 5 | 59 / 18 |
| ICL | 0 | 80 / 1 | 79 / 1 | 77 / 1 |
| ICL | 1 | 84 / 1 | 76 / 0 | 83 / 0 |
| ICL | 2 | 64 / 0 | 62 / 2 | 72 / 1 |

## Where the changes came from

| LoRA transition | Net correct | Net from correct ↔ missing | Net from correct ↔ wrong readable choice |
|---|---:|---:|---:|
| 16 → 64 | −40 | −15 (8 gained, 23 lost) | −25 (185 vs. 210 correct on 504 jointly readable pairs) |
| 64 → 256 | +16 | +11 (22 gained, 11 lost) | +5 (187 vs. 182 correct on 489 jointly readable pairs) |

For 16 → 64, both-readable pairs where neither condition retried contributed **+1** net solve. Both retried contributed **−8**. Pairs switching from direct to retry contributed **−13**, and retry to direct **−5**. Thus the net loss of readable correct choices is concentrated on questions requiring a retry in at least one condition. Receiving a retry is determined by the original response, so these comparisons do not isolate the causal effect of retrying.

The total number of LoRA retries was 294, 256 and 293 at N=16/64/256. Seed 0 shows the clearest failure of final-answer formatting: 104, 107 and 104 retries respectively, of which 25, 50 and 1 still had no readable answer. All 50 missing N=64 retries consumed their full 25 tokens. On GPQA/129 the N=16 output selected the correct B. The N=64 retry started “To detect the absorption feature at the Lyman-alpha wavelength” and ran out of tokens while explaining the problem. GPQA/94 illustrates a separate failure: the generous parser read C, B and C at the three sizes; the reference is C.

The 64 → 256 pooled improvement is entirely accounted for by seed 0 (+27); seed 1 gained one and seed 2 lost 12. On seed 0 alone, correct ↔ missing transitions contribute +20 of +27. A single response-letter preference does not account for the whole drop: at N=64 the pooled number of correct A, B, C and D choices changed by −4, −17, −5 and −14 relative to N=16. ICL had at most three missing answers across all 594 evaluations at any size. Its smaller dip is almost entirely switches between readable options.

## What the McNemar tests compare

The published report's ids() forms a set of (benchmark, task ID), omitting seed. Its p-values compare whether *any seed* solved each question at each size. That is a different outcome from the pooled accuracy shown in the report. For example, moving LoRA 16 → 64 changes the any-seed set by 28 gains and 41 losses; the same transition on individual seed/question pairs has 88 gains and 128 losses.

| Method and transition | Gains / losses by seed and question | Exact two-sided McNemar p | Question-blocked p |
|---|---:|---:|---:|
| LoRA 16 → 64 | 88 / 128 | .0078 | .0117 |
| LoRA 64 → 256 | 111 / 95 | .2960 | .2616 |
| ICL 16 → 64 | 87 / 98 | .4623 | .4861 |
| ICL 64 → 256 | 106 / 91 | .3185 | .3219 |

The blocked test sums the paired correctness differences across seeds for each question and computes the exact two-sided sign-flip distribution across questions (swapping size labels jointly within each question). This accounts for repeated questions across seeds under the exchangeability assumption. These are exploratory, unadjusted comparisons with only three adapter seeds.

The traces support a format and answer-selection problem on retry-prone questions, particularly for the seed-0 adapter. They do not establish a general N=64 training failure. Changing N changes both the nested set of training examples and the number of optimizer steps at fixed epochs. Attributing the dip to particular examples, overfitting or a learning-rate effect would require a controlled training comparison.
