"""Match offline public changes against dated watch rules."""
from .model import evaluate, replay

__all__ = ["evaluate", "replay"]
