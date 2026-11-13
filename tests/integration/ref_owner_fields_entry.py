import threading
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_owner_fields_pkg import Owner


_owners = []
_observed = []
_finalized = []
_typed_observed = []

ItemRef = svtypes.RemoteRef['sv://ref_owner_fields_pkg/Item']
VifRef = svtypes.RemoteRef['sv-vif://ref_owner_bus/full']


def modify_nested(value: svtypes.Ref[svtypes.Int], owner):
    assert value.value == 80
    owner.ready.value = 1
    svx.delay(2)
    assert value.value == 81
    value.value = 82
    _typed_observed.append('nested')


def clear_item(value: svtypes.Ref[ItemRef], owner):
    identity = value.value
    assert identity.object_number > 0
    owner.ready.value = 1
    svx.delay(1)
    assert value.value == identity
    value.value = None
    _typed_observed.append('item')


def clear_port(value: svtypes.Ref[VifRef], owner):
    identity = value.value
    assert identity.object_number > 0
    owner.ready.value = 1
    svx.delay(1)
    assert value.value == identity
    value.value = None
    _typed_observed.append('vif')


def modify(value: svtypes.Ref[svtypes.Int], owner, expected: int, mode: int):
    try:
        assert value.value == expected
        owner.ready.value = 1
        if mode in (4, 5):
            owner.mark_bound()
        svx.delay(10 if mode == 2 else 3 if mode == 4 else 1)
        assert value.value == (21 if mode == 4 else expected)
        value.value += 1
        _observed.append(value.value)
    finally:
        _finalized.append(mode)


class PythonOwner(Owner):
    def cancel_work(self):
        self.host_work(2)

    def work(self, mode) -> svx.Task:
        if mode == 6:
            modify_nested(self.packets[0].rows[1], self)
            return
        if mode == 7:
            clear_item(self.items[0], self)
            return
        if mode == 8:
            clear_port(self.ports[0], self)
            return
        target = self if mode in (0, 2, 4, 5) else self.other
        if mode == 1:
            assert self.peer.value.object_number > 0
        modify(target.values[1], target, 200 if mode == 1 else 20, mode)


@svx.export(name='owner-fields.prepare')
def prepare():
    _owners.extend((PythonOwner(), Owner()))
    _owners[0].other = _owners[1]
    svx.publish_object('owner-fields-first', _owners[0])
    svx.publish_object('owner-fields-second', _owners[1])


@svx.export(name='owner-fields.check')
def check():
    from svx import _ref_dispatch
    from svx._ref_continuation import current_ref_frame

    assert _observed == [21, 201, 21, 21, 22, 21]
    assert _finalized == [0, 1, 2, 0, 5, 4, 9]
    assert _typed_observed == ['nested', 'item', 'vif']
    assert list(_ref_dispatch._calls._frames.values()) == [current_ref_frame()]
    assert [thread for thread in threading.enumerate() if thread.name == 'svx-ref'] == [threading.current_thread()]


@svx.export(name='owner-fields.work')
def work():
    modify(_owners[0].values[1], _owners[0], 20, 9)


@svx.export(name='owner-fields.cancel')
def cancel():
    group = svx.fork_join_none([_owners[0].cancel_work])
    svx.delay(1)
    assert _owners[0].ready.value == 1
    group.kill()
    assert _finalized == [0, 1, 2]
    assert _owners[0].values.value == [10, 20, 30]
