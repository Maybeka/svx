import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
import gc
import weakref
from svx._ref_continuation import current_ref_frame
from svx_mirror.ref_owner_fields_pkg import Owner
from tests.integration.ref_assertions import assert_no_other_ref_frames

owner = None
other = None
finished = 0
other_finished = 0
seen_frames = []


def hold(value: svtypes.Ref[svtypes.Int], target, duration: int, expected: int):
    seen_frames.append(weakref.ref(current_ref_frame()))
    try:
        assert value.value == expected
        target.ready.value = 1
        if duration:
            svx.delay(duration)
        assert value.value == expected
        value.value += 1
    finally:
        if target is owner:
            global finished
            finished += 1
        else:
            global other_finished
            other_finished += 1


@svx.export(name='start-disable.prepare')
def prepare():
    global owner, other
    owner = Owner()
    other = Owner()
    owner.values.value = [10, 20, 30]
    other.values.value = [100, 200, 300]
    svx.publish_object('start-disable-owner', owner)
    svx.publish_object('start-disable-other', other)


@svx.export(name='start-disable.long')
def long_call():
    hold(owner.values[1], owner, 10, 20)


@svx.export(name='start-disable.other')
def other_call():
    hold(other.values[1], other, 3, 200)


@svx.export(name='start-disable.check')
def check():
    assert finished == owner.bound_count.value
    assert owner.values.value == [10, 20, 30]
    assert other.values.value == ([100, 201, 300] if other_finished else [100, 200, 300])
    assert_no_other_ref_frames()
    assert not owner._svx_field_storage._field_borrows
    assert not other._svx_field_storage._field_borrows
    gc.collect()
    for reference in seen_frames:
        assert reference() is None, 'a retired callback frame remains strongly referenced'


@svx.export(name='start-disable.recover')
def recover():
    hold(owner.values[1], owner, 0, 20)
    assert owner.values.value == [10, 21, 30]
    assert finished == 5 and other_finished == 1
    gc.collect()
    for reference in seen_frames[:-1]:
        assert reference() is None
    assert_no_other_ref_frames()
