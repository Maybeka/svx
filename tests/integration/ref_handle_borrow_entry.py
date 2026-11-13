"""Ref holder integration probe; capability opt-in is isolated to this fixture."""
import os

import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from tests.integration.ref_assertions import assert_no_other_ref_frames

Handle = svtypes.RemoteRef[
    'sv-vif://ref_handle_bus/full' if os.environ.get('SVX_REF_VIF_BORROW') == '1'
    else 'sv://ref_handle_borrow_pkg/Item']


def swap(first: svtypes.Ref[Handle], second: svtypes.Ref[Handle]):
    original_first = first.value
    original_second = second.value
    assert original_first != original_second
    svx.delay(2)
    assert first.value == original_first and second.value == original_second
    first.value = original_second
    second.value = original_first
    assert first.value == original_second and second.value == original_first


def work(items: svtypes.Ref[svtypes.Queue[Handle]]):
    swap(items[1], items[2])


@svx.export(name='ref_handle_borrow.prepare')
def prepare():
    from tests.integration import ref_backend_probe
    with svtypes.checked_library_sources(ref_backend_probe.__file__):
        ref_backend_probe.install_handle(Handle, work)


@svx.export(name='ref_handle_borrow.check')
def check():
    assert_no_other_ref_frames()
