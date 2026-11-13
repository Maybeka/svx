import pytest

pytestmark = pytest.mark.usefixtures('dynamic_element_refs')
import svtypes

from svx._ref_continuation import RefFrame, RefOperation, RefResult


def serve(frame, storage):
    step = frame.advance()
    while isinstance(step, RefOperation):
        reply = (storage.read(step.slot, step.descriptor, step.path) if step.operation == 'read'
                 else storage.write(step.slot, step.descriptor, step.path, step.operation, step.payload))
        step = frame.advance(reply)
    assert isinstance(step, RefResult)
    return step.value


def increment(value: svtypes.Ref[svtypes.Int]):
    value.value += 2


def test_fixed_element_forwarding_keeps_one_slot_and_releases_before_frame_exit():
    def inner(value: svtypes.Ref[svtypes.Int]):
        increment(value)

    def work(words: svtypes.Ref[svtypes.Array[svtypes.Int, 2]]):
        inner(words[0])
        return words.value

    def callback(slots):
        result = svtypes.run_checked(work, slots['words'])
        assert not frame._borrows
        return result

    storage = svtypes.MemoryExternalFieldStorage()
    storage.seed('words', svtypes.Array[svtypes.Int, 2](), [3, 4])
    frame = RefFrame(callback, {'words': (svtypes.Array[svtypes.Int, 2](), False)})
    assert isinstance(frame, svtypes.ExternalBorrowPathStorage)
    assert serve(frame, storage) == [5, 4]


def test_fixed_aggregate_element_and_its_member_forward_without_a_snapshot():
    class Packet(svtypes.SvStruct):
        count = svtypes.Int()

    array_type = svtypes.Array[Packet, 2]

    def update(packet: svtypes.Ref[Packet]):
        increment(packet.count)

    def work(packets: svtypes.Ref[array_type]):
        update(packets[0])
        return packets.value

    storage = svtypes.MemoryExternalFieldStorage()
    initial = array_type()
    svtypes.write_value(initial, [{'count': 3}, {'count': 4}])
    storage.seed('packets', array_type(), initial.value)
    frame = RefFrame(lambda slots: svtypes.run_checked(work, slots['packets']),
                     {'packets': (array_type(), False)})
    assert serve(frame, storage) == [{'count': 5}, {'count': 4}]


def test_const_fixed_element_ref_rejects_write_before_transport():
    def work(words: svtypes.Ref[svtypes.Array[svtypes.Int, 2]]):
        increment(words[0])

    frame = RefFrame(lambda slots: svtypes.run_checked(work, slots['words']),
                     {'words': (svtypes.Array[svtypes.Int, 2](), True)})
    # increment first reads its formal, then attempts a write.
    assert isinstance(frame.advance(), RefOperation)
    with pytest.raises(svtypes.ExternalStorageError, match='read-only'):
        frame.advance(svtypes.Int().pack(3))
    assert frame.closed and not frame._borrows


@pytest.mark.parametrize('codec, path', [
    (svtypes.Queue[svtypes.Int](), svtypes.FieldPath().index(0)),
    (svtypes.DynArray[svtypes.Int](), svtypes.FieldPath().index(0)),
    (svtypes.AssocArray[svtypes.String, svtypes.Int](),
     svtypes.FieldPath().key(svtypes.String(), 'key')),
    (svtypes.Queue[svtypes.Array[svtypes.Int, 2]](), svtypes.FieldPath().index(0).index(0)),
])
def test_movable_elements_are_not_misrepresented_as_fixed_path_tokens(codec, path):
    def callback(slots):
        frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), path)

    frame = RefFrame(callback, {'words': (codec, False)})
    with pytest.raises(svtypes.ExternalStorageError,
                       match=r"Ref slot 'words', path segment 0: dynamic-container elements require a live SV element binding"):
        frame.advance()
    assert frame.closed and not frame._borrows


def test_cancel_invalidates_fixed_borrow_and_unwinds_its_lease():
    cleanup = []

    def work(value: svtypes.Ref[svtypes.Int]):
        try:
            return value.value
        finally:
            cleanup.append('done')

    def entry(words: svtypes.Ref[svtypes.Array[svtypes.Int, 2]]):
        return work(words[0])

    frame = RefFrame(lambda slots: svtypes.run_checked(entry, slots['words']),
                     {'words': (svtypes.Array[svtypes.Int, 2](), False)})
    assert isinstance(frame.advance(), RefOperation)
    assert len(frame._borrows) == 1
    token = next(iter(frame._borrows))
    frame.close()
    assert cleanup == ['done']
    assert not frame._borrows
    with pytest.raises(svtypes.ExternalStorageClosedError, match='borrow is closed'):
        frame.read_borrow(token)
