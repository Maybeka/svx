"""Python arm of the native/bridged SV program scheduling comparison."""

import svx
from svx_mirror.detach_pkg import child, mark


@svx.export(name="audit.join")
def run():
    def slow():
        mark(0)
        svx.delay(2, "ns")
        mark(1)

    try:
        if svx.plusargs.ANY is not None:
            svx.fork_join_any((child, slow))
        elif svx.plusargs.AWAIT is not None:
            svx.fork_join_none((child, slow)).await_()
        else:
            svx.fork_join((child, slow))
        mark(1)
    finally:
        if svx.plusargs.CLEANUP_FORK is not None:
            svx.display("JOIN_PY_CLEANUP")
            svx.fork_join((slow,))
            svx.display("JOIN_PY_RESTARTED")
