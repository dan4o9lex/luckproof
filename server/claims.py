"""Decide whether a claimed improvement is larger than noise.

verify_claim() runs four steps: load the scores, test them, judge the test, report.
Every weakness found on the way is added to `flags`, so a verdict never hides its limits.
"""

import json
from dataclasses import dataclass, field
from statistics import fmean, stdev
from typing import Optional

import stats
from store import experiment_runs, fold

MIN_RUNS, GOOD_RUNS, MIN_EXAMPLES = 3, 5, 30


@dataclass
class Evidence:
    """Scores for both sides, and what is known about how they were made."""

    baseline: list = field(default_factory=list)
    candidate: list = field(default_factory=list)
    counts: Optional[tuple] = None
    variants_tried: int = 1
    comparable: bool = True
    settings_changed: Optional[list] = None
    flags: list = field(default_factory=list)


# ---- Step 1: load -----------------------------------------------------------


def _select(rows, name, metric, eval_set, flags):
    """Completed runs of one variant, keeping only the latest run per seed."""
    mine = [r for r in rows if fold(r["variant"]) == fold(name)]
    lost = sum(r["void_reason"] is not None or r["status"] != "completed" for r in mine)
    if lost:
        flags.append(
            f"'{name}' has {lost} failed, abandoned or voided run(s) that are not counted. "
            "Dropping bad runs can create a fake win."
        )
    unseeded, by_seed, usable = [], {}, 0
    for r in mine:
        if r["void_reason"] is not None or r["status"] != "completed" or fold(r["metric"]) != fold(metric):
            continue
        if eval_set is not None and fold(r["eval_set"]) != fold(eval_set):
            continue
        usable += 1
        if r["seed"] is None:
            unseeded.append(r)
        else:
            by_seed[(r["seed"], fold(r["eval_set"]))] = r
    if not usable:
        raise ValueError(f"No completed '{name}' runs with metric '{metric}' match.")
    repeats = usable - len(unseeded) - len(by_seed)
    if repeats:
        flags.append(f"'{name}' repeats a seed {repeats} time(s). Only the latest run per seed is counted.")
    if unseeded:
        flags.append(f"'{name}' has {len(unseeded)} run(s) with no seed recorded, so repeats can't be ruled out.")
    return unseeded + list(by_seed.values())


def _same_test(base, cand, flags):
    """False when the runs were scored on different eval sets."""
    names = {fold(r["eval_set"]) for r in base + cand}
    if "" in names:
        flags.append("Some runs have no eval_set recorded, so I can't confirm both sides used the same test.")
    names.discard("")
    if len(names) > 1:
        flags.append(f"The runs used different eval sets: {', '.join(sorted(names))}. Pass eval_set to compare on one.")
    return len(names) <= 1


def _changed_settings(base, cand, flags):
    """Names of settings that differ between the sides."""
    sides = [[json.loads(r["config"]) for r in side] for side in (base, cand)]
    keys = sorted({k for side in sides for config in side for k in config} - {"seed"})
    if not keys:
        flags.append("No configs recorded, so I can't check that only one thing changed.")
        return None

    def values(side, key):
        return {json.dumps(config.get(key), sort_keys=True) for config in side}

    changed = [k for k in keys if values(sides[0], k) != values(sides[1], k)]
    mixed = [k for k in keys if any(len(values(side, k)) > 1 for side in sides)]
    if len(changed) > 1:
        flags.append(
            f"{len(changed)} settings differ between the sides ({', '.join(changed)}). "
            "The gain can't be credited to any one of them."
        )
    if mixed:
        flags.append(f"Settings vary between runs of the same variant: {', '.join(mixed)}.")
    return changed


def _match_seeds(base, cand, flags):
    by_seed = [{r["seed"]: r for r in side if r["seed"] is not None} for side in (base, cand)]
    shared = sorted(set(by_seed[0]) & set(by_seed[1]))
    if len(shared) < max(len(base), len(cand)):
        flags.append(f"Only the {len(shared)} seed(s) present on both sides are used.")
    return [by_seed[0][s] for s in shared], [by_seed[1][s] for s in shared]


def _from_log(experiment, baseline, candidate, metric, eval_set, paired):
    if not (baseline and candidate and metric):
        raise ValueError("With experiment, also give baseline, candidate and metric.")
    if fold(baseline) == fold(candidate):
        raise ValueError("baseline and candidate are the same variant.")
    rows = experiment_runs(experiment)
    if not rows:
        raise ValueError(f"No runs logged under experiment '{experiment}'.")
    ev = Evidence()
    base = _select(rows, baseline, metric, eval_set, ev.flags)
    cand = _select(rows, candidate, metric, eval_set, ev.flags)
    ev.variants_tried = len({fold(r["variant"]) for r in rows if r["void_reason"] is None} - {fold(baseline)})
    ev.comparable = _same_test(base, cand, ev.flags)
    ev.settings_changed = _changed_settings(base, cand, ev.flags)
    if paired:
        base, cand = _match_seeds(base, cand, ev.flags)
    ev.baseline, ev.candidate = [r["score"] for r in base], [r["score"] for r in cand]
    return ev


def _from_lists(base, cand, paired):
    if base is None or cand is None:
        raise ValueError("Give both baseline_scores and candidate_scores.")
    if paired and len(base) != len(cand):
        raise ValueError("Paired lists must have the same length and order.")
    return Evidence([float(v) for v in base], [float(v) for v in cand])


