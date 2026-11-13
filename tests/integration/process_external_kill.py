import gc
import weakref
import svx
from tests.integration.ref_assertions import assert_no_other_ref_frames

finished = []


class Sentinel:
    pass


def immediate():
    pass


@svx.export(name='process-external-kill.run')
def run():
    sentinel = Sentinel()
    reference = weakref.ref(sentinel)

    def child(held=sentinel):
        try:
            assert held is not None
            svx.delay(100)
        finally:
            finished.append('finally')

    group = svx.fork_join_none((child,))
    del sentinel, child
    svx.delay(2)
    assert finished == ['finally']
    assert group.status() is svx.ProcessStatus.KILLED, group.status()
    group.await_()
    del group
    collected = svx.fork_join((immediate,))
    del collected
    gc.collect()
    assert reference() is None, 'externally killed child callable remains retained'
    assert_no_other_ref_frames()
    svx.display('PROCESS_EXTERNAL_KILL_PASS')
