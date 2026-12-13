"""Rebuild CS182 result tables and figures offline using Python 3.10+."""

import argparse
import csv
import gzip
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import NormalDist

from three_seed_contrasts import contrasts
from paper_figures import draw_figures, report

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "results/paper"
FOLLOW = ROOT / "results/seed0-followup"
S, P = "humaneval_synthetic", "humaneval_python"
BENCH = {S: 164, P: 164, "aime2024": 30, "aime2025": 30, "gpqa": 198}
SIZES = (16, 64, 256)
BASE = "Base"
ICL = {n: f"ICL {n}" for n in SIZES}
OLD = {n: f"LoRA {n} E3" for n in SIZES}
NEW = {n: f"LoRA {n} E1" for n in SIZES}
LOW = "LoRA 256 E1 (5e-5)"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(p):
    with (gzip.open if p.suffix == ".gz" else open)(p, "rt", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_scores():
    data = defaultdict(dict)
    old = read(INPUT / "original.csv.gz")
    new = read(INPUT / "epoch1.csv")
    check((len(old), len(new)) == (12306, 1312), "Wrong experiment sizes")
    seeds = {}
    for r in old + new:
        n, seed, b, task = int(r["n"]), int(r["seed"]), r["benchmark"], r["task_id"]
        if "rate" in r:
            check(seed == 0 and b in (S, P), "Invalid follow-up")
            rate = float(r["rate"])
            check(rate == .0001 or (n == 256 and rate == .00005), "Unknown learning rate")
            label = LOW if rate == .00005 else NEW[n]
            key = b, task
            check(seeds.setdefault(key, r["generation_seed"]) == r["generation_seed"],
                  f"Generation seed mismatch {key}")
        else:
            label = {"base": {0: BASE}, "icl": ICL, "lora": OLD}[r["model"]][n]
        group = data[label, b]
        check((seed, task) not in group, f"Duplicate {label} {b} {seed} {task}")
        for field in ("passed", "valid", "permissive"):
            r[field] = int(r.get(field, r["passed"]))
            check(r[field] in (0, 1), "Nonbinary outcome")
        r["extract"] = r["permissive"] if r.get("recovery") == "extract code" else r["passed"]
        check(r["passed"] <= r["extract"] <= r["permissive"], "Non-monotone recovery")
        if b in (S, P):
            check(r["passed"] <= r["valid"], "Invalid program marked as passed")
        group[seed, task] = r

    for b, size in BENCH.items():
        tasks = {t for seed, t in data[BASE, b] if seed == 0}
        check(len(tasks) == size, f"Missing {b} tasks")
        if b in (S, P):
            check(tasks == {f"HumanEval/{i}" for i in range(size)}, "Wrong HumanEval IDs")
        labels = [BASE, *ICL.values(), *OLD.values()]
        for label in labels + ([*NEW.values(), LOW] if b in (S, P) else []):
            expected = {(seed, t) for seed in range(3 if label in labels else 1) for t in tasks}
            check(data[label, b].keys() == expected, f"Incomplete {b} {label}")
    summaries = read(FOLLOW / "humaneval.csv")
    seen = set()
    for r in summaries:
        n = int(r["n"])
        label = LOW if float(r["learning_rate"]) == .00005 else NEW[n]
        check(int(r["seed"]) == 0 and float(r["checkpoint_epoch"]) == 1
              and (int(r["rank"]), int(r["alpha"])) == (8, 16)
              and float(r["learning_rate"]) == (.00005 if label == LOW else .0001),
              "Unexpected adapter configuration")
        k = label, r["benchmark"]
        seen.add(k)
        check(int(r["checkpoint_step"]) == n and int(r["tasks"]) == 164 and
              sum(x["passed"] for x in data[k].values()) == int(r["passed"]),
              f"Summary disagrees with task records {k}")
    check(len(summaries) == len(seen) == 8, "Expected four checkpoints in both languages")
    return data


def wilson(k, n=164):
    z = NormalDist().inv_cdf(.975)
    p = k / n
    center = p + z*z/(2*n)
    half = z * math.sqrt((p*(1-p) + z*z/(4*n))/n)
    return [max(0, 100*(center + sign*half)/(1+z*z/n)) for sign in (-1, 1)]


def paired(a, b, pooled=False):
    """Sets of passing (seed, task) pairs. Group randomization swaps whole tasks."""
    x, y = len(a-b), len(b-a)
    m = x + y
    if pooled and m >= 25:
        p = math.erfc(max(0, abs(x-y)-1) / math.sqrt(2*m))
    else:
        p = min(1, 2 * sum(math.comb(m, i) for i in range(min(x, y)+1)) / 2**m)
    if not pooled:
        return x, y, p
    delta = Counter(t for _, t in a-b)
    delta.subtract(t for _, t in b-a)
    counts = Counter({0: 1})
    for v in delta.values():
        if v:
            nxt = Counter()
            for total, weight in counts.items():
                nxt[total+v] += weight
                nxt[total-v] += weight
            counts = nxt
    grouped = sum(w for k, w in counts.items() if abs(k) >= abs(x-y)) / sum(counts.values())
    return x, y, p, grouped


def build(out):
    data = load_scores()
    tables = {}

    def table(name, header, rows):
        cols, values = header.split(), list(rows)
        check(values and all(len(row) == len(cols) for row in values), name)
        tables[name] = cols, values
        with (out / (name + ".csv")).open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(cols)
            writer.writerows(values)

    def hits(label, b, field="passed", seed=0):
        return {k for k, r in data[label, b].items() if (seed is None or k[0] == seed) and r[field]}

    def results(label):
        s, p = hits(label, S), hits(label, P)
        return [label, len(hits(label, S, "valid")), len(s), round(100*len(s)/164, 1),
                len(hits(label, P, "valid")), len(p), round(100*len(p)/164, 1), len(s & p)]

    points = read(FOLLOW / "validation-losses.csv")
    curves = defaultdict(dict)
    for r in points:
        curves[r["trial"]][int(r["update"])] = float(r["validation_loss"])
    summary = read(FOLLOW / "validation-summary.csv")
    check(len(curves) == len(summary) == 7 and len(points) == 91, "Incomplete sweep")
    sweep = []
    for r in summary:
        curve = curves[r["trial"]]
        check(set(curve) == set(range(0, 769, 64)), "Missing validation update")
        step = min(curve, key=curve.get)
        check(step == int(r["best_step"]) and curve[step] == float(r["best_validation_loss"]),
              "Validation minimum mismatch")
        sweep.append([int(r["rank"]), int(r["alpha"]), float(r["learning_rate"]),
                      *(round(curve[i], 3) for i in (256, 512, 768, step)), step])
    winner = min(summary, key=lambda r: float(r["best_validation_loss"]))
    check((winner["rank"], winner["alpha"], float(winner["learning_rate"]), winner["best_step"])
          == ("8", "16", .00005, "256"), "Selected checkpoint changed")
    epochs = read(INPUT / "small-validation.csv")
    table("04_validation", "N initial E1 E2 E3",
          [list(r.values()) for r in epochs] + [[256, *(round(curves["baseline"][i], 3)
                                                      for i in (0, 256, 512, 768))]])
    main = [BASE, ICL[16], NEW[16], ICL[64], NEW[64], ICL[256], LOW]
    all_runs = [BASE] + [m for n in SIZES for m in (ICL[n], OLD[n], NEW[n])] + [LOW]
    header = "setting syn_valid syn_pass syn_pct py_valid py_pass py_pct both"
    table("seed0_selected", header, map(results, main))
    valid_rows, tests = [], []
    for b in (S, P):
        for n in SIZES:
            i, l = ICL[n], LOW if n == 256 else NEW[n]
            v = hits(i, b, "valid") & hits(l, b, "valid")
            a, c = v & hits(i, b), v & hits(l, b)
            valid_rows.append([b, n, len(v), len(a), round(100*len(a)/len(v), 1),
                               len(c), round(100*len(c)/len(v), 1), len(a & c)])
        for i, l in [(ICL[16], LOW), (ICL[256], LOW), (NEW[256], LOW),
                     (ICL[16], NEW[16]), (ICL[64], NEW[64]), (ICL[256], NEW[256])]:
            tests.append([b, i, l, *paired(hits(i, b), hits(l, b))])
    table("07_valid_pairs", "language N valid ICL ICL_pct LoRA LoRA_pct both", valid_rows)
    table("03_sweep", "rank alpha rate E1 E2 E3 minimum update", sorted(sweep))
    table("05_settings", "setting value", read_pairs(INPUT / "settings.csv"))
    table("06_checkpoints", header, map(results, all_runs))
    original = [BASE, *ICL.values(), *OLD.values()]
    table("01_pooled", "setting synthetic python aime2024 aime2025 gpqa",
          ([m, *(round(100*len(hits(m, b, seed=None))/(3*size), 1)
                 for b, size in BENCH.items())] for m in original))
    table("08_extraction", "setting strict extraction permissive",
          ([m, *(len(hits(m, S, f, None)) for f in ("passed", "extract", "permissive"))]
           for m in original))
    for field, name in [("passed", "09_paired"), ("extract", "paired_extraction")]:
        table(name, "benchmark N ICL_only LoRA_only McNemar_p grouped_p",
              ([b, n, *paired(hits(ICL[n], b, field, None), hits(OLD[n], b, field, None), True)]
               for b in (BENCH if field == "passed" else [S]) for n in SIZES))
    failures = []
    for r in read(INPUT / "parse-subtypes.csv"):
        b, n = r["benchmark"], int(r["n"])
        counts = Counter(x["status"] for x in data[OLD[n], b].values() if not x["valid"])
        failures.append([b, n, counts["entry_point_missing"], counts["parse_error"],
                         r["missing_keyword"], r["repeated_in"], sum(counts.values())])
    table("10_failures", "language N missing_entry parse_error missing_keyword repeated_in rejected", failures)
    recovered = Counter()
    correct = Counter()
    for group in data.values():
        for r in group.values():
            rule = r.get("recovery", "original")
            if rule != "original":
                recovered[rule] += 1
                correct[rule] += r["permissive"]
    table("11_recovery", "rule valid correct", ([k, recovered[k], correct[k]] for k in recovered))
    budgets = []
    for b in (S, P):
        for m in (ICL[64], NEW[64], OLD[64]):
            rows = [v for (seed, _), v in data[m, b].items() if seed == 0]
            first = [r for r in rows if int(r["initial"]) == 2048]
            both = [r for r in first if int(r["followup"]) == 750]
            budgets.append([b, m, len(first), len(both), len(hits(m, b, "valid")), len(hits(m, b))])
    table("12_budget", "benchmark setting first_limit both_limits valid passed", budgets)
    table("13_intervals", "setting syn_low syn_high py_low py_high",
          ([m, *(round(x, 1) for b in (S, P) for x in wilson(len(hits(m, b))))] for m in all_runs))
    table("main_tests", "benchmark first second first_only second_only exact_p", tests)
    overlap = []
    for field in ("passed", "permissive"):
        a, b = [hits(OLD[n], "gpqa", field, None) for n in (16, 256)]
        overlap.append([field, len(a), len(b), len(a & b), len(a-b), len(b-a)])
    table("gpqa_overlap", "scoring N16 N256 shared N16_only N256_only", overlap)
    table("python_recovery", "setting strict extraction permissive",
          ([m, *(len(hits(m, P, f, None)) for f in ("passed", "extract", "permissive"))]
           for m in original))
    table("checkpoint_hashes", "N step rate adapter_sha256",
          ([r["n"], r["checkpoint_step"], r["learning_rate"], r["adapter_sha256"]]
           for r in read(FOLLOW / "humaneval.csv") if r["benchmark"] == S))
    table("pilot_excluded", "setting synthetic python",
          ([m, *(sum(int(t.split('/')[-1]) >= 32 for _, t in hits(m, b)) for b in (S, P))]
           for m in main))
    table("per_seed", "N seed method strict extraction",
          ([n, seed, m, len(hits(m, S, seed=seed)), len(hits(m, S, "extract", seed))]
           for n in SIZES for seed in range(3) for m in (ICL[n], OLD[n])))
    train = read(INPUT / "training.csv")
    for seed in range(3):
        updates = [int(r["update"]) for r in train if int(r["seed"]) == seed]
        check(updates == [*range(10, 768, 10), 768], f"Incomplete training series {seed}")
    table("02_followup", header, map(results, (ICL[256], OLD[256], NEW[256], LOW)))
    table("three_seed_contrasts",
          "language N ICL_valid LoRA_valid ICL_pass LoRA_pass gap_pp low high "
          "ICL_no_pilot LoRA_no_pilot ICL_both LoRA_both",
          contrasts(read(INPUT / "original.csv.gz")))
    tables = dict(sorted(tables.items()))
    draw_figures(out, tables, curves, summary, train)
    report(out, tables)
    print(f"Verified 12,306 original and 1,312 follow-up scores. Report: {out / 'index.html'}")


def read_pairs(path):
    return [list(r.values()) for r in read(path)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build/paper")
    output = parser.parse_args().out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    build(output)
