"""Python callers use the same public SvTypes variable-direction contract."""

import pytest
import svtypes

from svx import _native, inheritance, runtime
from svx.declarations import Inout, Output, _svtypes_binding
from svx.errors import SVXCancellationError, SVXInheritanceError


class Packet(svtypes.SvStruct):
    count = svtypes.Int()
    words = svtypes.Array[svtypes.Int, 2]()


class HandlePacket(svtypes.SvStruct):
    tag = svtypes.Int()
    child = svtypes.RemoteRef['sv://checked_handles/Item']()


@pytest.mark.parametrize('as_snapshot', [False, True])
def test_handle_struct_input_and_copyout_are_values(monkeypatch, as_snapshot):
    target = 'sv://checked_handles/Item'
    monkeypatch.setattr(inheritance, '_external_handle_targets', {target})
    reference = svtypes.RemoteRefValue(target, 71)
    packet = HandlePacket()
    packet.tag.value = 5
    packet.child.value = reference
    decode, encode, install, invoke = setup_call(monkeypatch,
        [('item', 'input', HandlePacket), ('copied', 'output', HandlePacket)], ['item'], ['copied'])
    def remote(*args):
        value = decode(args[-1])['item']
        assert value == {'tag': 5, 'child': reference}
        return encode({'copied': value})
    install(remote)
    copied = Output()
    invoke({'item': packet.value if as_snapshot else packet, 'copied': copied})
    assert copied.value == packet.value
    copied.value['tag'] = 8
    assert packet.tag.value == 5


@pytest.mark.parametrize('shape', ['scalar', 'queue', 'assoc', 'carrier'])
@pytest.mark.parametrize('static', [False, True])
def test_native_mirror_handles_are_normalized_before_checked_input(monkeypatch, shape, static):
    from svx.declarations import SVMirror
    target = 'sv://checked_handles/Item'
    class Mirror(SVMirror):
        __svx_foreign_class_id__ = target
    item = Mirror()
    item._svx_bind_remote_object(99)
    monkeypatch.setattr(_native, 'inheritance_get', lambda number: item if number == 99 else None)
    monkeypatch.setattr(inheritance, '_external_handle_targets', set())
    reference = svtypes.RemoteRefValue(target, 99)
    annotation, value, expected = {
        'scalar': (svtypes.RemoteRef[target], item, reference),
        'queue': (svtypes.Queue[svtypes.RemoteRef[target]], [item, None],
                  [reference, svtypes.RemoteRefValue(target, 0)]),
        'assoc': (svtypes.AssocArray[svtypes.String, svtypes.RemoteRef[target]], {'x': item}, {'x': reference}),
        'carrier': (svtypes.RemoteRef[target], svtypes.RemoteRef[target](reference), reference),
    }[shape]
    decode, encode, install, invoke = setup_call(monkeypatch,
        [('item', 'input', annotation)], ['item'], [], static=static)
    calls = []
    def remote(*args):
        calls.append(True)
        assert decode(args[-1]) == {'item': expected}
        return encode({})
    install(remote)
    invoke({'item': value})
    assert calls == [True]


@pytest.mark.parametrize('live', [False, True])
def test_mirror_input_rejects_unbound_or_retired_receiver_before_exchange(monkeypatch, live):
    from svx.declarations import SVMirror
    target = 'sv://checked_handles/Item'
    class Mirror(SVMirror):
        __svx_foreign_class_id__ = target
    item = Mirror()
    if live:
        item._svx_bind_remote_object(99)
    monkeypatch.setattr(_native, 'inheritance_get', lambda number: None)
    monkeypatch.setattr(inheritance, '_external_handle_targets', set())
    _, _, install, invoke = setup_call(monkeypatch,
        [('item', 'input', svtypes.RemoteRef[target])], ['item'], [])
    def unexpected(*args):
        pytest.fail('invalid receiver reached native exchange')
    install(unexpected)
    with pytest.raises(SVXInheritanceError, match='unbound|live|registered|retired|bound|unknown'):
        invoke({'item': item})


