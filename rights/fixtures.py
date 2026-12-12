"""Fictional policy captures, requests and local copy receipts for offline use."""

ORIGIN = "https://procure.test"
OWNER = "Canal Board"
OBSERVED = "2026-08-01T10:00:00Z"
CHECK = "2026-09-14T10:00:00Z"
REVISION = "2026-09-12T00:00:00Z"


def _rule(action, *, key=None, path="/notices/", kind="notice", owner=OWNER, effect="allow",
          start=OBSERVED, end="2027-01-01T00:00:00Z", **options):
    return {"id": key or action, "action": action, "path": path, "owner": owner, "class": kind,
            "effect": effect, "start": start, "end": end, **options}


def _item(key="bid", path="/notices/17", *, kind="notice", owner=OWNER, **options):
    return {"id": key, "url": ORIGIN + path, "owner": owner, "class": kind, **options}


def _copy():
    return dict(id="held17", snapshot="aug", rule="mirror", captured_at="2026-09-10T13:42:07Z")


def _ask(action, resource="bid", *, key=None, at=CHECK, **options):
    return dict(id=key or action, resource=resource, action=action, at=at, **options)


def _panel(rules, requests, *, resources=None, disallow=None, evidence="Footer notice 8",
           revision=None):
    first = dict(id="aug", origin=ORIGIN, url=ORIGIN + "/terms", observed_at=OBSERVED,
                 evidence=evidence, rules=rules)
    if disallow is not None:
        first["robots"] = dict(url=ORIGIN + "/robots.txt", disallow=disallow)
    snapshots = [first]
    if revision is not None:
        snapshots.append(dict(id="sep", origin=ORIGIN, url=ORIGIN + "/terms",
                              observed_at=REVISION, previous="aug", rules=revision,
                              evidence="Publisher circular  12/09"))
    return dict(snapshots=snapshots, resources=[_item()] if resources is None else resources,
                requests=requests)


def _before_after(action):
    return [_ask(action, key="before", at="2026-09-11T23:59:59Z"), _ask(action, key="after")]


