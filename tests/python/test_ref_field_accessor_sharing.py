from pathlib import PurePosixPath
from dataclasses import replace
import re

import pytest

from svx.declarations import manifest_from_declarations
from svx.generated_layout import with_sv_support
from svx.inheritance import emit_sv_mirrors
from svx.ref_root_leases import FieldLeaseDefinitions, _portable_binding_declaration
from svx.generated_names import sv_name_scope


@pytest.fixture(autouse=True)
def names():
    with sv_name_scope():
        yield


def test_pool_keys_include_complete_signature_body_and_lexical_identity():
    pool = FieldLeaseDefinitions('_svx__operations')
    definition = ['    static function chandle _svx__ref_field_words_value(',
                  '      ref int value, input bit readonly);',
                  '      return null;', '    endfunction', '']
    first = pool.bind_accessor('_svx__ref_field_words_value', definition, scope=('Owner.words', ()))
    assert first == pool.bind_accessor('_svx__ref_field_words_value', definition,
                                      scope=('Owner.words', ()))
    assert len(pool.accessors) == 1
    changed = [line.replace('ref int value', 'const ref int value') for line in definition]
    assert pool.bind_accessor('_svx__ref_field_words_value', changed,
                              scope=('Owner.words', ())) != first
    assert pool.bind_accessor('_svx__ref_field_words_value', definition,
                              scope=('Other.words', ())) != first
    changed = [line.replace('return null;', 'return value;') for line in definition]
    assert pool.bind_accessor('_svx__ref_field_words_value', changed,
                              scope=('Owner.words', ())) != first


def test_pool_rejects_nonstatic_definitions():
    pool = FieldLeaseDefinitions('_svx__operations')
    with pytest.raises(ValueError, match='static chandle'):
        pool.bind_accessor('read', ['    function chandle read('], scope=('Owner.words', ()))


def test_pool_plans_portability_once_per_immutable_target_group(monkeypatch):
    from svx import ref_roots
    from types import SimpleNamespace

    calls = []

    def native(target):
        calls.append(target)
        return target.parameters

    monkeypatch.setattr(ref_roots, 'receiver_types', native)
    pool = FieldLeaseDefinitions('_svx__operations')
    targets = (SimpleNamespace(parameters=('int',)), SimpleNamespace(parameters=('field_types::First',)))
    assert pool.portable_targets(targets)
    assert pool.portable_targets(targets)
    assert calls == list(targets)
    assert pool.target_scopes[id(targets)][0] is targets
    # Binding a new receiver/context does not change an immutable native signature.
    copies = tuple(SimpleNamespace(parameters=target.parameters) for target in targets)
    assert pool.portable_targets(copies)
    assert calls == list(targets)
    other = (SimpleNamespace(parameters=('First',)),)
    assert not pool.portable_targets(other)
    assert not pool.portable_targets(other)
    assert calls == [*targets, *other]


@pytest.mark.parametrize('declaration, portable', [
    ('ref bit [7:0] _svx__held', True),
    ('const ref field_types::First _svx__source_0', True),
    ('ref int _svx__source_2[4]', True),
    ('ref First _svx__held', False),
    ('ref bit [WIDTH-1:0] _svx__held', False),
    ('ref type(this.data) _svx__held', False),
    ('ref struct {int value;} _svx__held', False),
])
def test_binding_pool_requires_scope_independent_native_declarations(declaration, portable):
    assert _portable_binding_declaration(declaration) is portable


def test_method_holder_calls_existing_field_binding_scope_directly(tmp_path):
    source = tmp_path / 'binding_pool.sv'
    source.write_text(f'''package binding_pool;
      class Driver;
        int values[$];
        virtual task visit(ref int value); endtask
      endclass
    endpackage''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('binding_pool',))
    text = emit_sv_mirrors(model)
    main = text.split('class Driver extends binding_pool::Driver', 1)[1]
    pool = text.split('class _svx__field_Driver_ref_calls;', 1)[1].split(
        'endclass : _svx__field_Driver_ref_calls', 1)[0]
    assert '_svx__field_Driver_ref_calls::' in main
    assert not re.search(r'(?:function void|task) _svx__ref_lease_(?:select|target)_', main)
    assert 'incompatible captured/root receiver' in pool
    assert 'ref int _svx__held' in pool
    assert 'slot.value' in pool
    assert '_svx__ref_lease::finish_call(' in main
    assert 'svx_ref_close(' not in main


def test_moving_roots_skip_external_target_type_planning(tmp_path, monkeypatch):
    from svx import ref_roots
    from svx.inheritance import _codec_from_spec, _sv_parameters
    from svx.ref_generation import ref_route_scope
    from svx.ref_root_leases import emit_root_lease_call

    source = tmp_path / 'moving_binding.sv'
    source.write_text('''package moving_binding;
      class Driver;
        virtual task visit(ref int values[$]); endtask
      endclass
    endpackage''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('moving_binding',))
    method = model.classes[0].methods[0]
    parameter = method.parameters[0]
    held = ref_roots.native_layout_member(parameter, {'sv': parameter.type_binding.sv},
        _codec_from_spec(parameter.type_binding.runtime_spec()))
    declaration = _sv_parameters(replace(method, parameters=(replace(parameter, name='_svx__held'),)))
    calls = []
    original = ref_roots.receiver_types

    def counted(target):
        calls.append(target.canonical_id)
        return original(target)

    monkeypatch.setattr(ref_roots, 'receiver_types', counted)
    with ref_route_scope():
        emit_root_lease_call(method, held, declaration, '_svx__local_entry')
    expected = len(calls)
    calls.clear()
    with ref_route_scope(external_leases=object()):
        emit_root_lease_call(method, held, declaration, '_svx__local_entry')
    assert expected > 0
    assert len(calls) == expected


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_different_enum_and_record_fields_keep_distinct_native_operations(tmp_path, timing):
    kind, ending = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    source = tmp_path / 'accessors.sv'
    source.write_text(f'''package field_types;
      typedef enum int {{FIRST_ZERO, FIRST_ONE}} First;
      typedef enum int {{SECOND_ZERO, SECOND_ONE}} Second;
      typedef struct {{ First state; int samples[2]; }} Row;
    endpackage
    package accessors_pkg;
      class Child; int value; endclass
      class Driver;
        field_types::First firsts[$];
        field_types::Second seconds[$];
        field_types::Row rows[$];
        Child children[$];
        virtual {kind} first(ref bit [7:0] value); {ending}
        virtual {kind} second(ref bit [15:0] value); {ending}
      endclass
    endpackage''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('accessors_pkg',))
    text = emit_sv_mirrors(model)
    pool = text.split('class _svx__field_Driver_ref_calls;', 1)[1].split(
        'endclass : _svx__field_Driver_ref_calls', 1)[0]
    assert 'field_types::First' in pool
    assert 'field_types::Second' in pool
    assert 'field_types::Row' in pool
    assert 'accessors_pkg::Child' in pool
    names = re.findall(r'static function chandle (\w+)\(', pool)
    assert len(names) >= 8
    assert len(names) == len(set(names))
    assert '_svx__field_access__svx__' not in pool
    for field in ('firsts', 'seconds', 'rows', 'children'):
        assert '_svx__field_access_' + field + '(' in pool
    files = with_sv_support({PurePosixPath('mirrors.sv'): text})
    assert 'class _svx__field_Driver_ref_calls;' not in files[PurePosixPath('mirrors.sv')]
    assert 'class _svx__field_Driver_ref_calls;' in files[PurePosixPath('support/mirrors_fields.svh')]
