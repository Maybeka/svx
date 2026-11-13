import svtypes
import svx
from svx_mirror.checked_sv_directions_pkg import Driver


class State(svtypes.SvObject):
    seed = svtypes.Int()
    observed = svtypes.Int()
    total = svtypes.Int()
    values = svtypes.DynArray[svtypes.Int]()
    rows = svtypes.Queue[svtypes.Int]()
    flags = svtypes.Bit[8]()


_driver = None
_state = None
_mode = 'native'
_cleanup = 0


class PythonDriver(Driver):
    def callback(self, seed: svtypes.Int, observed: svtypes.Output[svtypes.Int],
                 total: svtypes.Inout[svtypes.Int]) -> svx.Task:
        global _cleanup
        try:
            self.exchange(seed, observed, total)
            scratch = svtypes.Int()
            subtotal = svtypes.Int()
            Driver.static_exchange(seed, scratch, subtotal)
            assert scratch.value == seed.value
            assert subtotal.value == seed.value
        finally:
            _cleanup += 1


def exchange():
    if _mode == 'callback':
        _driver.host_callback(_state.seed, _state.observed, _state.total)
    else:
        _driver.exchange(_state.seed, _state.observed, _state.total)


def observe():
    svx.delay(1)
    assert _state.seed.value == 3
    assert _state.observed.value == 77
    assert _state.total.value == 10


@svx.export(name='checked-sv-directions.run')
def run():
    global _driver, _state, _mode
    _driver = PythonDriver()
    _state = State()
    for _mode in ('native', 'callback'):
        _state.seed.value = 3
        _state.observed.value = 77
        _state.total.value = 10
        group = svx.fork_join_none([exchange])
        svx.delay(1)
        group.kill()
        group.await_()
        assert _state.observed.value == 77
        assert _state.total.value == 10

        group = svx.fork_join_none([exchange, observe])
        group.await_()
        assert _state.seed.value == 3
        assert _state.observed.value == 3
        assert _state.total.value == 13
    assert _cleanup == 2

    Driver.static_exchange(_state.seed, _state.observed, _state.total)
    assert _state.observed.value == 3
    assert _state.total.value == 16
    _state.rows.value = [1, 2]
    _driver.shapes(_state.values, _state.rows, _state.flags)
    assert _state.values.value == [4, 5, 6]
    assert _state.rows.value == [1, 2, 7]
    assert _state.flags.value == 0xc3
