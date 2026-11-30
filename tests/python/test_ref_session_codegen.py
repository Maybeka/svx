from dataclasses import replace
from pathlib import Path

import pytest

from svx.inheritance import _emit_sv_outbound_method
from tests.python.test_ref_generation import method


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('direction', ['ref', 'const ref'])
def test_callback_lifecycle_uses_one_sdk_session_without_storing_actuals(timing, direction):
    text = '\n'.join(_emit_sv_outbound_method(method(direction, timing)))
    wrapper = text.split(f'    virtual {"task" if timing == "task" else "function void"} update(', 1)[1]
    session = '_svx__ref_function' if timing == 'function' else '_svx__ref_lease'
    assert f'{direction} int count)' in wrapper
    assert wrapper.count(session + '::begin_call(') == 1
    assert wrapper.count(session + '::finish_call(') == 1
    assert 'svx_ref_begin(' not in wrapper and 'svx_ref_close(' not in wrapper
    assert 'svx_payload_destroy(request)' not in wrapper
    assert '.count = count' not in wrapper
    if timing == 'function':
        assert '_svx__ref_function_state _svx__ref_state;' in wrapper
        assert ' = new(' not in wrapper
        assert f'_svx__ref_update_count(count, _svx__ref_operation, _svx__ref_state.ok' in wrapper
        assert 'svx_ref_step(' not in wrapper and 'svx_field_operation_unpack(' not in wrapper
    else:
        assert '_svx__pump_update(count, _svx__ref_state);' in wrapper


def test_unframed_function_does_not_start_a_ref_session():
    declaration = method('input')
    text = '\n'.join(_emit_sv_outbound_method(declaration))
    assert 'svx_inheritance_call_python_function(' in text
    assert '::begin_call(' not in text and '_svx__ref_function_state' not in text


@pytest.mark.parametrize('name', ['request', 'ok', '_svx__ref_state', '_svx__ref_operation'])
def test_session_locals_do_not_shadow_the_actual_parameter(name):
    declaration = method()
    declaration = replace(declaration, parameters=(replace(declaration.parameters[0], name=name),))
    text = '\n'.join(_emit_sv_outbound_method(declaration))
    wrapper = text.split('    virtual function void update(', 1)[1]
    assert f'ref int {name})' in wrapper
    assert f'_svx__ref_function_state {name};' not in wrapper
    assert f'svx_field_operation {name};' not in wrapper
    assert f'({name}, ' in wrapper


def test_shared_sdk_has_no_type_specific_actual_storage_or_session_allocation():
    text = Path('sv/svx_inheritance.sv').read_text()
    engine = text.split('class _svx__ref_session #', 1)[1].split('endclass', 1)[0]
    assert 'new(' not in engine
    assert 'ref State state' in engine
    assert 'svx_ref_step_task(' not in engine
    assert engine.count('svx_ref_begin(') == engine.count('svx_ref_step(') == engine.count('svx_ref_close(') == 1
    assert 'svx_payload_destroy(request);' in engine and 'request = null;' in engine
    assert 'state.reply = null;' in engine and 'state.response = null;' in engine
