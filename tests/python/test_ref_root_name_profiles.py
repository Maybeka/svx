from dataclasses import replace

import svtypes

from svx.declarations import _svtypes_binding
from svx.generated_names import sv_name_scope
from svx.inheritance import Field, ForeignClass, Method, Parameter, _type_binding
from svx.ref_fields import prepare_interfaces
from svx.ref_generation import ref_route_scope
from svx.ref_root_leases import _candidate_groups, _target_groups, emit_root_lease_call
from svx.ref_roots import native_layout_member


def fixture():
    binding = _type_binding(_svtypes_binding(svtypes.Int, where='test'), 'test', allow_void=False)
    first = Method('sv://names/Driver#first', 'first', (Parameter('left', binding, 'ref'),),
                   None, None, 'function', False, False, False, ref_receiver_id='_svx__ref_first_0')
    second = replace(first, canonical_id='sv://names/Driver#second', name='second',
                     parameters=(replace(first.parameters[0], name='right'),),
                     ref_receiver_id='_svx__ref_second_1')
    owner = ForeignClass('sv://names/Driver', 'sv', 'names::Driver', (), None,
                         fields=(Field('count', binding),), ref_native_targets=(first, second))
    return first, second, owner


def test_target_names_are_not_binding_identity_inside_a_certified_profile():
    first, second, owner = fixture()
    assert _target_groups((first, second)) == ((first,), (second,))
    with sv_name_scope():
        prepare_interfaces((first, second), owners=(owner,))
        assert _target_groups((first, second)) == ((first, second),)


def test_candidate_cache_tracks_replaced_field_profile_plans():
    first, second, owner = fixture()
    targets = first, second
    with sv_name_scope(), ref_route_scope():
        assert _candidate_groups(targets, function_only=True) == ((first,), (second,))
        prepare_interfaces(targets, owners=(owner,))
        assert _candidate_groups(targets, function_only=True) == (targets,)
        prepare_interfaces(())
        assert _candidate_groups(targets, function_only=True) == ((first,), (second,))


def test_shared_root_selection_uses_actual_target_name_only_on_errors():
    first, second, owner = fixture()
    source = replace(first, ref_native_candidates=(first, second))
    held = native_layout_member(first.parameters[0], {'sv': 'int'}, svtypes.Int())
    with sv_name_scope(), ref_route_scope():
        prepare_interfaces((first, second), owners=(owner,))
        entry = emit_root_lease_call(source, held, 'ref int _svx__held', 'entry')
    text = '\n'.join(entry.lines)
    assert text.count('foreach (invocation.ref_ids[i]) if (invocation.ref_ids[i] == -1)') == 1
    assert '_argument_name(invocation.method_id, 0)' in text
    assert '".left: incompatible captured/root Ref selector"' not in text
    assert f'"{first.canonical_id}": begin' in text
    assert f'"{second.canonical_id}": begin' in text


def test_name_sharing_does_not_expand_subset_target_whitelist():
    first, second, owner = fixture()
    third = replace(second, canonical_id='sv://names/Driver#third', name='third',
                    parameters=(replace(second.parameters[0], name='third_arg'),),
                    ref_receiver_id='_svx__ref_third_2')
    targets = first, second, third
    source = replace(first, ref_native_candidates=(first, second))
    held = native_layout_member(first.parameters[0], {'sv': 'int'}, svtypes.Int())
    with sv_name_scope(), ref_route_scope():
        prepare_interfaces(targets, owners=(replace(owner, ref_native_targets=targets),))
        entry = emit_root_lease_call(source, held, 'ref int _svx__held', 'entry')
    text = '\n'.join(entry.lines)
    assert third.canonical_id not in text
    assert text.count('foreach (invocation.ref_ids[i]) if (invocation.ref_ids[i] == -1)') == 2
