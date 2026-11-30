from io import StringIO
import builtins

import pytest

from svx.cli import main


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_repeated_binding_shape_uses_mixin_without_new_virtual_entry(tmp_path, timing):
    kind, ending = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    source = tmp_path / 'source.sv'
    source.write_text('package p; class Driver;\n' + '\n'.join(
        f'{kind} {name}(ref int value, const ref int alias_value); {ending}'
        for name in ('first', 'second')) + '\nendclass endpackage')
    output = tmp_path / 'output'
    assert main(['export', '--sv-source', str(source), '--package', 'p', '--out', str(output)],
                out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in output.rglob('*.sv*'))
    assert text.count('virtual class _svx__ref_bind_first#(type B, type T0, type T1) extends B;') == 1
    assert kind + ' _svx__bind_0(ref T0 value)' in text
    assert '_svx__invoke(_svx__arg_0, value)' in text
    assert 'extends svx_call_records_pkg::_svx__ref_bind_first#(_svx__core_Driver_first_lease_state,' in text
    assert 'extends svx_call_records_pkg::_svx__ref_bind_first#(_svx__core_Driver_second_lease_state,' in text
    assert 'input C invocation' not in text
    assert 'virtual ' + kind + ' _svx__invoke(' not in text
    assert text.count(kind + ' _svx__bind_0(') == 1


def test_single_ref_uses_sdk_binding_even_without_other_methods(tmp_path):
    source = tmp_path / 'source.sv'
    source.write_text('package p; class Driver; function void first(ref int value); '
                      'endfunction endclass endpackage')
    output = tmp_path / 'output'
    assert main(['export', '--sv-source', str(source), '--package', 'p', '--out', str(output)],
                out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in output.rglob('*.sv*'))
    assert 'class _svx__ref_bind_' not in text
    assert '_svx__ref_single_function#(' in text
    assert 'function void _svx__bind_0(ref ' not in text


def test_non_ref_export_does_not_import_binding_generator(tmp_path, monkeypatch):
    source = tmp_path / 'source.sv'
    source.write_text('package p; class Driver; function int echo(int value); '
                      'return value; endfunction endclass endpackage')
    original = builtins.__import__

    def checked_import(name, *args, **kwargs):
        assert not name.endswith('ref_leases'), 'non-Ref export loaded the binding generator'
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', checked_import)
    assert main(['export', '--sv-source', str(source), '--package', 'p',
                 '--out', str(tmp_path / 'output')], out=StringIO()) == 0


def test_empty_receiver_set_clears_previous_artifact_binding_plan(tmp_path):
    from svx.declarations import manifest_from_declarations
    from svx.generated_names import sv_name_scope, type_declaration_cache
    from svx.ref_roots import emit_receiver_interfaces

    source = tmp_path / 'source.sv'
    source.write_text('package p; class Driver; function int echo(int value); '
                      'return value; endfunction endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('p',))
    with sv_name_scope():
        cache = type_declaration_cache()
        cache['ref_binding_templates'] = {'old_shape': '_svx__old_binding'}
        cache['ref_preparation_templates'] = {'old_shape': '_svx__old_slots'}
        assert emit_receiver_interfaces(model) == []
        assert cache['ref_binding_templates'] == {}
        assert cache['ref_preparation_templates'] == {}
