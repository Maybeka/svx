"""Bounded message graphs through real channels; no global registry resets."""

import gc
import weakref

import svtypes
import svx
from tests.integration.channel_type_matrix import MatrixValue, make_value, verify_value


@svx.export(name='channel_session.run')
def run():
    bus = svx.reqrsp_channel('session.matrix', MatrixValue, MatrixValue)
    references = []
    # The source is independently owned; channel receivers use SVX's weak registry.
    source = svtypes.CodecSession(origin=3, retain_objects=False)
    for index in range(1, 1001):
        sent = make_value(index, session=source)
        bus.put(sent)
        preview = bus.rsp.peek()
        actual = bus.get()
        assert actual is preview
        verify_value(actual, index)
        child = actual.first.value
        references.extend((weakref.ref(actual), weakref.ref(child)))
        actual.first.value = None
        actual.shared_node.value = None
        del sent, preview, actual, child
    gc.collect()
    assert all(reference() is None for reference in references)
    svx.display('SVX_CHANNEL_SESSION_PASS messages=1000 collected=2000')
