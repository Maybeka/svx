from dataclasses import replace
import os
import subprocess
import sys

import pytest
import svtypes

from svx.declarations import _svtypes_binding
from svx.errors import SVXInheritanceError
from svx.inheritance import (
    Method, Parameter, _type_binding, _emit_sv_outbound_method, _emit_sv_ref_access, _emit_sv_ref_holder,
    _emit_sv_ref_task_pump, _emit_sv_ref_acquire_branch,
    _contract_data, register_contract,
)


class ReadonlyPacket(svtypes.SvStruct):
    count = svtypes.Int()
    values = svtypes.Queue[svtypes.Int]()


def test_direct_scalar_ref_export_skips_unused_generation_backends(tmp_path):
    source = tmp_path / 'counter.sv'
    source.write_text(
        'package ref_scalar_pkg; class Counter; int value; '
        'virtual function void increment(ref int count); count++; endfunction '
        'endclass endpackage',
        encoding='utf-8',
    )
    result = subprocess.run(
        [sys.executable, '-c',
         'import sys; from svx.cli import main; '
         'assert main(sys.argv[1:]) == 0; '
         'unused = {"svx.ref_root_leases", "svx.source_layout", "svx.ref_function_fields"}; '
         'assert not (loaded := unused & sys.modules.keys()), loaded',
         'export', '--sv-source', str(source), '--sv-package', 'ref_scalar_pkg',
         '--out', str(tmp_path / 'export')],
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path)),
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / 'export' / 'mirrors.sv').is_file()


def method(direction='ref', timing='function', name='update'):
    binding = _type_binding(_svtypes_binding(svtypes.Int, where='test'), 'test', allow_void=False)
    return Method('sv://ref_generation/Driver#' + name, name,
                  (Parameter('count', binding, direction),), None, None, timing,
                  True, False, False)


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('static', [False, True])
def test_retained_ref_formals_do_not_collide_with_ordinary_handle_locals(timing, static):
    from svx.generated_names import sv_name_scope
    from svx.inheritance import HandleBinding, _emit_sv_ref_receiver

    binding = _type_binding(_svtypes_binding(svtypes.RemoteRef['sv://handles/Item'], where='handle'),
                            'handle', allow_void=False)
    endpoint = HandleBinding('sv_class', 'sv://handles/Item', 'handles::Item')
    parameters = tuple(Parameter(name, binding, direction, endpoint) for name, direction in (
        ('incoming', 'input'), ('produced', 'output'), ('changing', 'inout'), ('live', 'ref')))
    declaration = replace(method(timing=timing), parameters=parameters, is_static=static,
                          ref_receiver_id='_svx__ref_update_0')
    with sv_name_scope():
        text = '\n'.join(_emit_sv_ref_receiver(declaration, 'Target::' if static else 'super.', static=static))
    assert 'ref handles::Item _svx__argument_0' in text
    assert '      handles::Item _svx__argument_0;' not in text
    for name in ('incoming', 'produced', 'changing'):
        assert f'handles::Item _svx__value_{name};' in text
    assert 'update(_svx__value_incoming, _svx__value_produced, _svx__value_changing, _svx__argument_0);' in text


def test_ordinary_task_uses_common_frame_without_changing_its_parameters():
    text = '\n'.join(_emit_sv_outbound_method(method('input', 'task')))
    assert 'virtual task update(input int count);' in text
    assert '_svx__ref_lease::begin_call(' in text and '_svx__ref_task_pump::run(' in text
    assert '_svx__pump_update(' not in text
    assert 'svx_inheritance_call_python(' not in text
    assert 'ref int count' not in text


def test_ref_generation_uses_live_lvalue_helpers_not_request_or_response_copies():
    declaration = method()
    text = '\n'.join(_emit_sv_outbound_method(declaration))
    assert 'ref int count' in text
    assert 'function chandle _svx__ref_update_count' in text
    assert '_svx__ref_scalar#(int, int, svtypes_pkg::int_packer)::operate(value, operation, ok, error,' in text
    assert 'case (_svx__ref_state.slot)' in text
    assert '"count": _svx__ref_state.reply = _svx__ref_update_count(count,' in text
    assert '_svx__ref_function::begin_call(' in text
    assert '_svx__ref_function::next_function(' in text
    assert '_svx__ref_function::finish_call(' in text
    assert 'svx_ref_step(' not in text and 'svx_ref_close(' not in text
    assert 'request_value.count' not in text
    assert 'response_value.count' not in text


def test_const_ref_generation_has_no_assignment_or_mutation_of_formal():
    declaration = method('const ref')
    helper = '\n'.join(_emit_sv_ref_access(declaration, declaration.parameters[0]))
    assert 'const ref int value' in helper
    assert '_svx__ref_scalar#(int, int, svtypes_pkg::int_packer)::read(value, operation, ok, error)' in helper
    assert 'value = field_wire;' not in helper
    assert '::unpack(field_wire' not in helper


