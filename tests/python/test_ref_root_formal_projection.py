from dataclasses import replace
import json
import re

import pytest
import svtypes

from svx.declarations import _svtypes_binding
from svx.inheritance import Field, HandleBinding, Method, Parameter, _type_binding
from svx.ref_generation import ref_route_scope
from svx.ref_layout import declared_ref_layout
from svx.ref_roots import emit_root_call, receiver_capability, root_call_name, root_calls, root_formal_indices


def parameter(name, declaration, direction='ref'):
    binding = _type_binding(_svtypes_binding(declaration, where=name), name, allow_void=False)
    return Parameter(name, binding, direction,
                     ref_layout_json=json.dumps(declared_ref_layout(declaration(), where=name)))


def methods():
    source = Method('sv://projection/Driver#source', 'source', (
        parameter('unused', svtypes.Queue[svtypes.String]),
        parameter('pair', svtypes.Array[svtypes.Int, 2]),
        parameter('readonly', svtypes.Int, 'const ref'),
    ), None, None, 'task', True, False, False,
        ref_receiver_id='_svx__ref_source', ref_native_receiver='projection::Driver')
    target = replace(source, canonical_id='sv://projection/Driver#target', name='target',
                     parameters=(parameter('value', svtypes.Int),), ref_receiver_id='_svx__ref_target')
    return replace(source, ref_native_methods=(target,)), target


def renamed_source(source):
    return replace(source, canonical_id='sv://projection/Driver#renamed', name='renamed',
        parameters=tuple(replace(parameter, name='other_' + parameter.name)
                         for parameter in source.parameters))


def test_uniform_complete_name_profiles_skip_name_erasure_without_losing_accessors():
    from svx.ref_generation import prepare_ref_accessors, route_cache
    from svx.ref_roots import _root_source_prototype
    source, target = methods()
    with ref_route_scope():
        prepare_ref_accessors(iter((source,)), targets=(target,))
        assert route_cache('root_name_variance') is False
        assert _root_source_prototype(source.parameters) is None
        assert route_cache('root_prototypes') == {}
        assert route_cache('accessor_profiles') is not None


@pytest.mark.parametrize('where', ['source', 'target'])
def test_name_profile_includes_both_source_and_target_prototypes(where):
    from svx.ref_generation import prepare_ref_accessors, route_cache
    source, target = methods()
    sources, targets = (source,), (target,)
    if where == 'source':
        sources += (renamed_source(source),)
    else:
        targets += (replace(target, parameters=(replace(target.parameters[0], name='different'),)),)
    with ref_route_scope():
        prepare_ref_accessors(sources, targets=targets)
        assert route_cache('root_name_variance') is True


def test_missing_target_inventory_keeps_general_name_normalization():
    from svx.ref_generation import prepare_ref_accessors, route_cache
    source, _ = methods()
    with ref_route_scope():
        prepare_ref_accessors((source,))
        assert route_cache('root_name_variance') is True


def test_root_route_shares_fixed_geometry_without_changing_actual_names_or_positions():
    source, target = methods()
    other = renamed_source(source)
    with ref_route_scope():
        assert root_call_name(source, target) == root_call_name(other, target)
        first = root_calls(source, tuple(parameter.name for parameter in source.parameters))[1]
        second = root_calls(other, tuple(parameter.name for parameter in other.parameters))[1]
        assert first[1] == second[1]
        assert first[2] == ('pair',)
        assert second[2] == ('other_pair',)
        first_body = emit_root_call(source, target)
        assert first_body
        assert not emit_root_call(other, target)
    assert source.parameters[1].name == 'pair'
    assert other.parameters[1].name == 'other_pair'


def test_root_formal_plan_reuses_complete_prototypes_without_source_or_target_names(monkeypatch):
    from svx import ref_roots
    source, target = methods()
    other = renamed_source(source)
    renamed_target = replace(target, parameters=tuple(replace(item, name='target_' + item.name)
                                                     for item in target.parameters))

    def unnecessary(*args, **kwargs):
        pytest.fail('equivalent native prototypes should reuse the completed formal plan')

    with ref_route_scope():
        expected = root_formal_indices(source, target)
        assert expected == (1,)
        monkeypatch.setattr(ref_roots, 'fixed_member_actuals', unnecessary)
        assert root_formal_indices(other, renamed_target) == expected


@pytest.mark.parametrize('change', ['position', 'const', 'bounds', 'static'])
def test_root_route_name_normalization_preserves_semantic_source_differences(change):
    source, target = methods()
    other = renamed_source(source)
    if change == 'position':
        other = replace(other, parameters=(other.parameters[1], other.parameters[0], other.parameters[2]))
    elif change == 'const':
        other = replace(other, parameters=(other.parameters[0],
            replace(other.parameters[1], direction='const ref'), other.parameters[2]))
    elif change == 'bounds':
        other = replace(other, parameters=(other.parameters[0],
            parameter('other_pair', svtypes.Array[svtypes.Int, 3]), other.parameters[2]))
    else:
        other = replace(other, is_static=True)
    with ref_route_scope():
        assert root_call_name(source, target) != root_call_name(other, target)


@pytest.mark.parametrize('native', ['type(pair)', 'struct { int value; }'])
def test_root_route_name_normalization_keeps_dependent_or_fresh_source_names(native):
    source, target = methods()
    item = source.parameters[1]
    source = replace(source, parameters=(source.parameters[0], replace(item,
        type_binding=replace(item.type_binding, sv=native)), source.parameters[2]))
    other = renamed_source(source)
    with ref_route_scope():
        assert root_call_name(source, target) != root_call_name(other, target)


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_native_root_targets_share_only_after_all_actuals_are_selected(timing):
    from svx.generated_names import sv_name_scope
    from svx.ref_generation import route_cache

    source, target = methods()
    target = replace(target, timing=timing)
    other = replace(source, name='other', canonical_id='sv://projection/Driver#other',
                    parameters=(source.parameters[0], parameter('pair', svtypes.Array[svtypes.Int, 3]),
                                source.parameters[2]))
    with sv_name_scope(), ref_route_scope():
        first = '\n'.join(emit_root_call(source, target))
        second = '\n'.join(emit_root_call(other, target))
        assert len(route_cache('root_targets')) == 1
        shared = next(iter(route_cache('root_targets').values()))
    assert first.count('_svx__target = _svx__ref_lookup_receiver(') == 1
    assert '_svx__target = _svx__ref_lookup_receiver(' not in second
    assert shared + '(' in first and shared + '(' in second
    assert 'ref int _svx__selected_0' in first
    assert '_svx__root_1' in first and '_svx__root_1' in second
    assert ' < 2' in first and ' < 3' in second
    assert 'local_slot.value' in first and 'local_slot.value' in second


