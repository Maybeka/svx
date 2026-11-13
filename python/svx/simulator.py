"""Immutable information about the running simulator."""

from dataclasses import dataclass
from functools import cache

from . import _native


@dataclass(frozen=True, slots=True)
class SimulatorInfo:
    product: str
    version: str
    argv: tuple[str, ...]

    @property
    def argc(self) -> int:
        return len(self.argv)


@cache
def simulator_info() -> SimulatorInfo:
    """Read simulator-owned information lazily, without SV system functions."""
    product, version, arguments = _native.simulator_info()
    return SimulatorInfo(product, version, tuple(arguments))
