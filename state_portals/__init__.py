"""Inspect approved offline material. No network operations or publication."""

from policy.model import require

from .listings import inspect_listing
from .register import find_invitation, inspect_registers

__all__ = ["inspect", "find_invitation"]


def inspect(panel):
    """Return a private observation for one issuer page or a set of registers."""
    require(isinstance(panel, dict), "Expected a panel")
    if panel.get("layout") == "state-register":
        return inspect_registers(panel)
    return inspect_listing(panel)
