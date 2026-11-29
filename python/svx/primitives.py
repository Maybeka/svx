from __future__ import annotations

import math
from collections.abc import Callable

from . import _native
from .callback_context import require_blocking_operations_allowed, require_detach_allowed
from .process import ProcessGroup

_UNIT_TO_CODE: dict[str, int] = {
    "s": 0,
    "ms": 1,
    "us": 2,
    "ns": 3,
    "ps": 4,
    "fs": 5,
}
_UNIT_TO_PS: dict[str, float] = {
    "s": 10**12,
    "ms": 10**9,
    "us": 10**6,
    "ns": 10**3,
    "ps": 1,
    "fs": 0.001,
}
_MAX_DELAY_TICKS = (1 << 63) - 1


def _to_delay_args(value: int | float, unit: str) -> tuple[float, int]:
    duration = float(value)
    if not math.isfinite(duration):
        raise ValueError(f"svx.delay() value must be finite, got {value!r}")
    if duration < 0:
        raise ValueError(f"svx.delay() value must be non-negative, got {value!r}")
    try:
        unit_code = _UNIT_TO_CODE[unit]
    except KeyError:
        raise ValueError(f"unsupported svx.delay() unit: {unit!r}") from None
    if duration > _MAX_DELAY_TICKS / _UNIT_TO_PS[unit]:
        raise OverflowError(
            f"svx.delay() value exceeds the signed 64-bit simulator tick range: {value!r} {unit}"
        )
    return duration, unit_code


def display(message: object) -> None:
    _native.display(str(message))


def delay(value: int | float, unit: str = "ns") -> None:
    duration, unit_code = _to_delay_args(value, unit)
    require_blocking_operations_allowed("svx.delay()", simulation_wait=True)
    _native.delay(duration, unit_code)


def _validate_callables(callables: list[Callable[[], object]] | tuple[Callable[[], object], ...]):
    items = tuple(callables)
    if not items:
        raise ValueError("svx.fork_* requires at least one callable")
    for item in items:
        if not callable(item):
            raise TypeError(f"svx.fork_* expected callables, got {type(item).__name__}")
    return items


def fork_join(callables: list[Callable[[], object]] | tuple[Callable[[], object], ...]) -> ProcessGroup:
    require_blocking_operations_allowed("svx.fork_join()", simulation_wait=True)
    return ProcessGroup(_native.fork_join(_validate_callables(callables)))


def fork_join_any(callables: list[Callable[[], object]] | tuple[Callable[[], object], ...]) -> ProcessGroup:
    require_blocking_operations_allowed("svx.fork_join_any()", simulation_wait=True)
    return ProcessGroup(_native.fork_join_any(_validate_callables(callables)))


def fork_join_none(callables: list[Callable[[], object]] | tuple[Callable[[], object], ...]) -> ProcessGroup:
    require_detach_allowed("svx.fork_join_none()")
    return ProcessGroup(_native.fork_join_none(_validate_callables(callables)))
