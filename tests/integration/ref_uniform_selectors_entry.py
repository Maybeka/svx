import svtypes
import svx
from svx_mirror.ref_uniform_selectors_pkg import FunctionDriver, TaskDriver

finalized = []


class PythonFunctionDriver(FunctionDriver):
    def work0(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
              amount: svtypes.Ref[svtypes.Int]) -> svx.Function:
        super().work1(words, amount)
        super().work2(words, amount)
        super().work1(self.values, amount)


class PythonTaskDriver(TaskDriver):
    def work0(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
              amount: svtypes.Ref[svtypes.Int]) -> svx.Task:
        try:
            super().work1(words, amount)
            super().work2(words, amount)
            super().work1(self.values, amount)
        finally:
            finalized.append(True)


@svx.export(name='ref_uniform_selectors.run')
def run():
    from tests.integration.ref_assertions import assert_no_other_ref_frames

    function_driver = PythonFunctionDriver()
    assert function_driver.execute() == 21
    assert function_driver.values.value == [10, 3]
    svx.close_instance(function_driver)
    assert_no_other_ref_frames()
    svx.display('REF_UNIFORM_SELECTORS_FUNCTION_PASS')

    task_driver = PythonTaskDriver()
    result = svx.Output()
    task_driver.execute(result)
    assert result.value == 21 and task_driver.values.value == [10, 3]
    svx.close_instance(task_driver)
    assert_no_other_ref_frames()
    svx.display('REF_UNIFORM_SELECTORS_TASK_PASS')

    cancelled = PythonTaskDriver()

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

    again = PythonTaskDriver()
    output = svx.Output()
    again.execute(output)
    assert output.value == 21 and finalized == [True, True, True]
    svx.close_instance(again)
    assert_no_other_ref_frames()
    svx.display('REF_UNIFORM_SELECTORS_CANCEL_REUSE_PASS')
