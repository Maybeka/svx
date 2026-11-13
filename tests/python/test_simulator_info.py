from dataclasses import FrozenInstanceError
import subprocess
import sys

import pytest

import svx
from svx import _native
from svx._plusargs import PlusArgs


@pytest.fixture
def metadata(monkeypatch):
    calls = []
    arguments = ['simv', '-quiet', '+COUNT=008', '+FLAG', '+EMPTY=', '+TEXT=hello world',
                 '+COUNT=99', '+PATH=a=b+c', '+RATE=1.25', '+Bool=false',
                 '+items=value', '+dotted.name=dot', '+dash-name=dash',
                 '+__class__=class', '+', '+=ignored']

    def read():
        calls.append(True)
        return 'Example Simulator', '2026.1', arguments

    svx.simulator_info.cache_clear()
    monkeypatch.setattr(_native, 'simulator_info', read)
    monkeypatch.setattr(svx.plusargs, '_svx__values', None)
    yield calls, arguments
    svx.simulator_info.cache_clear()


def test_information_is_a_cached_immutable_class(metadata):
    calls, arguments = metadata
    assert calls == []
    info = svx.simulator_info()
    assert isinstance(info, svx.SimulatorInfo)
    assert info.product == 'Example Simulator'
    assert info.version == '2026.1'
    assert info.argv == tuple(arguments)
    assert info.argc == len(arguments)
    assert svx.simulator_info() is info
    assert calls == [True]
    arguments.append('+LATE=1')
    assert '+LATE=1' not in info.argv
    with pytest.raises(FrozenInstanceError):
        info.product = 'changed'


def test_plusargs_are_lazy_exact_strings_or_none(metadata):
    calls, _ = metadata
    assert calls == []
    assert svx.plusargs.COUNT == '008'
    assert type(svx.plusargs.COUNT) is str
    assert int(svx.plusargs.COUNT) == 8
    assert float(svx.plusargs.RATE) == 1.25
    assert svx.plusargs.FLAG == svx.plusargs.EMPTY == ''
    assert svx.plusargs.MISSING is None
    assert svx.plusargs['MISSING'] is None
    assert svx.plusargs.count is None
    assert svx.plusargs.Bool == 'false'
    assert svx.plusargs.TEXT == 'hello world'
    assert svx.plusargs.PATH == 'a=b+c'
    assert 'FLAG' in svx.plusargs and 'MISSING' not in svx.plusargs
    assert svx.plusargs['dotted.name'] == 'dot'
    assert svx.plusargs['dash-name'] == 'dash'
    assert svx.plusargs['__class__'] == 'class'
    assert svx.plusargs.items == 'value'
    assert '' not in svx.plusargs
    assert len(svx.plusargs) == 11
    assert calls == [True]
    with pytest.raises(AttributeError):
        svx.plusargs.COUNT.Int


def test_first_access_parses_all_arguments_only_once(metadata):
    calls, arguments = metadata
    plusargs = PlusArgs()
    assert calls == []
    assert plusargs.MISSING is None
    arguments.append('+LATE=1')
    assert plusargs.LATE is None
    assert plusargs.COUNT == '008'
    assert 'TEXT' in tuple(plusargs)
    assert calls == [True]


def test_failed_first_query_does_not_cache_an_empty_result(monkeypatch):
    attempts = []

    def read():
        attempts.append(True)
        if len(attempts) == 1:
            raise RuntimeError('simulator unavailable')
        return 'Example', '1', ('simv', '+COUNT=3')

    monkeypatch.setattr(_native, 'simulator_info', read)
    svx.simulator_info.cache_clear()
    plusargs = PlusArgs()
    try:
        with pytest.raises(RuntimeError, match='unavailable'):
            plusargs.COUNT
        assert plusargs.COUNT == '3'
        assert len(attempts) == 2
    finally:
        svx.simulator_info.cache_clear()


def test_plusargs_cannot_be_changed_and_keys_are_strings(metadata):
    with pytest.raises(AttributeError):
        svx.plusargs.COUNT = '7'
    with pytest.raises(TypeError):
        svx.plusargs['COUNT'] = '7'
    with pytest.raises(TypeError, match='string'):
        svx.plusargs[1]


def test_import_does_not_load_the_native_runtime():
    result = subprocess.run([sys.executable, '-c',
        'import sys, svx; assert "_svx_native" not in sys.modules; '
        'assert type(svx.plusargs).__name__ == "PlusArgs"'],
        text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
