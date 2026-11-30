from io import StringIO
import re

import pytest
import svtypes

from svx import inheritance
from svx.cli import main
from svx.declarations import _svtypes_binding


@pytest.mark.parametrize('enabled,timing,direction,reason', [
    ('yes', 'function', 'ref', 'must be a boolean'),
    (True, 'task', 'ref', 'requires function timing'),
])
def test_function_borrow_contract_failures_identify_method_and_reason(enabled, timing, direction, reason):
    method = 'sv://function/Sink#edit'
    spec = _svtypes_binding(svtypes.Int, where='function borrowing')
    signature = dict(timing=timing, parameters=(('value', direction, spec),),
                     request=(('value', spec),) if direction == 'input' else (), response=(),
                     ref_function_borrows=enabled)
    with pytest.raises(inheritance.SVXInheritanceError, match=method + ' ref_function_borrows ' + reason):
        inheritance.register_contract({method: signature})


@pytest.mark.parametrize('parameters', [(), (('mode', 'input', _svtypes_binding(svtypes.Int, where='mode')), )])
def test_function_field_borrow_contract_accepts_zero_ref_parameters(parameters):
    method = 'sv://zero/Driver#work' + str(len(parameters))
    inheritance.register_contract({method: dict(timing='function', parameters=parameters,
                                               request=tuple((name, spec) for name, _, spec in parameters),
                                               response=(), ref_function_borrows=True)})
    assert inheritance._method_contracts[method].ref_function_borrows


def test_function_capture_uses_shared_layout_and_native_core_without_task_or_fork(tmp_path):
    out = tmp_path/'generated'
    assert main(['export', '--sv-source', 'tests/integration/ref_function_lease.sv',
                 '--package', 'ref_function_lease_pkg', '--out', str(out)], out=StringIO()) == 0
    main_sv = (out/'mirrors.sv').read_text()
    start = main_sv.index('    function void _svx__function_pump_queue_work(')
    end = main_sv.index('    // Core operation:', start)
    pump = main_sv[start:end]
    assert 'function void _svx__hold_queue_work_words_item(' in pump
    assert '_svx__ref_lease::next_function(' in pump and 'svx_ref_step_task(' not in pump
    assert 'svx_ref_step(' not in pump
    assert '._svx__activate(' not in pump and '_svx__transfer_consumer(' not in pump
    assert not re.search(r'^\s*(?:static\s+)?task\b', pump, re.M)
    assert not re.search(r'^\s*(fork|join|join_none|join_any)\b', pump, re.M)
    assert '_svx__operation.path_index[0]' in pump
    assert 'receiver._svx__ref_call_mix_' in pump
    assert 'this.mix(' not in pump and 'super.mix(' not in pump
    assert 'another function capture is still active' in pump


@pytest.mark.parametrize('use_type', [False, True])
def test_packed_struct_ref_keeps_whole_variable_without_illegal_member_actuals(tmp_path, use_type):
    source = tmp_path / 'packed.sv'
    source.write_text('''package packed_refs;
  typedef struct packed { bit [7:0] data; bit valid; } Packet;
  class Driver;
    virtual function void run(ref Packet items[$]); endfunction
    virtual function void scalar(ref Packet item); endfunction
    function void update(ref Packet item); endfunction
    function void bits(ref bit [7:0] value); endfunction
  endclass
endpackage
''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--package', 'packed_refs',
                 '--out', str(output), *(['--use-type-reference'] if use_type else [])], out=StringIO()) == 0
    text = (output / 'mirrors.sv').read_text()
    assert '_svx__hold_run_items_item(' in text
    assert '_svx__hold_run_items_item_data(' not in text
    assert '_svx__hold_run_items_item_valid(' not in text
    assert not re.search(r'_svx__(?:root|source)_\d+\.data', text)
    assert 'packed struct members are not independent SV ref variables' in text
    assert 'receiver._svx__ref_call_update_' in text


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_missing_native_layout_does_not_advertise_moving_borrows(timing):
    binding = inheritance._type_binding(_svtypes_binding(svtypes.Queue[svtypes.Int], where='legacy'),
                                        'legacy', allow_void=False)
    method = inheritance.Method('sv://legacy/Driver#edit', 'edit',
                                (inheritance.Parameter('words', binding, 'ref'),), None, None,
                                timing, True, False, False)
    metadata = inheritance._contract_data(method)
    assert 'ref_function_borrows' not in metadata and 'ref_task_borrows' not in metadata
    text = '\n'.join(inheritance._emit_sv_outbound_method(method))
    assert '_svx__function_pump_' not in text


@pytest.mark.parametrize('declaration', ['ref int value', 'ref int values[2]'])
def test_fixed_function_formals_keep_the_existing_direct_loop(tmp_path, declaration):
    from svx.declarations import manifest_from_declarations

    source = tmp_path/'fixed.sv'
    source.write_text('package fixeds; class Driver; virtual function void edit(' + declaration +
                      '); endfunction endclass endpackage')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['fixeds::Driver'])
    method = manifest.classes[0].methods[0]
    assert 'ref_function_borrows' not in inheritance._contract_data(method)
    text = '\n'.join(inheritance._emit_sv_outbound_method(method))
    assert '_svx__function_pump_' not in text and '_svx__ref_function::next_function(' in text


@pytest.mark.parametrize('codec,fresh_queue', [(svtypes.Queue[svtypes.Int](), True),
                                             (svtypes.Queue[svtypes.String](), True),
                                             (svtypes.Array[svtypes.String, 2](), False)])
def test_whole_queue_write_uses_fresh_storage_but_fixed_slots_keep_assignment(codec, fresh_queue):
    text = '\n'.join(inheritance._emit_sv_deep_field_access(codec, 'root', 'sv://replace/Root.value'))
    assert ('root = {field_wire};' in text) is fresh_queue
    if not fresh_queue:
        assert 'root = field_wire;' in text


def test_signed_byte_queue_write_replaces_slots_without_queue_concatenation():
    codec = svtypes.Queue[svtypes.Bit[8, svtypes.Signed]]()
    text = '\n'.join(inheritance._emit_sv_deep_field_access(codec, 'root', 'sv://replace/Root.value'))
    assert 'root = {field_wire};' not in text
    assert text.index('field_offset, operation.payload.size());') < text.index('root.delete();')
    assert text.index('root.delete();') < text.index('root = field_wire;')
