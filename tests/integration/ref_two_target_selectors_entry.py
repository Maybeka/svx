import svtypes
import svx
from svx_mirror.ref_two_target_selectors_pkg import Driver

finalized = []


class PythonDriver(Driver):
    def first(self, value: svtypes.Ref[svtypes.Int],
              amount: svtypes.Ref[svtypes.Int]) -> svx.Task:
        try:
            super().second(value, value)
            assert value.value == 8
            super().second(self.stored, amount)
        finally:
            finalized.append(True)


@svx.export(name='ref_two_target_selectors.run')
def run():
    from tests.integration.ref_assertions import assert_no_other_ref_frames

    driver = PythonDriver()
    result = svx.Output()
    driver.execute(result)
    assert result.value == 24 and driver.stored.value == 16
    svx.close_instance(driver)
    assert_no_other_ref_frames()
    svx.display('REF_TWO_TARGET_SELECTORS_LIVE_ALIAS_PASS')

    cancelled = PythonDriver()

    def invoke():
        output = svtypes.Int()
        cancelled.execute(output)

    group = svx.fork_join_none([invoke])
    svx.delay(0.25)
    group.kill()
    group.await_()
    assert finalized == [True, True]
    svx.close_instance(cancelled)
    assert_no_other_ref_frames()
    svx.delay(1)

    again = PythonDriver()
    result = svx.Output()
    again.execute(result)
    assert result.value == 24 and finalized == [True, True, True]
    svx.close_instance(again)
    assert_no_other_ref_frames()
    svx.display('REF_TWO_TARGET_SELECTORS_CANCEL_REUSE_PASS')
