import struct

import pytest
pytestmark = pytest.mark.usefixtures('dynamic_element_refs')
import svtypes

from svx import inheritance
from svx._ref_continuation import RefFrame, RefResult
from svx._ref_outbound import lease_route
from svx.declarations import _svtypes_binding


def test_field_only_class_gets_native_binding_targets_without_new_generation_targets():
    from dataclasses import replace
    from svx.inheritance import Field, ForeignClass, Manifest, Method, Parameter, _type_binding
    from svx.ref_roots import bind_lineage_methods, bind_receiver_ids
    from svx.ref_fields import emit_provider

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='field binding'), 'field binding', allow_void=False)
    parent = ForeignClass('sv://fields/Parent', 'sv', 'fields::Parent', (), None,
                          fields=(Field('count', binding), Field('base_only', binding)))
    owner = ForeignClass('sv://fields/Owner', 'sv', 'fields::Owner', (), None,
                         fields=(Field('count', binding),), base_lineage=(parent,))
    method = Method('sv://fields/Sink#update', 'update', (Parameter('value', binding, 'ref'),),
                    None, None, 'function', False, False, False)
    another = replace(method, canonical_id='sv://fields/Sink#update_again', name='update_again')
    sink = ForeignClass('sv://fields/Sink', 'sv', 'fields::Sink', (method, another), None)
    manifest = Manifest('test', '2.0.0', 1, (), (owner, sink))
    bound = bind_receiver_ids(bind_lineage_methods(manifest, {owner.canonical_id: (parent,)}))
    actual = bound.classes[0]
    assert not actual.methods and len(bound.classes) == 2
    assert actual.ref_native_targets is bound.classes[1].ref_native_targets
    assert tuple(identity for identity, _ in actual.ref_native_fields) == (
        'sv://fields/Owner.count', 'sv://fields/Parent.base_only')
    assert tuple(target.canonical_id for target in actual.ref_native_targets) == (method.canonical_id, another.canonical_id)
    interfaces, lines = emit_provider(actual)
    assert len(interfaces) == 2
    text = '\n'.join(lines)
    assert 'this.count' in text and 'this.base_only' in text
    assert 'sv://fields/Owner.count' in text and 'sv://fields/Parent.count' not in text
    assert 'invocation.field_owners[depth] != owner_id' in text
    assert 'this.__svx_remote_object_id' not in text
    assert 'target._svx__ref_call_update_0(' in text
    assert 'target._svx__ref_call_update_again_1(' in text
    assert '::pack(' not in text and '::unpack(' not in text


def test_no_ref_manifest_does_not_build_native_field_catalogs():
    from svx.inheritance import Field, ForeignClass, Manifest, _type_binding
    from svx.ref_roots import bind_lineage_methods, bind_receiver_ids

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='ordinary fields'), 'ordinary fields', allow_void=False)
    owner = ForeignClass('sv://fields/Owner', 'sv', 'fields::Owner', (), None, fields=(Field('count', binding),))
    manifest = Manifest('test', '2.0.0', 1, (), (owner,))
    assert bind_lineage_methods(manifest, {owner.canonical_id: ()}) is manifest
    assert bind_receiver_ids(manifest) is manifest


