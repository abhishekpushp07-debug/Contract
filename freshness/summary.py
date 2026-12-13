"""Describe represented changes only. Separate uncertain and missing delays."""
from collections import defaultdict

from policy.model import fields
from sampling.design import number


def quantiles(delays):
    ordered = sorted(delays)
    n = len(ordered)
    result = dict(n=n, method="nearest_rank")
    for percent, minimum in ((50, 1), (95, 20), (99, 100)):
        rank = (n * percent + 99) // 100 if n >= minimum else None
        result[f"p{percent}"] = dict(rank=rank, seconds=ordered[rank - 1] if rank else None,
                                      required_n=minimum, supported=rank is not None)
    return result


def distribution(intervals):
    exact = [r["minimum_seconds"] for r in intervals if r and r["minimum_seconds"] == r["maximum_seconds"]]
    return dict(total=len(intervals), missing=intervals.count(None),
                positive_only=sum(bool(r) and r["maximum_seconds"] is None for r in intervals),
                interval=sum(bool(r) and r["maximum_exclusive"] for r in intervals),
                exact=quantiles(exact))


def budget(intervals, policy):
    fields(policy, "objective_seconds allowed_breach_bp")
    objective = number(policy["objective_seconds"], 1, 31_536_000)
    allowance = number(policy["allowed_breach_bp"], 0, 10000)
    confirmed = [r["minimum_seconds"] for r in intervals if r and r["minimum_seconds"] == r["maximum_seconds"]]
    n = len(confirmed)
    breaches = sum(value > objective for value in confirmed)
    return dict(metric="visibility_to_publication", **policy, n=n, excluded=len(intervals) - n,
                breaches=breaches, breach_percent=round(100 * breaches / n, 6) if n else None,
                budget_used_percent=round(breaches * 1_000_000 / (allowance * n), 6) if n and allowance else None,
                scope="observed_exact_only", platform_compliance=None)


def summarize(events, policy):
    intervals = [e["visibility_to_publication"] for e in events]
    report = dict(visibility_to_publication=distribution(intervals), by_source={}, by_kind={},
                  by_priority={}, by_day_type={}, channels={}, slo=budget(intervals, policy))
    report["visibility_counts"] = {basis: sum(e["visibility"]["basis"] == basis for e in events)
                                   for basis in ("missing", "positive_only", "interval", "independent_transition")}
    for attr in ("source", "kind", "priority", "day_type"):
        groups = defaultdict(list)
        for event in events:
            groups[event[attr]].append(event["visibility_to_publication"])
        report["by_" + attr] = {key: distribution(values) for key, values in sorted(groups.items())}
    channels = defaultdict(list)
    for event in events:
        for channel, receipt in event["channels"].items():
            channels[channel].append(receipt)
    for channel, rows in sorted(channels.items()):
        summary = dict(logical_events=len(rows), attempts=sum(r["attempts"] for r in rows),
                       additional_attempts=sum(r["additional_attempts"] for r in rows),
                       accepted=sum(r["accepted_at"] is not None for r in rows),
                       confirmed=sum(r["delivery"] == "confirmed" for r in rows),
                       bounced=sum(r["delivery"] == "bounced" for r in rows),
                       delivery_unknown=sum(r["delivery"] == "unknown" for r in rows))
        for metric in ("visibility_to_acceptance", "visibility_to_delivery"):
            summary[metric] = distribution([r[metric] for r in rows])
        for metric in ("acceptance_to_delivery_seconds", "publication_to_delivery_seconds"):
            summary[metric] = quantiles([r[metric] for r in rows if r[metric] is not None])
        report["channels"][channel] = summary
    return report