def test_native_root_target_sharing_keeps_static_and_instance_contexts_distinct():
    from svx.generated_names import sv_name_scope
    from svx.ref_generation import route_cache

    source, target = methods()
    other = replace(source, is_static=True, name='other', canonical_id='sv://projection/Driver#other')
    with sv_name_scope(), ref_route_scope():
        first = '\n'.join(emit_root_call(source, target))
        second = '\n'.join(emit_root_call(other, target))
        assert len(route_cache('root_targets')) == 2
        assert len(set(route_cache('root_targets').values())) == 2
    assert '    task _svx__root_target_target(' in first
    assert '    static task _svx__root_target_target_2(' in second


@pytest.mark.parametrize('native', ['type(owner.value)', 'enum { IDLE, BUSY }'])
def test_native_root_target_dependent_and_fresh_types_keep_original_definitions(native):
    from svx.generated_names import sv_name_scope
    from svx.ref_generation import route_cache

    source, target = methods()
    original = target.parameters[0]
    target = replace(target, parameters=(replace(original,
        type_binding=replace(original.type_binding, sv=native)),))
    other = replace(source, name='other', canonical_id='sv://projection/Driver#other',
                    parameters=(source.parameters[0], parameter('pair', svtypes.Array[svtypes.Int, 3]),
                                source.parameters[2]))
    with sv_name_scope(), ref_route_scope():
        first = '\n'.join(emit_root_call(source, target))
        second = '\n'.join(emit_root_call(other, target))
        assert not route_cache('root_targets')
    assert first.count('_svx__target = _svx__ref_lookup_receiver(') == 1
    assert second.count('_svx__target = _svx__ref_lookup_receiver(') == 1


def test_fixed_subslot_retains_its_original_source_index_and_selector(monkeypatch):
    from svx import ref_roots
    source, target = methods()
    assert root_formal_indices(source, target) == (1,)
    text = '\n'.join(emit_root_call(source, target))
    assert re.search(r'ref [^,\n]+ _svx__root_1,', text)
    assert '_svx__root_0,' not in text and '_svx__root_2,' not in text
    assert re.search(r'\b3: begin\n.*?_svx__root_1\[', text, re.S)
    monkeypatch.setattr(ref_roots, 'root_formal_indices',
                        lambda method, target=None: tuple(range(len(method.parameters))))
    original = '\n'.join(emit_root_call(source, target))
    decoder = lambda value: value[value.index('      int selectors[$];'):value.rindex('      ok = 1;')]
    assert decoder(text) == decoder(original)
    assert re.findall(r'^        \d+:', text, re.M) == re.findall(r'^        \d+:', original, re.M)


def test_const_ref_can_keep_readonly_source_but_mutable_ref_cannot():
    source, target = methods()
    assert root_formal_indices(source, target) == (1,)
    readonly = replace(target, parameters=(replace(target.parameters[0], direction='const ref'),))
    assert root_formal_indices(source, readonly) == (1, 2)
    assert root_formal_indices(source) == (0, 1, 2)
    mixed = replace(source, parameters=(
        replace(source.parameters[2], name='input_value', direction='input'),
        source.parameters[0],
        replace(source.parameters[2], name='output_value', direction='output'),
        source.parameters[1],
    ))
    assert root_formal_indices(mixed, target) == (1,)
    assert root_calls(mixed, ('queue_actual', 'array_actual'))[1][2] == ('array_actual',)


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_internal_stages_drop_roots_only_after_the_last_possible_use(timing):
    source, _ = methods()
    source = replace(source, timing=timing, parameters=(
        parameter('value', svtypes.Bit[8]), parameter('amount', svtypes.Int, 'const ref')))
    text = '\n'.join(emit_root_call(source))
    name = root_call_name(source)
    headers = [re.search(rf'\b{name}_{depth}\(([^\n]*)\);', text)[1] for depth in range(3)]
    assert '_svx__root_0' in headers[0] and '_svx__root_1' in headers[0]
    assert '_svx__root_0' not in headers[1] and '_svx__root_1' in headers[1]
    assert '_svx__root_' not in headers[2]
    assert 'ref bit [7:0] _svx__selected_0' in headers[2]
    assert 'const ref int _svx__selected_1' in headers[2]
    entry = re.search(rf'\b{name}\(([^\n]*)', text)[1]
    assert '_svx__root_0' in entry and '_svx__root_1' in entry


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_same_typed_roots_remain_available_for_later_alias_selection(timing):
    source, _ = methods()
    source = replace(source, timing=timing, parameters=(
        parameter('left', svtypes.Int), parameter('right', svtypes.Int)))
    text = '\n'.join(emit_root_call(source))
    name = root_call_name(source)
    middle = re.search(rf'\b{name}_1\(([^\n]*)\);', text)[1]
    assert '_svx__root_0' in middle and '_svx__root_1' in middle
    leaf = re.search(rf'\b{name}_2\(([^\n]*)\);', text)[1]
    assert '_svx__root_' not in leaf
    assert '_svx__selected_0' in leaf and '_svx__selected_1' in leaf


def test_zero_formals_keep_external_slots_fields_and_original_wire_rank():
    source, target = methods()
    target = replace(target, parameters=(parameter('value', svtypes.String),))
    source = replace(source, ref_native_methods=(target,))
    assert root_formal_indices(source, target) == ()
    text = '\n'.join(emit_root_call(source, target))
    assert '(, ' not in text
    assert '_svx__ref_slot_store::slots.exists' in text
    assert 'local_ids[local_index] == -1' in text
    assert 'selectors.size() != 2' in text
    calls = root_calls(source, ('original0', 'original1', 'original2'))
    assert calls[0][2] == ('original0', 'original1', 'original2')
    assert calls[1][2] == ()


def test_different_unused_types_share_only_when_selector_geometry_matches():
    source, target = methods()
    other = replace(source, name='other', canonical_id='sv://projection/Driver#other',
                    parameters=(parameter('unused', svtypes.Queue[svtypes.Int]), *source.parameters[1:]))
    shifted = replace(other, parameters=(parameter('unused', svtypes.Array[svtypes.String, 2]),
                                         *source.parameters[1:]))
    with ref_route_scope():
        assert root_call_name(source, target) == root_call_name(other, target)
        assert root_call_name(source, target) != root_call_name(shifted, target)
        assert emit_root_call(source, target)
        assert emit_root_call(other, target) == []
        assert emit_root_call(shifted, target)


def test_untyped_legacy_route_retains_every_source_formal():
    source, target = methods()
    assert root_formal_indices(source, replace(target, ref_receiver_id=None)) == (0, 1, 2)


