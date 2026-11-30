from dataclasses import replace
import json
import re

import pytest
import svtypes

from svx.declarations import manifest_from_declarations
from svx.generated_names import sv_name_scope
from svx.inheritance import _codec_from_spec, _emit_sv_ref_access, _emit_sv_ref_typed_access, _sv_ref_type_declaration, emit_sv_mirrors
from svx.ref_generation import prepare_ref_accessors, ref_route_scope, route_cache
from svx.ref_slot_access import SlotAccessDefinitions, _key
from tests.python.test_ref_access_sharing import method


def test_shared_slot_access_preserves_prototype_body_and_each_origin():
    first = method(name='first')
    second = method(name='second', parameter='other', direction='const ref')
    with sv_name_scope():
        definitions = SlotAccessDefinitions('Driver', (first, second))
        for index, declaration in enumerate((first, second)):
            parameter = declaration.parameters[0]
            alias = 'SlotType' + str(index)
            native = _sv_ref_type_declaration(parameter, alias)
            codec = _codec_from_spec(parameter.type_binding.runtime_spec())
            lines, call = definitions.bind(declaration, parameter, alias, native, codec)
            assert json.dumps(declaration.canonical_id + '.' + parameter.name) in call
            if index:
                assert lines == []
                continue
            name = re.search(r'function chandle (\w+)\(', lines[0])[1]
            restored = '\n'.join(lines).replace(name + '(', '_svx__access(', 1)
            restored = restored.replace(', input string _svx__source_context', '').replace(
                '_svx__source_context', json.dumps(declaration.canonical_id + '.' + parameter.name))
            original = '\n'.join(_emit_sv_ref_typed_access(replace(declaration, is_static=True),
                '_svx__access', f'ref {alias} value', codec,
                declaration.canonical_id + '.' + parameter.name))
            assert restored == original


@pytest.mark.parametrize('owner,native', [('Driver', 'enum {A, B} SlotType'),
                                         ('Driver', 'struct packed {int x;} SlotType'),
                                         ('', 'int SlotType')])
def test_fresh_nominal_declarations_and_missing_owner_keep_original_path(owner, native):
    first = method()
    with sv_name_scope():
        definitions = SlotAccessDefinitions(owner, (first, method(name='second')))
        assert definitions.bind(first, first.parameters[0], 'SlotType', native, svtypes.Int()) is None


def test_unique_slot_profile_has_no_shared_definition():
    first = method()
    with sv_name_scope():
        definitions = SlotAccessDefinitions('Driver', (first,))
        assert definitions.bind(first, first.parameters[0], 'SlotType', 'int SlotType', svtypes.Int()) is None


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_named_nominal_types_keep_separate_accessors_in_original_owner(tmp_path, timing):
    kind, ending = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    source = tmp_path / 'slots.sv'
    source.write_text(f'''package slot_types_pkg;
      typedef enum int {{A0, A1}} First;
      typedef enum int {{B0, B1}} Second;
      typedef struct {{ First state; int grid[2]; }} Row;
      typedef int Fixed[2];
      class Driver;
        virtual {kind} first(ref First a, ref Second b, ref Row row, ref Fixed values); {ending}
        virtual {kind} second(ref First a, ref Second b, ref Row row, ref Fixed values); {ending}
      endclass
    endpackage''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('slot_types_pkg',))
    text = emit_sv_mirrors(model)
    shared = re.findall(r'^    static function chandle (_svx__ref_\w+)\(', text, re.M)
    assert len(shared) == 4 and len(set(shared)) == 4
    assert text.count('return Driver::_svx__ref_') == 8
    assert '_svx__slot_access_' not in text
    assert 'typedef slot_types_pkg::First ' in text
    assert 'typedef slot_types_pkg::Second ' in text
    assert 'typedef slot_types_pkg::Row ' in text
    assert 'typedef slot_types_pkg::Fixed ' in text
    assert 'static function chandle _svx__access(' not in text
    assert text == emit_sv_mirrors(model)


@pytest.mark.parametrize('shared', [False, True])
def test_callback_reuse_is_scoped_and_opt_in(shared):
    declaration = method()
    parameter = declaration.parameters[0]
    with sv_name_scope(), ref_route_scope(shared_slots=shared):
        prepare_ref_accessors((declaration,))
        body = '\n'.join(_emit_sv_ref_access(declaration, parameter))
        registry = route_cache('slot_accessors')
        if not shared:
            assert registry is None
            assert 'static function' not in body
            return
        assert 'static function chandle' in body
        entry = registry['entries'][declaration.canonical_id, parameter.name]
        definitions = SlotAccessDefinitions('Driver', (declaration,), callbacks=registry['entries'])
        lines, call = definitions.bind(declaration, parameter, 'SlotType', 'int SlotType', svtypes.Int())
        assert lines == []
        assert call == f'Driver::{entry[1]}(value, operation, ok, error)'
    assert route_cache('slot_accessors') is None


def test_shared_callback_reuse_preserves_each_call_context():
    first, second = method(), method(name='second', parameter='other')
    with sv_name_scope(), ref_route_scope(shared_slots=True):
        prepare_ref_accessors((first, second))
        body = _emit_sv_ref_access(first, first.parameters[0])
        assert _emit_sv_ref_access(second, second.parameters[0]) == []
        registry = route_cache('slot_accessors')['entries']
        assert len(registry) == 2
        definitions = SlotAccessDefinitions('Driver', (first, second), callbacks=registry)
        for declaration in (first, second):
            parameter = declaration.parameters[0]
            lines, call = definitions.bind(declaration, parameter, 'SlotType', 'int SlotType', svtypes.Int())
            assert lines == []
            assert json.dumps(declaration.canonical_id + '.' + parameter.name) in call
            assert registry[declaration.canonical_id, parameter.name][1] in '\n'.join(body)


def test_readonly_callback_is_not_reused_as_writable_slot_access():
    declaration = method(direction='const ref')
    parameter = declaration.parameters[0]
    with sv_name_scope(), ref_route_scope(shared_slots=True):
        prepare_ref_accessors((declaration,))
        body = '\n'.join(_emit_sv_ref_access(declaration, parameter))
        assert 'static function' not in body
        assert route_cache('slot_accessors')['entries'] == {}


def test_callback_reuse_requires_exact_type_and_native_layout():
    declaration = method()
    parameter = declaration.parameters[0]
    entries = {(declaration.canonical_id, parameter.name): (_key(parameter), 'callback', False)}
    for other in (method(svtypes.Bit[8]), replace(declaration, parameters=(
            replace(parameter, ref_layout_json='{"sv":"integer"}'),))):
        definitions = SlotAccessDefinitions('Driver', (other,), callbacks=entries)
        assert definitions.bind(other, other.parameters[0], 'SlotType', 'int SlotType', svtypes.Int()) is None


def test_callback_reuse_keeps_utf8_diagnostic_context():
    declaration = replace(method(), canonical_id='sv://access/Driver#' + '\N{LATIN SMALL LETTER E WITH ACUTE}')
    parameter = declaration.parameters[0]
    entries = {(declaration.canonical_id, parameter.name): (_key(parameter), 'callback', True)}
    definitions = SlotAccessDefinitions('Driver', (declaration,), callbacks=entries)
    lines, call = definitions.bind(declaration, parameter, 'SlotType', 'int SlotType', svtypes.Int())
    assert lines == []
    assert json.dumps(declaration.canonical_id + '.' + parameter.name, ensure_ascii=False) in call
    assert '\\u00e9' not in call
