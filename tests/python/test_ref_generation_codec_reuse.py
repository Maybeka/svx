import pytest
import svtypes
from dataclasses import replace

from svx import inheritance
from svx.declarations import manifest_from_declarations


@pytest.mark.parametrize('declaration', ['int values[$];', 'int values[string][$];'])
def test_field_ref_helpers_materialize_root_once(tmp_path, monkeypatch, declaration):
    source = tmp_path / 'fields.sv'
    source.write_text(f'package fields_pkg; class Driver; {declaration} endclass endpackage')
    manifest = manifest_from_declarations(
        sv_source_files=(source,), sv_class_targets=('fields_pkg::Driver',))
    expected = inheritance._emit_sv_field_ref_helpers(manifest.classes, 'Driver')
    original = inheritance._codec_from_spec
    calls = []

    def materialize(spec, **options):
        calls.append(spec)
        return original(spec, **options)

    monkeypatch.setattr(inheritance, '_codec_from_spec', materialize)
    assert inheritance._emit_sv_field_ref_helpers(manifest.classes, 'Driver') == expected
    assert len(calls) == 1
    calls.clear()
    owner = manifest.classes[0]
    field = owner.fields[0]
    facts = {field.type_binding: True}
    assert inheritance._emit_sv_field_ref_helpers(manifest.classes, 'Driver', field_facts=facts) == expected
    assert len(calls) == 1  # A cached fact is not a cached codec for rendering.


@pytest.mark.parametrize('timing', ['task', 'function', 'mixed'])
def test_field_eligibility_is_computed_once_per_owner_group(tmp_path, monkeypatch, timing):
    from svx import ref_field_roots
    source = tmp_path / 'eligibility.sv'
    # The moving field enables function providers; the fixed aggregate is the probe being counted.
    lines = ['package eligibility_pkg; typedef struct { int count; } Record;',
             'class Driver;', *(f'Record records{index}[4];' for index in range(4)), 'int moving[$];']
    for index in range(4):
        kind = 'function' if timing == 'function' or timing == 'mixed' and index % 2 else 'task'
        lines.append(f'virtual {kind}{" void" if kind == "function" else ""} visit{index}(ref int value); '
                     f'end{kind}')
    source.write_text('\n'.join((*lines, 'endclass endpackage')))
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('eligibility_pkg',))
    owner = model.classes[0]
    assert len(owner.ref_callback_sources) == 4
    identity = owner.fields[0].type_binding.unified_type_name
    original = inheritance._codec_from_spec
    calls = []

    def materialize(spec, **options):
        if spec.get('unified_type_name') == identity:
            calls.append(spec)
        return original(spec, **options)

    monkeypatch.setattr(inheritance, '_codec_from_spec', materialize)
    from svx.value_exports import value_modules
    with value_modules(model.value_types, codegen=True):
        expected = ref_field_roots.emit_providers(model.classes, 'Driver')
        expected_interfaces = {'task': 4, 'function': 1, 'mixed': 3}[timing]
        assert expected[0] and expected[1] and len(expected[2]) == expected_interfaces
        assert len(calls) == 1
        assert ref_field_roots.emit_providers(model.classes, 'Driver') == expected
        assert len(calls) == 2  # A new emission does not inherit facts.
    actual = ref_field_roots.field_capture_codec

    def uncached(binding, facts=None):
        return actual(binding)

    monkeypatch.setattr(ref_field_roots, 'field_capture_codec', uncached)
    calls.clear()
    with value_modules(model.value_types, codegen=True):
        assert ref_field_roots.emit_providers(model.classes, 'Driver') == expected
    assert len(calls) == 4 * expected_interfaces


