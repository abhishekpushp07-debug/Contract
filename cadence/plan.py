"""Plan each channel from its own observation clock."""
from policy.model import fields, require

from .core import MINUTE, clock, count, stamp


CHANNELS = ("listing", "detail", "amendment", "archive")


def channel(name):
    require(name in CHANNELS, "Unknown collection channel")
    return name


def priority(watch):
    fields(watch, "deadline as_of risk_confirmed within_minutes priority")
    deadline = clock(watch["deadline"])
    remaining = deadline - clock(watch["as_of"])
    horizon = count(watch["within_minutes"], 1) * MINUTE
    require(type(watch["risk_confirmed"]) is bool, "Risk must be confirmed explicitly")
    value = count(watch["priority"], 1)
    return value if watch["risk_confirmed"] and MINUTE <= remaining <= horizon else 0


def plan(args):
    fields(args, "channels", "watch")
    channels = args["channels"]
    require(isinstance(channels, dict) and channels, "Specify at least one channel")
    due = {}
    for name, config in channels.items():
        fields(config, "last_checked interval_minutes", "processed_at")
        if "processed_at" in config:
            clock(config["processed_at"])
        due[channel(name)] = clock(config["last_checked"]) + count(config["interval_minutes"], 1) * MINUTE
    result = dict(due={name: stamp(t) for name, t in due.items()},
                  first_channel=min(due, key=lambda k: (due[k], k)))
    if "watch" in args:
        require("amendment" in channels, "A deadline watch needs an amendment channel")
        result["amendment_priority"] = priority(args["watch"])
    return result
