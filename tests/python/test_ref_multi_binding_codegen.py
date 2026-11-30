from io import StringIO
import re

import pytest

from svx.cli import main


def export(tmp_path, methods):
    source = tmp_path / 'source.sv'
    source.write_text('package p; class Driver;\n' + '\n'.join(methods) + '\nendclass endpackage')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--package', 'p', '--out', str(output)],
                out=StringIO()) == 0
    return '\n'.join(path.read_text() for path in output.rglob('*.sv*'))


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('mixed', [False, True])
def test_matching_methods_share_slots_validation_and_entries_but_not_receivers(tmp_path, timing, mixed):
    kind, end = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    suffix = ', ref string note' if mixed else ''
    text = export(tmp_path, [f'{kind} first(ref int value, const ref int alias_value{suffix}); {end}',
                             f'{kind} second(ref int other, const ref int alias_other{suffix}); {end}'])
    families = re.findall(r'  virtual class (_svx__ref_slots_\w+)#', text)
    assert len(families) == 1
    assert text.count('function bit _svx__prepare_native(') == 1
    assert text.count('function void _svx__binding_error();') == 2
    assert text.count('int _svx__failed_argument;') == 1
    assert text.count('virtual task _svx__start();') == (2 if mixed else 1)
    assert text.count('$cast(_svx__slot_0,') == 1
    assert text.count('$cast(_svx__slot_1,') == 1
    assert '0: error = {method_id, ".value: ", error};' in text
    assert '1: error = {method_id, ".alias_value: ", error};' in text
    assert '0: error = {method_id, ".other: ", error};' in text
    assert '1: error = {method_id, ".alias_other: ", error};' in text
    assert text.count('function bit _svx__prepare(') == 0
    assert text.count(kind + ' _svx__invoke(') == 2
    assert '_svx__ref_binding_slot' not in text
    if not mixed:
        assert text.count('_svx__ref_single_factory#(') == 2
        assert '_lease_call_0, 2)' in text


def test_function_and_task_share_type_state_but_not_their_timing_entries(tmp_path):
    text = export(tmp_path, ['function void first(ref int value, const ref int alias_value); endfunction',
                            'task second(ref int other, const ref int alias_other); #1ns; endtask'])
    assert text.count('function bit _svx__prepare_native(') == 1
    assert text.count('virtual task _svx__start();') == 2
    assert 'function void _svx__bind_0(' in text
    assert 'task _svx__bind_0(' in text
    assert text.count('virtual function void _svx__start_function();') == 1


def test_distinct_native_group_geometry_does_not_share_preparation(tmp_path):
    text = export(tmp_path, ['function void first(ref int value, const ref int alias_value); endfunction',
                            'function void second(ref int other, const ref string note); endfunction'])
    assert '_svx__ref_slots_' not in text
    assert '_svx__prepare_native(' not in text
    assert 'function bit _svx__prepare(' in text


def test_non_ref_parameters_keep_method_specific_request_decoding(tmp_path):
    text = export(tmp_path, ['function void first(ref int value, const ref int alias_value, input int step); endfunction',
                            'function void second(ref int other, const ref int alias_other, input string note); endfunction'])
    assert text.count('function bit _svx__prepare_native(') == 1
    assert 'req.step' in text and 'req.note' in text
    assert 'super.first(' in text and 'super.second(' in text


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_heterogeneous_binding_selects_only_held_group_before_local_fast_path(tmp_path, timing):
    kind, end = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    parameters = ', '.join(f'ref bit [{7 + i}:0] v{i}' for i in range(16))
    text = export(tmp_path, [f'{kind} first({parameters}); {end}',
                             f'{kind} second({parameters}); {end}'])
    assert text.count(kind + ' _svx__bind_ready(') == 16
    assert text.count(kind + ' _svx__bind_local_0(') == 2
    assert kind + ' _svx__bind_1(' not in text
    assert '_svx__bind_suffix_' not in text
    assert 'if (ref_ids[1] > 0 && ref_ids[2] > 0' in text
    assert '_svx__invoke(_svx__arg_0, _svx__slot_1.value' in text
    assert '_svx__bind_local_0(_svx__arg_0, _svx__placeholder_1' in text
    assert 'if (ref_ids[0] > 0) _svx__bind_local_1(_svx__slot_0.value, _svx__arg_1' in text
    assert 'else _svx__bind_local_1(_svx__arg_0, _svx__arg_1' in text


def test_small_heterogeneous_family_does_not_add_cold_completion_overhead(tmp_path):
    parameters = 'ref int value, const ref int alias_value, ref string note, ref bit [7:0] flag'
    text = export(tmp_path, [f'function void m{i}({parameters}); endfunction' for i in range(8)])
    assert '_svx__bind_ready(' not in text
    assert '_svx__bind_local_' not in text
    assert '_svx__bind_1(' in text
