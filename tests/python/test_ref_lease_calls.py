import struct
import re
from contextlib import contextmanager

import pytest
pytestmark = pytest.mark.usefixtures('dynamic_element_refs')
import svtypes

from svx import inheritance
from svx._ref_continuation import RefFrame, RefOperation, RefResult
from svx._ref_outbound import lease_route
from svx.declarations import _svtypes_binding


def test_captured_route_keeps_original_root_formals_and_local_slots_distinct(monkeypatch):
    from svx import _ref_outbound

    spec = _svtypes_binding(svtypes.Int, where='root lease')
    contract = inheritance._CallContract(tuple((name, 'ref', spec) for name in
                                               ('held', 'root', 'alias', 'scratch')), (), (),
                                         ref_lease_calls=True)
    values = {name: object() for name, _, _ in contract.parameters}
    seen = []

    @contextmanager
    def bind_locals(contract, method, values, prepare, *, skip):
        assert skip == {'held', 'root', 'alias'}
        seen.append('allocate-local-only')
        yield svtypes.Queue[svtypes.LongInt]().pack([19])
        seen.append('release-local')

    def callback(slots):
        token = frame.acquire_borrow('words', svtypes.FieldDescriptor(svtypes.Queue[svtypes.Int]()),
                                     svtypes.FieldPath().index(1))
        held_location = svtypes.ExternalStorageLocation('borrow', frame, svtypes.FieldDescriptor(svtypes.Int()),
                                                         _token=token)
        root_location = svtypes.external_storage_location(slots['count'])
        monkeypatch.setattr(svtypes, 'external_storage_location',
                            lambda variable: held_location if variable is values['held'] else
                            None if variable is values['scratch'] else root_location)
        route = lease_route(contract, 'sv://root/Sink#mix', values, 7)
        assert route is not None and route.root_keys == (None, 'count', 'count', None)
        with route.bind(contract, values, lambda: None):
            route(b'business')
        frame.release_borrow(token)

    frame = RefFrame(callback, {'words': (svtypes.Queue[svtypes.Int](), False),
                                'count': (svtypes.Int(), False)}, live_borrows=True)
    frame.root_names = ('words', 'count')
    monkeypatch.setattr(_ref_outbound, 'arguments', bind_locals)
    try:
        assert frame.advance().operation == '_svx__borrow'
        operation = frame.advance(struct.pack('<Q', 101))
        assert operation.slot == '_svx__lease:101'
        _, offset = svtypes.String().unpack(operation.payload)
        _, width = svtypes.Bit[64]().unpack(operation.payload[offset:])
        offset += width
        ids, width = svtypes.Queue[svtypes.LongInt]().unpack(operation.payload[offset:])
        assert ids == [0, -3, -3, 19]
        offset += width
        owners, width = svtypes.Queue[svtypes.Bit[64]]().unpack(operation.payload[offset:])
        assert owners == [0, 0, 0, 0]
        offset += width
        roots, width = svtypes.Queue[svtypes.String]().unpack(operation.payload[offset:])
        assert roots == ['', 'count', 'count', '']
        offset += width
        paths, width = svtypes.Queue[svtypes.Queue[svtypes.Bit[8]]]().unpack(operation.payload[offset:])
        assert not paths[0] and paths[1] == paths[2] and not paths[3]
        assert operation.payload[offset + width:] == b'business'
        assert frame.advance(b'').operation == '_svx__release'
        assert frame.advance(b'') == RefResult(None)
        assert seen == ['allocate-local-only', 'release-local']
    finally:
        frame.close()


def test_export_keeps_root_activations_in_moving_holders(tmp_path):
    from io import StringIO
    from svx.cli import main

    assert main(['export', '--sv-source', 'tests/integration/ref_root_lease.sv',
                 '--package', 'ref_root_lease_pkg', '--out', str(tmp_path/'generated')], out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in (tmp_path/'generated').rglob('*.sv'))
    assert 'request.native_call._svx__has_roots()' in text
    assert 'ref ref_root_lease_pkg::packet_t _svx__source_2' in text
    assert '_svx__source_2.samples[($left(' in text
    assert 'case (invocation.ref_ids[1])' in text
    assert 'no compatible captured/root Ref entry' in text
    assert '"sv://ref_root_lease_pkg/Sink#observe":' in text
    assert 'this.mix(' not in text and 'super.mix(' in text


