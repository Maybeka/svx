"""One-time parsing of simulator arguments into raw string values."""

from threading import Lock

from .simulator import simulator_info


class PlusArgs:
    """Exact-name, read-only plusargs; missing names return None."""

    __slots__ = ('_svx__values', '_svx__lock')

    def __init__(self):
        self._svx__values = None
        self._svx__lock = Lock()

    def _svx__load(self) -> dict[str, str]:
        if self._svx__values is None:
            with self._svx__lock:
                if self._svx__values is None:
                    values = {}
                    for argument in simulator_info().argv:
                        if not argument.startswith('+') or len(argument) == 1:
                            continue
                        name, _, value = argument[1:].partition('=')
                        if name and name not in values:
                            values[name] = value
                    self._svx__values = values
        return self._svx__values

    def __getitem__(self, name: str) -> str | None:
        if not isinstance(name, str):
            raise TypeError('plusarg name must be a string')
        return self._svx__load().get(name)

    def __getattr__(self, name: str) -> str | None:
        if name.startswith('__'):
            raise AttributeError(name)
        return self[name]

    def __contains__(self, name: str) -> bool:
        return name in self._svx__load()

    def __iter__(self):
        return iter(self._svx__load())

    def __len__(self) -> int:
        return len(self._svx__load())


plusargs = PlusArgs()
