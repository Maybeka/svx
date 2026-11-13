import json
import struct

import pytest
import svtypes

from svx._ref_continuation import RefFrame, RefOperation, RefResult
from svx.field_storage import FieldStorageKey, SVXFieldStorage, bind_projected_fields, projected_field_identities

pytestmark = pytest.mark.usefixtures('dynamic_element_refs')


def decode_path(encoded):
    path = svtypes.FieldPath()
    for segment in json.loads(encoded):
        if segment['kind'] == 'index':
            path = path.index(segment['index'])
        elif segment['kind'] == 'member':
            path = path.member(segment['name'])
        else:
            raise AssertionError('fixed-path fixture only uses members and indices')
    return path


class MemoryTransport:
    def __init__(self, codec, value):
        self.storage = svtypes.MemoryExternalFieldStorage()
        self.descriptor = svtypes.FieldDescriptor(codec)
        self.storage.seed((91, 'sv://borrow/Owner.words'), codec, value)
        self.calls = 0

    def read_field(self, object_id, field_id, descriptor, path):
        self.calls += 1
        return self.storage.read((object_id, field_id), self.descriptor, decode_path(path))

    def write_field(self, object_id, field_id, descriptor, path, operation, payload):
        self.calls += 1
        return self.storage.write((object_id, field_id), self.descriptor, decode_path(path),
                                  svtypes.FieldOperation(operation), payload)


def projected(codec, value):
    class Owner(svtypes.SvObject):
        words = codec

    owner = Owner()
    transport = MemoryTransport(codec, value)
    storage = SVXFieldStorage(transport)
    bind_projected_fields(owner, 91,
        projected_field_identities(owner, {'words': 'sv://borrow/Owner.words'}), storage=storage)
    return owner, storage, transport


def increment(value: svtypes.Ref[svtypes.Int]):
    value.value += 2


def test_projected_fixed_element_ref_uses_existing_typed_field_transport():
    owner, storage, _ = projected(svtypes.Array[svtypes.Int, 2](), [3, 4])

    def work(item):
        increment(item.words[0])
        return item.words.value

    assert isinstance(storage, svtypes.ExternalBorrowPathStorage)
    assert svtypes.run_checked(work, owner) == [5, 4]
    assert not storage._borrows


def test_projected_nested_aggregate_borrow_and_member_use_independent_tokens():
    class Packet(svtypes.SvStruct):
        count = svtypes.Int()

    array = svtypes.Array[Packet, 2]()
    svtypes.write_value(array, [{'count': 3}, {'count': 4}])
    owner, storage, _ = projected(svtypes.Array[Packet, 2](), array.value)

    def update(packet: svtypes.Ref[Packet]):
        increment(packet.count)

    def work(item):
        update(item.words[0])
        return item.words.value

    assert svtypes.run_checked(work, owner) == [{'count': 5}, {'count': 4}]
    assert not storage._borrows


