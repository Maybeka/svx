import threading
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from tests.integration.ref_assertions import assert_no_other_ref_frames
from svx_mirror.ref_binding_order_control_pkg import Driver

_driver = None


def leaf(value: svtypes.Ref[svtypes.Int], kind: int, receiver):
    expected = 10 if kind == 0 else 20
    assert value.value == expected
    receiver.mark_bound(value.value)
    svx.delay(1)
    assert value.value == expected
    value.value += 1


def row(value: svtypes.Ref[svtypes.Queue[svtypes.Int]], kind: int, receiver):
    leaf(value[receiver.index_once()], kind, receiver)


class PythonDriver(Driver):
    def work(self, rows: svtypes.Ref[svtypes.Queue[svtypes.Queue[svtypes.Int]]],
             kind: svtypes.Int) -> svx.Task:
        row(rows[1], kind.value, self)


@svx.export(name='binding-order.prepare')
def prepare():
    global _driver
    _driver = PythonDriver()
    svx.publish_object('binding-order-driver', _driver)


@svx.export(name='binding-order.check')
def check():
    from svx import _ref_dispatch

    assert_no_other_ref_frames()
