"""Internal holder-test setup; business callbacks still enter run_checked."""
import os

import svtypes
import svx
from svx import _ref_dispatch
from svx._ref_continuation import current_ref_frame


def _install(method, receiver, slots, invoke):
    original = _ref_dispatch.start

    def start(object_id, method_id, payload, function_context=False, protect_native=False):
        if method_id != method:
            return original(object_id, method_id, payload, function_context, protect_native)
        assert object_id == receiver and payload == b'' and not function_context
        identity = _ref_dispatch._calls.start(invoke, slots, live_borrows=True)
        _ref_dispatch._calls._frames[identity].protect_native = protect_native
        return identity

    _ref_dispatch.start = start


def install_handle(handle, work):
    def invoke(bindings):
        svtypes.run_checked(work, bindings['items'])
        return b''

    _install('sv://ref_handle_borrow_pkg/Driver#work', 902,
             {'items': (svtypes.Queue[handle](), False)}, invoke)


def install_child(work):
    def invoke(bindings):
        drain = os.environ.get('SVX_REF_CHILD_DRAIN') == '1'
        if os.environ.get('SVX_REF_CHILD_NONLIFO') == '1' or drain:
            # Qualify backend lifetime independently of checked helper nesting.
            frame = current_ref_frame()
            descriptor = svtypes.FieldDescriptor(svtypes.Queue[svtypes.Queue[svtypes.Int]]())
            parent = frame.acquire_borrow('rows', descriptor, svtypes.FieldPath().index(1))
            child = frame.acquire_borrow_child(parent, svtypes.FieldPath().index(1))
            if not drain:
                frame.release_borrow(parent)
            svx.delay(2)
            value, _ = svtypes.Int().unpack(frame.read_borrow(child))
            assert value == 20
            frame.write_borrow(child, svtypes.Int().pack(21))
            value, _ = svtypes.Int().unpack(frame.read_borrow(child))
            assert value == 21
            if not drain:
                frame.release_borrow(child)
                assert not frame._live_borrows
        else:
            svtypes.run_checked(work, bindings['rows'])
        return b''

    _install('sv://ref_child_borrow_pkg/Driver#work', 903,
             {'rows': (svtypes.Queue[svtypes.Queue[svtypes.Int]](), False)}, invoke)
