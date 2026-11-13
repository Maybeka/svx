"""Internal integration checks, excluding only the executing export frame."""

import threading

from svx import _ref_dispatch
from svx._ref_continuation import current_ref_frame


def assert_no_other_ref_frames():
    current = current_ref_frame()
    expected = [] if current is None else [current]
    assert list(_ref_dispatch._calls._frames.values()) == expected
    workers = [thread for thread in threading.enumerate() if thread.name == 'svx-ref']
    assert workers == ([] if current is None else [threading.current_thread()])