def test_typed_own_and_foreign_helpers_have_identical_bodies_and_share_one_family():
    source, _ = methods()
    source = replace(source, ref_native_receiver=None)
    foreign = replace(source, ref_native_receiver='projection::Driver')
    own_name = root_call_name(source)
    foreign_name = root_call_name(source, foreign)
    own = '\n'.join(emit_root_call(source)).replace(own_name, 'ROOT')
    other = '\n'.join(emit_root_call(source, foreign)).replace(foreign_name, 'ROOT')
    assert own == other
    with ref_route_scope():
        assert root_call_name(source) == root_call_name(source, foreign)
        assert emit_root_call(source)
        assert emit_root_call(source, foreign) == []


@pytest.mark.parametrize('change', ['direction', 'timing'])
def test_typed_receiver_family_keeps_the_complete_target_ref_prototype(change):
    source, target = methods()
    source = replace(source, parameters=(parameter('value', svtypes.Int),), ref_native_fields=())
    other_source = replace(source, name='other', canonical_id='sv://projection/Driver#other')
    if change == 'direction':
        other_target = replace(target, parameters=(replace(target.parameters[0], direction='const ref'),))
    else:
        other_target = replace(target, timing='function')
        target = replace(target, timing='task')
    with ref_route_scope():
        assert root_formal_indices(source, target) == root_formal_indices(other_source, other_target)
        assert root_call_name(source, target) != root_call_name(other_source, other_target)
        assert emit_root_call(source, target)
        assert emit_root_call(other_source, other_target)


def test_shared_route_hit_does_not_repeat_target_index_lookup():
    class Targets(tuple):
        iterations = 0

        def __iter__(self):
            self.iterations += 1
            return super().__iter__()

    source, target = methods()
    targets = Targets((target,))
    source = replace(source, ref_native_methods=targets)
    with ref_route_scope():
        first = root_call_name(source, target)
        assert root_call_name(source, target) == first
        assert targets.iterations == 1


def count_parameter_hashes(monkeypatch):
    calls = []
    original = Parameter.__hash__

    def hashed(value):
        calls.append(value)
        return original(value)

    monkeypatch.setattr(Parameter, '__hash__', hashed)
    return calls


@pytest.mark.parametrize('with_fields', [False, True])
def test_fixed_member_identity_index_preserves_structural_sharing(monkeypatch, with_fields):
    from svx.ref_roots import fixed_member_actuals
    source, _ = methods()
    if with_fields:
        value = source.parameters[1]
        field = Field('items', value.type_binding, ref_layout_json=value.ref_layout_json)
        source = replace(source, ref_native_fields=(('sv://projection/Driver.items', field),))
    clone = replace(source, parameters=tuple(replace(p) for p in source.parameters))
    calls = count_parameter_hashes(monkeypatch)
    with ref_route_scope():
        first = fixed_member_actuals(source)
        count = len(calls)
        assert count > 0
        assert fixed_member_actuals(source) is first
        assert len(calls) == count
        assert fixed_member_actuals(clone) is first
        assert len(calls) > count
        count = len(calls)
        assert fixed_member_actuals(clone) is first
        assert len(calls) == count


def test_formal_identity_index_preserves_equal_distinct_prototypes(monkeypatch):
    source, target = methods()
    clone = replace(source, parameters=tuple(replace(p) for p in source.parameters))
    other_target = replace(target, parameters=tuple(replace(p) for p in target.parameters))
    calls = count_parameter_hashes(monkeypatch)
    with ref_route_scope():
        first = root_formal_indices(source, target)
        count = len(calls)
        assert first == (1,) and count > 0
        assert root_formal_indices(source, target) is first
        assert len(calls) == count
        assert root_formal_indices(clone, other_target) is first
        assert len(calls) > count
        count = len(calls)
        assert root_formal_indices(clone, other_target) is first
        assert len(calls) == count


def test_route_name_identity_index_does_not_replace_structural_sharing(monkeypatch):
    source, target = methods()
    clone = replace(source, name='alias', canonical_id='sv://projection/Driver#alias',
                    parameters=tuple(replace(p) for p in source.parameters))
    calls = count_parameter_hashes(monkeypatch)
    with ref_route_scope():
        first = root_call_name(source, target)
        count = len(calls)
        assert count > 0
        assert root_call_name(source, target) == first
        assert len(calls) == count
        assert root_call_name(clone, target) == first
        count = len(calls)
        assert root_call_name(clone, target) == first
        assert len(calls) == count
        assert root_call_name(source, source) == root_call_name(source)


def test_route_identity_index_retains_owners_only_until_scope_exit():
    import gc
    import weakref
    from svx.ref_generation import route_cache
    source, target = methods()
    reference = weakref.ref(source)
    with ref_route_scope():
        root_call_name(source, target)
        del source
        gc.collect()
        assert reference() is not None
    gc.collect()
    assert route_cache('root_names') is None
    assert reference() is None


@pytest.mark.parametrize('mutable', ['source', 'target'])
def test_mutable_parameter_sequences_bypass_route_identity_index(monkeypatch, mutable):
    from svx import ref_roots
    from svx.ref_generation import route_cache
    source, target = methods()
    if mutable == 'source':
        source = replace(source, parameters=list(source.parameters))
    else:
        target = replace(target, parameters=list(target.parameters))
    original = ref_roots.fixed_member_actuals
    calls = []

    def fixed(*args, **kwargs):
        calls.append(args[0])
        return original(*args, **kwargs)

    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', fixed)
    with ref_route_scope():
        root_call_name(source, target)
        count = len(calls)
        root_call_name(source, target)
        assert len(calls) > count
        assert route_cache('root_names') == {}
        if mutable == 'source':
            source.parameters[:] = [source.parameters[0]]
        else:
            target.parameters[:] = [parameter('value', svtypes.String)]
        assert root_formal_indices(source, target) == ()


def test_unhashable_prototype_does_not_enter_identity_indices():
    from svx.ref_generation import route_cache
    source, target = methods()
    value = source.parameters[1]
    source = replace(source, parameters=(source.parameters[0], replace(value,
        type_binding=replace(value.type_binding, python_args=([],))), source.parameters[2]))
    with ref_route_scope():
        assert root_formal_indices(source, target) == (1,)
        assert root_call_name(source, target) == root_call_name(source, target)
        assert route_cache('roots') == {}
        assert route_cache('root_names') == {}
        assert route_cache('root_formals') == {}
        assert route_cache('fixed_members') == {}


def test_receiver_capability_is_reused_only_for_the_same_immutable_method(monkeypatch):
    from svx import ref_roots
    source, _ = methods()
    original = ref_roots.has_native_self
    calls = []

    def native_self(method):
        calls.append(method)
        return original(method)

    monkeypatch.setattr(ref_roots, 'has_native_self', native_self)
    with ref_route_scope():
        assert receiver_capability(source)
        assert receiver_capability(source)
        assert len(calls) == 1
        assert not receiver_capability(replace(source, ref_receiver_id=None))
        assert len(calls) == 2
    assert receiver_capability(source)
    assert len(calls) == 3


