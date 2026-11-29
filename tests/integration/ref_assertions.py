"""Account for the current frame and any explicitly identified live siblings."""

import threading

from svx import _ref_dispatch
from svx._ref_continuation import current_ref_frame


def assert_no_other_ref_frames(*live_siblings):
    current = current_ref_frame()
    expected = set(live_siblings)
    if current is not None:
        expected.add(current)
    assert set(_ref_dispatch._calls._frames.values()) == expected
    workers = {thread for thread in threading.enumerate() if thread.name == 'svx-ref'}
    assert workers == {frame._worker for frame in expected}
