from dataclasses import replace
from types import SimpleNamespace

import pytest

from svx.inheritance import Method, Parameter, TypeBinding
from svx.ref_field_roots import FieldHolderProfiles, accessor_timings, capture_name


INT = TypeBinding('int', 'int', 'int_packer', ())
ROOTS = (Parameter('value', INT, 'ref'),)


def method(name, targets=(), **kwargs):
    return Method('sv://pkg/Driver#' + name, name, ROOTS, None, None,
                  'task', True, False, False, ref_native_candidates=targets,
                  ref_capture_id=name, **kwargs)


def reference(sources):
    if len(sources) < 2:
        return ()
    groups = {'function': set(), 'task': set()}
    for source in sources:
        if source.timing == 'function':
            profile = capture_name(source)
        else:
            targets = source.ref_native_candidates or (source, *source.ref_native_methods)
            roots = tuple(p for p in source.parameters if p.direction in {'ref', 'const ref'})
            profile = (roots, source.is_static, tuple((target.canonical_id,
                target.ref_receiver_id, target.ref_native_receiver, target.timing,
                target.is_static) for target in targets))
            try:
                hash(profile)
            except TypeError:
                profile = id(source)
        groups[source.timing].add(profile)
    return tuple(kind for kind, values in groups.items() if len(values) > 1)


@pytest.mark.parametrize('change', ['same', 'equal_copy', 'order', 'target', 'receiver',
                                     'native_receiver', 'target_timing', 'target_static',
                                     'root', 'const', 'source_static', 'unhashable'])
def test_full_ordered_metadata_equivalence(change):
    targets = (method('a'), method('b'))
    first = method('first', targets)
    second = method('second', targets)
    if change == 'equal_copy':
        second = replace(second, ref_native_candidates=tuple(replace(t) for t in targets))
    elif change == 'order':
        second = replace(second, ref_native_candidates=targets[::-1])
    elif change in {'target', 'receiver', 'native_receiver', 'target_timing', 'target_static'}:
        field, value = {'target': ('canonical_id', 'sv://pkg/Other#b'),
                        'receiver': ('ref_receiver_id', 'another'),
                        'native_receiver': ('ref_native_receiver', 'other_pkg::Driver'),
                        'target_timing': ('timing', 'function'),
                        'target_static': ('is_static', True)}[change]
        second = replace(second, ref_native_candidates=(targets[0], replace(targets[1], **{field: value})))
    elif change == 'root':
        second = replace(second, parameters=(replace(ROOTS[0], type_binding=replace(INT, sv='int unsigned')),))
    elif change == 'const':
        second = replace(second, parameters=(replace(ROOTS[0], direction='const ref'),))
    elif change == 'source_static':
        second = replace(second, is_static=True)
    elif change == 'unhashable':
        first = replace(first, parameters=(replace(ROOTS[0], type_binding=replace(INT, python_args=([],))),))
        second = replace(second, parameters=first.parameters)
    expected = () if change in {'same', 'equal_copy'} else ('task',)
    assert accessor_timings([first, second]) == reference([first, second]) == expected


def test_hash_collision_is_not_semantic_identity():
    class Colliding(str):
        def __hash__(self):
            return 0

    targets = [replace(method('target'), canonical_id=Colliding(name)) for name in ('one', 'two')]
    sources = [method('source' + str(i), (target,)) for i, target in enumerate(targets)]
    assert accessor_timings(sources) == reference(sources) == ('task',)


@pytest.mark.parametrize('count', [8, 64, 256])
def test_shared_frozen_target_sequence_is_read_once(monkeypatch, count):
    targets = tuple(method('target' + str(i)) for i in range(count))
    target_ids = {id(target) for target in targets}
    sources = [method('source' + str(i), targets) for i in range(count)]
    original = Method.__getattribute__
    reads = 0

    def tracked(self, name):
        nonlocal reads
        if name == 'canonical_id' and id(self) in target_ids:
            reads += 1
        return original(self, name)

    monkeypatch.setattr(Method, '__getattribute__', tracked)
    assert accessor_timings(sources) == ()
    assert reads == count
    reads = 0
    assert reference(sources) == ()
    assert reads == count * count


@pytest.mark.parametrize('as_tuple', [False, True])
def test_mutable_legacy_targets_are_not_identity_cached(as_tuple):
    target = SimpleNamespace(canonical_id='one', ref_receiver_id=None,
                             ref_native_receiver=None, timing='task', is_static=False)
    targets = (target,) if as_tuple else [target]
    sources = [method('first', targets), method('second', targets)]

    class Changing:
        def __len__(self):
            return 2

        def __iter__(self):
            yield sources[0]
            target.canonical_id = 'two'
            yield sources[1]

    assert accessor_timings(Changing()) == ('task',)


def test_timing_families_and_single_source_shortcut():
    first = replace(method('first'), timing='function')
    second = method('second')
    assert accessor_timings([first, second]) == ()
    assert accessor_timings([]) == accessor_timings([first]) == ()
    assert accessor_timings([first, replace(first, ref_capture_id='other')]) == ('function',)


def test_profiles_are_shared_with_holder_emission_without_rereading_metadata(monkeypatch):
    targets = tuple(method('target' + str(i)) for i in range(64))
    sources = [method('source' + str(i), targets) for i in range(64)]
    tracked_ids = {id(target) for target in targets}
    reads = 0
    original = Method.__getattribute__

    def tracked(self, name):
        nonlocal reads
        if name == 'canonical_id' and id(self) in tracked_ids:
            reads += 1
        return original(self, name)

    monkeypatch.setattr(Method, '__getattribute__', tracked)
    profiles = FieldHolderProfiles()
    assert accessor_timings(sources, holder_profiles=profiles) == ()
    for _ in range(64):
        assert {profiles.key(source) for source in sources} == {0}
    assert reads == 64
    assert len(profiles.profiles) == 1


def test_profile_timing_and_unhashable_legacy_metadata():
    profiles = FieldHolderProfiles()
    source = method('source', (method('target'),))
    assert profiles.key(source) != profiles.key(replace(source, timing='function'))
    legacy = replace(source, parameters=(replace(ROOTS[0], type_binding=replace(INT, python_args=([],))),))
    assert profiles.key(legacy) is None


def test_mutable_parameter_list_and_tuple_subclass_do_not_get_source_identity_cache():
    profiles = FieldHolderProfiles()
    parameters = list(ROOTS)
    source = replace(method('source', (method('target'),)), parameters=parameters)
    first = profiles.key(source)
    parameters[0] = replace(parameters[0], direction='const ref')
    assert profiles.key(source) != first

    current = [method('a')]

    class ChangingTuple(tuple):
        def __iter__(self):
            return iter(current)

    source = method('another', ChangingTuple(current))
    first = profiles.key(source)
    current[:] = [method('b')]
    assert profiles.key(source) != first


@pytest.mark.parametrize('where', ['target', 'parameter'])
def test_metadata_access_errors_are_not_hidden_as_cache_misses(where):
    class Broken:
        @property
        def canonical_id(self):
            raise TypeError('broken target metadata')

        @property
        def direction(self):
            raise TypeError('broken parameter metadata')

    source = method('source', (Broken(),)) if where == 'target' else replace(
        method('source'), parameters=(Broken(),))
    with pytest.raises(TypeError, match='broken ' + where + ' metadata'):
        FieldHolderProfiles().key(source)