def _from_counts(counts, paired):
    if paired:
        raise ValueError("Counts can't be paired. Pass per-example 0/1 score lists instead.")
    if any(v is None for v in counts):
        raise ValueError("Counts mode needs all four correct/total values.")
    cb, nb, cc, nc = counts
    if not (0 <= cb <= nb and 0 <= cc <= nc and nb > 0 and nc > 0):
        raise ValueError("correct must be between 0 and total, and total must be positive.")
    return Evidence(
        counts=counts,
        flags=[
            "Counts cover test-set noise only, not variation between training seeds. If both models answered the "
            "same questions, paired 0/1 lists are more sensitive."
        ],
    )


# ---- Step 2: test -----------------------------------------------------------


def _run_test(ev, paired, alpha):
    """Return (test name, result or None, reason when there is no result)."""
    if ev.counts:
        if min(ev.counts[1], ev.counts[3]) < MIN_EXAMPLES:
            return None, None, f"Too few test examples: at least {MIN_EXAMPLES} per side are needed."
        return "two proportions", stats.two_proportions(*ev.counts, alpha), None
    base, cand = ev.baseline, ev.candidate
    n = min(len(base), len(cand))
    if n < MIN_RUNS:
        return (
            None,
            None,
            f"Too few runs: at least {MIN_RUNS} per side are needed, and {GOOD_RUNS} or more is better.",
        )
    result = (stats.paired if paired else stats.welch)(base, cand, alpha)
    if result is None:
        return (
            None,
            None,
            (
                "The scores show no usable variation, so noise can't be measured. Check that the seed is "
                "actually changing something."
            ),
        )
    if n < GOOD_RUNS:
        ev.flags.append(f"Fewer than {GOOD_RUNS} runs per side: the result leans on scores being roughly bell-shaped.")
    if not paired:
        return "Welch t-test", result, None
    if set(base) | set(cand) <= {0.0, 1.0}:
        wins, losses = sum(c > b for b, c in zip(base, cand)), sum(c < b for b, c in zip(base, cand))
        if wins + losses < 10:
            ev.flags.append(f"Only {wins + losses} questions were answered differently, which is little evidence.")
        result["p_value"] = stats.binomial_two_sided(wins, losses)
        return "exact McNemar test (interval from paired t)", result, None
    return "paired t-test", result, None


# ---- Step 3: judge ----------------------------------------------------------


def _judge(ev, gain, interval, p, alpha, min_effect, problem):
    if not ev.comparable:
        return "not_comparable", "The two sides were scored on different tests."
    if problem:
        return "insufficient_evidence", problem
    if p >= alpha or interval[0] <= 0 <= interval[1]:
        return "not_supported", "The difference is within noise. This does not prove the two are equal."
    if gain < 0:
        return "worse", "The candidate is reliably worse than the baseline."
    if gain < min_effect:
        return "real_but_small", "The gain looks real but is below the size you said matters."
    return "supported", "The gain is larger than noise would explain."


def _describe(scores):
    return {
        "mean": fmean(scores) if scores else None,
        "sd": stdev(scores) if len(scores) > 1 else None,
        "n": len(scores),
    }


def _short(value):
    """Drop empty fields and round to six significant digits."""
    if isinstance(value, dict):
        return {k: _short(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_short(v) for v in value]
    return float(f"{value:.6g}") if isinstance(value, float) else value


# ---- Step 4: report ---------------------------------------------------------


def verify_claim(
    higher_is_better,
    experiment=None,
    baseline=None,
    candidate=None,
    metric=None,
    eval_set=None,
    baseline_scores=None,
    candidate_scores=None,
    baseline_correct=None,
    baseline_total=None,
    candidate_correct=None,
    candidate_total=None,
    paired=False,
    variants_tried=1,
    min_effect=0,
    alpha=0.05,
):
    """Test one claim and return a verdict, the numbers behind it, and its weaknesses."""
    counts = (baseline_correct, baseline_total, candidate_correct, candidate_total)
    sources = (
        experiment is not None,
        baseline_scores is not None or candidate_scores is not None,
        any(v is not None for v in counts),
    )
    if sum(sources) != 1:
        raise ValueError("Give exactly one source: experiment (logged runs), score lists, or correct/total counts.")
    if sources[0]:
        ev = _from_log(experiment, baseline, candidate, metric, eval_set, paired)
    elif sources[1]:
        ev = _from_lists(baseline_scores, candidate_scores, paired)
    else:
        ev = _from_counts(counts, paired)

    tried = max(ev.variants_tried, variants_tried)
    bar = alpha / tried
    if tried > 1:
        ev.flags.append(f"{tried} variants were tried, so p must be below {bar:.3g}, not {alpha:g}.")

    name, test, problem = _run_test(ev, paired, bar)
    sign = 1 if higher_is_better else -1
    gain = sign * test["difference"] if test else None
    interval = sorted(sign * x for x in test["ci"]) if test else None
    p = test["p_value"] if test else None
    verdict, why = _judge(ev, gain, interval, p, bar, min_effect, problem)

    if ev.counts:
        cb, nb, cc, nc = ev.counts
        sides = {"mean": cb / nb, "n": nb}, {"mean": cc / nc, "n": nc}
    else:
        sides = _describe(ev.baseline), _describe(ev.candidate)
    report = {
        "verdict": verdict,
        "why": why,
        "baseline": sides[0],
        "candidate": sides[1],
        "test": name,
        "improvement": gain,
        "improvement_ci": interval,
        "p_value": p,
        "variants_tried": tried if tried > 1 else None,
        "settings_changed": ev.settings_changed,
    }
    if verdict == "not_supported" and not ev.counts and not paired:
        target = min_effect or abs(gain)
        report["runs_needed_per_side"] = stats.runs_needed(ev.baseline, ev.candidate, target, bar)
        if report["runs_needed_per_side"]:
            report["runs_needed_note"] = f"Rough, for a gain of {target:.3g}. Use all-new runs, checked once."
    report["flags"] = ev.flags or None
    return _short(report)