def test_identical_ref_prototype_does_not_query_projection_geometry(monkeypatch):
    from svx import ref_roots
    source, target = methods()
    target = replace(target, parameters=source.parameters)

    def forbidden(*args, **kwargs):
        raise AssertionError('identical Ref prototypes already retain every formal')

    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', forbidden)
    assert root_formal_indices(source, target) == (0, 1, 2)


def test_ref_parameter_tuple_reuse_is_scoped_and_mutable_sequences_are_not_cached():
    from svx.ref_roots import _ref_parameters
    source, _ = methods()
    with ref_route_scope():
        first = _ref_parameters(source)
        assert _ref_parameters(source) is first
        changed = replace(source, parameters=(replace(source.parameters[0], direction='input'),
                                              *source.parameters[1:]))
        assert len(_ref_parameters(changed)) == 2
        mutable = replace(source, parameters=list(source.parameters))
        assert len(_ref_parameters(mutable)) == 3
        mutable.parameters[0] = replace(mutable.parameters[0], direction='input')
        assert len(_ref_parameters(mutable)) == 2
    assert _ref_parameters(source) == first
    assert _ref_parameters(source) is not first


@pytest.mark.parametrize('timing', ['task', 'function'])
def test_lease_target_body_is_shared_without_source_formals_or_extra_dispatch(timing):
    from svx.ref_root_leases import emit_root_lease_call
    source, target = methods()
    target = replace(target, timing=timing)
    source = replace(source, timing=timing, ref_native_candidates=(target,))
    held = parameter('held', svtypes.Int)

    def emit(method, value, name):
        from svx.inheritance import _codec_from_spec
        from svx.ref_roots import native_layout_member
        member = native_layout_member(value, json.loads(value.ref_layout_json),
                                      _codec_from_spec(value.type_binding.runtime_spec()))
        return '\n'.join(emit_root_lease_call(
            method, member, f'ref {value.type_binding.sv} _svx__held', name).lines)

    with ref_route_scope():
        first = emit(source, held, 'first')
        second = emit(replace(source, name='other', canonical_id='sv://projection/Driver#other'),
                      parameter('held', svtypes.String), 'second')
    definition = rf'    {"task" if timing == "task" else "function void"} (\w+)\(input _svx__ref_native_call invocation, [^\n]+\);\n(.*?)    end{timing}'
    leaves = re.findall(definition, first + '\n' + second, re.S)
    assert len(leaves) == 1
    name, body = leaves[0]
    assert name.startswith('_svx__ref_lease_target_')
    assert all(value not in body for value in ('_svx__held', '_svx__source_', '_svx__root_context'))
    assert 'receiver._svx__' in body
    assert f'{name}(invocation,' in first and f'{name}(invocation,' in second
    assert 'case (invocation.ref_ids[0])' in first and 'case (invocation.ref_ids[0])' in second
    standalone = emit(source, held, 'standalone')
    assert re.findall(definition, standalone, re.S)[0][1] == body
    with ref_route_scope():
        assert emit(source, held, 'first') == first


def test_lease_target_sharing_preserves_static_activation_boundary():
    from svx.ref_root_leases import emit_root_lease_call
    source, target = methods()
    source = replace(source, ref_native_candidates=(target,))
    from svx.ref_roots import native_layout_member
    value = parameter('held', svtypes.Int)
    held = native_layout_member(value, json.loads(value.ref_layout_json), svtypes.Int())
    with ref_route_scope():
        first = '\n'.join(emit_root_lease_call(source, held, 'ref int _svx__held', 'first').lines)
        static = '\n'.join(emit_root_lease_call(replace(source, is_static=True), held,
                                              'ref int _svx__held', 'static_route').lines)
    assert re.search(r'^    task \w+\(input _svx__ref_native_call invocation,', first, re.M)
    assert re.search(r'^    static task \w+\(input _svx__ref_native_call invocation,', static, re.M)


@pytest.mark.parametrize('first_timing', ['task', 'function'])
@pytest.mark.parametrize('static', [False, True])
def test_function_target_leaf_is_shared_by_task_and_function_sources(first_timing, static):
    source, target = methods()
    target = replace(target, timing='function')
    source = replace(source, timing=first_timing, is_static=static, ref_native_candidates=(target,))
    other = replace(source, timing='task' if first_timing == 'function' else 'function')
    with ref_route_scope():
        first = lease_entry(source, svtypes.Int, 'first')
        second = lease_entry(other, svtypes.Int, 'second')
    qualifier = 'static ' if static else ''
    leaves = re.findall(r'^    ' + qualifier + r'function void (\w+)\(input _svx__ref_native_call invocation,',
                        '\n'.join((*first.lines, *second.lines)), re.M)
    assert len(leaves) == 1
    assert leaves[0] + '(invocation,' in '\n'.join(first.lines)
    route = re.escape(json.dumps(target.canonical_id)) + r': (\w+)\('
    first_route = re.search(route, '\n'.join(first.lines))[1]
    second_route = re.search(route, '\n'.join(second.lines))[1]
    assert first_route == second_route
    assert len(re.findall(r'^    ' + qualifier + r'function void ' + first_route + r'\(',
                          '\n'.join((*first.lines, *second.lines)), re.M)) == 1
    first_kind = 'task' if first_timing == 'task' else 'function void'
    second_kind = 'function void' if first_timing == 'task' else 'task'
    assert first.lines[0].startswith(f'    {qualifier}{first_kind} {first.name}(')
    assert second.lines[0].startswith(f'    {qualifier}{second_kind} {second.name}(')
    assert 'task ' + leaves[0] + '(' not in '\n'.join((*first.lines, *second.lines))


@pytest.mark.parametrize('native', ['type(owner.value)', 'enum { IDLE, BUSY }'])
def test_open_target_prototypes_keep_the_original_leaf_context(monkeypatch, native):
    from svx import ref_roots
    source, target = methods()
    target = replace(target, timing='function')
    source = replace(source, ref_native_candidates=(target,))
    monkeypatch.setattr(ref_roots, 'receiver_types', lambda method: (native,))
    with ref_route_scope():
        first = lease_entry(source, svtypes.Int, 'task_source')
        second = lease_entry(replace(source, timing='function'), svtypes.Int, 'function_source')
    assert re.search(r'^    task \w+\(input _svx__ref_native_call invocation,', '\n'.join(first.lines), re.M)
    assert re.search(r'^    function void \w+\(input _svx__ref_native_call invocation,', '\n'.join(second.lines), re.M)


