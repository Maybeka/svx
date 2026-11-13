"""Real generated methods preserve checked user-to-framework carrier forwarding."""

from io import StringIO
from pathlib import Path
import os
import subprocess
import sys
from types import ModuleType

import pytest

from svx.cli import main
from svx import inheritance


@pytest.mark.parametrize('loaded', [None, 'svx_mirror', 'svx_py', 'svx_vif'])
def test_checked_bridge_scope_includes_unloaded_generated_siblings_but_not_user_sources(tmp_path, monkeypatch, loaded):
    packages = ('svx_mirror', 'svx_py', 'svx_vif')
    for name in packages:
        (tmp_path / name).mkdir()
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.syspath_prepend(str(tmp_path))
    if loaded is not None:
        module = ModuleType(loaded)
        module.__path__ = [str(tmp_path / loaded)]
        monkeypatch.setitem(sys.modules, loaded, module)
    sources = inheritance._checked_bridge_sources(None)
    for name in packages:
        assert tmp_path / name in sources
        if name != loaded:
            assert name not in sys.modules
    assert tmp_path not in sources


@pytest.mark.parametrize('mode', ['normal', 'failure', 'saved', 'untyped'])
def test_checked_callback_can_forward_formals_to_real_generated_methods(tmp_path, mode):
    repo = Path(__file__).resolve().parents[2]
    generated = tmp_path / 'generated'
    source = tmp_path / 'source.sv'
    source.write_text((repo / 'tests/integration/checked_sv_directions.sv').read_text(encoding='utf-8') + '''
package checked_sv_helpers_pkg;
  function void exchange(input int seed, output int observed, inout int total);
    observed = seed;
    total += seed;
  endfunction
  function void update(ref int value, const ref int observed);
    value += observed;
  endfunction
endpackage
''', encoding='utf-8')
    assert main(['export', '--sv-source', str(source),
                 '--class', 'checked_sv_directions_pkg::Driver',
                 '--package', 'checked_sv_helpers_pkg', '--out', str(generated)],
                out=StringIO()) == 0
    entry = tmp_path / 'entry.py'
    entry.write_text('''import sys
import inspect
import pytest
import svtypes
from svtypes.checked_call import _annotation_contract
from svx import _native, inheritance, runtime
from svx_mirror.checked_sv_directions_pkg import Driver
from svx_mirror.checked_sv_helpers_pkg import exchange as package_exchange
from svx_mirror.checked_sv_helpers_pkg import update as package_update

for gateway in (Driver.exchange, Driver.static_exchange, package_exchange):
    parameters = list(inspect.signature(gateway).parameters.values())
    if parameters[0].name == 'self':
        parameters = parameters[1:]
    assert [p.name for p in parameters] == ['seed', 'observed', 'total']
    assert [_annotation_contract(p.annotation).direction for p in parameters] == ['input', 'output', 'inout']
parameters = list(inspect.signature(package_update).parameters.values())
assert [p.name for p in parameters] == ['value', 'observed']
# Both formals need stable Ref capture; the SVX contract enforces const permission.
assert [_annotation_contract(p.annotation).direction for p in parameters] == ['ref', 'ref']
assert inheritance._method_contracts['svpkg://checked_sv_helpers_pkg#update'].parameters[1][1] == 'const ref'

mode = sys.argv[1]
calls = []
failure = RuntimeError('native failed')

def untyped(value):
    return value.value

class PythonDriver(Driver):
    def callback(self, seed: svtypes.Int, observed: svtypes.Output[svtypes.Int],
                 total: svtypes.Inout[svtypes.Int]):
        self.exchange(seed, observed, total)
        scratch = svtypes.Int()
        subtotal = svtypes.Int()
        Driver.static_exchange(seed, scratch, subtotal)
        assert scratch.value == seed.value
        assert subtotal.value == seed.value
        package_exchange(seed, scratch, subtotal)
        assert scratch.value == seed.value
        assert subtotal.value == 2 * seed.value
        if mode == 'saved':
            forbidden = observed
        if mode == 'untyped':
            untyped(seed)

def remote(*args, **kwargs):
    method, payload = args[-2:]
    calls.append(method)
    if mode == 'failure':
        raise failure
    contract = inheritance._method_contracts[method]
    request = inheritance._unpack_call_record(inheritance._contract_schema(contract, method, 'request'), payload)
    seed = inheritance._record_field(request, 'seed')
    total = inheritance._record_field(request, 'total')
    schema = inheritance._contract_schema(contract, method, 'response')
    return inheritance._pack_call_record(schema, inheritance._record_value(
        schema, contract.response_fields, {'observed': seed, 'total': total + seed}))

instance = object.__new__(PythonDriver)
object.__setattr__(instance, '_svx_remote_object_id', 1)
_native.inheritance_get = lambda identity: instance
_native.inheritance_call_sv = remote
_native.inheritance_call_sv_static = remote
runtime.codec_session = lambda: None
method = 'sv://checked_sv_directions_pkg/Driver#callback'
contract = inheritance._method_contracts[method]
schema = inheritance._contract_schema(contract, method, 'request')
request = inheritance._pack_call_record(schema, inheritance._record_value(
    schema, contract.request_fields, {'seed': 3, 'total': 10}))
if mode == 'normal':
    payload = inheritance.dispatch_python_call(1, method, request)
    response = inheritance._unpack_call_record(inheritance._contract_schema(contract, method, 'response'), payload)
    assert inheritance._record_field(response, 'observed') == 3
    assert inheritance._record_field(response, 'total') == 13
    assert len(calls) == 3
elif mode == 'failure':
    with pytest.raises(RuntimeError) as error:
        inheritance.dispatch_python_call(1, method, request)
    assert error.value.__cause__ is failure
    assert 'native failed' in str(error.value)
    assert len(calls) == 1
else:
    message = 'cannot be stored' if mode == 'saved' else 'parameter has no variable carrier contract'
    with pytest.raises(svtypes.CheckedAccessError, match=message):
        inheritance.dispatch_python_call(1, method, request)
    assert len(calls) == 3
print('CHECKED_GENERATED_BRIDGE_PASS', mode)
''', encoding='utf-8')
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(repo / 'python'),
               str(repo.parent / 'svtypes/python'), str(generated / 'python'))),
               PYTHONDONTWRITEBYTECODE='1')
    result = subprocess.run([sys.executable, str(entry), mode], cwd=tmp_path,
                            env=env, text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'CHECKED_GENERATED_BRIDGE_PASS ' + mode in result.stdout