@pytest.mark.parametrize('annotation', [svtypes.Array[svtypes.Int, 2], svtypes.DynArray[svtypes.Int],
    svtypes.Queue[svtypes.Int], svtypes.AssocArray[svtypes.String, svtypes.Queue[svtypes.Int]], ReadonlyPacket])
def test_const_aggregate_pack_uses_a_mutable_value_snapshot_without_rebinding_the_formal(annotation):
    binding = _type_binding(_svtypes_binding(annotation, where='test'), 'test', allow_void=False)
    declaration = replace(method('const ref'), parameters=(Parameter('count', binding, 'const ref'),))
    helper = '\n'.join(_emit_sv_ref_access(declaration, declaration.parameters[0]))
    if '_svx__ref_sequence#' in helper:
        from pathlib import Path
        sdk = (Path(__file__).resolve().parents[2] / 'sv/svx_ref_sequences.sv').read_text()
        read = sdk.split('static function chandle read(', 1)[1].split('endfunction', 1)[0]
        assert 'Wire read_value = value;' in read
        assert 'Packer::pack(read_value, bytes);' in read
        assert '::read(value, operation, ok, error, 0)' in helper
    else:
        assert '_svx__read_value = value;' in helper
        assert '::pack(_svx__read_value, bytes);' in helper
    assert '::pack(value, bytes);' not in helper
    assert 'value = field_wire;' not in helper
    assert '.delete(' not in helper and '.push_back(' not in helper
    assert 'type(' not in helper


@pytest.mark.parametrize('direction', ['ref', 'const ref'])
@pytest.mark.parametrize('static', [False, True])
def test_task_holder_owns_the_typed_ref_and_reuses_its_access_function(direction, static):
    declaration = replace(method(direction, timing='task'), is_static=static)
    text = '\n'.join(_emit_sv_ref_holder(declaration, declaration.parameters[0]))
    assert f'{direction} int value' in text
    assert ('static task' in text) is static
    assert 'response = _svx__ref_update_count(value, request.operation, ok, error);' in text
    assert '_svx__endpoint._svx__activate();' in text
    assert '_svx__endpoint._svx__next(request, stop);' in text
    assert '_svx__endpoint._svx__complete(ok, response, error);' in text
    assert '::pack' not in text and '::unpack' not in text
    assert 'value =' not in text


def test_task_holder_does_not_silently_change_a_function_into_a_task():
    declaration = method()
    with pytest.raises(SVXInheritanceError, match='function callback'):
        _emit_sv_ref_holder(declaration, declaration.parameters[0])


@pytest.mark.parametrize('direction', ['input', 'output', 'inout'])
def test_task_holder_does_not_misrepresent_a_value_direction_as_ref(direction):
    declaration = method(direction, timing='task')
    with pytest.raises(SVXInheritanceError, match='actual ref formal'):
        _emit_sv_ref_holder(declaration, declaration.parameters[0])


def test_task_pump_preserves_only_the_ref_formals_and_delegates_typed_access():
    declaration = method(timing='task')
    count = declaration.parameters[0]
    declaration = replace(declaration, parameters=(replace(count, name='seed', direction='input'),
                                                   count, replace(count, name='other', direction='const ref')))
    text = '\n'.join(_emit_sv_ref_task_pump(declaration))
    assert 'ref int count, const ref int other' in text
    assert 'input int seed' not in text
    assert '_svx__ref_update_count(count,' in text
    assert '_svx__ref_update_other(other,' in text
    assert '._svx__service_lease(' in text
    assert '._svx__resolve(' not in text
    assert '::pack' not in text and '::unpack' not in text


def test_task_pump_calls_an_explicit_acquisition_handler_with_its_actual_private_names():
    declaration = method(timing='task')
    text = '\n'.join(_emit_sv_ref_task_pump(declaration,
                    {'count': lambda state, operation: [f'acquire(count, {state}, {operation});']}))
    assert 'acquire(count, _svx__state, _svx__operation);' in text
    assert 'live Ref acquisition is not generated' not in text


def test_selected_ref_acquisition_generates_lifetime_without_a_value_copy():
    declaration = method(timing='task')
    count = declaration.parameters[0]
    declaration = replace(declaration, parameters=(replace(count, name='seed', direction='input'),
                                                   count, replace(count, name='other', direction='const ref')))
    text = '\n'.join(_emit_sv_ref_acquire_branch(
        declaration, 'state', value_expression='count[index]', holder_name='_svx__hold_element'))
    assert '_svx__hold_element(count[index], _svx__endpoint);' in text
    assert '_svx__pump_update(count, other, state);' in text
    assert '._svx__wait_active(state.ok, state.error);' in text
    assert '._svx__register(' in text and '._svx__token_payload(' in text
    assert '._svx__release(' in text and '._svx__close(' in text
    assert 'state.ok && !_svx__cleanup_ok' in text
    assert '._svx__enter();' in text and '._svx__leave();' in text
    assert 'join_none' not in text and 'type(' not in text
    assert 'pack(' not in text and 'unpack(' not in text