def test_legacy_inout_mirror_handle_and_output_share_checked_path(monkeypatch):
    from svx.declarations import SVMirror
    target = 'sv://checked_handles/Item'
    class Mirror(SVMirror):
        __svx_foreign_class_id__ = target
    item = Mirror()
    item._svx_bind_remote_object(99)
    monkeypatch.setattr(_native, 'inheritance_get', lambda number: item if number == 99 else None)
    monkeypatch.setattr(inheritance, '_external_handle_targets', set())
    annotation = svtypes.RemoteRef[target]
    decode, encode, install, invoke = setup_call(monkeypatch,
        [('item', 'inout', annotation), ('result', 'output', annotation)], ['item'], ['item', 'result'])
    def remote(*args):
        assert decode(args[-1])['item'].object_number == 99
        return encode({'item': item, 'result': item})
    install(remote)
    current, result = Inout(item), Output()
    invoke({'item': current, 'result': result})
    assert current.value == result.value == svtypes.RemoteRefValue(target, 99)


def setup_call(monkeypatch, parameters, request_names, response_names, *, static=False):
    method = 'sv://checked_calls/Driver#exchange'
    bindings = {name: _svtypes_binding(annotation, where='checked call test')
                for name, _, annotation in parameters}
    contract = inheritance._CallContract(
        tuple((name, direction, bindings[name]) for name, direction, _ in parameters),
        tuple((name, bindings[name]) for name in request_names),
        tuple((name, bindings[name]) for name in response_names))
    monkeypatch.setattr(inheritance, '_method_contracts', {method: contract})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)

    def decode(payload):
        schema = inheritance._contract_schema(contract, method, 'request')
        record = inheritance._unpack_call_record(schema, payload)
        return {name: inheritance._record_field(record, name) for name in request_names}

    def encode(values):
        if not contract.response_fields:
            return b''
        schema = inheritance._contract_schema(contract, method, 'response')
        return inheritance._pack_call_record(
            schema, inheritance._record_value(schema, contract.response_fields, values))

    def install(target):
        monkeypatch.setattr(_native, 'inheritance_call_sv_static' if static else 'inheritance_call_sv', target)

    def invoke(values):
        return (inheritance.invoke_sv_static('sv://checked_calls/Driver', method, values) if static else
                inheritance.invoke_sv(1, method, values))

    return decode, encode, install, invoke


@pytest.mark.parametrize('static', [False, True])
def test_standard_variables_are_copied_in_and_published_only_after_normal_return(monkeypatch, static):
    decode, encode, install, invoke = setup_call(monkeypatch,
        [('seed', 'input', svtypes.Int), ('total', 'inout', svtypes.Int), ('observed', 'output', svtypes.Int)],
        ['seed', 'total'], ['total', 'observed'], static=static)
    seed, total, observed = svtypes.Int(3), svtypes.Int(10), svtypes.Int(77)

    def remote(*args):
        assert decode(args[-1]) == {'seed': 3, 'total': 10}
        assert (seed.value, total.value, observed.value) == (3, 10, 77)
        return encode({'total': 13, 'observed': 3})

    install(remote)
    assert invoke({'seed': seed, 'total': total, 'observed': observed}) is None
    assert (seed.value, total.value, observed.value) == (3, 13, 3)


def test_mixed_legacy_holder_and_standard_variable_use_one_direction_path(monkeypatch):
    _, encode, install, invoke = setup_call(monkeypatch,
        [('total', 'inout', svtypes.Int), ('observed', 'output', svtypes.Int)],
        ['total'], ['total', 'observed'])
    total, observed = Inout(10), svtypes.Int(77)
    install(lambda *args: encode({'total': 13, 'observed': 3}))
    invoke({'total': total, 'observed': observed})
    assert (total.value, observed.value) == (13, 3)


def test_cancellation_preserves_standard_variables_and_exception_identity(monkeypatch):
    _, _, install, invoke = setup_call(monkeypatch,
        [('total', 'inout', svtypes.Int), ('observed', 'output', svtypes.Int)],
        ['total'], ['total', 'observed'])
    total, observed = svtypes.Int(10), svtypes.Int(77)
    cancelled = SVXCancellationError('cancelled checked call')

    def remote(*args):
        raise cancelled

    install(remote)
    with pytest.raises(SVXCancellationError) as caught:
        invoke({'total': total, 'observed': observed})
    assert caught.value is cancelled
    assert (total.value, observed.value) == (10, 77)


