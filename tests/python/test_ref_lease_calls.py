import struct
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
    assert 'implements _svx__const_ref_value_call#(' in text
    assert 'virtual task _svx__run_const(const ref ' in text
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
    assert text.count('task _svx__bind_') == 2 * (count + 1)
    assert text.count('receiver._svx__ref_call_mixed_0(') == 2
