from dataclasses import replace

import svtypes
import pytest

from svx.declarations import _svtypes_binding
from svx.inheritance import HandleBinding, Method, Parameter, _type_binding
from svx.ref_roots import bind_native_methods


class CountingTuple(tuple):
    def __new__(cls, values):
        value = super().__new__(cls, values)
        value.iterations = 0
        return value

    def __iter__(self):
        self.iterations += 1
        return super().__iter__()


def method(index, parameters, **options):
    return Method(f'sv://candidates/Driver#m{index}', f'm{index}', parameters,
                  None, None, options.pop('timing', 'function'), False, False, False, **options)


def binding(codec):
    return _type_binding(_svtypes_binding(codec, where='candidate test'),
                         'candidate test', allow_void=False)


def test_candidate_parameter_and_field_extraction_is_linear():
    integer = binding(svtypes.Int)
    inputs, fields, methods = [], [], []
    for index in range(32):
        inputs.append(CountingTuple((Parameter('count', integer, 'ref'),)))
        fields.append(CountingTuple(((f'field{index}', Parameter('stored', integer, 'ref')),)))
        methods.append(method(index, inputs[-1], ref_native_fields=fields[-1]))
    result = bind_native_methods(tuple(methods))
    for index, actual in enumerate(result):
        assert tuple(m.canonical_id for m in actual.ref_native_methods) == tuple(
            m.canonical_id for position, m in enumerate(methods) if position != index)
        assert len(actual.ref_native_candidates) == 32
    assert [values.iterations for values in inputs] == [3] * 32
    assert [values.iterations for values in fields] == [1] * 32


def test_nonref_task_identity_and_nonref_function_candidates_are_preserved():
    integer = binding(svtypes.Int)
    target = method('target', (Parameter('count', integer, 'ref'),))
    task = method('task', (), timing='task')
    function = method('function', ())
    actual_task, actual_function = bind_native_methods((task, function), targets=(target,))
    assert actual_task is task
    assert actual_function.ref_native_methods == ()
    assert tuple(m.canonical_id for m in actual_function.ref_native_candidates) == (target.canonical_id,)


def test_candidate_extraction_does_not_survive_a_new_call_or_require_hashable_parameters():
    integer = binding(svtypes.Int)
    text = binding(svtypes.String)
    parameters = [Parameter('count', integer, 'ref')]
    source = method('source', parameters)
    target = method('target', (Parameter('count', integer, 'ref'),))
    assert bind_native_methods((source,), targets=(target,))[0].ref_native_methods == (target,)
    parameters[0] = replace(parameters[0], type_binding=text)
    assert bind_native_methods((source,), targets=(target,))[0].ref_native_methods == ()


def test_type_index_skips_unrelated_fields_but_preserves_every_field_identity(monkeypatch):
    from svx import ref_roots

    integer, text = binding(svtypes.Int), binding(svtypes.String)
    fields = tuple((f'field{i}', Parameter(f'stored{i}', replace(text), 'ref')) for i in range(64))
    source = method('source', (Parameter('count', integer, 'ref'),), ref_native_fields=fields)
    targets = tuple(method(i, (Parameter('words', binding(svtypes.Queue[svtypes.Bit[8+i]]), 'ref'),
                               Parameter('count', integer, 'const ref'))) for i in range(16))
    calls = []
    original = ref_roots._same_native_type

    def compare(left, right):
        calls.append((left, right))
        return original(left, right)

    monkeypatch.setattr(ref_roots, '_same_native_type', compare)
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', lambda *a, **k: pytest.fail('scalar root already matches'))
    result = bind_native_methods((source,), targets=targets)[0]
    assert result.ref_native_methods == targets
    assert len(calls) == len(targets)
    assert result.ref_native_fields is fields
    assert len({identity for identity, _ in result.ref_native_fields}) == 64


@pytest.mark.parametrize('mismatch', ['native', 'encoding'])
def test_type_index_is_only_a_prefilter_and_keeps_native_and_encoding_checks(monkeypatch, mismatch):
    from svx import ref_roots

    integer, text = binding(svtypes.Int), binding(svtypes.String)
    other = (replace(integer, sv='other_pkg::Integer') if mismatch == 'native' else
             replace(integer, encoding_descriptor=(*integer.encoding_descriptor, ('test_revision', 2))))
    source = method('source', (Parameter('text', text, 'ref'),),
                    ref_native_fields=(('field', Parameter('stored', other, 'ref')),))
    target = method('target', (Parameter('count', integer, 'ref'),))
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', lambda *a, **k: ())
    assert not bind_native_methods((source,), targets=(target,))[0].ref_native_methods


def test_type_index_preserves_handle_endpoint_checks(monkeypatch):
    from svx import ref_roots

    reference = binding(svtypes.RemoteRef['sv://handles/Item'])
    endpoint = HandleBinding('sv_class', 'sv://handles/Item', 'handles::Item')
    source = method('source', (Parameter('count', binding(svtypes.Int), 'ref'),),
                    ref_native_fields=(('field', Parameter('stored', reference, 'ref', endpoint)),))
    target = method('target', (Parameter('item', reference, 'ref', replace(endpoint, sv_type='other::Item')),))
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', lambda *a, **k: ())
    assert not bind_native_methods((source,), targets=(target,))[0].ref_native_methods