def test_field_eligibility_rechecks_changed_bindings_and_never_retains_codecs(tmp_path, monkeypatch):
    from svx.ref_field_roots import field_capture_codec
    source = tmp_path / 'field_facts.sv'
    source.write_text('package field_facts_pkg; class Driver; int moving[$]; int fixed_value; endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('field_facts_pkg',))
    moving, fixed = model.classes[0].fields
    original = inheritance._codec_from_spec
    calls = []

    def materialize(spec, **options):
        calls.append(spec)
        return original(spec, **options)

    monkeypatch.setattr(inheritance, '_codec_from_spec', materialize)
    facts = {}
    eligible, codec = field_capture_codec(moving.type_binding, facts)
    assert eligible and codec is not None and len(calls) == 1
    assert facts == {moving.type_binding: True}
    codec.value = [99]
    assert field_capture_codec(moving.type_binding, facts) == (True, None)
    assert len(calls) == 1
    changed = replace(fixed, name=moving.name)
    eligible, fresh = field_capture_codec(changed.type_binding, facts)
    assert not eligible and fresh is not None and len(calls) == 2
    assert facts == {moving.type_binding: True, changed.type_binding: False}
    assert field_capture_codec(replace(changed, name='other').type_binding, facts) == (False, None)
    assert len(calls) == 2
    assert field_capture_codec(moving.type_binding, {})[0] is True
    assert len(calls) == 3


@pytest.mark.parametrize('declaration', ['int values0[4]; int values1[4];',
                                        'int values0[$]; int values1[$];'])
def test_standalone_field_helpers_reuse_type_facts_without_sharing_render_codecs(tmp_path, monkeypatch, declaration):
    source = tmp_path / 'same_type.sv'
    source.write_text(f'package same_type_pkg; class Driver; {declaration} endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('same_type_pkg',))
    original = inheritance._codec_from_spec
    calls = []

    def materialize(spec, **options):
        calls.append(spec)
        return original(spec, **options)

    monkeypatch.setattr(inheritance, '_codec_from_spec', materialize)
    expected = inheritance._emit_sv_field_ref_helpers(model.classes, 'Driver')
    assert len(calls) == 1
    assert inheritance._emit_sv_field_ref_helpers(model.classes, 'Driver') == expected
    assert len(calls) == 2


@pytest.mark.parametrize('legacy', [False, True])
def test_noncanonical_or_unhashable_bindings_keep_fresh_codec_behavior(tmp_path, monkeypatch, legacy):
    from svx.ref_field_roots import field_capture_codec
    source = tmp_path / 'fallback.sv'
    source.write_text('package fallback_pkg; class Driver; int value; endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('fallback_pkg',))
    binding = model.classes[0].fields[0].type_binding
    if legacy:
        binding = replace(binding, svtypes_identity_json=None, python_module='svtypes', python_symbol='Int')
    else:
        # Ignored legacy arguments must not make canonical declarations fail hashing.
        binding = replace(binding, python_args=([],))
    original = inheritance._codec_from_spec
    calls = []

    def materialize(spec, **options):
        calls.append(spec)
        return original(spec, **options)

    monkeypatch.setattr(inheritance, '_codec_from_spec', materialize)
    facts = {}
    first = field_capture_codec(binding, facts)
    second = field_capture_codec(binding, facts)
    assert first[0] is False and second[0] is False
    assert first[1] is not second[1] and len(calls) == 2
    assert not facts


def test_field_capture_facts_preserve_full_native_binding_identity(tmp_path, monkeypatch):
    from svx.ref_field_roots import field_capture_codec
    source = tmp_path / 'native.sv'
    source.write_text('package native_pkg; class Driver; int value; endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('native_pkg',))
    binding = model.classes[0].fields[0].type_binding
    alternate = replace(binding, sv='native_pkg::IntAlias')
    facts = {}
    assert field_capture_codec(binding, facts)[1] is not None
    assert field_capture_codec(alternate, facts)[1] is not None
    assert len(facts) == 2
    assert field_capture_codec(binding, facts) == (False, None)


def test_layout_collection_does_not_query_packed_metadata_for_leaf_nodes(tmp_path, monkeypatch):
    source = tmp_path / 'leaf.sv'
    source.write_text('package leaf_pkg; class Driver; task visit(ref int value); '
                      'endtask endclass endpackage')
    manifest = manifest_from_declarations(
        sv_source_files=(source,), sv_class_targets=('leaf_pkg::Driver',))
    method = manifest.classes[0].methods[0]

    def forbidden(value):
        raise AssertionError('a leaf layout has no packed members to visit')

    monkeypatch.setattr(svtypes, 'schema_descriptor', forbidden)
    _, nodes, _ = inheritance._collect_sv_ref_native_layout(
        method, method.parameters[0], emit_accessors=False, codec=svtypes.Int())
    assert tuple(nodes) == ((),)


def test_root_only_subslot_collection_does_not_materialize_object_fields(tmp_path, monkeypatch):
    from svx.ref_roots import fixed_member_actuals
    source = tmp_path / 'roots.sv'
    source.write_text('package roots_pkg; typedef int Pair[2]; typedef int Triple[3]; '
        'class Driver; Triple values; task inspect(ref Pair pair); endtask endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_class_targets=('roots_pkg::Driver',))
    owner = model.classes[0]
    method = replace(owner.methods[0], ref_native_fields=(('sv://roots_pkg/Driver.values', owner.fields[0]),))
    complete = fixed_member_actuals(method)
    assert {item[0][0] for item in complete} == {'root', 'field'}
    original = inheritance._codec_from_spec
    calls = []

    def materialize(spec, **options):
        calls.append(spec)
        return original(spec, **options)

    monkeypatch.setattr(inheritance, '_codec_from_spec', materialize)
    roots = fixed_member_actuals(method, include_fields=False)
    assert roots == tuple(item for item in complete if item[0][0] == 'root')
    assert len(calls) == 1

    from svx.ref_generation import ref_route_scope
    calls.clear()
    with ref_route_scope():
        assert fixed_member_actuals(method) == complete
        assert len(calls) == 2
        assert fixed_member_actuals(replace(method, name='different_target')) == complete
        assert len(calls) == 2
        assert fixed_member_actuals(method, include_fields=False) == roots
        assert len(calls) == 2
        changed = replace(method, ref_native_fields=(('sv://roots_pkg/Driver.other',
                                                    replace(owner.fields[0], name='other')),))
        assert fixed_member_actuals(changed)[-1][1].startswith('this.other[')
        assert len(calls) == 3
    assert fixed_member_actuals(method) == complete
    assert len(calls) == 5

    calls.clear()
    facts = {}
    assert fixed_member_actuals(method, cache=facts) == complete
    assert len(calls) == 2
    renamed = replace(method, parameters=(replace(method.parameters[0], name='renamed'),))
    renamed_members = fixed_member_actuals(renamed, cache=facts)
    assert renamed_members[0][0][1] == 'renamed'
    assert renamed_members[-1] == complete[-1]
    assert len(calls) == 3

    from svx.ref_roots import bind_callback_fields
    callbacks = tuple(replace(method, canonical_id=f'sv://roots_pkg/Driver#{name}',
                              name=name, ref_native_candidates=(method,)) for name in ('first', 'second'))
    calls.clear()
    bound = bind_callback_fields(callbacks, (owner,))
    assert all(item.ref_native_methods for item in bound)
    assert len(calls) == 0
    from svx.declarations import _svtypes_binding
    leaf = inheritance._type_binding(_svtypes_binding(svtypes.Int, where='leaf'), 'leaf', allow_void=False)
    target = replace(method, parameters=(replace(method.parameters[0], type_binding=leaf, ref_layout_json=None),))
    callbacks = tuple(replace(item, ref_native_candidates=(target,)) for item in callbacks)
    calls.clear()
    bound = bind_callback_fields(callbacks, (owner,))
    assert all(item.ref_native_methods for item in bound)
    assert len(calls) == 2
    legacy_binding = replace(method.parameters[0].type_binding, python_args=([],))
    legacy = replace(method, parameters=(replace(method.parameters[0], type_binding=legacy_binding),))
    with ref_route_scope():
        assert fixed_member_actuals(legacy) == complete
        assert fixed_member_actuals(legacy, cache={}) == complete
