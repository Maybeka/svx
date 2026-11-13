import threading
import os

import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_cli_borrow_pkg import Driver
from tests.integration.ref_assertions import assert_no_other_ref_frames

_driver = None


def increment(value: svtypes.Ref[svtypes.Int]):
    assert value.value == 20
    svx.delay(2)
    assert value.value == 20
    value.value += 1
    assert value.value == 21


def edit_row(row: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
    increment(row[1])


def concurrent_leaf(value: svtypes.Ref[svtypes.Int], duration: int):
    assert value.value == 20
    svx.delay(duration)
    assert value.value == 20
    value.value = 21


def concurrent_row(row: svtypes.Ref[svtypes.Queue[svtypes.Int]], duration: int):
    concurrent_leaf(row[1], duration)


class PythonDriver(Driver):
    finished_order = []

    def work(self, values: svtypes.Ref[svtypes.Queue[svtypes.Queue[svtypes.Int]]]) -> svx.Task:
        if os.environ.get('SVX_REF_CLI_BIND') == '1':
            edit_row(values[self.mark()])
        else:
            edit_row(values[1])

    def concurrent(self, values: svtypes.Ref[svtypes.Queue[svtypes.Queue[svtypes.Int]]],
                   duration: svtypes.Int) -> svx.Task:
        if os.environ.get('SVX_REF_CLI_NONLIFO') == '1':
            from tests.integration import ref_cli_borrow_framework

            with svtypes.checked_library_sources(ref_cli_borrow_framework.__file__):
                ref_cli_borrow_framework.non_lifo(values, duration.value)
        else:
            concurrent_row(values[1], duration.value)
        self.finished_order.append(duration.value)


@svx.export(name='ref_cli_borrow.prepare')
def prepare():
    global _driver
    _driver = PythonDriver()
    svx.publish_object('ref-cli-driver', _driver)


@svx.export(name='ref_cli_borrow.check')
def check():
    from svx import _ref_dispatch

    assert_no_other_ref_frames()


@svx.export(name='ref_cli_borrow.check_concurrent')
def check_concurrent():
    assert _driver.finished_order == [1, 3]
    check()


@svx.export(name='ref_cli_borrow.cancel')
def cancel():
    group = svx.fork_join_none([_driver.host])
    svx.delay(1)
    group.kill()
    group.await_()
    check()
    _driver.host()
    assert _driver.stored.value == [[1, 2], [10, 21, 30], [40, 50]]
    check()
