# Offline notification recorder

`dispatch.deliver(intent)` replays a bounded history for one tenant, public source and channel. The caller supplies pseudonymous subscriptions, effective notice revisions, worker checks, simulated responses and receipt evidence. This module never sends messages, contacts a provider, polls or runs a background worker. No addresses, credentials, subscriber names, signed links or private content belong in the inputs. Keep the inputs and decisions private.

## Reproduce a correction

Use Python 3.11+ on POSIX and a new directory. Here the first worker times out. A receipt confirms the original alert, the correction cites it, and a later opt-out stops a pending reminder retry.

```sh
umask 077
mkdir -p private/dispatch
python3 -B - <<'PY'
import json
from pathlib import Path
from dispatch import alert_key, deliver

def at(minute):
    return f"2026-05-12T07:{minute:02}:00Z"

def key(minute):
    return alert_key("west", "R9", "local", "Bridge6", "B", at(minute))

def confirmation(minute, reference, received):
    return dict(key=key(minute), attempt=1, at=at(received),
                provider_id=reference, result="delivered")

route = dict(subscriber="R9", consent_at="2026-04-03T10:00:00Z", revoked_at=at(20))
base = dict(subscriber="R9", tender="Bridge6", lot="B", expires_at=at(50))
original = dict(base, kind="deadline", version=7, at=at(0), evidence="Order7", path="/orders/7",
                previous="2026-05-18T10:00:00Z", deadline="2026-05-19T10:00:00Z",
                runs=[dict(at=at(1), outcome="timeout"), dict(at=at(3), outcome="unavailable")])
correction = dict(original, version=8, at=at(6), evidence="Order8", path="/orders/8",
                  kind="correction", original=key(0), previous="2026-05-18T09:00:00Z",
                  runs=[dict(at=at(7), outcome="accepted", provider_id="Second")])
reminder = dict(base, kind="reminder", version=8, at=at(15), evidence="Order8", path="/orders/8",
                deadline=correction["deadline"],
                runs=[dict(at=at(19), outcome="unavailable"), dict(at=at(21), outcome="unavailable")])
intent = dict(tenant="west", source="works", issuer="Works Office", host="works.example",
              channel="local", access="public", transport="recorder", as_of=at(30),
              policy=dict(offset=330, per_minute=5, retry_seconds=120, max_attempts=2,
                          advance="normal", sms_limit=300),
              subscriptions=[route], jobs=[original, correction, reminder],
              receipts=[confirmation(6, "Second", 8), confirmation(0, "First", 4)])
report = deliver(intent)
one, two, three = report["messages"]
assert one["status"] == two["status"] == "delivered"
assert len(one["attempts"]) == 1 and one["checks"][1]["result"] == "reconcile"
assert one["key"] in two["attempts"][0]["message"]["body"]
assert three["status"] == "unsubscribed" and len(three["attempts"]) == 1
assert report["production_sends"] == 0
with Path("private/dispatch/input.json").open("x", encoding="utf-8") as f:
    json.dump(intent, f)
PY
./tenderctl dispatch deliver --input private/dispatch/input.json --out private/dispatch/run
```

Read `private/dispatch/run/dispatch-decision.json`. The CLI installs one closed 0600 file without replacing an existing decision. It rejects symlinks and duplicate JSON fields. Use a trusted directory on a filesystem with hard links. The report preserves recorder attempts, message content, worker decisions and reconciled receipts. Retain the complete input history and append new checks or confirmations to replay a later cutoff. There is no shared store, automatic retry or cross-process rate enforcement.

## Input and evidence