@pytest.mark.parametrize('field_mode', [False, True])
def test_native_lease_route_retains_token_and_full_receiver_without_reading_actual(monkeypatch, field_mode):
    from svx.field_storage import FieldStorageKey, SVXFieldStorage, _FieldBorrow

    spec = _svtypes_binding(svtypes.Int, where='native lease')
    contract = inheritance._CallContract((('first', 'ref', spec), ('second', 'const ref', spec)), (), (),
                                         ref_lease_calls=True)
    method = 'sv://lease/Sink#update'
    receiver = (1 << 40) + 17
    codec = svtypes.Queue[svtypes.Int]()
    storage = SVXFieldStorage()

    def callback(slots):
        token = frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(1))
        selected_storage, selected_token = frame, token
        if field_mode:
            selected_token = _FieldBorrow(frame, token, FieldStorageKey(7, 'sv://lease/Driver.words'))
            storage._field_borrows.add(selected_token)
            selected_storage = storage
        location = svtypes.ExternalStorageLocation('borrow', selected_storage, svtypes.FieldDescriptor(svtypes.Int()),
                                                   _token=selected_token)
        monkeypatch.setattr(svtypes, 'external_storage_location', lambda variable: location)
        route = lease_route(contract, method, {'first': None, 'second': None}, receiver)
        assert route is not None
        route(b'business-request')
        if field_mode:
            storage._field_borrows.remove(selected_token)
        frame.release_borrow(token)

    frame = RefFrame(callback, {'words': (codec, False)}, live_borrows=True)
    try:
        assert frame.advance().operation == '_svx__borrow'
        operation = frame.advance(struct.pack('<Q', 101))
        assert isinstance(operation, RefOperation)
        assert operation.slot == '_svx__lease:101' and operation.operation == '_svx__invoke'
        assert not len(operation.path)
        actual_method, offset = svtypes.String().unpack(operation.payload)
        actual_receiver, width = svtypes.Bit[64]().unpack(operation.payload[offset:])
        assert actual_method == method and actual_receiver == receiver
        selectors, selector_width = svtypes.Queue[svtypes.LongInt]().unpack(operation.payload[offset + width:])
        assert selectors == [0, 0]
        assert operation.payload[offset + width + selector_width:] == b'business-request'
        assert frame.advance(b'').operation == '_svx__release'
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()
        storage.close()


@pytest.mark.parametrize('flag,receiver_calls,reason', [('yes', True, 'must be a boolean'),
                                                      (True, False, 'requires ref_receiver_calls')])
def test_native_lease_capability_errors_include_method_and_reason(flag, receiver_calls, reason):
    spec = _svtypes_binding(svtypes.Int, where='lease validation')
    with pytest.raises(inheritance.SVXInheritanceError, match='sv://lease/Sink#update ref_lease_calls ' + reason):
        inheritance.register_contract({'sv://lease/Sink#update': {
            'parameters': (('value', 'ref', spec),), 'request': (), 'response': (),
            'ref_root_calls': True, 'ref_receiver_calls': receiver_calls, 'ref_lease_calls': flag}})


def test_native_lease_adapter_reuses_typed_business_entry_and_preserves_const():
    from dataclasses import replace
    from svx.inheritance import Method, Parameter, _type_binding, _emit_sv_ref_slot_types
    from svx.ref_leases import supports_lease_call

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='lease'), 'lease', allow_void=False)
    method = Method('sv://lease/Sink#observe', 'observe', (Parameter('value', binding, 'const ref'),),
                    None, None, 'function', False, False, False, ref_receiver_id='_svx__ref_observe_0')
    text = '\n'.join(_emit_sv_ref_slot_types(method, '_svx__core_observe'))
    assert '_svx__const_ref_single_function#(_svx__core_observe_lease_state,' in text
    assert 'localparam string _svx__argument_name = "value";' in text
    assert 'receiver._svx__ref_call_observe_0(request, ok, response, error, _svx__arg_0);' in text
    assert 'this.observe(' not in text and 'super.observe(' not in text
    assert '_svx__ref_native_calls::factories["sv://lease/Sink#observe"]' in text
    other = _type_binding(_svtypes_binding(svtypes.String, where='lease'), 'lease', allow_void=False)
    mixed = replace(method, parameters=method.parameters + (Parameter('other', other, 'ref'),))
    assert supports_lease_call(mixed)
    mixed_text = '\n'.join(_emit_sv_ref_slot_types(mixed, '_svx__core_observe'))
    assert '_lease_call_0 extends' in mixed_text and '_lease_call_1 extends' in mixed_text
    assert 'const ref _svx__core_observe_value_type _svx__arg_0, ref _svx__core_observe_other_type _svx__arg_1' in mixed_text


