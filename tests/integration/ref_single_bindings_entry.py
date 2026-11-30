import svtypes
import svx

svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_single_bindings_pkg import Driver
from tests.integration.ref_assertions import assert_no_other_ref_frames


class PythonDriver(Driver):
    def function_work(self, values: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function:
        self.bump(values[0])
        assert self.observe(values[0]) == 4
        local = svtypes.Int(10)
        self.bump(local)
        assert self.observe(local) == 11
        self.bump(self.count)
        assert self.observe(self.count) == 21

    def task_work(self, values: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Task:
        self.bump(values[0])
        self.grow(values[0])
        assert self.observe(values[0]) == 7
        self.inspect(values[0])
        assert self.seen.value == 7
        local = svtypes.Int(10)
        self.grow(local)
        self.inspect(local)
        assert local.value == self.seen.value == 12
        self.grow(self.count)
        self.inspect(self.count)
        assert self.count.value == self.seen.value == 23


driver = None


@svx.export(name='ref_single_bindings.prepare')
def prepare():
    global driver
    driver = PythonDriver()
    svx.publish_object('single-bindings', driver)


@svx.export(name='ref_single_bindings.check')
def check():
    assert_no_other_ref_frames()