* Use UTC seconds ending in Z. The input and standard sorted JSON encoding must each fit in 1 MiB. Limit each ID to 128 ASCII letters, digits, periods, underscores or hyphens, starting with a letter or digit. Use at most 256 subscription records, 256 jobs, 32 checks per job, 2,048 distinct checks and 2,048 receipts. Set `as_of` at or after all observations.
* Provide a reviewed issuer name, a lowercase DNS host and a static absolute path for each official link. The recorder constructs the internal archive link from tender and lot IDs. A synthetic `temporary_link` on the same path with a single placeholder session query can exercise sanitization. It is omitted from the caller report and rendered messages. Use only independently verified public facts and official links. The recorder checks local consistency and cannot authenticate publishers, provider receipts, consents or access rights.
* Each subscription records `subscriber`, `consent_at` and optional `revoked_at` or `invalid_at`. Each job supplies the fields shown above. Use `deadline` for a closing change, `reminder` for an upcoming closing and `correction` to correct a prior delivered closing alert for the same subscriber, tender and lot. Reference its canonical `original` key. For a scoped service notice use `kind="outage"` with `service` set to `documents`, `listing` or `search` and omit the deadline fields. Supply a fresh effective instant per event. The identity includes tenant, subscriber, channel, tender, lot and effective time. Combine retries under one job.
* `version` is a positive integer. Include up to 512 additional `updates` with tender, lot, at, version and evidence for effective changes without an alert. All recipients must agree on the old and new closings for a given tender, lot and version. Reminders cite only the new closing. Receipt IDs and correction links belong to each recipient. A higher effective version suppresses older unsent drafts. Optional `available_at` can delay release. Expiry, deadlines and revocation take effect at the stated instant.
* Each `runs` item gives a worker time and the response the recorder would return if allowed. Use `accepted` with a unique provider ID, `invalid_recipient` for permanent rejection or `unavailable` for bounded retry. Both `timeout` and `timeout_after_acceptance` wait for reconciliation. Include the receipt's alert key, one-based attempt number, provider ID, time and result of `accepted`, `delivered` or `bounced`. Exact repeated receipts collapse. Conflicts, stale attempts, mismatched identifiers and impossible chronology fail the replay. The same second processes workers in key order, then acceptance, then terminal receipts. Delay stays null without a known acceptance instant.
* Configure a rolling 60-second limit of 1–1,000 attempts, 1–10 attempts per alert, and a fixed retry delay of 1–3,600 seconds. Workers recheck consent, holds, freshness and revision before each attempt. A retry that cannot fit the window expires. Use `email`, `sms` or `local` for the channel label. SMS uses a single ASCII line and a 1–480 character cap. Overflow suppresses the attempt. The cap does not estimate carrier segments.
* `offset` is a fixed UTC offset in minutes from −720 to 840. Daylight saving is unsupported. Optional `digest` sets a local HH:MM boundary. The last closed interval excludes its end, which starts the next window. The report groups keys by event time. Each eligible item retains its own recording. Set `advance` to `urgent` to exempt earlier closing dates from digest scheduling, or `normal` for ordinary scheduling. Optional `quiet` is a local HH:MM pair with an exclusive end. Quiet hours and upstream holds still apply to urgent jobs.
* Acceptance counts only explicit acknowledgements. Delivery counts only confirmed jobs. The bounce denominator counts distinct attempted alerts in this channel cohort. Optional `spend_paise` gives total integer channel spend. The decision divides by confirmed deliveries, rounds half up to the nearest paise and reports null without a denominator.

## Watch handoff and checks

Pass a reviewed [watch panel](../watches/README.md) and one emitted deadline alert ID to `from_watch(panel, alert_id, source=..., issuer=..., host=..., path=..., version=..., expires_at=...)`. This replays the panel, selects the cited source, preserves the canonical ID and route restrictions, and builds one intent with empty runs. At least one matched watch must have selected `submission` when the event occurred and still allow it at the cutoff. A simultaneous opening change alone cannot authorize a closing alert. Append worker checks and refresh consent and effective revisions through the new cutoff. Recheck paused and deleted watches before using a later snapshot. A later observation for that lot requires a fresh review. When preparing public facts from [amendments](../amendment/README.md), verify the cited change and convert issuer-local deadlines to UTC explicitly. The handoff test exercises this path.

```sh
python3 -B -m unittest discover -s dispatch/tests
./tenderctl dispatch deliver --case all --out private/dispatch/examples
```

Select P079.01 through P079.26 individually or C079.01 through C079.25 by topic. C079.11 runs both rejection examples. Each case checks expected facts, one targeted error, a sorted JSON reload and reverse-order replay.