@pytest.mark.parametrize('case', ['function', 'no_refs'])
def test_selected_ref_acquisition_rejects_invalid_owning_frame(case):
    declaration = method(timing='task')
    declaration = replace(declaration, **({'timing': 'function'} if case == 'function' else {'parameters': ()}))
    with pytest.raises(SVXInheritanceError, match='task with ref parameters'):
        _emit_sv_ref_acquire_branch(declaration, 'state', value_expression='value', holder_name='hold')


def test_task_wrapper_uses_one_generated_loop_not_two_protocol_implementations():
    text = '\n'.join(_emit_sv_outbound_method(method(timing='task')))
    assert text.count('._svx__next_task(') == 1
    assert 'svx_ref_step_task(' not in text
    assert 'task _svx__pump_update(' in text
    wrapper = text.split('virtual task update(', 1)[1]
    assert '_svx__pump_update(count, _svx__ref_state);' in wrapper
    assert 'forever begin' not in wrapper
    assert '_svx__ref_done' not in wrapper and '_svx__ref_operation' not in wrapper


@pytest.mark.parametrize('case', ['function', 'no_refs', 'unknown_handler'])
def test_task_pump_rejects_incorrect_generation_contracts(case):
    declaration = method(timing='task')
    handlers = None
    if case == 'function':
        declaration = replace(declaration, timing='function')
    elif case == 'no_refs':
        declaration = replace(declaration, parameters=())
    else:
        handlers = {'missing': lambda *_: []}
    with pytest.raises(SVXInheritanceError):
        _emit_sv_ref_task_pump(declaration, handlers)


def test_task_pump_quotes_method_context_in_generated_diagnostics():
    import json

    declaration = replace(method(timing='task'), canonical_id='sv://"quoted"/Driver#update')
    text = '\n'.join(_emit_sv_ref_task_pump(declaration))
    assert json.dumps('live Ref acquisition is not generated for ' + declaration.canonical_id + '.count') in text


def test_task_generation_selects_task_step_and_preserves_parameter_names():
    declaration = method(timing='task')
    declaration = replace(declaration, parameters=(replace(declaration.parameters[0], name='ok'),))
    text = '\n'.join(_emit_sv_outbound_method(declaration))
    assert 'task update(ref int ok)' in text
    assert '._svx__next_task(' in text
    assert '_svx__ref_update_ok(ok,' in text
    assert '_svx__ref_cancel_call();' not in text
    assert 'bit ok;' not in text


def test_shared_task_protocol_owns_response_cleanup_and_cancellation():
    from pathlib import Path
    runtime = (Path(__file__).resolve().parents[2] / 'sv/svx_inheritance.sv').read_text()
    body = runtime.split('task _svx__ref_task_state::_svx__next_task(', 1)[1].split('endtask', 1)[0]
    assert body.count('svx_ref_step_task(') == 1
    assert body.index('reply = null;') < body.index('_svx__ref_cancel_call();')
    assert body.index('if (!ok || done) return;') < body.index('svx_payload_to_byte_queue(')
    assert body.index('svx_payload_destroy(response);') < body.index('response = null;')
    assert 'if (!svx_field_operation_unpack(bytes, operation, error)) ok = 0;' in body
    service = runtime.split('task _svx__ref_task_state::_svx__service_lease(', 1)[1].split('endtask', 1)[0]
    assert service.count('leases._svx__resolve(') == 1
    assert service.index('if (!handled) return;') < service.index('if (operation.code == 8)')
    assert 'leases._svx__release(identity, ok, error);' in service
    assert '_svx__ref_invoke_lease(endpoint, operation, ok, reply, error);' in service
    assert 'endpoint._svx__call(operation, ok, reply, error);' in service


def test_generated_ref_contract_registers_without_value_record_fields(monkeypatch):
    from svx import inheritance

    declaration = method(name='registered')
    monkeypatch.setattr(inheritance, '_method_contracts', {})
    data = _contract_data(declaration)
    register_contract({declaration.canonical_id: data})
    contract = inheritance._method_contracts[declaration.canonical_id]
    assert contract.parameters[0][1] == 'ref'
    assert contract.request_fields == ()
    assert contract.response_fields == ()