@pytest.mark.parametrize('timing', ['task', 'function'])
def test_matching_call_contexts_do_not_plan_function_leaf_eligibility(monkeypatch, timing):
    from svx import ref_root_leases
    source, target = methods()
    target = replace(target, timing=timing)
    source = replace(source, timing=timing, ref_native_candidates=(target,))

    def unexpected(types):
        raise AssertionError('matching contexts have no function-context conversion to plan')

    monkeypatch.setattr(ref_root_leases, '_closed_function_signature', unexpected)
    with ref_route_scope():
        entry = lease_entry(source, svtypes.Int, 'task')
    kind = 'task' if timing == 'task' else 'function void'
    assert re.search(r'^    ' + kind + r' \w+\(input _svx__ref_native_call invocation,', '\n'.join(entry.lines), re.M)


def test_closed_function_signature_is_a_reused_pure_text_fact(monkeypatch):
    from svx import ref_root_leases
    fact = ref_root_leases._closed_function_signature
    fact.cache_clear()
    original = ref_root_leases.re.search
    calls = []

    def observed(pattern, value):
        calls.append(value)
        return original(pattern, value)

    monkeypatch.setattr(ref_root_leases.re, 'search', observed)
    signature = ('int', 'pkg::state_t')
    assert fact(signature) and fact(tuple(list(signature)))
    assert calls == list(signature)


def test_task_target_binding_chain_is_never_entered_from_a_function():
    source, target = methods()
    source = replace(source, ref_native_candidates=(target,))
    with ref_route_scope():
        task_entry = lease_entry(source, svtypes.Int, 'task_source')
        function_entry = lease_entry(replace(source, timing='function'), svtypes.Int, 'function_source')
    assert re.search(r'^    task _svx__ref_lease_select_target_0\(', '\n'.join(task_entry.lines), re.M)
    assert '_svx__ref_lease_select_' not in '\n'.join(function_entry.lines)
    assert json.dumps(target.canonical_id) not in '\n'.join(function_entry.lines)


def lease_entry(source, declaration, name, **kwargs):
    from svx.ref_root_leases import emit_root_lease_call
    from svx.ref_roots import native_layout_member
    held = parameter('held', declaration)
    native = native_layout_member(held, json.loads(held.ref_layout_json), declaration())
    return emit_root_lease_call(source, native, f'ref {native.sv} _svx__held', name, **kwargs)


def lease_text(source, declaration, name):
    return '\n'.join(lease_entry(source, declaration, name).lines)


@pytest.mark.parametrize('timing', ['task', 'function'])
def test_lease_suffix_stages_share_only_the_actuals_used_by_the_remaining_call(timing):
    from svx.generated_names import sv_name_scope
    source, target = methods()
    target = replace(target, timing=timing, parameters=(parameter('text', svtypes.String),
        parameter('amount', svtypes.Int, 'const ref')))
    source = replace(source, timing=timing, ref_native_candidates=(target,))
    other = replace(source, canonical_id='sv://projection/Driver#other', name='other',
                    parameters=(parameter('unused', svtypes.Queue[svtypes.Bit[8]]), *source.parameters[1:]))
    with sv_name_scope(), ref_route_scope():
        first = lease_text(source, svtypes.Bit[8], 'first')
        second = lease_text(other, svtypes.Bit[16], 'second')
    pattern = r'^    (?:task|function void) (_svx__ref_lease_select_target_1\w*)\(([^\n]*)\);\n(.*?)^    end(?:task|function)'
    stages = re.findall(pattern, first + '\n' + second, re.M | re.S)
    assert len(stages) == 1
    name, formals, body = stages[0]
    assert '_svx__source_1' in formals and '_svx__source_2' in formals
    assert all(value not in formals for value in ('_svx__held', '_svx__source_0', '_svx__root_context'))
    assert '_svx__actual_0' in formals
    assert '-3: begin' in body and '-4: begin' in body
    assert '-2: begin' not in body
    assert f'{name}(_svx__source_1, _svx__source_2, invocation, ' in first
    assert f'{name}(_svx__source_1, _svx__source_2, invocation, ' in second
    assert 'case (invocation.ref_ids[0])' in first and 'case (invocation.ref_ids[0])' in second


def test_lease_stage_without_original_actuals_still_accepts_external_slots_and_fields():
    from svx.generated_names import sv_name_scope
    source, target = methods()
    source = replace(source, parameters=(parameter('texts', svtypes.Queue[svtypes.String]),),
                     ref_native_candidates=(target,))
    with sv_name_scope(), ref_route_scope():
        text = lease_text(source, svtypes.Bit[8], 'empty')
    stage = re.search(r'^    task (_svx__ref_lease_select_target_0\w*)\(([^\n]*)\);\n(.*?)^    endtask',
                      text, re.M | re.S)
    assert stage is not None and stage[2] == 'input _svx__ref_native_call invocation'
    assert f'{stage[1]}(invocation);' in text
    assert '_svx__ref_slot_store::slots.exists' in stage[3]
    assert 'invocation.ref_ids[0] == -1' in stage[3]
    assert 'incompatible captured/root Ref selector' in stage[3]
    assert 'wrong captured/root Ref argument count' in stage[3]


@pytest.mark.parametrize('timing', ['task', 'function'])
@pytest.mark.parametrize('count', [1, 2, 4])
def test_native_lease_chain_checks_argument_count_once_before_selection(timing, count):
    source, target = methods()
    target = replace(target, timing=timing, parameters=tuple(
        parameter(f'value{index}', svtypes.Int, 'const ref' if index == count - 1 else 'ref')
        for index in range(count)))
    source = replace(source, timing=timing, ref_native_candidates=(target,))
    with ref_route_scope():
        text = lease_text(source, svtypes.Int, 'counted')
    assert text.count('wrong captured/root Ref argument count') == 1
    entry = re.search(r'\b(?:task|function void) _svx__ref_lease_select_target_0\([^\n]*\);\n(.*?)end(?:task|function)',
                      text, re.S)
    assert entry is not None
    assert entry[1].index(f'invocation.ref_ids.size() != {count}') < entry[1].index('invocation.ref_ids[0]')
    for index in range(count):
        assert f'invocation.ref_ids[{index}] > 0' in text
    assert text.count('incompatible or retired native Ref slot') == count


@pytest.mark.parametrize('direction,retained', [('ref', True), ('const ref', False)])
def test_lease_moving_root_keeps_original_negative_selector_and_diagnostics(direction, retained):
    from svx.generated_names import sv_name_scope
    source, target = methods()
    source = replace(source, parameters=(parameter('unrelated', svtypes.Queue[svtypes.String]),
        parameter('words', svtypes.Queue[svtypes.Int], direction)), ref_native_candidates=(target,))
    with sv_name_scope(), ref_route_scope():
        text = lease_text(source, svtypes.Bit[16], 'moving')
    stage = re.search(r'^    task _svx__ref_lease_select_target_0\w*\(([^\n]*)\);\n(.*?)^    endtask',
                      text, re.M | re.S)
    assert stage is not None
    assert ('_svx__source_1' in stage[1]) is retained
    assert ('_svx__root_context' in stage[1]) is retained
    assert '-2: begin' not in stage[2]
    assert ('-3: begin' in stage[2]) is retained
    assert ('.words -> sv://projection/Driver#target.value:' in stage[2]) is retained


