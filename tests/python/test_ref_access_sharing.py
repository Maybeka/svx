from dataclasses import replace

import pytest
import svtypes

from svx.declarations import _svtypes_binding
from svx.generated_names import sv_name_scope
from svx.inheritance import (
    Method, Parameter, _type_binding, _emit_sv_ref_access, _ref_access_name,
    _ref_access_context,
)
from svx.ref_generation import prepare_ref_accessors, ref_route_scope


def method(codec=svtypes.Int, *, name='first', parameter='count', direction='ref', static=False):
    binding = _type_binding(_svtypes_binding(codec, where='test'), 'test', allow_void=False)
    return Method('sv://access/Driver#' + name, name,
                  (Parameter(parameter, binding, direction),), None, None, 'function',
                  True, False, static)


def test_same_type_accessors_share_definition_not_call_context():
    first = method()
    second = method(name='second', parameter='other')
    with sv_name_scope(), ref_route_scope():
        first_name = _ref_access_name(first, first.parameters[0])
        second_name = _ref_access_name(second, second.parameters[0])
        assert first_name == second_name
        before = '\n'.join(_emit_sv_ref_access(first, first.parameters[0]))
        assert _emit_sv_ref_access(second, second.parameters[0]) == []
        assert 'input string _svx__source_context' in before
        assert '::operate(value, operation, ok, error, _svx__source_context)' in before
        assert 'sv://access/Driver#first.count' not in before
        assert _ref_access_context(first, first.parameters[0]) == ', "sv://access/Driver#first.count"'
        assert _ref_access_context(second, second.parameters[0]) == ', "sv://access/Driver#second.other"'


def test_first_shared_accessor_reuses_its_original_name_reservation():
    declaration = method()
    parameter = declaration.parameters[0]
    with sv_name_scope(), ref_route_scope():
        common = _ref_access_name(declaration, parameter)
        assert _ref_access_name(declaration, parameter, shared=False) == common


def test_unique_profiles_do_not_add_context_arguments_without_sharing():
    declarations = (method(), method(svtypes.Bit[8], name='second'))
    with sv_name_scope(), ref_route_scope():
        prepare_ref_accessors(declarations)
        for declaration in declarations:
            parameter = declaration.parameters[0]
            assert _ref_access_context(declaration, parameter) == ''
            assert '_svx__source_context' not in '\n'.join(_emit_sv_ref_access(declaration, parameter))


def test_prepared_profiles_share_different_names_without_changing_slot_names():
    first, second = method(), method(name='second', parameter='other')
    with sv_name_scope(), ref_route_scope():
        prepare_ref_accessors((first, second))
        assert _ref_access_name(first, first.parameters[0]) == _ref_access_name(second, second.parameters[0])
        assert _ref_access_context(first, first.parameters[0]) != _ref_access_context(second, second.parameters[0])


@pytest.mark.parametrize('change', ['const', 'static', 'native_layout', 'type'])
def test_access_sharing_preserves_complete_type_and_operation_boundaries(change):
    first = method()
    other = method(name='second')
    if change == 'const':
        other = replace(other, parameters=(replace(other.parameters[0], direction='const ref'),))
    elif change == 'static':
        other = replace(other, is_static=True)
    elif change == 'native_layout':
        other = replace(other, parameters=(replace(other.parameters[0], ref_layout_json='{"sv":"integer"}'),))
    else:
        other = method(svtypes.Bit[8], name='second')
    with sv_name_scope(), ref_route_scope():
        assert _ref_access_name(first, first.parameters[0]) != _ref_access_name(other, other.parameters[0])


@pytest.mark.parametrize('codec', [svtypes.Int, svtypes.Queue[svtypes.Int],
    svtypes.AssocArray[svtypes.String, svtypes.Queue[svtypes.Int]]])
def test_context_parameter_only_replaces_diagnostic_literals(codec):
    declaration = method(codec)
    parameter = declaration.parameters[0]
    original = '\n'.join(_emit_sv_ref_access(declaration, parameter))
    with sv_name_scope(), ref_route_scope():
        shared = '\n'.join(_emit_sv_ref_access(declaration, parameter))
    restored = shared.replace(', input string _svx__source_context', '')
    restored = restored.replace('_svx__source_context', '"sv://access/Driver#first.count"')
    assert restored == original


def test_accessor_definitions_do_not_leak_across_scopes_or_standalone_calls():
    declaration = method()
    outputs = []
    for _ in range(2):
        with sv_name_scope(), ref_route_scope():
            outputs.append(_emit_sv_ref_access(declaration, declaration.parameters[0]))
    assert outputs[0] == outputs[1] and outputs[0]
    plain = '\n'.join(_emit_sv_ref_access(declaration, declaration.parameters[0]))
    assert '_svx__source_context' not in plain
    with ref_route_scope(controllers_only=True):
        assert '\n'.join(_emit_sv_ref_access(declaration, declaration.parameters[0])) == plain


def test_diagnostic_context_preserves_utf8_source_labels():
    label = 'sv://access/Driver#' + '\N{LATIN SMALL LETTER E WITH ACUTE}'
    declaration = replace(method(), canonical_id=label)
    parameter = declaration.parameters[0]
    plain = '\n'.join(_emit_sv_ref_access(declaration, parameter))
    with sv_name_scope(), ref_route_scope():
        shared = '\n'.join(_emit_sv_ref_access(declaration, parameter))
        context = _ref_access_context(declaration, parameter).removeprefix(', ')
    assert context == '"' + label + '.count"'
    restored = shared.replace(', input string _svx__source_context', '').replace('_svx__source_context', context)
    assert restored == plain


def test_nested_native_reference_conversion_uses_the_explicit_source_expression():
    from svx.struct_contract import _convert_native_reference
    schema = {'kind': 'queue', 'element': {'kind': 'dyn_array', 'element': {
        'kind': 'remote_ref', 'target_type_name': 'sv://access/Item'}}}
    plain = '\n'.join(_convert_native_reference(schema, 'wire', 'native', encode=False, where='origin'))
    shared = '\n'.join(_convert_native_reference(schema, 'wire', 'native', encode=False, where='origin',
                                               where_expression='_svx__source_context'))
    assert shared.replace('_svx__source_context', '"origin"') == plain
    assert 'svx_fatal_svx(_svx__source_context, error)' in shared


def test_unhashable_custom_bindings_keep_the_independent_accessor_path():
    declaration = method()
    parameter = replace(declaration.parameters[0], type_binding=replace(
        declaration.parameters[0].type_binding, python_args=([1],)))
    with sv_name_scope(), ref_route_scope():
        assert _ref_access_context(declaration, parameter) == ''
        assert _ref_access_name(declaration, parameter).startswith('_svx__ref_first_count')
