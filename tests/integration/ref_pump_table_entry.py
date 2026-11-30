import svtypes
import svx
from svx_mirror.ref_pump_table_pkg import Driver

finalized = []


class PythonDriver(Driver):
    def work0(self, value: svtypes.Ref[svtypes.Bit[8]], amount: svtypes.Ref[svtypes.Int]) -> svx.Task:
        local = svtypes.Bit[9]()
        local.value = 1
        assert amount.value == 3
        try:
            super().work1(local, amount)
            assert amount.value == 9
            assert local.value == 10
            super().work0(value, amount)
            assert value.value == 10
        finally:
            finalized.append(True)


@svx.export(name='ref_pump_table.run')
def run():
    driver = PythonDriver()
    result = svx.Output()
    driver.execute(result)
    assert result.value == 10
    svx.close_instance(driver)
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
    svx.display('REF_PUMP_TABLE_LIVE_ALIAS_PASS')

    cancelled = PythonDriver()

    def invoke():
        output = svtypes.Int()
        cancelled.execute(output)

    group = svx.fork_join_none([invoke])
    svx.delay(0.25)
    group.kill()
    group.await_()
    assert finalized == [True, True]
    assert_no_other_ref_frames()
    svx.close_instance(cancelled)
    svx.delay(1)
    again = PythonDriver()
    again_result = svx.Output()
    again.execute(again_result)
    assert again_result.value == 10
    assert finalized == [True, True, True]
    svx.close_instance(again)
    assert_no_other_ref_frames()
    svx.display('REF_PUMP_TABLE_CANCEL_REUSE_PASS')
