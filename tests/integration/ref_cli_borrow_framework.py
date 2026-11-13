"""Framework-side lease qualification using only public SvTypes interfaces."""

import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)


def non_lifo(values: svtypes.Ref[svtypes.Queue[svtypes.Queue[svtypes.Int]]], duration: int):
    location = svtypes.external_storage_location(values)
    assert location is not None and location.kind == 'field' and not location.path.segments
    view = svtypes.bind_external_value(location.descriptor, location.storage, location.key,
                                      readonly=location.readonly, session=location.session)
    parent = svtypes.borrow_element(view, 1)
    child = None
    try:
        child = parent.child(svtypes.FieldPath().index(1))
        parent.close()
        assert child.value == 20
        svx.delay(duration)
        assert child.value == 20
        child.value = 21
    finally:
        if child is not None:
            child.close()
        parent.close()
        view.close()
    try:
        child.value
    except svtypes.ExternalStorageClosedError:
        pass
    else:
        raise AssertionError('closed child lease remained usable')
