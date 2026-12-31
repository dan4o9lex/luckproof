"""Small-sample statistics using only the standard library."""

import math
from statistics import NormalDist, fmean, variance


def _betacf(a, b, x):
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 1000):
        for num in (
            m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
            -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1)),
        ):
            d = 1.0 + num * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + num / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-14:
            break
    return h


def betainc(a, b, x):
    """Regularized incomplete beta function."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1 - x) / b


def t_two_sided_p(t, df):
    return betainc(df / 2, 0.5, df / (df + t * t))


def t_critical(alpha, df):
    """t such that the two-sided p-value equals alpha."""
    lo, hi = 0.0, 1.0
    while t_two_sided_p(hi, df) > alpha:
        hi *= 2
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_two_sided_p(mid, df) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _t_result(diff, se, df, alpha):
    half = t_critical(alpha, df) * se
    return {
        "difference": diff,
        "ci": [diff - half, diff + half],
        "p_value": t_two_sided_p(diff / se, df),
        "df": df,
    }


def _flat(squared_error, values):
    """True when variation is only floating-point rounding, at any scale."""
    scale = max(abs(v) for v in values)
    return squared_error <= (scale * 1e-12) ** 2


def binomial_two_sided(wins, losses):
    """Exact sign (McNemar) p-value for discordant pairs."""
    n, k = wins + losses, min(wins, losses)
    if n == 0 or 2 * k == n:
        return 1.0
    return min(1.0, 2 * betainc(n - k, k + 1, 0.5))


def welch(base, cand, alpha):
    """Welch t-test. Returns None when neither side varies."""
    nb, nc = len(base), len(cand)
    vb, vc = variance(base) / nb, variance(cand) / nc
    if _flat(vb + vc, base + cand):
        return None
    df = (vb + vc) ** 2 / (vb**2 / (nb - 1) + vc**2 / (nc - 1))
    return _t_result(fmean(cand) - fmean(base), math.sqrt(vb + vc), df, alpha)


def paired(base, cand, alpha):
    """Paired t-test. Returns None when every difference is identical."""
    diffs = [c - b for b, c in zip(base, cand)]
    v = variance(diffs) / len(diffs)
    if _flat(v, base + cand):
        return None
    return _t_result(fmean(diffs), math.sqrt(v), len(diffs) - 1, alpha)


def two_proportions(cb, nb, cc, nc, alpha):
    """Pooled z-test, with Newcombe's interval (behaves near 0% and 100%)."""
    pb, pc = cb / nb, cc / nc
    z = NormalDist().inv_cdf(1 - alpha / 2)

    def wilson(p, n):
        mid = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return mid - half, mid + half

    lb, ub = wilson(pb, nb)
    lc, uc = wilson(pc, nc)
    d = pc - pb
    pool = (cb + cc) / (nb + nc)
    se = math.sqrt(pool * (1 - pool) * (1 / nb + 1 / nc))
    p = 1.0 if se == 0 else 2 * (1 - NormalDist().cdf(abs(d) / se))
    return {
        "difference": d,
        "ci": [d - math.hypot(pc - lc, ub - pb), d + math.hypot(uc - pc, pb - lb)],
        "p_value": p,
    }


def runs_needed(base, cand, effect, alpha, power=0.8):
    """Approximate runs per side for an unpaired test to detect `effect`."""
    if effect == 0:
        return None
    n = NormalDist()
    z = n.inv_cdf(1 - alpha / 2) + n.inv_cdf(power)
    total = (variance(base) + variance(cand)) * (z / effect) ** 2
    return max(3, math.ceil(total) + 1)