def test_public_ref_annotation_is_the_svtypes_contract():
    import svx
    from svx.declarations import _parameter_declarations_from_annotations

    assert svx.Ref is svtypes.Ref

    def update(self, count):
        pass

    for marker, direction in ((svx.Ref, 'ref'), (svtypes.Input, 'input'),
                              (svtypes.Output, 'output'), (svtypes.Inout, 'inout')):
        parameters = _parameter_declarations_from_annotations(update, {'count': marker[svtypes.Int]})
        assert parameters[0]['direction'] == direction


def test_export_cli_preserves_native_ref_and_const_ref(tmp_path):
    import json
    from io import StringIO
    from svx.cli import main

    source = tmp_path / 'refs.sv'
    source.write_text('package ref_inputs_pkg; class Driver; '
                      'virtual function void update(ref int first, const ref int second); '
                      'first = second; endfunction endclass endpackage\n')
    out = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'ref_inputs_pkg::Driver',
                 '--out', str(out)], out=StringIO()) == 0
    data = json.loads((out / 'inheritance.json').read_text())
    declaration = next(item for item in data['classes'] if item['symbol'] == 'ref_inputs_pkg::Driver')
    parameters = declaration['methods'][0]['parameters']
    assert [parameter['direction'] for parameter in parameters] == ['ref', 'const ref']
    generated = '\n'.join(path.read_text() for path in out.rglob('*.sv*'))
    assert '_svx__ref_function::begin_call(' in generated
    assert 'const ref int second' in generated
    assert 'Python -> SV Ref bridge is not connected yet' not in generated
    assert '_svx__ref_slot_store::decode_request(request,' in generated
    assert 'sv://ref_inputs_pkg/Driver#update@svx_ref_prepare' in generated
    assert '_svx__argument_0.value, _svx__argument_1.value' in generated
    assert '_svx__typed_ref_slot#(' in generated


@pytest.mark.parametrize('kind', ['class', 'vif'])
@pytest.mark.parametrize('dimensions', ['[$]', '[]', '[2]'])
def test_reverse_ref_handle_collections_use_native_handle_declarations(tmp_path, kind, dimensions):
    from io import StringIO
    from svx.cli import main

    prefix = 'interface ref_bus; int count; endinterface\n' if kind == 'vif' else ''
    handle = 'virtual ref_bus' if kind == 'vif' else 'Node'
    source = tmp_path / 'handles.sv'
    source.write_text(prefix + 'package ref_handles_pkg; class Node; endclass '
                      f'class Driver; task take(ref {handle} values{dimensions}); '
                      'endtask endclass endpackage\n')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'ref_handles_pkg::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    generated = (output / 'mirrors.sv').read_text()
    assert 'sv://ref_handles_pkg/Driver#take@svx_ref_prepare' in generated
    assert '_svx__typed_ref_slot#(' in generated


@pytest.mark.parametrize('direction', ['ref', 'const ref'])
def test_ref_only_container_still_emits_the_required_type_package(tmp_path, direction):
    from io import StringIO
    from svx.cli import main

    source = tmp_path / 'ref_only.sv'
    source.write_text(f'package refs; class Driver; virtual task update({direction} int values[$]); '
                      'endtask endclass endpackage')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'refs::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    code = '\n'.join(path.read_text() for path in output.rglob('*') if path.suffix in {'.sv', '.svh'})
    assert 'package svx_call_records_pkg;' in code
    assert 'typedef int _svx__array_queue_int32 [$];' in code
    assert f'{direction} svx_call_records_pkg::_svx__array_queue_int32 values' in code


@pytest.mark.parametrize('shape', ['', '[$]', '[]', '[2]', '[string]', '[string][$]'])
@pytest.mark.parametrize('direction', ['ref', 'const ref'])
def test_handle_ref_helpers_share_typed_paths_and_const_emits_no_mutation(tmp_path, shape, direction):
    from svx.declarations import manifest_from_declarations

    source = tmp_path / 'handles.sv'
    source.write_text('package ref_shapes; class Item; endclass class Owner; '
                      f'virtual function void visit({direction} Item items{shape}); '
                      'endfunction endclass endpackage\n', encoding='utf-8')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['ref_shapes::Owner'])
    owner = next(item for item in manifest.classes if item.symbol == 'ref_shapes::Owner')
    declaration = next(item for item in owner.methods if item.name == 'visit')
    helper = '\n'.join(_emit_sv_ref_access(declaration, declaration.parameters[0]))
    assert '::encode' in helper
    assert 'handle Ref requires a handle-slot operation' not in helper
    assert 'svx_call_records_pkg::_svx__array_' not in helper
    if direction == 'const ref':
        assert 'field_native;' not in helper
        assert '.delete(' not in helper
        assert '.push_back(' not in helper
        assert '.insert(' not in helper
        assert 'field_length' not in helper
    else:
        assert '::decode' in helper
        assert 'svx_require_unpacked_all(' in helper
