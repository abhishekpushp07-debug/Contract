"""Descriptive tender scores and design-weighted ratios within a reviewed sample."""
from collections import Counter, defaultdict
from fractions import Fraction

from policy.model import require


def percent(x):
    return round(float(100 * x), 6)


def _rate(n, d, pending):
    value = percent(Fraction(n, d)) if d and not pending else None
    return dict(numerator=n, denominator=d, percent=value, pending=pending,
                caveat=("empty" if not d else "pending_review" if pending else
                        "tiny_sample" if d < 5 else None))


def scores(counts):
    tp = counts["correct"]
    eligible = tp + counts["missed"] + counts["pending"]
    displayed = counts["displayed"]
    require(displayed == tp + counts["false"] + counts["unresolved"], "Unreconciled product counts")
    return dict(correct=tp, eligible=eligible, missed=counts["missed"], false_positive=counts["false"],
                ambiguous=counts["ambiguous"], excluded=counts["excluded"], displayed=displayed,
                recall=_rate(tp, eligible, counts["pending"]),
                precision=_rate(tp, displayed, counts["unresolved"]))


def _macro(groups, metric):
    rates = [row[metric] for row in groups.values()]
    known = [Fraction(r["numerator"], r["denominator"]) for r in rates if r["percent"] is not None]
    return dict(convention="equal_region", available=len(known), regions=len(rates),
                percent=percent(sum(known) / len(known)) if known and len(known) == len(rates) else None)


def _weighted(plan, days, holdout, has_links):
    weights, strata, zero = {}, [], False
    for row in plan["strata"]:
        size = row["eligible"]
        n = row["reserved"] if holdout else row["sampled"] - row["reserved"]
        strata.append(dict(source=row["source"], category=row["category"], population=size, selected=n,
                           weight=str(Fraction(size, n)) if n else None))
        if n:
            weights[row["source"], row["category"]] = Fraction(size, n)
        else:
            zero = True
    reasons = []
    if zero:
        reasons.append("zero_probability_stratum")
    if has_links:
        reasons.append("unknown_joint_inclusion")
    if any(c["pending"] or c["unresolved"] or c["ambiguous"] for c in days.values()):
        reasons.append("unresolved_classification")
    result = dict(method="inverse_probability_ratio", strata=strata, unavailable=reasons,
                  recall=None, precision=None)
    if not reasons:
        heavy = {a["source"]: set(a["heavy_days"]) for a in plan["frame"]["allocation"]}
        totals = Counter()
        for uid, counts in days.items():
            sid, day = uid.split("@")
            category = "heavy" if day in heavy[sid] else "ordinary"
            rate = scores(counts)
            for measure in ("eligible", "correct", "displayed"):
                totals[measure] += weights[sid, category] * rate[measure]
        for metric, base in (("recall", "eligible"), ("precision", "displayed")):
            n, d = totals["correct"], totals[base]
            result[metric] = dict(weighted_numerator=str(n), weighted_denominator=str(d),
                                  percent=percent(n / d) if d else None)
    return result


def summarize(plan, days, sources, holdout, has_links):
    result = dict(overall=scores(sum(days.values(), Counter())),
                  source_day={uid: scores(c) for uid, c in sorted(days.items())})
    for output, field in (("source_type", "family"), ("region", "state"), ("jurisdiction", "level")):
        groups = defaultdict(Counter)
        for uid, counts in days.items():
            groups[sources[uid.split("@")[0]][field]].update(counts)
        result[output] = {name: scores(c) for name, c in sorted(groups.items())}
    result["macro"] = {m: _macro(result["region"], m) for m in ("recall", "precision")}
    result["weighted"] = _weighted(plan, days, holdout, has_links)
    return result
