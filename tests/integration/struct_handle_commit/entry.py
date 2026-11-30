import os
import svx
from svtypes import RemoteRefValue
from svx_mirror.review_pkg import Owner
from _svx_value_types.review_pkg import Packet


@svx.export(name="review.run")
def run():
    a, b = Owner(), Owner()
    mode = os.environ['CASE']
    if mode == 'return':
        returned = a.copy_packet()
        assert isinstance(returned, dict)
        assert returned['tag'] == 7 and a.same(returned)
        returned['tag'] = 29
        assert a.tag() == 7
        b.replace(returned)
        b.set_child_n(51)
        assert a.child_n() == 51 and b.tag() == 29
        svx.display('RETURN_PASS')
        return
    old_id = a.packet.child.value
    b_id = b.packet.child.value
    assert old_id.object_number and b_id != old_id
    if mode.startswith('collection_'):
        bad = RemoteRefValue(old_id.target_type_name, 0x7fffffffffffffff)
        if mode == 'collection_fixed':
            a.slots.fixed_items.value = [b_id, bad]
        elif mode == 'collection_dynamic':
            a.slots.dyn_items.value = [b_id, bad]
        elif mode == 'collection_queue':
            a.slots.q.value = [b_id, bad]
        elif mode == 'collection_map':
            a.slots.by_key.value = {'a': b_id, 'b': bad}
        elif mode == 'collection_index':
            a.slots.q[1].value = bad
        elif mode == 'collection_key':
            a.slots.by_key.value['a'] = bad
        raise AssertionError('invalid handle assignment returned')
    snap = a.packet.value
    assert snap['child'] == old_id and snap['tag'] == 7
    a.packet.tag.value = 12
    assert a.tag() == 12 and snap['tag'] == 7
    if mode in ('argument', 'typed'):
        if mode == 'typed':
            arg = Packet()
            arg.tag.value = 7
            arg.child.value = old_id
            b.replace(arg)
        else:
            b.replace(snap)
        assert b.tag() == 7
        b.set_child_n(50)
        assert a.child_n() == 50
        svx.display('ARGUMENT_PASS')
        return
    a.packet.child.value = b_id
    b.set_child_n(88)
    assert a.child_n() == 88 and a.tag() == 12
    svx.display('LEAF_REBIND_PASS')
    a.packet.value = snap
    assert a.child_n() == 11 and b.child_n() == 88 and a.tag() == 7
    svx.display('WHOLE_PASS')
    if mode == 'invalid_whole':
        snap['child'] = RemoteRefValue(old_id.target_type_name, 0x7fffffffffffffff)
        snap['tag'] = 98
        svx.display('BAD_WHOLE_BEGIN')
        a.packet.value = snap
        svx.display('BAD_WHOLE_RETURNED')
    elif mode == 'invalid':
        svx.display('BAD_HANDLE_BEGIN')
        a.packet.child.value = RemoteRefValue(old_id.target_type_name, 0x7fffffffffffffff)
        svx.display('BAD_HANDLE_RETURNED')
    else:
        a.packet.child.value = RemoteRefValue(old_id.target_type_name, 0)
        assert a.child_n() == -1 and b.child_n() == 88
        svx.display('NULL_REBIND_PASS')
