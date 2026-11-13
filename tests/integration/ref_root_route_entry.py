import svtypes
import svx
import weakref
from svx_mirror.root_route_pkg import Driver, InheritedDriver, ProbeMiddle

driver = None
cancelled = False
cancelled_marker = None
inherited_driver = None
inherited_cancelled = False
inherited_marker = None
field_markers = []
field_finished = []


class Marker:
    pass


class PythonDriver(Driver):
    def relay(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        if value.value == -1:
            return super().relay(value)
        super().watch(value)
        return value.value

    def relay_task(self, value: svtypes.Ref[svtypes.Int]) -> svx.Task:
        global cancelled, cancelled_marker
        cancel = value.value == -1
        marker = Marker()
        if cancel:
            cancelled_marker = weakref.ref(marker)
        try:
            super().settle(value, 2)
            value.value += 1
        finally:
            if cancel:
                cancelled = True

    def probe(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        super().probe(value)
        value.value += 10

    def probe_call(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        super().probe_call(value)
        value.value += 20

    def probe_0(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        super().probe_0(value)
        value.value += 30

    def root_cycle(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return super().root_cycle(value)

    def aliases(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int]) -> svx.Function:
        super().aliases(second, first)

    def typed(self, first: svtypes.Ref[svtypes.Int], label: svtypes.Ref[svtypes.String],
              second: svtypes.Ref[svtypes.Int], voltage: svtypes.Ref[svtypes.Real],
              previous: svtypes.Output[svtypes.Int], total: svtypes.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return super().typed(second, label, first, voltage, previous, total)

    def edit_queue(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                   count: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        result = super().edit_queue(words, count)
        words.value.append(count.value)
        return result

    def clear(self, peer: svtypes.Ref[svtypes.RemoteRef['sv://root_route_pkg/Driver']]) -> svx.Function:
        super().clear(peer)
        assert peer.value.is_null

    def watch(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        value.value += 1

    def apply(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int],
              step: svtypes.Int, mode: svtypes.Int, previous: svtypes.Output[svtypes.Int],
              total: svtypes.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        if mode.value == 1:
            result = super().apply(second, first, step.value, mode.value, previous, total)
        elif mode.value == 2:
            result = super().apply(first, first, step.value, mode.value, previous, total)
        elif mode.value == 4:
            result = super().apply(self.saved_first, second, step.value, mode.value, previous, total)
        elif mode.value == 5:
            result = super().apply(self.saved_first, self.saved_first, step.value, mode.value, previous, total)
        elif mode.value == 7:
            previous.value = first.value
            super().aliases(second, first)
            result = first.value * 100 + second.value
        elif mode.value == 8:
            previous.value = first.value
            super().watch(second)
            result = first.value * 100 + second.value
        else:
            result = super().apply(first, second, step.value, mode.value, previous, total)
        first.value += 1
        return result

    def timed(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int],
              step: svtypes.Int, mode: svtypes.Int, previous: svtypes.Output[svtypes.Int],
              total: svtypes.Inout[svtypes.Int]) -> svx.Task:
        global cancelled, cancelled_marker
        marker = Marker()
        if mode.value in (3, 6, 9):
            cancelled_marker = weakref.ref(marker)
        try:
            if mode.value in (7, 9):
                previous.value = first.value
                super().settle(second, step.value)
            elif mode.value == 8:
                super().apply(second, first, step.value, mode.value, previous, total)
            elif mode.value in (4, 6):
                super().timed(self.saved_first, self.saved_second, step.value,
                              3 if mode.value == 6 else mode.value, previous, total)
            else:
                super().timed(first, second, step.value, mode.value, previous, total)
            first.value += 1
        finally:
            if mode.value in (3, 6, 9):
                cancelled = True


class PythonInherited(InheritedDriver):
    def inherited_fields(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        Driver.watch(self, self.child_value)
        Driver.watch(self, self.child_words[1])
        value.value = self.child_value.value

    def inherited_fields_task(self, value: svtypes.Ref[svtypes.Int]) -> svx.Task:
        marker = Marker()
        field_markers.append(weakref.ref(marker))
        try:
            Driver.settle(self, self.child_words[1], 2)
            value.value = self.child_words[1].value
        finally:
            field_finished.append(True)

    def relay(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        super().watch(value)
        return value.value

    def relay_task(self, value: svtypes.Ref[svtypes.Int]) -> svx.Task:
        super().settle(value, 2)

    def route(self, child: svtypes.Ref[svtypes.Int], mode: svtypes.Int,
              previous: svtypes.Output[svtypes.Int], total: svtypes.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        previous.value = child.value
        if mode.value == 0:
            result = super().apply(child, child, 2, 0, previous, total)
        elif mode.value == 1:
            super().watch(self.saved_first)
            result = self.saved_first.value
        elif mode.value == 2:
            super().watch(self.child_value)
            result = self.child_value.value
        elif mode.value == 3:
            super().probe(child)
            result = child.value
        elif mode.value == 4:
            Driver.probe(self, child)
            result = child.value
        else:
            ProbeMiddle.probe(self, child)
            result = child.value
        child.value += 1
        return result

    def route_task(self, child: svtypes.Ref[svtypes.Int], mode: svtypes.Int) -> svx.Task:
        global inherited_cancelled, inherited_marker
        marker = Marker()
        if mode.value == 3:
            inherited_marker = weakref.ref(marker)
        try:
            if mode.value == 0:
                super().settle(child, 2)
            elif mode.value in (1, 3):
                super().settle(self.child_value, 2)
            else:
                super().settle(self.saved_first, 2)
            child.value += 1
        finally:
            if mode.value == 3:
                inherited_cancelled = True


@svx.export(name='root-route.prepare')
def prepare():
    global driver, inherited_driver
    driver = PythonDriver()
    svx.publish_object('root-route-driver', driver)
    inherited_driver = PythonInherited()
    svx.publish_object('root-route-inherited', inherited_driver)


@svx.export(name='root-route.check-inherited-fields')
def check_inherited_fields():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert field_finished == [True, True]
    for marker in field_markers:
        assert marker() is None
    assert_no_other_ref_frames()
    print('ROOT_ROUTE_INHERITED_FIELD_CLEANUP_PASS', flush=True)


@svx.export(name='root-route.check-inherited')
def check_inherited():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert inherited_cancelled and inherited_marker() is None
    assert_no_other_ref_frames()
    print('ROOT_ROUTE_INHERITED_CANCEL_PASS', flush=True)


@svx.export(name='root-route.check')
def check():
    from svx import _ref_dispatch
    assert cancelled and cancelled_marker() is None
    assert len(_ref_dispatch._calls._frames) == 1
    print('ROOT_ROUTE_PYTHON_PASS', flush=True)