def test_output_open_array_capacity_is_read_from_the_actual_not_unassigned_formal(monkeypatch):
    array = svtypes.DynArray[svtypes.Int]
    decode, encode, install, invoke = setup_call(monkeypatch,
        [('values', 'output', array)], ['values'], ['values'])
    values = array()
    values.value = [9, 8]

    def remote(*args):
        assert decode(args[-1]) == {'values': [9, 8]}
        assert values.value == [9, 8]
        return encode({'values': [11, 12]})

    install(remote)
    invoke({'values': values})
    assert values.value == [11, 12]


def test_unwritable_output_is_rejected_before_native_call(monkeypatch):
    _, _, install, invoke = setup_call(monkeypatch,
        [('observed', 'output', svtypes.Int)], [], ['observed'])
    calls = []
    install(lambda *args: calls.append(args))
    with pytest.raises(svtypes.CheckedAccessError, match='output requires a writable variable') as caught:
        invoke({'observed': 5})
    assert calls == []
    assert any('sv://checked_calls/Driver#exchange' in note for note in caught.value.__notes__)


def test_sv_formal_that_is_a_python_keyword_preserves_its_original_name(monkeypatch):
    decode, encode, install, invoke = setup_call(monkeypatch,
        [('from', 'inout', svtypes.Int)], ['from'], ['from'])

    def remote(*args):
        assert decode(args[-1]) == {'from': 4}
        return encode({'from': 5})

    install(remote)
    value = svtypes.Int(4)
    invoke({'from': value})
    assert value.value == 5


@pytest.mark.parametrize('annotation,initial,changed', [
    (svtypes.Bit[8], 0x12, 0xc3),
    (svtypes.String, 'before', 'after'),
    (svtypes.Real, 1.25, 2.5),
    (svtypes.Array[svtypes.Int, 2], [1, 2], [3, 4]),
    (svtypes.DynArray[svtypes.Int], [1], [3, 4, 5]),
    (svtypes.Queue[svtypes.Int], [1], [3, 4]),
    (svtypes.AssocArray[svtypes.String, svtypes.Int], {'old': 1}, {'new': 2}),
    (Packet, {'count': 1, 'words': [2, 3]}, {'count': 4, 'words': [5, 6]}),
])
def test_standard_inout_uses_public_value_contract_for_each_shape(monkeypatch, annotation, initial, changed):
    decode, encode, install, invoke = setup_call(monkeypatch,
        [('value', 'inout', annotation)], ['value'], ['value'])
    variable = svtypes.materialize_type_spec(annotation, location='test actual')
    svtypes.write_value(variable, initial)

    def remote(*args):
        assert decode(args[-1]) == {'value': initial}
        return encode({'value': changed})

    install(remote)
    invoke({'value': variable})
    assert svtypes.read_value(variable) == changed


def test_output_aliases_publish_in_declared_parameter_order(monkeypatch):
    _, encode, install, invoke = setup_call(monkeypatch,
        [('first', 'inout', svtypes.Int), ('second', 'output', svtypes.Int)],
        ['first'], ['first', 'second'])
    value = svtypes.Int(10)
    install(lambda *args: encode({'first': 11, 'second': 99}))
    invoke({'first': value, 'second': value})
    assert value.value == 99


def test_malformed_response_does_not_publish_any_standard_output(monkeypatch):
    _, _, install, invoke = setup_call(monkeypatch,
        [('total', 'inout', svtypes.Int), ('observed', 'output', svtypes.Int)],
        ['total'], ['total', 'observed'])
    total, observed = svtypes.Int(10), svtypes.Int(77)
    install(lambda *args: b'\x01')
    with pytest.raises(ValueError, match='Not enough bytes'):
        invoke({'total': total, 'observed': observed})
    assert (total.value, observed.value) == (10, 77)