def fixture(number):
    """Build a fresh panel without reading the clock, files or a live source."""
    if type(number) is not int or not 1 <= number <= 26:
        raise ValueError("Unknown permission case")
    if number == 1:
        return _panel([_rule("metadata")], [_ask("metadata")],
                      evidence="Footer of notice 17")
    if number == 2:
        return _panel([_rule("metadata")], _before_after("metadata"),
                      evidence="Publisher circular  01/08",
                      revision=[_rule("metadata", effect="deny", start=REVISION)])
    if number == 3:
        return _panel([_rule("display_title")], [_ask("display_title")],
                      resources=[_item(title="Works tender 17")])
    if number == 4:
        return _panel([_rule("mirror", kind="drawing"),
                       _rule("mirror", key="studio", kind="drawing", owner="Delta Studio", effect="deny")],
                      [_ask("mirror", key="issuer"), _ask("mirror", "plan", key="consultant")],
                      resources=[_item(path="/notices/outline.pdf", kind="drawing"),
                                 _item("plan", "/notices/plan.pdf", kind="drawing", owner="Delta Studio")])
    if number == 5:
        return _panel([_rule("detail")], [_ask("detail", key="open"),
                                          _ask("detail", "hidden", key="closed")],
                      resources=[_item(), _item("hidden", "/notices/private/23")],
                      disallow=["/notices/private/"])
    if number == 6:
        return _panel([_rule("metadata", path="/feed/", contract="F-7")],
                      [_ask("metadata", key="licensed"), _ask("metadata", "other", key="outside")],
                      resources=[_item(path="/feed/17"), _item("other", "/feed-archive/17")],
                      evidence="Signed feed annex F-7")
    if number == 7:
        return _panel([_rule("metadata", kind="sbd")],
                      [_ask("metadata"), _ask("retrieve"), _ask("mirror")],
                      resources=[_item(path="/notices/bid.pdf", kind="sbd")], disallow=[])
    if number == 8:
        return _panel([_rule("listing", min_minutes=60)],
                      [_ask("listing", key="early", interval_minutes=20),
                       _ask("listing", key="due", interval_minutes=60)],
                      resources=[_item(path="/notices/current")], disallow=[])
    if number == 9:
        return _panel([_rule("listing", min_minutes=60),
                       _rule("detail", path="/notices/17", effect="deny")],
                      [_ask("listing", "index", interval_minutes=60), _ask("detail")],
                      resources=[_item("index", "/notices/current"), _item()], disallow=[])
    if number == 10:
        return _panel([_rule("retrieve", kind="sbd", effect="bidder_only")], [_ask("retrieve")],
                      resources=[_item(path="/notices/bid.pdf", kind="sbd")], disallow=[])
    if number == 11:
        return _panel([_rule("retain", days=7)],
                      [_ask("retain", key="within"),
                       _ask("retain", key="cutoff", at="2026-09-17T13:42:07Z")],
                      resources=[_item(captured_at="2026-09-10T13:42:07Z")])
    if number == 12:
        return _panel([_rule("extract")], [_ask("extract"), _ask("display_text")],
                      resources=[_item(text="Survey notes for internal use")])
    if number == 13:
        return _panel([_rule("quote", max_chars=10)], [_ask("quote")],
                      resources=[_item(text="Canal gate repairs in the east district")])
    if number == 14:
        return _panel([_rule("display_title")], [_ask("display_title")],
                      resources=[_item(title="पुल  मरम्मत / Bridge repairs")], evidence="Title licence 17")
    if number == 15:
        return _panel([], [_ask("mirror")],
                      resources=[_item(path="/notices/public.pdf", kind="sbd", public=True)])
    if number == 16:
        return _panel([_rule("derivative", effect="deny", contract="D-8")], [_ask("derivative")],
                      resources=[_item(text="Draft project summary")])
    if number == 17:
        return _panel([_rule("mirror", kind="drawing")],
                      [_ask("mirror", key="listed"), _ask("mirror", "plan", key="unlisted")],
                      resources=[_item(path="/notices/plan.pdf", kind="drawing"),
                                 _item("plan", "/drawings/plan.pdf", kind="drawing")])
    if number == 18:
        return _panel([_rule("mirror", kind="sbd"),
                       _rule("mirror", kind="drawing", key="plans", effect="deny")],
                      [_ask("mirror", key="standard"), _ask("mirror", "plan", key="design")],
                      resources=[_item(path="/notices/bid.pdf", kind="sbd", copy=_copy()),
                                 _item("plan", "/notices/plan.pdf", kind="drawing")])
    if number == 19:
        return _panel([_rule("metadata", start="2026-09-01T00:00:00Z")],
                      [_ask("metadata", key="august", at="2026-08-31T23:59:59Z"),
                       _ask("metadata", key="september", at="2026-09-01T00:00:00Z")])
    if number == 20:
        end = "2026-09-13T00:00:00Z"
        return _panel([_rule("mirror", kind="sbd", end=end)], _before_after("mirror"),
                      resources=[_item(path="/notices/bid.pdf", kind="sbd", copy=_copy())],
                      revision=[_rule("mirror", kind="sbd", end=end)])
    if number == 21:
        return _panel([_rule("mirror", contract="R-3"),
                       _rule("mirror", key="veto", effect="deny", contract="R-4")], [_ask("mirror")])
    if number == 22:
        return _panel([_rule("link")], [_ask("link"), _ask("mirror")])
    if number == 23:
        return _panel([_rule("display_title")], _before_after("display_title"),
                      resources=[_item(title="Canal maintenance")],
                      revision=[_rule("display_title", effect="deny", start=REVISION)])
    if number == 24:
        return _panel([_rule("metadata", kind="sbd"), _rule("link", kind="sbd")],
                      [_ask("metadata"), _ask("link"), _ask("mirror")],
                      resources=[_item(path="/notices/bid.pdf", kind="sbd", public=True)])
    if number == 25:
        return _panel([_rule("mirror", kind="sbd", withdrawn_at="2026-09-14T12:00:00Z")],
                      [_ask("mirror", key="before", at="2026-09-14T11:59:59Z"),
                       _ask("mirror", key="after", at="2026-09-14T12:00:00Z")],
                      resources=[_item(path="/notices/bid.pdf", kind="sbd", copy=_copy())])
    return _panel([_rule("metadata"), _rule("link"),
                   _rule("extract", path="/drawings/", kind="drawing", contract="E-4")],
                  [_ask("metadata"), _ask("link"), _ask("extract", "plan"), _ask("extract", key="outside")],
                  resources=[_item(), _item("plan", "/drawings/plan.pdf", kind="drawing")])


def phase_fixture():
    """An old download exists. The current terms on that drawing permit only an official link and metadata."""
    return _panel([_rule("mirror", kind="drawing")],
                  [_ask(action) for action in ("metadata", "link", "retrieve", "extract", "mirror")],
                  resources=[_item(path="/notices/gate.pdf", kind="drawing", public=True, copy=_copy())],
                  revision=[_rule(action, kind="drawing", start=REVISION, effect=effect)
                            for action, effect in (("metadata", "allow"), ("link", "allow"),
                                                   ("retrieve", "deny"), ("extract", "deny"),
                                                   ("mirror", "deny"))])
