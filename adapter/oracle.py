"""Release-specific regression expectations keyed by the exact example bytes."""
from copy import deepcopy

from policy.model import require


_BID_VALUE = "87fe4315fdeebc9a24b1f1bab9e116b50e3463a716fc572340cd28bb30f1bb31"
_EXPECTATIONS = {
    (_BID_VALUE, "flat-register-1"): dict(label="Bid Value", raw="INR 50.75", name=None,
                                          amount=None, warning="unknown_column"),
    (_BID_VALUE, "flat-register-2"): dict(label="Bid Value", raw="INR 50.75", name="amount",
                                          amount=dict(currency="INR", paise=5075), warning=None),
}


def expectation(digest, version):
    key = (digest, version)
    require(key in _EXPECTATIONS, "No expectation for that capture and release")
    return dict(parser_version=version, **deepcopy(_EXPECTATIONS[key]))
