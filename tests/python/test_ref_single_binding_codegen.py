from dataclasses import replace
from pathlib import Path

import pytest

from svx.ref_leases import emit_lease_calls
from tests.python.test_ref_generation import method


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('direction', ['ref', 'const ref'])
@pytest.mark.parametrize('native', ['int', 'p::Mode', 'p::Packet', 'p::Words', 'p::Item'])
def test_single_ref_binding_keeps_only_method_state_and_native_call(timing, direction, native):
    declaration = replace(method(direction, timing), ref_receiver_id='_svx__ref_update_0')
    text = '\n'.join(emit_lease_calls(declaration, 'Core', (native,)))
    prefix = '_svx__const_ref_single_' if direction == 'const ref' else '_svx__ref_single_'
    assert f'extends {prefix}{timing}#(Core_lease_state, {native});' in text
    assert 'localparam string _svx__argument_name = "count";' in text
    assert f'{direction} {native} _svx__arg_0' in text
    assert 'receiver._svx__ref_call_update_0(request, ok, response, error, _svx__arg_0);' in text
    assert text.count('new()') == 0
    assert 'typedef _svx__ref_single_factory#(Core_lease_call_0) Core_lease_factory;' in text
    assert f'_svx__native_method_id = "{declaration.canonical_id}"' in text
    assert 'virtual class Core_lease_state extends _svx__ref_native_call' in text
    assert 'function bit _svx__prepare(' not in text
    assert '_svx__bind_0(' not in text and '_svx__placeholder_0' not in text
    assert '_svx__slot_0' not in text
    assert 'virtual function void _svx__invoke(' not in text
    assert 'virtual task _svx__invoke(' not in text


def test_sdk_single_bindings_keep_timing_and_permission_boundaries_separate():
    source = (Path(__file__).resolve().parents[2] / 'sv/svx_ref_slots.sv').read_text()
    factory = source.split('class _svx__ref_single_factory #', 1)[1].split('endclass', 1)[0]
    assert factory.count('new()') == 1
    assert 'RefCount == 1 ? held_index != 0 : held_index < 0 || held_index >= RefCount' in factory
    assert 'invocation.method_id = Call::_svx__native_method_id;' in factory
    assert 'compatible = $cast(invocation.receiver, receiver);' in factory
    for readonly in (False, True):
        prefix = '_svx__const_ref_single_' if readonly else '_svx__ref_single_'
        interface = '_svx__const_ref_value_call' if readonly else '_svx__ref_value_call'
        direction = 'const ref' if readonly else 'ref'
        for timing in ('function', 'task'):
            body = source.split(f'virtual class {prefix}{timing} #', 1)[1].split('endclass', 1)[0]
            assert f'extends B implements {interface}#(T)' in body
            assert f'{direction} T value' in body
            assert f'{timing} ' + ('void ' if timing == 'function' else '') + '_svx__bind(' in body
            assert ('_svx__start_function()' in body) is (timing == 'function')
            assert '_svx__invoke(_svx__slot_0.value)' in body
            assert '_svx__invoke(value)' in body
            assert 'new(' not in body and 'value =' not in body
            assert '::_svx__argument_name' in body