def test_shared_lease_stages_do_not_erase_source_member_diagnostics():
    from svx.generated_names import sv_name_scope
    source, target = methods()
    source = replace(source, parameters=(parameter('words', svtypes.Queue[svtypes.Int]),),
                     ref_native_candidates=(target,))
    other = replace(source, name='other', canonical_id='sv://projection/Driver#other',
                    parameters=(replace(source.parameters[0], name='renamed'),))
    with sv_name_scope(), ref_route_scope():
        first_entry = lease_entry(source, svtypes.Bit[8], 'first')
        second_entry = lease_entry(other, svtypes.Bit[8], 'second')
    first, second = '\n'.join(first_entry.lines), '\n'.join(second_entry.lines)
    assert '.words -> sv://projection/Driver#target.value:' in first
    assert '.renamed -> sv://projection/Driver#target.value:' in second
    pattern = r'^    task (_svx__ref_lease_select_target_0\w*)\('
    assert re.findall(pattern, first, re.M) != re.findall(pattern, second, re.M)
    assert first_entry.context == '"sv://projection/Driver#source"'
    assert second_entry.context == '"sv://projection/Driver#other"'
    assert '{_svx__root_context, ' in first and '{_svx__root_context, ' in second


@pytest.mark.parametrize('timing', ['task', 'function'])
@pytest.mark.parametrize('static', [False, True])
def test_shared_lease_entry_returns_direct_call_and_caller_context(timing, static):
    from svx.generated_names import sv_name_scope
    source, target = methods()
    target = replace(target, timing=timing)
    source = replace(source, timing=timing, is_static=static,
                     parameters=(parameter('words', svtypes.Queue[svtypes.Int]),), ref_native_candidates=(target,))
    other = replace(source, name='other', canonical_id='sv://projection/Driver#other')
    with sv_name_scope(), ref_route_scope():
        first = lease_entry(source, svtypes.Int, 'first_wrapper')
        second = lease_entry(other, svtypes.Int, 'second_wrapper')
        dynamic = lease_entry(other, svtypes.Int, 'dynamic_wrapper', source_context='caller_context')
    assert first.lines and not second.lines and not dynamic.lines
    assert first.name == second.name == dynamic.name
    assert first.context == json.dumps(source.canonical_id)
    assert second.context == json.dumps(other.canonical_id)
    assert dynamic.context == 'caller_context'
    text = '\n'.join(first.lines)
    assert all(name not in text for name in ('first_wrapper', 'second_wrapper', 'dynamic_wrapper'))
    qualifier = 'static ' if static else ''
    kind = 'task' if timing == 'task' else 'function void'
    assert f'    {qualifier}{kind} {first.name}(' in text
    assert 'input string _svx__root_context' in text


@pytest.mark.parametrize('context', [None, 'caller_context'])
def test_unshared_lease_entry_preserves_its_exact_context_formal(context):
    source, target = methods()
    source = replace(source, parameters=(parameter('words', svtypes.Queue[svtypes.Int]),),
                     ref_native_candidates=(target,))
    entry = lease_entry(source, svtypes.Int, 'direct', source_context=context)
    assert entry.name == 'direct' and entry.context == context
    signature = entry.lines[0]
    assert ('input string caller_context' in signature) is (context is not None)


def test_closed_lease_entry_drops_unused_context_and_root_actuals():
    source, target = methods()
    source = replace(source, ref_native_candidates=(target,))
    entry = lease_entry(source, svtypes.Int, 'direct', source_context='caller_context')
    assert entry.context is None and entry.root_indices == (-1, 1)
    assert '_svx__source_0' not in entry.lines[0] and 'caller_context' not in entry.lines[0]
    assert entry.invoke('held', ('unused', 'active'), 'invocation') == 'direct(held, active, invocation)'


@pytest.mark.parametrize('timing', ['task', 'function'])
@pytest.mark.parametrize('static', [False, True])
def test_complete_lease_dispatch_reuses_definition_after_dead_held_removal(timing, static):
    from svx.generated_names import sv_name_scope
    source, target = methods()
    target = replace(target, timing=timing)
    source = replace(source, timing=timing, is_static=static, ref_native_candidates=(target,))
    with sv_name_scope(), ref_route_scope():
        first = lease_entry(source, svtypes.Bit[8], 'byte_holder')
        second = lease_entry(source, svtypes.String, 'string_holder')
    assert first.lines and not second.lines
    assert first.name == second.name and first.root_indices == second.root_indices == (1,)
    assert first.context is None and second.context is None
    assert second.invoke('ignored', ('unused', 'pair', 'readonly'), 'request') == first.name + '(pair, request)'


def test_complete_dispatch_reuse_is_scoped_to_its_generated_owner():
    from svx.generated_names import sv_name_scope
    source, target = methods()
    source = replace(source, ref_native_candidates=(target,))
    with sv_name_scope():
        with ref_route_scope():
            first = lease_entry(source, svtypes.Bit[8], 'first')
        with ref_route_scope():
            second = lease_entry(source, svtypes.String, 'second')
    assert first.lines and second.lines and first.name != second.name


@pytest.mark.parametrize('timing', ['task', 'function'])
def test_static_selector_plan_reuses_before_rendering_a_stage(monkeypatch, timing):
    from svx import ref_generation
    from svx.generated_names import sv_name_scope
    source, target = methods()
    target = replace(target, timing=timing)
    source = replace(source, timing=timing, parameters=(source.parameters[1],),
                     ref_native_candidates=(target,))
    original = ref_generation.route_cache
    armed = False

    def checked(kind):
        assert not (armed and kind == 'lease_stages'), 'identical static plan rendered its body again'
        return original(kind)

    monkeypatch.setattr(ref_generation, 'route_cache', checked)
    with sv_name_scope(), ref_route_scope():
        first = lease_entry(source, svtypes.Bit[8], 'first')
        armed = True
        second = lease_entry(source, svtypes.String, 'second')
        assert len(original('lease_selectors')) == 1
    assert first.name == second.name and first.lines and not second.lines
    assert second.root_indices == (0,)