def test_mixed_lease_route_binds_only_local_actuals_and_retires_ids(monkeypatch):
    from contextlib import contextmanager
    from svx import _ref_outbound

    events = []

    @contextmanager
    def local_arguments(contract, method_id, values, prepare, *, skip):
        assert skip == frozenset({'moving'})
        events.append('allocate')
        try:
            yield svtypes.Queue[svtypes.LongInt]().pack([19, 19])
        finally:
            events.append('restore-and-release')

    monkeypatch.setattr(_ref_outbound, 'arguments', local_arguments)
    route = _ref_outbound._LeaseCall(None, 101, 'sv://lease/Sink#mixed', 7,
                                    ('local_a', 'moving', 'local_b'), frozenset({'moving'}))
    with pytest.raises(inheritance.SVXInheritanceError, match='mixed captured/local Ref slots are not prepared'):
        route(b'')
    with pytest.raises(ValueError, match='business failure'):
        with route.bind(None, {}, lambda: events.append('prepare')):
            assert route.ref_ids == (19, 0, 19)
            raise ValueError('business failure')
    assert not route.ref_ids
    assert events == ['prepare', 'allocate', 'restore-and-release']


@pytest.mark.parametrize('count', [4, 20])
def test_heterogeneous_lease_binding_uses_stages_not_argument_combinations(count):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import emit_lease_calls

    bindings = tuple(_type_binding(_svtypes_binding(kind, where='stages'), 'stages', allow_void=False)
                     for kind in (svtypes.Int, svtypes.String))
    method = Method('sv://lease/Sink#mixed', 'mixed',
                    tuple(Parameter(f'arg_{i}', bindings[i % 2], 'ref') for i in range(count)),
                    None, None, 'task', False, False, False, ref_receiver_id='_svx__ref_mixed_0')
    text = '\n'.join(emit_lease_calls(method, '_svx__core_mixed',
                                     tuple(f'Arg{i}Type' for i in range(count))))
    assert text.count('task _svx__bind_') == 2 * count
    assert text.count('task _svx__invoke(') == 1
    assert text.count('receiver._svx__ref_call_mixed_0(') == 1


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_lease_terminal_is_shared_between_const_and_mutable_selection(timing):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import emit_lease_calls

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='terminal'), 'terminal', allow_void=False)
    method = Method('sv://lease/Sink#mixed', 'mixed',
                    (Parameter('first', binding, 'ref'), Parameter('second', binding, 'const ref')),
                    None, None, timing, False, False, False, ref_receiver_id='_svx__ref_mixed_0')
    text = '\n'.join(emit_lease_calls(method, '_svx__core_mixed', ('First', 'Second')))
    kind = 'function void' if timing == 'function' else 'task'
    assert text.count(f'{kind} _svx__invoke(') == 1
    assert f'{kind} _svx__invoke(ref First _svx__arg_0, const ref Second _svx__arg_1);' in text
    assert text.count('receiver._svx__ref_call_mixed_0(') == 1
    assert f'{kind} _svx__bind_2(' not in text
    assert f'{kind} _svx__bind_const_2(' not in text
    assert '_svx__invoke(_svx__arg_0, value);' in text
    assert '_svx__invoke(_svx__arg_0, _svx__slot_1.value);' in text
    assert '_svx__invoke(value,' not in text


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_const_and_mutable_lease_share_preparation_but_keep_permissions(timing):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import emit_lease_calls

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='prepare'), 'prepare', allow_void=False)
    method = Method('sv://lease/Sink#mixed', 'mixed',
                    (Parameter('first', binding, 'ref'), Parameter('second', binding, 'const ref')),
                    None, None, timing, False, False, False, ref_receiver_id='_svx__ref_mixed_0')
    text = '\n'.join(emit_lease_calls(method, '_svx__core_mixed', ('First', 'Second')))
    assert text.count('function bit _svx__prepare(') == 1
    assert '_svx__prepare_const' not in text
    assert 'if (!_svx__prepare(0)) return;' in text
    assert 'if (!_svx__prepare(1)) return;' in text
    assert 'if (_svx__readonly && ref_ids[0] == 0)' in text
    assert '_svx__readonly && ref_ids[1]' not in text
    assert text.count('if (_svx__has_roots())') == 1
    assert text.count('$cast(_svx__slot_0,') == 1
    assert text.count('$cast(_svx__slot_1,') == 1
    assert text.count('incompatible or retired native Ref slot') == 2
    if timing == 'function':
        assert 'if (!_svx__without_held_actual() || !_svx__prepare(0)) return;' in text


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('directions,tail', [
    (('ref', 'const ref', 'const ref'), 1),
    (('const ref', 'ref', 'const ref'), 2),
    (('const ref', 'const ref', 'ref'), 3),
])
def test_held_binding_reuses_const_tail_only_after_last_mutable_formal(timing, directions, tail):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import emit_lease_calls

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='tail'), 'tail', allow_void=False)
    method = Method('sv://lease/Sink#mixed', 'mixed',
                    tuple(Parameter(f'arg_{i}', binding, direction) for i, direction in enumerate(directions)),
                    None, None, timing, False, False, False, ref_receiver_id='_svx__ref_mixed_0')
    text = '\n'.join(emit_lease_calls(method, '_svx__core_mixed', ('First', 'Second', 'Third')))
    kind = 'function void' if timing == 'function' else 'task'
    for depth in range(3):
        assert (f'{kind} _svx__bind_{depth}(' in text) == (depth < tail)
        assert f'{kind} _svx__bind_const_{depth}(const ref First value' in text
    if tail < 3:
        arguments = ', '.join(f'_svx__arg_{i}' for i in range(tail - 1))
        prefix = 'value, ' + (arguments + ', ' if arguments else '')
        assert f'_svx__bind_const_{tail}({prefix}value);' in text


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_const_tail_can_keep_other_typed_mutable_arguments(timing):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import _emit_adapter

    integer, string = tuple(_type_binding(_svtypes_binding(kind, where='tail'), 'tail', allow_void=False)
                            for kind in (svtypes.Int, svtypes.String))
    method = Method('sv://lease/Sink#mixed', 'mixed',
                    (Parameter('first', integer, 'ref'), Parameter('alias', integer, 'const ref'),
                     Parameter('note', string, 'ref')),
                    None, None, timing, False, False, False, ref_receiver_id='_svx__ref_mixed_0')
    text = '\n'.join(_emit_adapter(method, '_svx__call', ('First', 'Alias', 'Note'), (0, 1)))
    kind = 'function void' if timing == 'function' else 'task'
    assert f'{kind} _svx__bind_1(' not in text
    assert f'{kind} _svx__bind_2(' not in text
    assert f'{kind} _svx__bind_const_2(const ref First value, ref First _svx__arg_0, const ref Alias _svx__arg_1)' in text
    assert '_svx__invoke(_svx__arg_0, _svx__arg_1, value)' not in text


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('count', [2, 4])
def test_distinct_held_types_inherit_one_state_and_direct_native_call(timing, count):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import emit_lease_calls

    kinds = (svtypes.Int, svtypes.String, svtypes.Bit[9], svtypes.Array[svtypes.Int, 3])[:count]
    parameters = tuple(Parameter(f'arg_{i}', _type_binding(_svtypes_binding(kind, where='state'),
                                                         'state', allow_void=False), 'ref')
                       for i, kind in enumerate(kinds))
    method = Method('sv://lease/Sink#mixed', 'mixed', parameters, None, None,
                    timing, False, False, False, ref_receiver_id='_svx__ref_mixed_0')
    text = '\n'.join(emit_lease_calls(method, '_svx__core_mixed',
                                     tuple(f'Arg{i}Type' for i in range(count))))
    assert text.count('virtual class _svx__core_mixed_lease_call extends _svx__ref_native_call;') == 1
    assert text.count('extends _svx__core_mixed_lease_call implements') == count
    from svx.ref_roots import receiver_type
    assert text.count(receiver_type(method) + ' receiver;') == 1
    for index in range(count):
        assert text.count(f'_svx__typed_ref_slot#(Arg{index}Type) _svx__slot_{index};') == 1
        assert text.count(f'Arg{index}Type _svx__placeholder_{index};') == 1
    kind = 'function void' if timing == 'function' else 'task'
    assert text.count(f'{kind} _svx__invoke(') == 1
    assert text.count('receiver._svx__ref_call_mixed_0(') == 1
    factory = text.split('class _svx__core_mixed_lease_factory', 1)[1]
    assert factory.count('selected = new();') == count
    assert factory.count('invocation = selected;') == count
    assert factory.count('compatible = $cast(invocation.receiver, receiver);') == 1
    assert factory.count('invocation.target = receiver;') == 1
    assert factory.count('invocation.method_id = "sv://lease/Sink#mixed";') == 1
    assert factory.index('default: return null;') < factory.index('invocation.method_id =')
    for index in range(count):
        assert (f'{index}: begin\n'
                f'            _svx__core_mixed_lease_call_{index} selected = new();\n'
                '            invocation = selected;\n'
                '          end') in factory
    assert text.count('function bit _svx__prepare(') == 1
    assert text.count('if (_svx__has_roots())') == 1
    for index in range(count):
        assert f'_svx__prepare({index}, 0)' in text
        assert text.count(f'$cast(_svx__slot_{index},') == 1


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_shared_preparation_keeps_native_group_and_const_permissions(timing):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import emit_lease_calls

    bindings = tuple(_type_binding(_svtypes_binding(kind, where='prepare'), 'prepare', allow_void=False)
                     for kind in (svtypes.Int, svtypes.String))
    method = Method('sv://lease/Sink#mixed', 'mixed',
                    tuple(Parameter(f'arg_{i}', bindings[i // 2], 'ref' if i % 2 == 0 else 'const ref')
                          for i in range(4)), None, None, timing, False, False, False,
                    ref_receiver_id='_svx__ref_mixed_0')
    text = '\n'.join(emit_lease_calls(method, '_svx__core_mixed', ('A', 'B', 'C', 'D')))
    assert text.count('function bit _svx__prepare(') == 1
    for group in range(2):
        for readonly in range(2):
            assert f'_svx__prepare({group}, {readonly})' in text
    for index in range(4):
        condition = f'_svx__held_group != {index // 2}'
        if index % 2 == 0:
            condition += ' || _svx__readonly'
        assert f'if (({condition}) && ref_ids[{index}] == 0)' in text
        assert text.count(f'$cast(_svx__slot_{index},') == 1


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('order,start', [((0, 1, 2), 2), ((0, 1, 0, 2), 3),
                                        ((0, 1, 2, 0), 3), ((0, 1, 2, 3), 2)])
def test_binding_suffix_is_shared_only_after_two_groups_finish(timing, order, start):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import emit_lease_calls

    bindings = tuple(_type_binding(_svtypes_binding(kind, where='suffix'), 'suffix', allow_void=False)
                     for kind in (svtypes.Int, svtypes.String, svtypes.Bit[9], svtypes.Bit[10]))
    method = Method('sv://lease/Sink#mixed', 'mixed',
                    tuple(Parameter(f'arg_{i}', bindings[group], 'ref') for i, group in enumerate(order)),
                    None, None, timing, False, False, False, ref_receiver_id='_svx__ref_mixed_0')
    aliases = tuple(f'Arg{i}' for i in range(len(order)))
    text = '\n'.join(emit_lease_calls(method, '_svx__core_mixed', aliases))
    kind = 'function void' if timing == 'function' else 'task'
    expected = sum(max(start, max(i for i, group in enumerate(order) if group == current) + 1)
                   for current in set(order))
    assert len(re.findall(r'\b(?:function void|task) _svx__bind_\d+\(', text)) == expected
    for depth in range(len(order)):
        assert (f'{kind} _svx__bind_suffix_{depth}(' in text) == (depth >= start)
        if depth >= start:
            prototype = ', '.join(f'ref Arg{i} _svx__arg_{i}' for i in range(depth))
            assert f'{kind} _svx__bind_suffix_{depth}({prototype});' in text
    assert text.count('receiver._svx__ref_call_mixed_0(') == 1


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_shared_suffix_keeps_const_prefix_and_selected_held_alias(timing):
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_leases import emit_lease_calls

    bindings = tuple(_type_binding(_svtypes_binding(kind, where='suffix'), 'suffix', allow_void=False)
                     for kind in (svtypes.Int, svtypes.String, svtypes.Bit[8]))
    parameters = tuple(Parameter(f'arg_{i}', bindings[group], direction) for i, (group, direction)
                       in enumerate(((0, 'ref'), (0, 'const ref'), (1, 'ref'),
                                     (2, 'ref'), (1, 'const ref'))))
    method = Method('sv://lease/Sink#mixed', 'mixed', parameters, None, None, timing,
                    False, False, False, ref_receiver_id='_svx__ref_mixed_0')
    text = '\n'.join(emit_lease_calls(method, '_svx__core_mixed', ('A', 'B', 'C', 'D', 'E')))
    kind = 'function void' if timing == 'function' else 'task'
    assert f'{kind} _svx__bind_suffix_4(ref A _svx__arg_0, const ref B _svx__arg_1, ref C _svx__arg_2, ref D _svx__arg_3);' in text
    assert '_svx__bind_suffix_4(_svx__arg_0, _svx__arg_1, _svx__arg_2, value);' in text
    assert '_svx__bind_const_1(value, value);' in text
