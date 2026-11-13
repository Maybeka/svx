import gc
import weakref
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx._ref_continuation import current_ref_frame
from svx_mirror.ref_root_owner_fields_pkg import Owner


_owners = []
_finished = []
_values = []
_frames = []


def exercise(count: svtypes.Ref[svtypes.Int], value: svtypes.Ref[svtypes.Int], owner,
             mode: int):
    try:
        assert value.value == 20
        count.value += 1
        owner.ready.value = 1
        svx.delay(10 if mode else 1)
        assert count.value == 99
        assert value.value == 20
        value.value += 2
        count.value += 3
        _values.append(value.value)
    finally:
        _finished.append(mode)


class PythonOwner(Owner):
    def work(self, count: svtypes.Ref[svtypes.Int], mode: svtypes.Int) -> svx.Task:
        _frames.append(weakref.ref(current_ref_frame()))
        exercise(count, self.values[1], self, mode.value)

    def work_queue(self, counts: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Task:
        _frames.append(weakref.ref(current_ref_frame()))
        exercise(counts[1], self.values[1], self, 0)


@svx.export(name='root-owner.prepare')
def prepare():
    _owners.append(PythonOwner())
    svx.publish_object('root-owner', _owners[0])


@svx.export(name='root-owner.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames

    assert _values == [22, 22, 22]
    assert _finished == [0, 1, 0, 0]
    assert not _owners[0]._svx_field_storage._field_borrows
    assert_no_other_ref_frames()
    gc.collect()
    assert len(_frames) == 4
    for reference in _frames:
        assert reference() is None