@pytest.mark.parametrize('subpath', [False, True])
def test_lease_field_route_keeps_distinct_owner_ids_and_never_migrates_fields(monkeypatch, subpath):
    from svx.field_storage import SVXFieldStorage, FieldStorageKey

    spec = _svtypes_binding(svtypes.Int, where='lease fields')
    names = ('held', 'first', 'second', 'alias')
    contract = inheritance._CallContract(tuple((name, 'ref', spec) for name in names), (), (), ref_lease_calls=True)
    method = 'sv://fields/Sink#update'
    owner_ids = ((1 << 40) + 5, (1 << 40) + 9)
    storage = SVXFieldStorage()
    class Packet(svtypes.SvStruct):
        count = svtypes.Int()
        samples = svtypes.Array[svtypes.Int, 3]()

    field_id = 'sv://fields/Owner.packet' if subpath else 'sv://fields/Owner.count'
    first_root = svtypes.bind_external_value(Packet() if subpath else svtypes.Int(), storage, FieldStorageKey(owner_ids[0], field_id))
    second_root = svtypes.bind_external_value(Packet() if subpath else svtypes.Int(), storage, FieldStorageKey(owner_ids[1], field_id))
    first = object() if subpath else first_root
    second = object() if subpath else second_root
    codec = svtypes.Queue[svtypes.Int]()
    moved = object()
    original_location = svtypes.external_storage_location

    def callback(slots):
        token = frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(1))
        location = svtypes.ExternalStorageLocation('borrow', frame, svtypes.FieldDescriptor(svtypes.Int()), _token=token)
        def locate(value):
            if value is moved:
                return location
            if subpath and (value is first or value is second):
                position = 0 if value is first else 1
                path = svtypes.FieldPath().member('count') if value is first else svtypes.FieldPath().member('samples').index(2)
                return svtypes.ExternalStorageLocation('field', storage, svtypes.FieldDescriptor(Packet()),
                    _key=FieldStorageKey(owner_ids[position], field_id), _path=path)
            return original_location(value)
        monkeypatch.setattr(svtypes, 'external_storage_location', locate)
        values = dict(zip(names, (moved, first, second, first)))
        route = lease_route(contract, method, values, 7)
        assert route is not None
        with route.bind(contract, values, lambda: None):
            assert route.ref_ids == (0, -1, -1, -1)
            route(b'business')
        frame.release_borrow(token)

    frame = RefFrame(callback, {'words': (codec, False)}, live_borrows=True)
    try:
        assert frame.advance().operation == '_svx__borrow'
        operation = frame.advance(struct.pack('<Q', 101))
        assert operation.slot == '_svx__lease:101' and operation.operation == '_svx__invoke'
        offset = 0
        for kind, expected in ((svtypes.String(), method), (svtypes.Bit[64](), 7),
                               (svtypes.Queue[svtypes.LongInt](), [0, -1, -1, -1]),
                               (svtypes.Queue[svtypes.Bit[64]](), [0, owner_ids[0], owner_ids[1], owner_ids[0]]),
                               (svtypes.Queue[svtypes.String](), ['', field_id, field_id, field_id])):
            actual, width = kind.unpack(operation.payload[offset:])
            assert actual == expected
            offset += width
        from svx.field_storage import _field_operation_wire, _path_wire
        paths, width = svtypes.Queue[svtypes.Queue[svtypes.Bit[8]]]().unpack(operation.payload[offset:])
        first_path = svtypes.FieldPath().member('count') if subpath else svtypes.FieldPath()
        second_path = svtypes.FieldPath().member('samples').index(2) if subpath else svtypes.FieldPath()
        assert paths == [[], *(list(_field_operation_wire(_path_wire(path), 'read', None))
                               for path in (first_path, second_path, first_path))]
        offset += width
        assert operation.payload[offset:] == b'business'
        assert frame.advance(b'').operation == '_svx__release'
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()
        first_root.close()
        second_root.close()
        storage.close()


@pytest.mark.parametrize('route_name', ['root_route', 'lease_route'])
def test_native_routes_honor_public_readonly_location_before_binding_fields(monkeypatch, route_name):
    from svx import _ref_outbound
    from svx.field_storage import SVXFieldStorage, FieldStorageKey

    storage = SVXFieldStorage()
    key = FieldStorageKey(7, 'sv://fields/Owner.count')
    view = svtypes.bind_external_value(svtypes.Int(), storage, key, readonly=True)
    spec = _svtypes_binding(svtypes.Int, where='readonly field')
    contract = inheritance._CallContract((('value', 'ref', spec),), (), (),
                                         ref_root_calls=True, ref_lease_calls=True)

    def callback(slots):
        with pytest.raises(svtypes.ExternalStorageError, match='sv://fields/Sink#update.value: external Ref slot is read-only'):
            getattr(_ref_outbound, route_name)(contract, 'sv://fields/Sink#update', {'value': view}, 7)

    frame = RefFrame(callback, {})
    frame.root_method_ids = ('sv://fields/Sink#update',)
    frame.root_receiver_id = 7
    try:
        assert frame.advance() == RefResult(None)
    finally:
        frame.close()
        view.close()
        storage.close()


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_field_only_route_without_ref_frame_uses_matching_native_entry(monkeypatch, timing):
    from svx import _native
    from svx.field_storage import SVXFieldStorage, FieldStorageKey
    from svx.callback_context import blocking_operations_disallowed
    from svx.errors import SVXContextError

    storage = SVXFieldStorage()
    view = svtypes.bind_external_value(svtypes.Int(), storage, FieldStorageKey(7, 'sv://fields/Owner.count'))
    spec = _svtypes_binding(svtypes.Int, where='direct field')
    contract = inheritance._CallContract((('value', 'ref', spec),), (), (), timing=timing, ref_lease_calls=True)
    calls = []
    monkeypatch.setattr(_native, 'inheritance_call_sv_static', lambda *args, **kwargs: calls.append((args, kwargs)) or b'response')
    route = lease_route(contract, 'sv://fields/Sink#update', {'value': view}, 9)
    try:
        assert route is not None and route.frame is None and route.identity is None
        with route.bind(contract, {'value': view}, lambda: None):
            assert route.ref_ids == (-1,)
            with blocking_operations_disallowed('executing test SV function callback'):
                if timing == 'task':
                    with pytest.raises(SVXContextError, match='Sink#update is not allowed while executing test SV function callback'):
                        route(b'')
                    assert not calls
                else:
                    assert route(b'') == b'response'
            if timing == 'task':
                assert route(b'') == b'response'
        assert calls[0][0][:2] == ('svx://ref-slots', 'invoke_fields:9:sv://fields/Sink#update')
        assert calls[0][1] == {'function': timing == 'function'}
    finally:
        view.close()
        storage.close()
