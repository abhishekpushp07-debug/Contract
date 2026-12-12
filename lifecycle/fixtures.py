"""Fictional register extracts for offline regression checks."""
from base64 import b64encode

from sources.onboarding import evaluate


BOARD = dict(buyer="parks", source_id="issuer", tenant="north", selector="works")
MIRROR = dict(buyer="parks", source_id="bulletin", tenant="public", selector="parks")


def delivery(event_id, kind, effective, assertion, *, source=None, scope="package",
             observed=None, processed=None, envelope=None, **facts):
    channel = source or BOARD
    url = f"https://{channel['source_id']}.example/{channel['tenant']}/{event_id}"
    scope_key = dict(channel, url=url)
    profile = dict(scope_key, evidence=dict(kind="official", source="Parks directory entry 6",
                                           observed_at="2026-01-02T08:00:00Z"))
    checked = evaluate(dict(candidates=[dict(scope_key, display_name="Parks")], links=[profile]))
    values = dict(title="Park drainage", reference="NW-017", extra_id=event_id, extra_kind=kind,
                  extra_effective_at=effective, extra_scope=scope, extra_assertion=assertion)
    for key, value in facts.items():
        name = key if key in ("deadline", "round", "reference") else "extra_" + key
        values[name] = value
    raw = "\n".join(f"{k} = {v}" for k, v in values.items()).encode()
    fields = [dict(name=k, kind="time" if k == "deadline" else "text", raw=v)
              for k, v in values.items()]
    seen = observed or effective
    obs = dict(sequence=1, source_key=checked["profiles"][0]["source_key"], url=url,
               body_b64=b64encode(raw).decode(), fields=fields,
               observed_at=seen, fetched_at=seen, processed_at=processed or seen,
               parser_version="extract-1", normalization_version="literal-1")
    return dict(kind="detail", record=event_id, envelope=envelope or "fetch-" + event_id,
                profile=profile, observation=obs)


def panel(*items, as_of="2026-05-04T12:00:00Z", known_at="2026-07-01T00:00:00Z",
          clock="utc", lots=None, mirrors=None):
    return dict(issuer=BOARD.copy(), mirrors=mirrors or [], lots=lots or ["N"], as_of=as_of,
                known_at=known_at, clock=clock, deliveries=list(items))


def fixture(n):
    close = "2026-05-06T12:00:00Z"
    next_close = "2026-05-13T12:00:00Z"
    after = "2026-05-09T15:00:00Z"
    issue = delivery("notice", "published", "2026-04-01T08:00:00Z",
                     "Invitation to submit bids", deadline=close)
    closing = delivery("receipt", "closing", close, "Submission desk closed")
    opening = delivery("technical", "bid_opening", "2026-05-06T14:00:00Z",
                       "Technical bids opened")
    award = delivery("decision", "award", "2026-05-08T10:00:00Z", "Contract award signed",
                     signed_award="Signed order W-03", amount="INR 42,010.00")
    cancellation = delivery("order", "cancelled", "2026-05-09T11:00:00Z",
                            "The parks board cancels invitation NW-017")

    def amendment(observed, envelope):
        return delivery("change", "extension", "2026-04-03T09:00:00Z",
                        "Submission period extended by seven days", predecessor="notice",
                        previous_deadline=close, deadline=next_close, observed=observed,
                        processed="2026-04-09T07:00:00Z", envelope=envelope)

    edit = amendment("2026-04-04T10:00:00Z", "first")
    again = amendment("2026-04-05T10:00:00Z", "second")
    if n == 1:
        return panel(issue)
    if n in (2, 19):
        return panel(issue, closing, opening, as_of=after)
    if n == 3:
        return panel(issue, delivery("answers", "clarification", "2026-04-20T10:00:00Z",
                                     "Bidder questions answered in Annex A"))
    if n in (4, 11, 24):
        return panel(issue, edit)
    if n == 5:
        return panel(issue, cancellation, as_of=after)
    if n == 6:
        return panel(issue, delivery("memo", "withdrawn", "2026-04-18T10:00:00Z",
                                     "Administrative withdrawal of the whole package"),
                     lots=["N", "S"])
    if n == 7:
        return panel(delivery("first", "published", "2026-04-01T07:00:00Z",
                              "First invitation", round="I", deadline=close),
                     delivery("ended", "closing", close, "First round closed", round="I"),
                     delivery("repeat", "retender", "2026-05-08T11:00:00Z",
                              "Second call follows first round", predecessor="ended",
                              round="II", deadline=next_close), as_of=after)
    if n == 8:
        return panel(issue, closing, award, as_of=after)
    if n in (9, 21):
        label = "Tender under review" if n == 9 else "Stage Q-4"
        return panel(delivery("label", "status", "2026-04-20T13:00:00Z",
                              "Portal status " + label, native_state=label))
    if n in (10, 22):
        return panel(issue, as_of=after)
    if n == 12:
        return panel(again, issue, edit)
    if n == 13:
        return panel(issue, *[delivery(key, "clarification", "2026-04-10T12:00:00Z",
                                       "Answer " + key) for key in ("B", "A")])
    if n == 14:
        return panel(issue, delivery("corr-I", "clarification", "2026-04-05T12:00:00Z",
                                     "Drain size in schedule I"),
                     delivery("corr-II", "clarification", "2026-04-07T10:00:00Z",
                              "Revised drain size supersedes schedule I", predecessor="corr-I"))
    if n == 15:
        correction = delivery("fix", "award_correction", "2026-05-09T11:00:00Z",
                              "Amount corrected by issuer", predecessor="decision",
                              signed_award="Signed order W-03A", previous_amount="INR 42,010.00",
                              amount="INR 42,100.00")
        return panel(issue, closing, award, correction, as_of=after)
    if n == 16:
        return panel(issue, edit, again, amendment("2026-04-06T08:00:00Z", "third"))
    if n in (17, 25):
        date = "2026-05-10T12:00:00Z"
        extension = delivery("one", "extension", "2026-04-28T12:00:00Z",
                             "First four-day extension", predecessor="notice",
                             previous_deadline=close, deadline=date)
        second = delivery("two", "extension", "2026-05-01T12:00:00Z",
                          "Second four-day extension", predecessor="one", previous_deadline=date,
                          deadline="2026-05-14T12:00:00Z")
        return panel(issue, extension, second) if n == 17 else panel(second, extension, issue)
    if n == 18:
        return panel(issue, delivery("late", "extension", "2026-05-08T09:00:00Z",
                                     "Reopen for submission until 13 May", predecessor="notice",
                                     previous_deadline=close, deadline=next_close), as_of=after)
    if n == 20:
        return panel(issue, closing, as_of=after)
    if n == 23:
        return panel(issue, delivery("rumour", "award_claim", "2026-05-08T12:00:00Z",
                                     "Award reported, no signed notice", source=MIRROR),
                     cancellation, as_of=after, mirrors=[MIRROR.copy()])
    if n == 26:
        return panel(issue, delivery("mirror", "status", "2026-05-09T12:00:00Z",
                                     "Mirror row reads Open", native_state="Open", source=MIRROR),
                     cancellation, as_of=after, mirrors=[MIRROR.copy()])
    raise ValueError("Unknown example")
