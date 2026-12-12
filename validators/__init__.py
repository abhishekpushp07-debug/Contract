"""Offline validation of caller-supplied observations. No transport."""
from base64 import b64decode, b64encode

from policy.model import fields, require, rows
from .store import ValidatorStore


def _play(panel, store_type=ValidatorStore):
    fields(panel, "resources steps as_of", "freshness_seconds full_seconds diagnostics")
    options = {k: panel[k] for k in ("freshness_seconds", "full_seconds") if k in panel}
    store = store_type(panel["resources"], **options)
    require(rows(panel["steps"], "steps"), "No observations")
    for step in panel["steps"]:
        fields(step, "source_key url checked_at status headers",
               "body_b64 request conditional published_at")
        kwargs = step.copy()
        encoded = kwargs.pop("body_b64", "")
        require(isinstance(encoded, str), "Expected base64")
        body = b64decode(encoded, validate=True)
        require(b64encode(body).decode("ascii") == encoded, "Noncanonical base64")
        for name in ("conditional", "request"):
            require(isinstance(kwargs.get(name, {}), dict), "Expected a header map")
        store.observe(body=body, **kwargs)
    return store


def revalidate(panel):
    return _play(panel).report(panel["as_of"], diagnostics=panel.get("diagnostics", False))