def test_borrowed_fixed_container_slot_retains_relative_structural_operations():
    owner, storage, _ = projected(svtypes.Array[svtypes.Queue[svtypes.Int], 1](), [[1, 2]])

    def edit(queue: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
        queue.value.append(9)
        queue.value.insert(0, 4)
        removed = queue.value.pop()
        queue.value[0] += 3
        queue.value[1] = 8
        return removed

    def work(item):
        return edit(item.words[0]), item.words.value

    assert isinstance(storage, svtypes.ExternalBorrowFieldStorage)
    assert svtypes.run_checked(work, owner) == (9, [[7, 8, 2]])
    assert not storage._borrows


def test_native_field_pop_keeps_the_encoded_removed_value(monkeypatch):
    from svx.field_storage import _NativeFieldTransport

    payload = svtypes.Int().pack(9)
    monkeypatch.setattr('svx._native.inheritance_call_sv', lambda *args, **kwargs: payload)
    assert _NativeFieldTransport().write_field(91, 'sv://borrow/Owner.words', '{}',
        '[{"kind":"index","index":0}]', 'pop', None) == payload


def test_projected_borrow_backend_close_invalidates_tokens_without_transport():
    owner, storage, transport = projected(svtypes.Array[svtypes.Int, 2](), [3, 4])
    with svtypes.borrow_element(owner.words, 0) as selected:
        assert selected.value == 3
        calls = transport.calls
        storage.close()
        with pytest.raises(svtypes.ExternalStorageClosedError, match='borrow is closed'):
            _ = selected.value
        assert transport.calls == calls
    assert not storage._borrows


def test_projected_dynamic_element_ref_rejects_before_transport_with_field_context():
    owner, storage, transport = projected(svtypes.Queue[svtypes.Int](), [3, 4])

    def work(item):
        increment(item.words[0])

    with pytest.raises(svtypes.CheckedAccessError,
                       match=r"SVX field 'sv://borrow/Owner.words' on object 91, path segment 0") as error:
        svtypes.run_checked(work, owner)
    assert isinstance(error.value.__cause__, svtypes.ExternalStorageError)
    assert transport.calls == 0
    assert not storage._borrows


def test_readonly_field_binding_preserves_permissions_through_fixed_borrow():
    _, storage, transport = projected(svtypes.Array[svtypes.Int, 2](), [3, 4])
    bound = svtypes.bind_external_value(svtypes.Array[svtypes.Int, 2](), storage,
        FieldStorageKey(91, 'sv://borrow/Owner.words'), readonly=True)

    def work(words: svtypes.Ref[svtypes.Array[svtypes.Int, 2]]):
        increment(words[0])

    with pytest.raises(svtypes.ExternalStorageError, match='read-only'):
        svtypes.run_checked(work, bound)
    assert transport.calls == 1  # The read succeeds; no write crosses the boundary.
    assert not storage._borrows


def test_cancelled_ref_callback_releases_projected_field_borrow_without_closing_owner():
    owner, storage, _ = projected(svtypes.Array[svtypes.Int, 2](), [3, 4])
    cleanup = []

    def hold(value: svtypes.Ref[svtypes.Int], wait: svtypes.Ref[svtypes.Int]):
        try:
            value.value += 2
            return wait.value
        finally:
            cleanup.append('done')

    def work(item, wait: svtypes.Ref[svtypes.Int]):
        return hold(item.words[0], wait)

    frame = RefFrame(lambda slots: svtypes.run_checked(work, owner, slots['wait']),
                     {'wait': (svtypes.Int(), False)})
    assert isinstance(frame.advance(), RefOperation)
    assert len(storage._borrows) == 1
    frame.close()
    assert cleanup == ['done'] and not storage._borrows
    assert owner.words.value == [5, 4]


def test_projected_moving_element_uses_current_task_frame_lease_not_transport_path():
    owner, storage, transport = projected(svtypes.Queue[svtypes.Int](), [10, 20])

    def work(item):
        increment(item.words[1])

    frame = RefFrame(lambda slots: svtypes.run_checked(work, owner), {}, owner_fields=True)
    step = frame.advance()
    assert step.slot == '_svx__field:91:sv://borrow/Owner.words'
    assert step.operation == '_svx__borrow' and step.path == svtypes.FieldPath().index(1)
    transport.storage.seed((91, 'sv://borrow/Owner.words'), transport.descriptor, [99])
    actual, released = 20, False
    step = frame.advance(struct.pack('<Q', 101))
    while isinstance(step, RefOperation):
        assert step.slot == '_svx__lease:101' and len(step.path) == 0
        if step.operation == '_svx__release':
            released = True
            reply = b''
        elif step.operation == 'read':
            reply = svtypes.Int().pack(actual)
        else:
            assert step.operation is svtypes.FieldOperation.SET
            actual, consumed = svtypes.Int().unpack(step.payload)
            assert consumed == len(step.payload)
            reply = b''
        step = frame.advance(reply)
    assert isinstance(step, RefResult) and released and actual == 22
    assert not storage._field_borrows and not frame._field_storages
    assert owner.words.value == [99]  # The replacement slot was never used for the borrow.
    assert not storage._closed


def test_cancelled_moving_field_frame_cleans_tokens_but_keeps_owner_usable():
    owner, storage, _ = projected(svtypes.Queue[svtypes.Int](), [10, 20])
    cleanup = []

    def hold(value: svtypes.Ref[svtypes.Int]):
        try:
            return value.value
        finally:
            cleanup.append('done')

    def work(item):
        hold(item.words[1])

    frame = RefFrame(lambda slots: svtypes.run_checked(work, owner), {}, owner_fields=True)
    assert frame.advance().operation == '_svx__borrow'
    assert frame.advance(struct.pack('<Q', 101)).operation == 'read'
    assert len(storage._field_borrows) == 1
    frame.close()
    assert cleanup == ['done'] and not storage._field_borrows
    assert not frame._field_storages and not frame._live_borrows
    assert owner.words.value == [10, 20] and not storage._closed


def test_finished_frame_invalidates_even_framework_retained_field_token():
    owner, storage, _ = projected(svtypes.Queue[svtypes.Int](), [10, 20])
    saved = []

    def framework(slots):
        saved.append(storage.acquire_borrow(FieldStorageKey(91, 'sv://borrow/Owner.words'),
            svtypes.FieldDescriptor(svtypes.Queue[svtypes.Int]()), svtypes.FieldPath().index(1)))

    frame = RefFrame(framework, {}, owner_fields=True)
    assert frame.advance().operation == '_svx__borrow'
    assert isinstance(frame.advance(struct.pack('<Q', 101)), RefResult)
    assert not storage._field_borrows
    with pytest.raises(svtypes.ExternalStorageClosedError, match='Owner.words.*borrow is closed'):
        storage.read_borrow(saved[0])
    assert owner.words.value == [10, 20]
