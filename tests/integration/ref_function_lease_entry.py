import weakref
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_function_lease_pkg import Driver, Sink

sink = None
markers = []


class Marker:
    pass


def add(value: svtypes.Ref[svtypes.Int]):
    value.value += 1


def modify(value: svtypes.Ref[svtypes.Int], count: svtypes.Ref[svtypes.Int], note: svtypes.Ref[svtypes.String]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    scratch = svtypes.Int(5)
    assert value.value == 21
    value.value += 3
    assert sink.observe(value) == 24
    assert sink.mix(value, count, scratch, value, note) == 39
    assert value.value == 31 and count.value == 8 and scratch.value == 36
    add(value)
    assert sink.observe(value) == 32
    return value.value


def queue_edit(value: svtypes.Ref[svtypes.Int], words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
               count: svtypes.Ref[svtypes.Int], note: svtypes.Ref[svtypes.String]):
    value.value = 21
    words.value.insert(0, 99)
    assert words.value.pop(2) == 21
    return modify(value, count, note)


def dynamic_edit(value: svtypes.Ref[svtypes.Int], words: svtypes.Ref[svtypes.DynArray[svtypes.Int]],
                 count: svtypes.Ref[svtypes.Int], note: svtypes.Ref[svtypes.String]):
    value.value = 21
    words.value = []
    return modify(value, count, note)


def assoc_edit(value: svtypes.Ref[svtypes.Int], words: svtypes.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]],
               count: svtypes.Ref[svtypes.Int], note: svtypes.Ref[svtypes.String]):
    value.value = 21
    words.value = {'target': 999}
    return modify(value, count, note)


def string_edit(value: svtypes.Ref[svtypes.String], words: svtypes.Ref[svtypes.Queue[svtypes.String]],
                expected_parent: svtypes.String):
    marker = Marker()
    markers.append(weakref.ref(marker))
    words.value = ['replacement']
    assert words.value == ['replacement']
    value.value = 'held'
    sink.prefix(value)
    assert value.value == 'native-held', f'held string: {value.value}'
    assert words.value == ['replacement'], f'detached string changed new queue: {words.value}'
    assert words.value == [expected_parent.value], f'parent queue: {words.value}'


def read_only(value: svtypes.Ref[svtypes.Int], count: svtypes.Ref[svtypes.Int]):
    return sink.observe_update(value, count)


def guard(value: svtypes.Ref[svtypes.Int]):
    assert value.value == 20
    try:
        svx.delay(1)
    except RuntimeError as error:
        assert 'not allowed while executing SV function callback' in str(error)
    else:
        raise AssertionError('function capture allowed a delay')


def fail(value: svtypes.Ref[svtypes.Int]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    value.value = 77
    raise ValueError('expected function failure')


def pair(first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int]):
    return first.value + second.value


class PythonDriver(Driver):
    def queue_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]], count: svtypes.Ref[svtypes.Int],
                   note: svtypes.Ref[svtypes.String]) -> svx.Function[svtypes.Int]:
        return queue_edit(words[1], words, count, note)

    def dynamic_work(self, words: svtypes.Ref[svtypes.DynArray[svtypes.Int]], count: svtypes.Ref[svtypes.Int],
                     note: svtypes.Ref[svtypes.String]) -> svx.Function[svtypes.Int]:
        return dynamic_edit(words[1], words, count, note)

    def assoc_work(self, words: svtypes.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]],
                   count: svtypes.Ref[svtypes.Int], note: svtypes.Ref[svtypes.String]) -> svx.Function[svtypes.Int]:
        return assoc_edit(words['target'], words, count, note)

    def read_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]], count: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return read_only(words[1], count)

    def string_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.String]],
                    expected_parent: svtypes.String) -> svx.Function:
        string_edit(words[0], words, expected_parent)

    def guard_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function:
        guard(words[1])

    def recover_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function[svtypes.Int]:
        try:
            fail(words[1])
        except ValueError as error:
            assert str(error) == 'expected function failure'
        count = svtypes.Int(0)
        result = read_only(words[0], count)
        assert count.value == 10
        return result

    def pair_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function[svtypes.Int]:
        return pair(words[0], words[1])


@svx.export(name='ref-function-lease.prepare')
def prepare():
    global sink
    sink = Sink()
    svx.publish_object('ref-function-lease.sink', sink)
    svx.publish_object('ref-function-lease.driver', PythonDriver())


@svx.export(name='ref-function-lease.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert len(markers) == 5
    for marker in markers:
        assert marker() is None
    assert_no_other_ref_frames()
    print('REF_FUNCTION_LEASE_CLEANUP_PASS', flush=True)
