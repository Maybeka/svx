from dataclasses import replace

import pytest

from svx import inheritance
from svx.declarations import manifest_from_declarations
from svx.generated_names import name_for, sv_name_scope, type_declaration_cache
from svx.owner_records import _local_call_records
from svx.value_exports import value_modules


def field_model(tmp_path, declaration):
    source = tmp_path / 'types.sv'
    source.write_text('package types_pkg; typedef struct { int code; } Record; '
                      'typedef enum {IDLE, BUSY} State; class Driver; '
                      + declaration + ' endclass endpackage')
    return manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('types_pkg',))


def count_rendering(monkeypatch):
    calls = []
    original = inheritance._render_sv_collection_typedef

    def render(binding, **options):
        result = original(binding, **options)
        calls.append((binding, result))
        return result

    monkeypatch.setattr(inheritance, '_render_sv_collection_typedef', render)
    return calls


@pytest.mark.parametrize('declaration', [
    'int values[4];', 'int values[$];', 'int values[string][$];',
    'Record values[4];', 'Record values[string][$];', 'State values[3];',
])
def test_collection_declaration_reuse_keeps_qualification_dynamic(tmp_path, monkeypatch, declaration):
    model = field_model(tmp_path, declaration)
    binding = model.classes[0].fields[0].type_binding
    calls = count_rendering(monkeypatch)
    with value_modules(model.value_types, codegen=True):
        with sv_name_scope():
            qualified = inheritance._sv_value_type(binding)
            assert qualified.startswith('svx_call_records_pkg::')
            assert inheritance._sv_value_type(binding) == qualified
            unqualified = inheritance._sv_value_type(binding, qualified=False)
            assert unqualified == qualified.removeprefix('svx_call_records_pkg::')
            token = _local_call_records.set(True)
            try:
                with sv_name_scope():
                    assert inheritance._sv_value_type(binding) == unqualified
            finally:
                _local_call_records.reset(token)
            assert len(calls) == 1
            assert all(value is None or all(isinstance(part, str) for part in value)
                       for value in type_declaration_cache().values())
        with sv_name_scope():
            assert inheritance._sv_value_type(binding) == qualified
        assert len(calls) == 2


def test_named_value_views_do_not_share_rendered_declarations(tmp_path, monkeypatch):
    model = field_model(tmp_path, 'Record values[4];')
    binding = model.classes[0].fields[0].type_binding
    calls = count_rendering(monkeypatch)
    with sv_name_scope():
        with value_modules(model.value_types, codegen=False):
            original = inheritance._sv_collection_typedef(binding)
            with value_modules(model.value_types, codegen=True):
                generated = inheritance._sv_collection_typedef(binding)
                assert inheritance._sv_collection_typedef(binding) == generated
            assert inheritance._sv_collection_typedef(binding) == original
        assert len(calls) == 2
        assert original != generated


def test_native_spelling_and_missing_typedef_results_are_distinct(tmp_path, monkeypatch):
    model = field_model(tmp_path, 'int values[4];')
    binding = model.classes[0].fields[0].type_binding
    alias = replace(binding, sv='other_pkg::WholeArray')
    calls = count_rendering(monkeypatch)
    with value_modules(model.value_types), sv_name_scope():
        expected = inheritance._sv_collection_typedef(binding)
        assert expected is not None
        assert inheritance._sv_collection_typedef(alias) is None
        assert inheritance._sv_collection_typedef(alias) is None
        assert inheritance._sv_value_type(alias) == alias.sv
        assert inheritance._sv_collection_typedef(binding) == expected
        assert len(calls) == 2


def test_value_view_extension_invalidates_declarations(tmp_path, monkeypatch):
    model = field_model(tmp_path, 'int values[4];')
    binding = model.classes[0].fields[0].type_binding
    calls = count_rendering(monkeypatch)
    with value_modules() as modules, sv_name_scope():
        expected = inheritance._sv_collection_typedef(binding)
        modules.add(model.value_types[0])
        assert inheritance._sv_collection_typedef(binding) == expected
        assert len(calls) == 2


def test_declaration_cache_belongs_to_name_allocation_scope(tmp_path, monkeypatch):
    model = field_model(tmp_path, 'int values[4];')
    binding = model.classes[0].fields[0].type_binding
    calls = count_rendering(monkeypatch)
    with value_modules(model.value_types):
        with sv_name_scope():
            first = inheritance._sv_collection_typedef(binding)
        with sv_name_scope():
            name_for(('other',), lambda: first[0].removeprefix('_svx__'))
            second = inheritance._sv_collection_typedef(binding)
            assert second[0] == first[0] + '_2'
        assert len(calls) == 2


def test_failed_rendering_is_not_cached(tmp_path, monkeypatch):
    model = field_model(tmp_path, 'int values[4];')
    binding = model.classes[0].fields[0].type_binding
    original = inheritance._render_sv_collection_typedef
    calls = []

    def render(value, **options):
        calls.append(value)
        if len(calls) == 1:
            raise ValueError('render failure context')
        return original(value, **options)

    monkeypatch.setattr(inheritance, '_render_sv_collection_typedef', render)
    with value_modules(model.value_types), sv_name_scope():
        with pytest.raises(ValueError, match='render failure context'):
            inheritance._sv_collection_typedef(binding)
        expected = inheritance._sv_collection_typedef(binding)
        assert inheritance._sv_collection_typedef(binding) == expected
        assert len(calls) == 2


@pytest.mark.parametrize('fallback', ['legacy', 'unhashable', 'no_view', 'no_names', 'explicit_codec'])
def test_declaration_rendering_fallbacks_stay_fresh(tmp_path, monkeypatch, fallback):
    model = field_model(tmp_path, 'int values[4];')
    binding = model.classes[0].fields[0].type_binding
    if fallback == 'legacy':
        binding = replace(binding, svtypes_identity_json=None,
                          python_module='svtypes', python_symbol='Int', python_args=())
    elif fallback == 'unhashable':
        binding = replace(binding, python_args=([],))
    codec = None
    if fallback == 'explicit_codec':
        codec = inheritance._codec_from_spec(binding.runtime_spec())
    calls = count_rendering(monkeypatch)
    from contextlib import nullcontext
    with (value_modules(model.value_types) if fallback != 'no_view' else nullcontext()):
        with (sv_name_scope() if fallback != 'no_names' else nullcontext()):
            first = inheritance._sv_collection_typedef(binding, codec=codec)
            assert inheritance._sv_collection_typedef(binding, codec=codec) == first
            assert len(calls) == 2