def test_static_selector_plan_preserves_fixed_array_bounds_and_const_permissions():
    from svx.generated_names import sv_name_scope
    from svx.ref_generation import route_cache
    source, target = methods()
    source = replace(source, parameters=(source.parameters[1],), ref_native_candidates=(target,))
    with sv_name_scope(), ref_route_scope():
        first = lease_entry(source, svtypes.Bit[8], 'two')
        larger = replace(source, parameters=(parameter('pair', svtypes.Array[svtypes.Int, 3]),))
        second = lease_entry(larger, svtypes.String, 'three')
        readonly = replace(source, parameters=(replace(source.parameters[0], direction='const ref'),))
        third = lease_entry(readonly, svtypes.Bit[16], 'readonly')
        assert len(route_cache('lease_selectors')) == 3
    assert len({first.name, second.name, third.name}) == 3
    assert 'path.path_index[0] < 2' in '\n'.join(first.lines)
    assert 'path.path_index[0] < 3' in '\n'.join(second.lines)
    assert third.root_indices == ()


def test_moving_roots_keep_the_full_selector_path():
    from svx.ref_generation import route_cache
    source, target = methods()
    source = replace(source, ref_native_candidates=(target,))
    with ref_route_scope():
        entry = lease_entry(source, svtypes.Int, 'moving')
        assert route_cache('lease_selectors') == {}
    assert entry.lines and entry.root_indices == (-1, 1)


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('count', [2, 4])
def test_uniform_targets_share_selection_but_keep_each_receiver_and_error(timing, count):
    from svx.generated_names import sv_name_scope

    source, target = methods()
    source = replace(source, timing=timing)
    targets = tuple(replace(target, timing=timing, name=f'target{i}',
                            canonical_id=f'sv://projection/Driver#target{i}',
                            ref_receiver_id=f'_svx__ref_target{i}') for i in range(count))
    source = replace(source, ref_native_candidates=targets)
    with sv_name_scope(), ref_route_scope():
        entry = lease_entry(source, svtypes.Int, 'group')
    text = '\n'.join(entry.lines)
    assert text.count('incompatible or retired native Ref slot') == 1
    assert text.count('incompatible captured/root receiver') == len(targets)
    for target in targets:
        assert f'"{target.canonical_id}": begin' in text
        assert f'receiver._svx__ref_call_{target.name}(' in text
    assert 'if (!invocation.ok) begin\n        case (invocation.method_id)' in text
    assert ': no compatible captured/root Ref entry' in text
    assert 'ref int _svx__actual_0' in text


@pytest.mark.parametrize('change', ['name', 'type', 'const', 'timing', 'duplicate'])
def test_uniform_group_requires_exact_native_prototype_and_unique_target(change):
    from svx.ref_root_leases import _uniform_target_group

    _, target = methods()
    targets = [replace(target, canonical_id=f'sv://projection/Driver#target{i}') for i in range(3)]
    assert _uniform_target_group(targets) == tuple(targets)
    item = targets[-1]
    if change == 'name':
        item = replace(item, parameters=(replace(item.parameters[0], name='other'),))
    elif change == 'type':
        item = replace(item, parameters=(parameter('value', svtypes.Bit[32]),))
    elif change == 'const':
        item = replace(item, parameters=(replace(item.parameters[0], direction='const ref'),))
    elif change == 'timing':
        item = replace(item, timing='function')
    else:
        item = targets[0]
    assert not _uniform_target_group([*targets[:-1], item])


def test_uniform_group_uses_complete_metadata_without_rendering_types(monkeypatch):
    from svx.ref_root_leases import _uniform_target_group
    from svx import ref_roots

    _, target = methods()
    targets = [replace(target, canonical_id=f'sv://projection/Driver#target{i}') for i in range(3)]

    def unexpected(*args):
        pytest.fail('complete Parameter equality already includes the native type and handle')

    monkeypatch.setattr(ref_roots, 'receiver_types', unexpected)
    assert _uniform_target_group(targets) == tuple(targets)
    targets[-1] = replace(targets[-1], parameters=(parameter('other', svtypes.Int),))
    assert not _uniform_target_group(targets)


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('capture_dispatch', [False, True])
def test_mixed_targets_share_each_exact_prototype(timing, capture_dispatch):
    from svx.generated_names import sv_name_scope
    from svx.ref_root_leases import emit_root_lease_call
    from svx.ref_roots import native_layout_member

    source, target = methods()
    targets = tuple(replace(target, timing=timing, name=f'target{i}',
                            canonical_id=f'sv://projection/Driver#target{i}',
                            ref_receiver_id=f'_svx__ref_target{i}',
                            parameters=(parameter('value', kind),))
                    for i, kind in enumerate((svtypes.Int, svtypes.Bit[8], svtypes.Int,
                                               svtypes.Bit[8], svtypes.String)))
    source = replace(source, timing=timing, ref_native_candidates=targets)
    held = parameter('held', svtypes.Int)
    native = native_layout_member(held, {'sv': 'int'}, svtypes.Int())
    with sv_name_scope(), ref_route_scope():
        entry = emit_root_lease_call(source, native, 'ref int _svx__held', 'mixed',
                                     capture_dispatch=capture_dispatch)
    text = '\n'.join(entry.lines)
    if entry.dispatcher is not None:
        text += '\n' + '\n'.join(entry.dispatcher.emit())
        assert len(entry.dispatcher.rows) == len(targets)
        helpers = {row.target: row.helper for row in entry.dispatcher.rows}
        assert helpers[targets[0].canonical_id] == helpers[targets[2].canonical_id]
        assert helpers[targets[1].canonical_id] == helpers[targets[3].canonical_id]
    # Two pairs and one singleton select their actuals only three times.
    assert text.count('incompatible or retired native Ref slot') == 3
    assert text.count('incompatible captured/root receiver') == len(targets)
    for target in targets:
        assert f'"{target.canonical_id}"' in text
        assert f'receiver._svx__ref_call_{target.name}(' in text
    assert ': no compatible captured/root Ref entry' in text


def test_mixed_groups_preserve_names_const_and_duplicate_target_semantics():
    from svx.ref_root_leases import _target_groups

    _, target = methods()
    first = replace(target, canonical_id='first')
    second = replace(target, canonical_id='second')
    renamed = replace(target, canonical_id='renamed',
                      parameters=(parameter('different', svtypes.Int),))
    readonly = replace(target, canonical_id='readonly',
                       parameters=(parameter('value', svtypes.Int, 'const ref'),))
    assert _target_groups([first, renamed, second, readonly]) == (
        (first, second), (renamed,), (readonly,))
    assert _target_groups([first, second, first]) == ((first,), (second,), (first,))


def test_candidate_groups_are_prepared_once_per_inventory_and_call_context(monkeypatch):
    from svx import ref_root_leases

    _, target = methods()
    function = replace(target, canonical_id='function', timing='function')
    task = replace(target, canonical_id='task', timing='task')
    targets = (function, task)
    original = ref_root_leases._target_groups
    calls = []

    def checked(candidates):
        calls.append(tuple(candidates))
        return original(candidates)

    monkeypatch.setattr(ref_root_leases, '_target_groups', checked)
    with ref_route_scope():
        for _ in range(3):
            assert ref_root_leases._candidate_groups(targets, function_only=False) == ((function,), (task,))
            assert ref_root_leases._candidate_groups(targets, function_only=True) == ((function,),)
    assert calls == [(function, task), (function,)]


