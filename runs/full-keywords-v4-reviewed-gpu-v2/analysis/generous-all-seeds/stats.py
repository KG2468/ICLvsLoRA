"""Statistics helpers: Wilson score intervals and McNemar tests."""

from __future__ import annotations

import math

Z = 1.959963984540054  # 95% two-sided normal quantile


def wilson(x: int, n: int, z: float = Z) -> tuple[float, float]:
    """Wilson score interval (lo, hi) for a binomial proportion, in percent."""
    if n == 0:
        return (0.0, 0.0)
    p = x / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (100 * max(0.0, center - half), 100 * min(1.0, center + half))


def wilson_str(x: int, n: int, digits: int = 1) -> str:
    lo, hi = wilson(x, n)
    return f"[{lo:.{digits}f}–{hi:.{digits}f}]"


def _binom_two_sided(k: int, n: int) -> float:
    """Exact two-sided binomial test p-value for k successes in n trials."""
    if n == 0:
        return 1.0
    p = 0.5
    def pmf(i):
        return math.comb(n, i) * p**i * (1 - p) ** (n - i)
    observed = pmf(k)
    return min(1.0, sum(pmf(i) for i in range(n + 1) if pmf(i) <= observed + 1e-12))


def mcnemar(b: int, c: int) -> tuple[float, str]:
    """McNemar's test on discordant pairs (b = A-only, c = B-only).

    Returns (p_value, method). Exact binomial when b + c < 25, otherwise
    chi-squared with continuity correction.
    """
    n = b + c
    if n == 0:
        return 1.0, "exact"
    if n < 25:
        return _binom_two_sided(min(b, c), n), "exact"
    stat = (abs(b - c) - 1) ** 2 / n
    # chi-squared df=1 survival function
    p = math.erfc(math.sqrt(stat / 2))
    return p, "chi2"


def fmt_p(p: float) -> str:
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"
