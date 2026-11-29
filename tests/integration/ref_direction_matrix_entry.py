import svtypes
import svx
import weakref
from svx_mirror.ref_direction_matrix_pkg import Driver

markers = []
finished = []
waiting_group = None


class Marker:
    pass


class PythonDriver(Driver):
    def outer_input(self, value: svtypes.Int, mode: svtypes.Int):
        self.forward(value, mode.value)
        return value.value

    def outer_output(self, value: svtypes.Output[svtypes.Int], mode: svtypes.Int):
        value.value = 4
        self.forward(value, mode.value)
        return value.value

    def outer_inout(self, value: svtypes.Inout[svtypes.Int], mode: svtypes.Int):
        self.forward(value, mode.value)
        return value.value

    def outer_ref(self, value: svtypes.Ref[svtypes.Int], mode: svtypes.Int):
        if mode.value < 0:
            svx.set_exception_policy(svx.REPORT)
            try:
                if mode.value == -1:
                    svx.delay(0)
                elif mode.value == -2:
                    self.task_ref(value)
                elif mode.value == -3:
                    svx.channel('ref-test').put_payload(b'x')
                elif mode.value == -4:
                    svx.channel('ref-test').get_payload()
                elif mode.value == -5:
                    svx.channel('ref-test').peek_payload()
                elif mode.value == -6:
                    svx.fork_join((lambda: None,))
                elif mode.value == -7:
                    svx.fork_join_any((lambda: None,))
                elif mode.value == -8:
                    waiting_group.await_()
            except BaseException:
                print('REF_ILLEGAL_WAIT_CAUGHT', flush=True)
            return value.value
        if mode.value == 0:
            channel = svx.channel('ref-try')
            assert channel.try_get_payload() is None
            assert channel.try_put_payload(b'x')
            assert channel.try_put_payload(b'y')
            assert channel.try_get_payload().data == b'x'
            assert channel.try_get_payload().data == b'y'
            assert channel.try_get_payload() is None
        self.forward(value, mode.value)
        return value.value

    def forward(self, value: svtypes.Ref[svtypes.Int], mode: svtypes.Int):
        if mode.value == 0:
            self.inner_input(value)
        elif mode.value == 1:
            self.inner_output(value)
        elif mode.value == 2:
            self.inner_inout(value)
        else:
            self.inner_ref(value)

    def outer_task_input(self, value: svtypes.Int, mode: svtypes.Int):
        marker = Marker()
        markers.append(weakref.ref(marker))
        try:
            self.forward_task(value, mode.value)
        finally:
            finished.append(mode.value)

    def outer_task_output(self, value: svtypes.Output[svtypes.Int], mode: svtypes.Int):
        value.value = 4
        self.forward_task(value, mode.value)

    def outer_task_inout(self, value: svtypes.Inout[svtypes.Int], mode: svtypes.Int):
        self.forward_task(value, mode.value)

    def outer_task_ref(self, value: svtypes.Ref[svtypes.Int], mode: svtypes.Int):
        self.forward_task(value, mode.value)

    def forward_task(self, value: svtypes.Ref[svtypes.Int], mode: svtypes.Int):
        if mode.value == 0:
            self.task_input(value)
        elif mode.value == 1:
            self.task_output(value)
        elif mode.value == 2:
            self.task_inout(value)
        else:
            self.task_ref(value)


@svx.export(name='ref-direction-matrix.prepare')
def prepare():
    global waiting_group
    if svx.plusargs.REF_ILLEGAL_WAIT == '-8':
        waiting_group = svx.fork_join_none((lambda: svx.delay(10),))
    svx.publish_object('ref-direction-matrix', PythonDriver())


@svx.export(name='ref-direction-matrix.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert finished == [0, 1, 2, 3, 3]
    assert len(markers) == 5
    for reference in markers:
        assert reference() is None
    assert_no_other_ref_frames()
    print('REF_DIRECTION_MATRIX_CANCEL_PASS', flush=True)
