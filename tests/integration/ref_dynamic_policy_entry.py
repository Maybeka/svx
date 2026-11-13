import svtypes
import svx
from svx_mirror.ref_dynamic_policy_pkg import Driver, Sink

enabled = False
sink = None
rejections = 0


def increment(value: svtypes.Ref[svtypes.Int]):
    sink.increment(value)


def read_input(value: svtypes.Int):
    return value.value


def write_output(value: svtypes.Output[svtypes.Int]):
    value.value = 80


def update_inout(value: svtypes.Inout[svtypes.Int]):
    value.value += 2


def input_pair(first: svtypes.Int, second: svtypes.Int):
    first.value += 1
    return first.value + second.value


def copyout_pair(first: svtypes.Output[svtypes.Int], second: svtypes.Inout[svtypes.Int]):
    first.value = 11
    second.value += 1


def ordinary_python_values(values):
    total = count = 0
    for index, value in enumerate(values):
        total += index + value
        count += 1
    ordered = sorted(values, key=lambda value: -value)
    assert sum(value for value in ordered) == total - sum(range(count))
    record = {'kind': 'sample', 'count': count, 'temporary': True}
    del record['temporary']
    match record:
        case {'kind': 'sample', 'count': observed}:
            assert observed == count
        case _:
            raise AssertionError('ordinary Python match changed behavior')
    return total


class PythonDriver(Driver):
    def check(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
              dynamic_words: svtypes.Ref[svtypes.DynArray[svtypes.Int]],
              assoc_words: svtypes.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]],
              count: svtypes.Ref[svtypes.Int]):
        global rejections
        assert ordinary_python_values(words.value) == 10
        assert getattr(self, 'fixed_words')[0].value == self.fixed_words[0].value
        try:
            forbidden = lambda: words.value
        except svtypes.CheckedAccessError:
            pass
        else:
            raise AssertionError('Ref was retained in a lambda closure')
        assert input_pair(words[0], dynamic_words[0]) == 31
        assert words[0].value == 10 and dynamic_words[0].value == 20
        copyout_pair(words[0], dynamic_words[0])
        assert words[0].value == 11 and dynamic_words[0].value == 21
        words[0].value = 10
        dynamic_words[0].value = 20
        assert sink.input_pair(words[0], dynamic_words[0]) == 30
        sink.copyout_pair(words[0], dynamic_words[0])
        assert words[0].value == 11 and dynamic_words[0].value == 21
        words[0].value = 10
        dynamic_words[0].value = 20
        if enabled:
            increment(words[0])
            increment(dynamic_words[0])
            increment(assoc_words['key'])
            increment(self.stored[0])
        else:
            try:
                increment(words[0])
            except (svtypes.ExternalStorageError, svtypes.CheckedAccessError) as error:
                assert 'disabled by default' in str(error) and 'words' in str(error)
                rejections += 1
            else:
                raise AssertionError('queue element Ref accepted without consent')
            try:
                increment(dynamic_words[0])
            except (svtypes.ExternalStorageError, svtypes.CheckedAccessError) as error:
                assert 'disabled by default' in str(error) and 'dynamic_words' in str(error)
                rejections += 1
            else:
                raise AssertionError('dynamic array element Ref accepted without consent')
            try:
                increment(assoc_words['key'])
            except (svtypes.ExternalStorageError, svtypes.CheckedAccessError) as error:
                assert 'disabled by default' in str(error) and 'assoc_words' in str(error)
                rejections += 1
            else:
                raise AssertionError('associative element Ref accepted without consent')
            try:
                increment(self.stored[0])
            except (svtypes.ExternalStorageError, svtypes.CheckedAccessError) as error:
                assert 'disabled by default' in str(error) and 'stored' in str(error)
                rejections += 1
            else:
                raise AssertionError('field element Ref accepted without consent')
        # Scalar and fixed-array element Ref work without opting in. Whole
        # containers remain usable, including resize when no element Ref is held.
        increment(count)
        increment(self.fixed_words[0])
        words[0].value += 1
        self.stored[0].value += 1
        assert read_input(words[0]) == (14 if enabled else 11)
        write_output(dynamic_words[0])
        update_inout(assoc_words['key'])
        words.value.append(40)

    def work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
             dynamic_words: svtypes.Ref[svtypes.DynArray[svtypes.Int]],
             assoc_words: svtypes.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]],
             count: svtypes.Ref[svtypes.Int]) -> svx.Function:
        self.check(words, dynamic_words, assoc_words, count)

    def task_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                  dynamic_words: svtypes.Ref[svtypes.DynArray[svtypes.Int]],
                  assoc_words: svtypes.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]],
                  count: svtypes.Ref[svtypes.Int]) -> svx.Task:
        self.check(words, dynamic_words, assoc_words, count)


@svx.export(name='ref-dynamic-policy.prepare')
def prepare():
    global sink
    sink = Sink()
    driver = PythonDriver()
    driver.stored.value = [50]
    driver.fixed_words.value = [60, 70]
    svx.publish_object('ref-dynamic-policy.driver', driver)


@svx.export(name='ref-dynamic-policy.enable')
def enable():
    global enabled
    assert rejections == 8
    svx.enable_dynamic_element_refs(assume_stable=True)
    enabled = True


@svx.export(name='ref-dynamic-policy.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert rejections == 8
    assert_no_other_ref_frames()
    print('REF_DYNAMIC_POLICY_CLEANUP_PASS', flush=True)
    print('REF_ORDINARY_PYTHON_CAPABILITIES_PASS', flush=True)
