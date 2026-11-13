import svtypes
import svx
import weakref
from svx_mirror.ref_direction_matrix_pkg import Driver

markers = []
finished = []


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
