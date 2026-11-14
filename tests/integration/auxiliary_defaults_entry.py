import sys

import svtypes
import svx
from svx import _inheritance_diagnostics as diagnostics
from svtypes.coverage.declaration import BoundCoverGroup


_descriptor = svtypes.encoding_descriptor


def unexpected_descriptor(*args, **kwargs):
    raise AssertionError('default generated import audited an encoding snapshot')


svtypes.encoding_descriptor = unexpected_descriptor
try:
    from svx_mirror.auxiliary_defaults_pkg import COUNT, Driver
finally:
    svtypes.encoding_descriptor = _descriptor


class PythonDriver(Driver):
    def transform(self, value: svtypes.Int, result: svtypes.Output[svtypes.Int]) -> svx.Task:
        if svx.plusargs.TRACE is not None:
            assert diagnostics._call_path.get()
        svx.delay(1)
        result.value = value.value * 2


class ForbiddenTrace:
    def get(self):
        raise AssertionError('default call collected a trace')

    def set(self, value):
        raise AssertionError('default call allocated a trace')


def unexpected_coverage(*args, **kwargs):
    raise AssertionError('internal record instantiated automatic coverage')


def exercise():
    instance = PythonDriver(COUNT)
    try:
        assert instance.status(4) == 7
        instance.data.value = 9
        assert instance.data.value == 9
        current, updated = svx.Inout(20), svx.Output()
        instance.update(5, current, updated)
        assert current.value == updated.value == instance.data.value == 25
        result = svx.Output()
        instance.dispatch(6, result)
        assert result.value == 12
    finally:
        svx.close_instance(instance)


@svx.export(name='auxiliary-defaults.run')
def run():
    assert not any(name.startswith('svx_audits.') for name in sys.modules)
    original_coverage = BoundCoverGroup.instantiate
    original_path = diagnostics._call_path
    BoundCoverGroup.instantiate = unexpected_coverage
    try:
        if svx.plusargs.TRACE is None:
            diagnostics._call_path = ForbiddenTrace()
            exercise()
        else:
            with svx.trace_inheritance_calls():
                exercise()
    finally:
        BoundCoverGroup.instantiate = original_coverage
        diagnostics._call_path = original_path
    assert not any(name.startswith('svx_audits.') for name in sys.modules)
    svx.validate_generated_contracts()
    assert any(name.startswith('svx_audits.') for name in sys.modules)
    print('SVX_AUXILIARY_DEFAULTS_PASS trace=' + str(svx.plusargs.TRACE is not None), flush=True)