def test_type_index_keeps_const_roots_and_writable_fields_separate(monkeypatch):
    from svx import ref_roots

    integer = binding(svtypes.Int)
    source = method('source', (Parameter('count', integer, 'const ref'),))
    target = method('target', (Parameter('count', integer, 'ref'),))
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', lambda *a, **k: ())
    assert not bind_native_methods((source,), targets=(target,))[0].ref_native_methods
    readonly = replace(target, parameters=(replace(target.parameters[0], direction='const ref'),))
    assert bind_native_methods((source,), targets=(readonly,))[0].ref_native_methods == (readonly,)
    field = Parameter('stored', integer, 'ref')
    with_field = replace(source, ref_native_fields=(('field', field),))
    assert bind_native_methods((with_field,), targets=(target,))[0].ref_native_methods == (target,)


def test_type_index_does_not_hash_bindings_or_survive_changed_field_lists(monkeypatch):
    from svx import ref_roots

    integer = replace(binding(svtypes.Int), python_kwargs=(('legacy_options', []),))
    with pytest.raises(TypeError):
        hash(integer)
    text = binding(svtypes.String)
    fields = [('field', Parameter('stored', integer, 'ref'))]
    source = method('source', (Parameter('text', text, 'ref'),), ref_native_fields=fields)
    target = method('target', (Parameter('count', integer, 'ref'),))
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', lambda *a, **k: ())
    assert bind_native_methods((source,), targets=(target,))[0].ref_native_methods == (target,)
    fields[0] = ('field', Parameter('stored', text, 'ref'))
    assert not bind_native_methods((source,), targets=(target,))[0].ref_native_methods


def test_child_type_index_keeps_all_geometry_and_skips_unrelated_types(monkeypatch):
    from svx import ref_roots

    integer, text = binding(svtypes.Int), binding(svtypes.String)
    source = method('source', (Parameter('text', text, 'ref'),))
    member = ref_roots._NativeMember('int', integer.unified_type_name, integer.encoding_descriptor,
                                     'ref', array_bounds=(4, 7))
    other = ref_roots._NativeMember('string', text.unified_type_name, text.encoding_descriptor, 'ref')
    geometry = (tuple((('field', f'text{i}', ()), f'this.text{i}', other) for i in range(64)) +
                tuple((('field', f'field{i}', ('*', 'count')), f'this.items{i}[{{index0}}].count', member)
                      for i in range(64)))
    materialized, comparisons = [], []
    original = ref_roots._same_native_type

    def fixed(actual_source, **kwargs):
        materialized.append(actual_source)
        return geometry

    def compare(left, right):
        comparisons.append((left, right))
        return original(left, right)

    targets = tuple(method(i, (Parameter('value', integer, 'ref'),)) for i in range(16))
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', fixed)
    monkeypatch.setattr(ref_roots, '_same_native_type', compare)
    result = bind_native_methods((source,), targets=targets)[0]
    assert result.ref_native_methods == targets
    assert materialized == [source]
    assert comparisons == [(integer, member)] * len(targets)
    assert len(geometry) == 128 and all(item[2].array_bounds == (4, 7) for item in geometry[64:])


def test_child_index_uses_endpoint_equivalence_not_full_collection_handle_equality(monkeypatch):
    from svx import ref_roots

    scalar = binding(svtypes.RemoteRef['sv://handles/Item'])
    collection = binding(svtypes.Queue[svtypes.RemoteRef['sv://handles/Item']])
    endpoint = HandleBinding('sv_class', 'sv://handles/Item', 'handles::Item')
    child_handle = replace(endpoint, collection_binding=collection)
    assert child_handle != endpoint
    source = method('source', (Parameter('text', binding(svtypes.String), 'ref'),))
    target = method('target', (Parameter('item', scalar, 'ref', endpoint),))
    child = ref_roots._NativeMember('handles::Item', scalar.unified_type_name,
                                    scalar.encoding_descriptor, 'ref', child_handle)
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', lambda *a, **k: ((('field', 'items', ('*',)), 'items[0]', child),))
    assert bind_native_methods((source,), targets=(target,))[0].ref_native_methods == (target,)
    wrong = replace(child, handle=replace(child_handle, sv_type='other::Item'))
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', lambda *a, **k: ((('field', 'items', ('*',)), 'items[0]', wrong),))
    assert not bind_native_methods((source,), targets=(target,))[0].ref_native_methods


@pytest.mark.parametrize('difference', ['native', 'encoding', 'const'])
def test_child_index_retains_full_native_and_const_checks(monkeypatch, difference):
    from svx import ref_roots

    integer = binding(svtypes.Int)
    child = ref_roots._NativeMember('int', integer.unified_type_name, integer.encoding_descriptor, 'ref')
    if difference == 'native':
        child = replace(child, sv='other_pkg::Integer')
    elif difference == 'encoding':
        child = replace(child, encoding_descriptor=(*child.encoding_descriptor, ('test_revision', 2)))
    else:
        child = replace(child, direction='const ref')
    source = method('source', (Parameter('text', binding(svtypes.String), 'ref'),))
    target = method('target', (Parameter('count', integer, 'ref'),))
    monkeypatch.setattr(ref_roots, 'fixed_member_actuals', lambda *a, **k: ((('field', 'record', ('count',)), 'record.count', child),))
    assert not bind_native_methods((source,), targets=(target,))[0].ref_native_methods
    if difference == 'const':
        readonly = replace(target, parameters=(replace(target.parameters[0], direction='const ref'),))
        assert bind_native_methods((source,), targets=(readonly,))[0].ref_native_methods == (readonly,)
