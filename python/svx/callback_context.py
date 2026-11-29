"""Generic restrictions for synchronous foreign callback contexts.

Some foreign runtimes invoke Python through a SystemVerilog function.  A
function callback may inspect state and spawn detached work, but cannot wait
or advance simulation time itself. Generated integrations use
this small context manager around such callbacks.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from collections.abc import Iterator

from .errors import SVXContextError


_BLOCKING_REASON: ContextVar[str | None] = ContextVar("svx_blocking_reason", default=None)
_NO_DETACH: ContextVar[str | None] = ContextVar("svx_no_detach", default=None)


@contextmanager
def blocking_operations_disallowed(reason: str, *, allow_detach: bool = False) -> Iterator[None]:
    """Reject blocking SVX operations while executing a synchronous callback."""

    token = _BLOCKING_REASON.set(reason)
    detach = None if allow_detach else _NO_DETACH.set(reason)
    try:
        yield
    finally:
        if detach is not None:
            _NO_DETACH.reset(detach)
        _BLOCKING_REASON.reset(token)


def require_detach_allowed(operation: str) -> None:
    if (reason := _NO_DETACH.get()) is not None:
        raise SVXContextError(f"{operation} is not allowed while {reason}")


def require_blocking_operations_allowed(operation: str, *, simulation_wait: bool = False) -> None:
    """Raise before an operation can leave a function callback context."""

    reason = _BLOCKING_REASON.get()
    if reason is not None:
        if simulation_wait:
            from ._native import check_simulation_wait
            check_simulation_wait(operation, reason)
        raise SVXContextError(f"{operation} is not allowed while {reason}")


def _release_in_function_context(instance: object) -> None:
    # Guard attribute lookup too: a custom descriptor can execute user code.
    with blocking_operations_disallowed("executing SV function object cleanup"):
        release = getattr(instance, "_svx_release_projected_fields", None)
        if release is not None:
            release()
