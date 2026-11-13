import svtypes
import svx
import weakref

sink = None
source = None
worker = None
second_worker = None
cancel_outputs = []
worker_markers = []
worker_finished = []


class Marker:
    pass


@svx.sv_mirror('sv://ref_static_pkg/Source')
class Source(svx.SVMirror):
    pass


def increment(value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int]):
    value.value += 1
    assert alias_value.value == value.value


@svx.inheritance_class()
class Hooks:
    @staticmethod
    @svx.inheritance_method
    def closed_ref(value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                   delta: svtypes.Int) -> svx.Function[svtypes.Int]:
        from svx_mirror.ref_static_pkg import Services, package_edit
        observed = svtypes.Int(0)
        total = svtypes.Int(4)
        result = Services.edit(value, alias_value, delta, observed, total)
        assert result == 2 * value.value and observed.value == alias_value.value
        previous = value.value
        result = package_edit(value, alias_value, 1, observed, total)
        assert value.value == previous + 1 and observed.value == alias_value.value
        assert total.value == 4 + previous + value.value
        return result

    @staticmethod
    @svx.inheritance_method
    def closed_wait(value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                    delta: svtypes.Int) -> svx.Task:
        from svx_mirror.ref_static_pkg import Services, package_wait
        previous = value.value
        Services.wait_value(value, delta)
        assert alias_value.value == previous + delta.value
        package_wait(value, delta.value + 1)
        assert alias_value.value == previous + 2 * delta.value + 1

    @staticmethod
    @svx.inheritance_method
    def edit(value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
             delta: svtypes.Int) -> svx.Function[svtypes.Int]:
        increment(value, alias_value)
        return sink.edit(value, alias_value, delta)

    @staticmethod
    @svx.inheritance_method
    def wait_value(value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                   delta: svtypes.Int) -> svx.Task:
        increment(value, alias_value)
        svx.delay(1)
        sink.wait_value(value, delta)
        assert alias_value.value == value.value


@svx.inheritance_class()
class Worker:
    @svx.inheritance_method
    def closed_ref(self, value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                   delta: svtypes.Int, observed: svtypes.Output[svtypes.Int],
                   total: svtypes.Inout[svtypes.Int], depth: svtypes.Int) -> svx.Function[svtypes.Int]:
        if depth.value:
            return second_worker.closed_ref(value, alias_value, delta, observed, total, depth.value - 1)
        from svx_py.tests.integration.ref_static_entry import Hooks as BoundHooks
        result = BoundHooks.closed_ref(value, alias_value, delta)
        observed.value = alias_value.value
        total.value += value.value
        return result

    @svx.inheritance_method
    def closed_wait(self, value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                    delta: svtypes.Int, observed: svtypes.Output[svtypes.Int],
                    total: svtypes.Inout[svtypes.Int], depth: svtypes.Int) -> svx.Task:
        marker = Marker()
        worker_markers.append(weakref.ref(marker))
        try:
            if depth.value:
                second_worker.closed_wait(value, alias_value, delta, observed, total, depth.value - 1)
            else:
                from svx_py.tests.integration.ref_static_entry import Hooks as BoundHooks
                BoundHooks.closed_wait(value, alias_value, delta)
                observed.value = alias_value.value
                total.value += value.value
        finally:
            worker_finished.append(depth.value)


class PythonSource(Source):
    def closed_ref(self, value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                   delta: svtypes.Int) -> svx.Function[svtypes.Int]:
        observed = svtypes.Int(0)
        total = svtypes.Int(4)
        result = worker.closed_ref(value, alias_value, delta, observed, total, 1)
        assert observed.value == alias_value.value and total.value == 4 + value.value
        return result

    def closed_wait(self, value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                    delta: svtypes.Int) -> svx.Task:
        observed = svtypes.Int(0)
        total = svtypes.Int(4)
        worker.closed_wait(value, alias_value, delta, observed, total, 1)
        assert observed.value == alias_value.value and total.value == 4 + value.value


@svx.export(name='ref-static.prepare')
def prepare():
    global sink, source, worker, second_worker
    from svx_mirror.ref_static_pkg import Sink
    from svx_py.tests.integration.ref_static_entry import Worker as BoundWorker
    sink = Sink()
    worker = BoundWorker()
    second_worker = BoundWorker()
    source = PythonSource()


@svx.export(name='ref-static.local')
def local():
    from svx_mirror.ref_static_pkg import Services, package_edit, package_wait, package_grow
    from svx_py.tests.integration.ref_static_entry import Hooks as BoundHooks
    value = svtypes.Int(10)
    observed = svtypes.Int(0)
    total = svtypes.Int(3)
    words = svtypes.Queue[svtypes.Int]()
    words.value = [1, 2]
    assert Services.edit(value, value, 2, observed, total) == 24
    assert value.value == 12 and observed.value == 12 and total.value == 15
    assert package_edit(value, value, 3, observed, total) == 30
    assert value.value == 15 and observed.value == 15 and total.value == 30
    Services.wait_value(value, 1)
    package_wait(value, 2)
    assert value.value == 18
    assert BoundHooks.edit(value, value, 2) == 42
    assert value.value == 21
    package_grow(words)
    assert words.value == [1, 2, 99]
    assert source.exercise() == 69
    assert worker.closed_ref(value, value, 1, observed, total, 1) == 46
    assert value.value == 23
    source.exercise_wait(observed)
    assert observed.value == 15
    print('REF_STATIC_LOCAL_PASS', flush=True)


@svx.export(name='ref-static.cancel')
def cancel():
    observed = svtypes.Int(0)
    try:
        source.exercise_wait(observed)
        raise AssertionError('cancelled generated-view callback resumed its tail')
    finally:
        cancel_outputs.append(observed.value)


@svx.export(name='ref-static.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
    assert cancel_outputs == [0]
    assert worker_finished == [0, 1, 0, 1]
    assert len(worker_markers) == 4
    for marker in worker_markers:
        assert marker() is None
    print('REF_STATIC_CANCEL_PASS', flush=True)
    print('REF_STATIC_CLEANUP_PASS', flush=True)