def test_first_or_identical_dispatch_body_does_not_hash_the_rows(monkeypatch):
    from svx.generated_names import sv_name_scope
    from svx.ref_root_leases import _DispatchRow
    from svx.ref_generation import route_cache
    source, target = methods()
    targets = tuple(replace(target, name=f'target{i}', canonical_id=f'sv://projection/Driver#target{i}',
                            ref_receiver_id=f'_svx__ref_target{i}',
                            parameters=tuple(replace(p, name=f'{p.name}_{i}') for p in target.parameters))
                    for i in range(3))
    source = replace(source, ref_native_candidates=targets)

    def unexpected(self):
        raise AssertionError('unique or identical bodies must not hash the complete rows')

    monkeypatch.setattr(_DispatchRow, '__hash__', unexpected)
    with sv_name_scope(), ref_route_scope():
        first = lease_entry(source, svtypes.Bit[8], 'first', capture_dispatch=True)
        second = lease_entry(source, svtypes.String, 'second', capture_dispatch=True)
        buckets = tuple(route_cache('dispatch_bodies').values())
    assert first.dispatcher is not None and second.dispatcher is None
    assert first.name == second.name and not second.lines
    assert len(buckets) == 1 and buckets[0][2] is None


def test_same_prototype_keeps_distinct_dispatch_bodies_and_reuses_each():
    from svx.generated_names import sv_name_scope
    from svx.ref_generation import route_cache
    source, target = methods()
    targets = tuple(replace(target, name=f'target{i}', canonical_id=f'sv://projection/Driver#target{i}',
                            ref_receiver_id=f'_svx__ref_target{i}',
                            parameters=tuple(replace(p, name=f'{p.name}_{i}') for p in target.parameters))
                    for i in range(3))
    other_targets = tuple(replace(item, name=item.name + '_other', canonical_id=item.canonical_id + '_other',
                                  ref_receiver_id=item.ref_receiver_id + '_other') for item in targets)
    first_source = replace(source, ref_native_candidates=targets)
    other_source = replace(source, ref_native_candidates=other_targets)
    with sv_name_scope(), ref_route_scope():
        first = lease_entry(first_source, svtypes.Bit[8], 'first', capture_dispatch=True)
        other = lease_entry(other_source, svtypes.String, 'other', capture_dispatch=True)
        reused_other = lease_entry(other_source, svtypes.Bit[16], 'reuse_other', capture_dispatch=True)
        reused_first = lease_entry(first_source, svtypes.Bit[32], 'reuse_first', capture_dispatch=True)
        buckets = tuple(route_cache('dispatch_bodies').values())
    assert first.dispatcher is not None and other.dispatcher is not None
    assert first.name != other.name
    assert reused_other.name == other.name and not reused_other.lines
    assert reused_first.name == first.name and not reused_first.lines
    assert len(buckets) == 1 and len(buckets[0][2]) == 1


@pytest.mark.parametrize('declaration', ['ref type(owner.value) _svx__held',
                                       'ref enum { IDLE, BUSY } _svx__held'])
@pytest.mark.parametrize('target_timing', ['task', 'function'])
def test_open_or_nominal_lease_prototypes_are_not_pruned(declaration, target_timing):
    from svx.ref_root_leases import emit_root_lease_call
    from svx.ref_roots import native_layout_member
    source, target = methods()
    target = replace(target, timing=target_timing)
    source = replace(source, ref_native_candidates=(target,))
    parameter_value = parameter('held', svtypes.Bit[8])
    native = native_layout_member(parameter_value, {'sv': 'bit [7:0]'}, svtypes.Bit[8]())
    with ref_route_scope():
        entry = emit_root_lease_call(source, native, declaration, 'nominal', source_context='origin')
    assert entry.root_indices == (-1, 0, 1, 2) and entry.context == 'origin'
    assert declaration in entry.lines[0] and 'input string _svx__root_context' in entry.lines[0]
    assert re.search(r'^    task _svx__ref_lease_select_target_0\(', '\n'.join(entry.lines), re.M)


@pytest.mark.parametrize('kind,identity,native', [
    ('sv_class', 'sv://projection/Item', 'projection::Item'),
    ('virtual_interface', 'sv-vif://ProjectionBus/full', 'virtual ProjectionBus'),
])
@pytest.mark.parametrize('matching', [True, False])
def test_lease_fixed_handle_subslot_projection_checks_native_endpoint(kind, identity, native, matching):
    from svx.generated_names import sv_name_scope
    source, target = methods()
    scalar = svtypes.RemoteRef[identity]
    array = svtypes.Array[scalar, 2]
    root = parameter('handles', array)
    endpoint = HandleBinding(kind, identity, native)
    source_endpoint = endpoint if matching else replace(endpoint, sv_type=native + '_other')
    root = replace(root, handle=replace(source_endpoint, collection_binding=root.type_binding),
                   ref_layout_json=json.dumps(declared_ref_layout(array(), where='handles', handle_type=native)))
    target = replace(target, parameters=(replace(parameter('handle', scalar), handle=endpoint),))
    source = replace(source, parameters=(root,), ref_native_candidates=(target,))
    with sv_name_scope(), ref_route_scope():
        text = lease_text(source, svtypes.Bit[8], 'handles')
    stage = re.search(r'^    task _svx__ref_lease_select_target_0\w*\(([^\n]*)\);\n(.*?)^    endtask',
                      text, re.M | re.S)
    assert stage is not None
    assert ('_svx__source_0' in stage[1]) is matching
    assert ('-2: begin' in stage[2]) is matching


@pytest.mark.parametrize('kind,identity,native', [
    ('sv_class', 'sv://projection/Item', 'projection::Item'),
    ('virtual_interface', 'sv-vif://ProjectionBus/full', 'virtual ProjectionBus'),
])
def test_handle_subslot_requires_the_same_native_endpoint(kind, identity, native):
    source, target = methods()
    scalar = svtypes.RemoteRef[identity]
    array = svtypes.Array[scalar, 2]
    root = parameter('handles', array)
    endpoint = HandleBinding(kind, identity, native)
    root = replace(root, handle=replace(endpoint, collection_binding=root.type_binding),
                   ref_layout_json=json.dumps(declared_ref_layout(array(), where='handles', handle_type=native)))
    source = replace(source, parameters=(root,))
    leaf = replace(parameter('handle', scalar), handle=endpoint)
    target = replace(target, parameters=(leaf,))
    assert root_formal_indices(source, target) == (0,)
    different = replace(leaf, handle=replace(endpoint, sv_type=native + '_other'))
    assert root_formal_indices(source, replace(target, parameters=(different,))) == ()
