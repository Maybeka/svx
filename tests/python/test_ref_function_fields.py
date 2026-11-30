from io import StringIO
import re

import pytest

from svx.cli import main
from svx.declarations import manifest_from_declarations
from svx.inheritance import _contract_data


@pytest.mark.parametrize('use_type', [False, True])
def test_function_field_capture_keeps_typed_roots_and_function_only_provider(tmp_path, use_type):
    from pyslang import SourceManager
    from pyslang.syntax import SyntaxTree
    from svx.cli import sv_dir
    from svx.sv_scan import _check_source_diagnostics

    out = tmp_path/'generated'
    assert main(['export', '--sv-source', 'tests/integration/ref_function_field.sv',
                 '--package', 'ref_function_field_pkg', '--out', str(out),
                 *(['--use-type-reference'] if use_type else [])], out=StringIO()) == 0
    source = '\n'.join(path.read_text() for path in out.rglob('*')
                       if path.suffix in {'.sv', '.svh'})
    manager = SourceManager()
    manager.addUserDirectories(str(out))
    manager.addUserDirectories(str(sv_dir().parent))
    tree = SyntaxTree.fromFile(str(out/'mirrors.sv'), manager)
    _check_source_diagnostics(tree, 'expanded function field providers')
    # The field holder is a real function activation, independent of the task
    # holders which the same owner also provides for task callbacks.
    functions = re.findall(r'\b(?:static |virtual )?function void _svx__hold_work_value_item\b.*?endfunction',
                           str(tree.root), re.S)
    assert functions
    for body in functions:
        assert '_svx__ref_lease::next_function(' in body
        assert 'svx_ref_step(' not in body
        assert '_svx__controller._svx__function_route_work_' in body
        assert 'input svx_call_records_pkg::_svx__ref_capture_work_' in body
        assert not re.search(r'\b(?:fork|join_none|svx_ref_step_task)\b', body)
    assert 'pure virtual function void _svx__capture_roots_work_' in source
    assert 'pure virtual function void _svx__function_route_work_' in source
    assert 'controller, this' in source
    assert 'field owner lacks a function Ref entry' in source
    assert 'this.names, operation,' in source
    if use_type:
        assert '__svx_resident_value = {field_wire};' in source
    else:
        assert '`SVX_QUEUE_FIELD_ACCESSORS(' in source


def test_scalar_ref_function_enables_field_capture_only_when_project_has_moving_fields(tmp_path):
    source = tmp_path/'fields.sv'
    source.write_text('package fields; class Driver; virtual function void edit(ref int value); '
                      'endfunction endclass class Owner; string names[$]; endclass endpackage')
    manifest = manifest_from_declarations(sv_source_files=[source],
                                          sv_class_targets=['fields::Driver', 'fields::Owner'])
    method = manifest.classes[0].methods[0]
    assert method.ref_capture_id is not None
    assert _contract_data(method)['ref_function_borrows'] is True


def test_zero_ref_function_field_interfaces_have_no_empty_type_or_argument_lists(tmp_path):
    source = tmp_path / 'zero.sv'
    source.write_text('package zero_fields; class Driver; virtual function int work(); return 0; '
                      'endfunction endclass class Owner; int words[$]; endclass endpackage')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_package_targets=['zero_fields'])
    method = next(owner for owner in manifest.classes if owner.name == 'Driver').methods[0]
    assert not method.parameters and method.ref_capture_id is not None
    assert _contract_data(method)['ref_function_borrows'] is True
    assert 'ref_root_calls' not in _contract_data(method)
    out = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--package', 'zero_fields',
                 '--out', str(out)], out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in out.rglob('*') if path.suffix in {'.sv', '.svh'})
    assert '_svx__ref_lease::begin_call(' in text and '_svx__function_pump_work(' in text
    assert 'pure virtual function void _svx__capture_roots_work_' in text
    assert not re.search(r'#\(\s*\)|\(\s*,|,\s*,', text)


@pytest.mark.parametrize('use_type', [False, True])
def test_python_static_field_capture_keeps_original_roots_without_source_instance(tmp_path, monkeypatch, use_type):
    from svx import ref_policy
    monkeypatch.setattr(ref_policy, '_dynamic_element_refs_enabled', False)
    out = tmp_path / 'generated'
    assert main(['export', '--python-module', 'tests.integration.ref_function_field_entry',
                 '--sv-source', 'tests/integration/ref_function_field.sv',
                 '--package', 'ref_function_field_pkg', '--out', str(out),
                 *(['--use-type-reference'] if use_type else [])], out=StringIO()) == 0
    text = (out / 'mirrors.sv').read_text()
    owner = text.split('virtual class Hooks implements ', 1)[1].split('endclass : Hooks', 1)[0]
    assert 'static function void _svx__function_pump_plain(' in owner
    assert 'static function void _svx__function_pump_bare(' in owner
    assert 'static function void _svx__function_pump_rooted(' in owner
    assert 'static function void _svx__function_pump_rooted_again(' in owner
    assert 'static function void _svx__function_pump_rooted_words(' in owner
    assert re.search(r'class \w+_controller_implementation implements ', owner)
    assert re.search(r'controller = _svx__function_route_rooted_\w+_controller\(\);', owner)
    assert re.search(r'controller = _svx__function_route_rooted_words_\w+_controller\(\);', owner)
    header = text.split('virtual class Hooks implements ', 1)[1].split(';', 1)[0]
    assert '_controller' not in header
    assert '$cast(controller, this)' not in owner
    assert not re.search(r'#\(\s*\)|\(\s*,|,\s*,', owner)
    assert '"py://tests/integration/ref_function_field_entry/Hooks#rooted", request, 1);' in owner
    assert '"py://tests/integration/ref_function_field_entry/Hooks#rooted_again", request, 1);' in owner
    assert len(re.findall(r'^    static function [^\n]+ _svx__function_route_rooted_\d+_controller\(', owner, re.M)) == 1


@pytest.mark.parametrize('declaration', ['string names[$]', 'int numbers[$]'])
def test_queue_field_set_constructs_fresh_queue_in_type_mode(tmp_path, declaration):
    source = tmp_path/'queue.sv'
    source.write_text('package queues; class Owner; ' + declaration + '; endclass endpackage')
    out = tmp_path/'generated'
    assert main(['export', '--sv-source', str(source), '--package', 'queues', '--out', str(out),
                 '--use-type-reference'], out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in out.rglob('*.sv'))
    assert '__svx_resident_value = {field_wire};' in text


def test_enabling_field_capture_does_not_make_packed_members_into_ref_actuals(tmp_path):
    source = tmp_path/'packed.sv'
    source.write_text('package packed_fields; typedef struct packed {bit [3:0] data; bit valid;} Packet; '
                      'class Driver; virtual function void edit(ref Packet packet); endfunction endclass '
                      'class Owner; string names[$]; endclass endpackage')
    out = tmp_path/'generated'
    assert main(['export', '--sv-source', str(source), '--package', 'packed_fields',
                 '--out', str(out)], out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in out.rglob('*')
                     if path.suffix in {'.sv', '.svh'})
    assert 'function void _svx__function_pump_edit(' in text
    assert '_svx__hold_edit_packet_data' not in text
    assert '_svx__hold_edit_packet_valid' not in text
    assert 'fixed Ref paths do not require moving captures' in text
