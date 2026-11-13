"""Relative-child holder integration; opt-in remains local to this fixture."""

import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from tests.integration.ref_assertions import assert_no_other_ref_frames


def increment(value: svtypes.Ref[svtypes.Int]):
    assert value.value == 20
    svx.delay(2)
    assert value.value == 20
    value.value += 1
    assert value.value == 21


def row_work(row: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
    increment(row[1])


def work(rows: svtypes.Ref[svtypes.Queue[svtypes.Queue[svtypes.Int]]]):
    row_work(rows[1])


@svx.export(name='ref_child_borrow.prepare')
def prepare():
    from tests.integration import ref_backend_probe
    with svtypes.checked_library_sources(ref_backend_probe.__file__):
        ref_backend_probe.install_child(work)


@svx.export(name='ref_child_borrow.check')
def check():
    assert_no_other_ref_frames()


@svx.export(name='ref_child_borrow.cancel')
def cancel():
    from svx import _native

    def invoke():
        _native.inheritance_call_sv(904, 'probe.run', b'')

    group = svx.fork_join_none([invoke])
    svx.delay(1)
    group.kill()
    group.await_()
    check()
    _native.inheritance_call_sv(904, 'probe.run', b'')
    check()
