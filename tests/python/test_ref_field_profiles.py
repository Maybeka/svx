from dataclasses import replace

import pytest
import svtypes

from svx.declarations import _svtypes_binding
from svx.generated_names import sv_name_scope
from svx.inheritance import Field, ForeignClass, Method, Parameter, _type_binding
from svx.ref_fields import (
    binder_name, bound_interface, complete_provider_group, emit_bound_entry, emit_provider,
    interface_identity, prepare_interfaces,
)


def methods():
    binding = _type_binding(_svtypes_binding(svtypes.Int, where='profile'), 'profile', allow_void=False)
    first = Method('sv://profiles/Driver#first', 'first', (Parameter('value', binding, 'ref'),),
                   None, None, 'function', False, False, False, ref_receiver_id='_svx__ref_first_0')
    second = replace(first, canonical_id='sv://profiles/Driver#second', name='second',
                     ref_receiver_id='_svx__ref_second_1')
    return first, second


def owner(targets, declaration=svtypes.Int):
    binding = _type_binding(_svtypes_binding(declaration, where='field'), 'field', allow_void=False)
    return ForeignClass('sv://profiles/Owner', 'sv', 'profiles::Owner', (), None,
                        fields=(Field('count', binding),), ref_native_targets=targets)


def test_exact_field_profile_shares_binder_and_interface_only_inside_render_scope():
    first, second = methods()
    with sv_name_scope():
        prepare_interfaces((first, second), target_inventories=((first, second),))
        assert binder_name(first) == binder_name(second)
        assert interface_identity(first) == interface_identity(second)
    assert binder_name(first) != binder_name(second)


@pytest.mark.parametrize('change', ['direction', 'timing', 'native'])
def test_nonidentical_field_profiles_remain_separate(change):
    first, second = methods()
    parameter, = second.parameters
    if change == 'direction':
        second = replace(second, parameters=(replace(parameter, direction='const ref'),))
    elif change == 'timing':
        second = replace(second, timing='task')
    else:
        binding = _type_binding(_svtypes_binding(svtypes.Bit[32], where='profile'), 'profile', allow_void=False)
        second = replace(second, parameters=(replace(parameter, type_binding=binding),))
    with sv_name_scope():
        prepare_interfaces((first, second))
        assert binder_name(first) != binder_name(second)


def test_partial_provider_inventory_does_not_acquire_another_methods_capability():
    first, second = methods()
    with sv_name_scope():
        prepare_interfaces((first, second), target_inventories=((first,), (first, second)))
        assert binder_name(first) != binder_name(second)


def test_parameter_names_do_not_duplicate_the_native_field_binding_flow():
    from svx.ref_fields import emit_interface

    first, second = methods()
    second = replace(second, parameters=(replace(second.parameters[0], name='different'),))
    source = owner((first, second))
    with sv_name_scope():
        prepare_interfaces((first, second), owners=(source,))
        assert binder_name(first) == binder_name(second)
        interface = '\n'.join(emit_interface(first))
        assert '"sv://profiles/Driver#first": return "value";' in interface
        assert '"sv://profiles/Driver#second": return "different";' in interface
        interfaces, lines = emit_provider(source)
        assert len(interfaces) == 1
        text = '\n'.join(lines)
        assert text.count('function void ' + binder_name(first) + '(') == 1
        assert '_argument_name(invocation.method_id, 0)' in text
        assert 'incompatible or out-of-range fixed field path' in text
        assert 'incompatible field' in text


def test_renamed_parameters_do_not_widen_partial_provider_capabilities():
    first, second = methods()
    second = replace(second, parameters=(replace(second.parameters[0], name='different'),))
    with sv_name_scope():
        prepare_interfaces((first, second), owners=(owner((first,)),))
        assert binder_name(first) != binder_name(second)


def test_same_parameter_names_do_not_emit_a_diagnostic_lookup():
    from svx.ref_fields import emit_interface

    targets = methods()
    with sv_name_scope():
        prepare_interfaces(targets, owners=(owner(targets),))
        assert '_argument_name' not in '\n'.join(emit_interface(targets[0]))


def test_field_profile_preparation_replaces_previous_plans():
    first, second = methods()
    with sv_name_scope():
        prepare_interfaces((first, second))
        assert binder_name(first) == binder_name(second)
        prepare_interfaces(())
        assert binder_name(first) != binder_name(second)
        assert bound_interface(first, ('int',)) is None


def test_only_profiles_with_matching_provider_fields_get_bound_entries():
    targets = methods()
    with sv_name_scope():
        prepare_interfaces(targets, owners=(owner(targets, svtypes.String),))
        assert all(bound_interface(method, ('int',)) is None for method in targets)
        prepare_interfaces(targets, owners=(replace(owner(targets), fields=()),))
        assert all(bound_interface(method, ('int',)) is None for method in targets)
        prepare_interfaces(targets, owners=(owner(targets),))
        assert bound_interface(targets[0], ('int',)) == bound_interface(targets[1], ('int',))
        assert bound_interface(targets[0], ('int',)) is not None


