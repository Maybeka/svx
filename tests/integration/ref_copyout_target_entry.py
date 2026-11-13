import svtypes
import svx
from svx_mirror.ref_copyout_target_pkg import Driver

_driver = None


class PythonDriver(Driver):
    produced_finishes = 0
    exchanged_finishes = 0

    def produce(self, item: svtypes.Output[svtypes.Int]) -> svx.Task:
        try:
            item.value = 77
            svx.delay(2)
        finally:
            self.produced_finishes += 1

    def exchange(self, item: svtypes.Inout[svtypes.Int]) -> svx.Task:
        try:
            assert item.value == 20
            item.value = 77
            svx.delay(2)
        finally:
            self.exchanged_finishes += 1


@svx.export(name='ref-copyout-target.prepare')
def prepare():
    global _driver
    _driver = PythonDriver()
    svx.publish_object('ref-copyout-target-driver', _driver)


@svx.export(name='ref-copyout-target.check')
def check():
    assert _driver.produced_finishes == 7
    assert _driver.exchanged_finishes == 1
