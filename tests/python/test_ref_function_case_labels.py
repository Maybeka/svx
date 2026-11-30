import json
import re

import pytest

from svx.declarations import manifest_from_declarations
from svx.inheritance import Parameter
from svx.ref_function_leases import emit_function_pump


@pytest.fixture
def function_case_method(tmp_path):
    source = tmp_path / 'cases.sv'
    source.write_text('package cases_pkg; class Driver; int stored[$]; '
                      'virtual function void work(ref int count); endfunction endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('cases_pkg',))
    owner = model.classes[0]
    field = owner.fields[0]
    value = Parameter('value', field.type_binding, 'ref', field.handle, ref_layout_json=field.ref_layout_json)
    return owner.methods[0], (owner.canonical_id + '.stored', value)


@pytest.mark.parametrize('count', [0, 1, 2, 3, 4, 6, 7])
def test_function_controller_preserves_exact_individual_dispatch(function_case_method, monkeypatch, count):
    from pyslang.syntax import SyntaxTree
    from svx import ref_roots
    from svx.ref_function_fields import emit_controller
    from svx.sv_scan import _check_source_diagnostics

    method, field = function_case_method
    labels = ('first', 'second', 'first', 'quoted"slot', 'back\\slash', 'comma,slot', 'last')[:count]
    monkeypatch.setattr(ref_roots, 'root_calls', lambda method, actuals: tuple(
        (label, 'native_route', actuals) for label in labels))
    text = '\n'.join(emit_controller(method, True))
    sections = re.findall(r'case \(slot\)(.*?)\n +default: begin', text, re.S)
    assert sections
    for section in sections:
        calls = list(re.finditer(r'native_route\([^;\n]*\);', section))
        # Grouped string case items regress native dispatch even with equal calls.
        rows = section.strip().splitlines()
        assert len(rows) == len(labels)
        assert len(calls) == len(labels)
        assert len({call.group() for call in calls}) == bool(labels)
        for row, label in zip(rows, labels):
            assert row.strip().startswith(json.dumps(label) + ': native_route(')
        snippet = 'module tb; initial begin string slot; case (slot) ' + section + ' default: ; endcase end endmodule'
        _check_source_diagnostics(SyntaxTree.fromText(snippet), 'function Ref case labels')


def test_nonfield_function_routes_keep_distinct_calls(function_case_method, monkeypatch):
    from svx import ref_roots
    method, _ = function_case_method
    monkeypatch.setattr(ref_roots, 'root_calls', lambda method, actuals: (
        ('first', 'route_first', ('first_root',)),
        ('second', 'route_second', ('second_root',)),
    ))
    text = '\n'.join(emit_function_pump(method, root_call=True))
    body = text.split('function void _svx__function_pump_work(', 1)[1].split('endfunction', 1)[0]
    assert '"first": route_first(first_root,' in body
    assert '"second": route_second(second_root,' in body
    assert '"first", "second"' not in body


def test_field_loop_without_root_calls_does_not_emit_controller_case(function_case_method, monkeypatch):
    from svx import ref_roots
    method, field = function_case_method

    def forbidden(method):
        raise AssertionError('no root cases requested')

    monkeypatch.setattr(ref_roots, 'root_slots', forbidden)
    text = '\n'.join(emit_function_pump(method, root_call=False, field=field))
    assert '_svx__controller._svx__function_route_' not in text
    assert 'unknown function Ref slot' in text


@pytest.mark.parametrize('count', [0, 32])
def test_field_root_cases_are_formatted_once_for_all_holding_loops(function_case_method, monkeypatch, count):
    from svx import ref_function_fields, ref_roots
    method, field = function_case_method
    labels = tuple(f'_svx__invoke:target_{index}' for index in range(count))
    calls = []
    original = ref_function_fields.route_name

    def slots(source):
        assert source is method
        calls.append('slots')
        return labels

    def name(source):
        assert source is method
        calls.append('name')
        return original(source)

    monkeypatch.setattr(ref_roots, 'root_slots', slots)
    monkeypatch.setattr(ref_function_fields, 'route_name', name)
    text = '\n'.join(emit_function_pump(method, root_call=True, field=field))
    sections = re.findall(r'case \(_svx__inline.slot\)(.*?)\n +"count": begin', text, re.S)
    assert len(sections) > 1
    assert calls == (['slots', 'name'] if count else ['slots'])
    assert all(section == sections[0] for section in sections)
    assert not sections[0].strip()
    assert text.count('_svx__controller._svx__function_route_') == (len(sections) if count else 0)
    assert ('_svx__inline.slot.substr(0, 12) == "_svx__invoke:"' in text) == bool(count)


def test_controller_rejects_unknown_routes_with_source_context_and_excludes_tasks(tmp_path):
    from svx.ref_function_fields import emit_controller
    source = tmp_path / 'boundaries.sv'
    source.write_text('package boundaries_pkg; class Driver; int stored[$]; '
                      'virtual function void work(ref int value); endfunction '
                      'virtual task delayed(ref int value); #1; endtask '
                      'endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('boundaries_pkg',))
    method = next(item for item in model.classes[0].methods if item.name == 'work')
    text = '\n'.join(emit_controller(method, True))
    assert '"_svx__invoke:sv://boundaries_pkg/Driver#delayed"' not in text
    assert 'state.ok = 0;' in text
    assert method.canonical_id + ': unknown original-root route ' in text
    assert ', slot};' in text


def test_nonfield_root_cases_reuse_formatted_calls_without_losing_actuals(tmp_path, monkeypatch):
    from svx import ref_roots
    source = tmp_path / 'moving.sv'
    source.write_text('package moving_pkg; class Driver; '
                      'virtual function void work(ref int values[$]); endfunction '
                      'endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('moving_pkg',))
    method = model.classes[0].methods[0]
    calls = []

    def routes(source, actuals):
        assert source is method
        calls.append(actuals)
        return (('first', 'route_first', ('first_root',)),
                ('second', 'route_second', ('second_root',)))

    monkeypatch.setattr(ref_roots, 'root_calls', routes)
    text = '\n'.join(emit_function_pump(method, root_call=True))
    sections = re.findall(r'case \(_svx__inline.slot\)(.*?)\n +"values": begin', text, re.S)
    assert len(sections) > 1
    assert calls == [('_svx__source_0',)]
    assert all(section == sections[0] for section in sections)
    assert '"first": route_first(first_root,' in sections[0]
    assert '"second": route_second(second_root,' in sections[0]