def test_bound_entry_uses_factory_receiver_and_does_not_reenter_field_binding():
    targets = methods()
    with sv_name_scope():
        prepare_interfaces(targets, owners=(owner(targets),))
        text = '\n'.join(emit_bound_entry(targets[0], ('int',)))
    assert 'method_id != "sv://profiles/Driver#first" || receiver == null' in text
    assert 'receiver._svx__ref_call_first_0(' in text
    assert '$cast' not in text
    assert 'field_owners' not in text and 'has_fields' not in text
    assert 'incompatible native field target' in text


def test_last_field_actual_goes_directly_to_bound_target_without_terminal_recursion():
    targets = methods()
    source = owner(targets)
    with sv_name_scope():
        prepare_interfaces(targets, owners=(source,))
        interfaces, lines = emit_provider(source)
        name = binder_name(targets[0])
    text = '\n'.join(lines)
    assert len(interfaces) == 1
    assert '_svx__bound._svx__invoke_bound(this.count)' in text
    assert f'{name}(invocation, depth + 1, owner_id, this.count)' not in text
    assert 'invalid native field binding context' in text
    assert 'incompatible or out-of-range fixed field path' in text


@pytest.mark.parametrize('shared', [False, True])
@pytest.mark.parametrize('timing', ['function', 'task'])
def test_provider_coalesces_already_bound_actuals_into_one_reentry(shared, timing):
    first, second = methods()
    parameters = tuple(replace(first.parameters[0], name=f'v{i}') for i in range(8))
    first = replace(first, parameters=parameters, timing=timing)
    second = replace(second, parameters=parameters, timing=timing)
    targets = (first, second) if shared else (first,)
    source = owner(targets)
    with sv_name_scope():
        prepare_interfaces(targets, owners=(source,))
        _, lines = emit_provider(source)
        name = binder_name(first)
    text = '\n'.join(lines)
    skip = 'invocation._svx__next_field(depth)'
    assert skip in text
    assert text.index('invalid native field binding context') < text.index(skip)
    assert text.index('if (depth == 8)') < text.index(skip)
    assert f'{name}(invocation, invocation._svx__next_field(depth), owner_id, ' in text
    assert f'{name}(invocation, depth, invocation.field_owners[depth]' in text
    assert f'{name}(invocation, depth + 1, owner_id, this.count' in text
    assert 'invocation.field_paths[depth].path_kind.size() == 0' in text
    assert text.count('typedef int ') == 1
    assert ('if (depth + 1 == 8)' in text) == shared


def test_provider_reuses_exact_native_aliases_without_merging_nominal_types():
    first, second = methods()
    binding = first.parameters[0].type_binding
    left, right = replace(binding, sv='profiles::First'), replace(binding, sv='profiles::Second')
    parameters = (Parameter('left', left, 'ref'), Parameter('right', right, 'ref'),
                  Parameter('alias_left', left, 'const ref'))
    targets = tuple(replace(method, parameters=parameters) for method in (first, second))
    source = replace(owner(targets), fields=(Field('count', left),))
    with sv_name_scope():
        prepare_interfaces(targets, owners=(source,))
        _, lines = emit_provider(source)
    text = '\n'.join(lines)
    assert text.count('typedef profiles::First ') == 1
    assert text.count('typedef profiles::Second ') == 1
    assert '_arg_2_type' not in text


def test_shared_root_provider_requires_the_complete_global_profile():
    first, second = methods()
    third = replace(second, canonical_id='sv://profiles/Driver#third', name='third',
                    ref_receiver_id='_svx__ref_third_2')
    with sv_name_scope():
        prepare_interfaces((first, second, third))
        assert complete_provider_group((first, second, third))
        assert complete_provider_group((third, first, second))
        assert not complete_provider_group((first, second))
        assert not complete_provider_group((first, first, third))
        assert not complete_provider_group(())
    assert not complete_provider_group((first, second, third))


@pytest.mark.parametrize('subset', [False, True])
def test_root_leaf_hoists_provider_only_for_closed_target_inventory(subset):
    from svx.ref_generation import ref_route_scope
    from svx.ref_root_leases import emit_root_lease_call
    from svx.ref_roots import native_layout_member, receiver_method_name

    first, second = methods()
    third = replace(second, canonical_id='sv://profiles/Driver#third', name='third',
                    ref_receiver_id='_svx__ref_third_2')
    all_targets = first, second, third
    targets = all_targets[:2] if subset else all_targets
    source = replace(first, ref_native_candidates=targets)
    held = first.parameters[0]
    native = native_layout_member(held, {'sv': 'int'}, svtypes.Int())
    with sv_name_scope(), ref_route_scope():
        prepare_interfaces(all_targets)
        entry = emit_root_lease_call(source, native, 'ref int _svx__held', 'entry')
    text = '\n'.join(entry.lines)
    scans = text.count('foreach (invocation.ref_ids[i]) if (invocation.ref_ids[i] == -1)')
    assert scans == (len(targets) if subset else 1)
    assert text.count('incompatible captured/root receiver') == len(targets)
    assert 'if (!invocation.ok) begin\n        case (invocation.method_id)' in text
    for target in targets:
        assert f'"{target.canonical_id}": begin' in text
        assert f'receiver.{receiver_method_name(target)}(' in text
