import svtypes
import svx
from contextvars import ContextVar
from svx_mirror.detach_pkg import Gate, child as sv_child, mark


seen = []
gate = None
group = None
caller_tag = ContextVar('detached_caller', default=None)


def child():
    seen.append('started')
    if svx.plusargs.EXCHANGE is not None:
        from svx.inheritance import call_sv
        from svx.errors import SVXRemoteError
        caller_tag.set('child')
        item = Override()
        result, current = svx.Output(), svx.Inout(9)
        item.exchange(7, result, current)
        assert (result.value, current.value) == (9, 18)
        try:
            call_sv(999999, 'unknown', b'')
        except SVXRemoteError as error:
            assert error.code == 'unknown_object'
        else:
            raise AssertionError('missing receiver accepted')
        assert caller_tag.get() == 'child'
        mark(1)
        svx.display('DETACH_EXCHANGE_PASS')
        return
    if svx.plusargs.SV_TASK_PREFIX is not None:
        sv_child()
        return
    mark(0)
    svx.delay(1, 'ns')
    mark(1)


class Override(Gate):
    def sample(self, value):
        assert caller_tag.get() == 'child'
        mark(0)
        return value + 2

    def launch(self):
        global group
        group = svx.fork_join_none([child])
        return len(seen)

    def launch_copy(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        global group
        snapshot = value.value

        def later():
            assert snapshot == 17
            try:
                value.value = 99
            except (svtypes.CheckedAccessError, svtypes.ExternalStorageClosedError):
                svx.display('DETACH_RETIRED_REF_PASS')
            else:
                raise AssertionError('fork extended the lifetime of an SV Ref formal')
            child()

        group = svx.fork_join_none([later])
        return len(seen)


@svx.export(name='detach.prepare')
def prepare():
    global gate
    gate = Override()
    svx.publish_object('detach.gate', gate)


@svx.export(name='detach.task')
def task():
    group = svx.fork_join_none([child])
    assert not seen
    svx.display(f'DETACH_TASK_AT_RETURN {len(seen)}')
    if svx.plusargs.PRE_KILL is not None:
        group.kill()
        assert group.status() is svx.ProcessStatus.KILLED
    else:
        group.await_()
        assert group.status() is svx.ProcessStatus.FINISHED


@svx.export(name='detach.confirm')
def confirm():
    expected = (svx.ProcessStatus.KILLED if svx.plusargs.BEFORE is not None or
                svx.plusargs.AFTER is not None else svx.ProcessStatus.FINISHED)
    group.await_()
    assert group.status() is expected
