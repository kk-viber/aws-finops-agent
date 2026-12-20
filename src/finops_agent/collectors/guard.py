"""A hard read-only guard for boto3.

Even with a read-only IAM role, the agent refuses to send any API call whose name is not
a read. This is defence in depth: a bug or a bad prompt can't turn into a write.
"""

from __future__ import annotations

READ_PREFIXES = ("Describe", "List", "Get", "Lookup", "Search", "Head")


class ReadOnlyViolation(RuntimeError):
    pass


def is_read_operation(name: str) -> bool:
    return name.startswith(READ_PREFIXES)


def _guard(model=None, **_kwargs):
    name = getattr(model, "name", "")
    if not is_read_operation(name):
        raise ReadOnlyViolation(f"Blocked non-read AWS API call: {name}")


def install(session) -> None:
    """Install the guard on a boto3.Session. Every client made from it is covered."""
    session.events.register("before-call", _guard)
