import weakref
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)

@svx.sv_mirror('sv://ref_function_field_pkg/Driver')
class Driver(svx.SVMirror):
    pass

sink = None
owner = None
other_owner = None
markers = []
task_markers = []
task_exits = 0
worker = None
second_worker = None
view_markers = []
view_finished = []
view_outputs = []


class Marker:
    pass


def modify(value: svtypes.Ref[svtypes.Int], count: svtypes.Ref[svtypes.Int],
           note: svtypes.Ref[svtypes.String]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    scratch = svtypes.Int(5)
    owner.words.value = []
    assert value.value == 20
    assert sink.mix(value, count, scratch, value, note) == 35
    assert value.value == 27 and count.value == 8 and scratch.value == 32
    assert owner.words.value == []
    return value.value


def modify_roots(value: svtypes.Ref[svtypes.Int], words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                 count: svtypes.Ref[svtypes.Int], note: svtypes.Ref[svtypes.String]):
    result = modify(value, count, note)
    # This native call uses only original roots while a foreign field is held.
    assert sink.inspect(words, count) == 11
    return result


def modify_string(value: svtypes.Ref[svtypes.String]):
    owner.names.value = ['replacement']
    sink.prefix(value)
    assert value.value == 'native-original', f'held String value: {value.value}'
    assert owner.names.value == ['replacement'], f'new String queue: {owner.names.value}'


def fail(value: svtypes.Ref[svtypes.Int]):
    value.value = 77
    raise ValueError('expected field failure')


def plain_field(mode: svtypes.Int):
    scratch = svtypes.Int(5)
    note = svtypes.String('plain')
    if mode.value == 0:
        result = sink.mix(owner.fixed_values[1], owner.counter, scratch, owner.fixed_values[1], note)
    elif mode.value == 1:
        result = sink.mix(owner.words[1], owner.counter, scratch, owner.words[1], note)
    elif mode.value == 2:
        result = sink.mix(owner.words[0], owner.words[1], scratch, owner.words[0], owner.names[0])
        assert owner.words.value == [30, 21, 30] and scratch.value == 35
        assert owner.names.value == ['plain-native']
        return result
    elif mode.value == 3:
        result = sink.mix(owner.words[0], other_owner.words[1], scratch, owner.words[0], other_owner.names[0])
        assert owner.words.value == [30, 20, 30] and other_owner.words.value == [10, 21, 30]
        assert other_owner.names.value == ['plain-native'] and scratch.value == 35
        return result
    elif mode.value == 4:
        result = sink.mix(owner.words[0], owner.rows[0].grid[1], scratch, owner.words[0], owner.names[0])
        assert owner.rows[0].grid.value == [10, 21] and scratch.value == 35
        return result
    else:
        result = sink.mix(owner.rows[0].grid[1], owner.words[0], scratch, owner.rows[0].grid[1], owner.names[0])
        assert owner.rows[0].grid.value == [10, 30] and owner.words.value == [11, 20, 30]
        assert scratch.value == 35
        return result
    assert owner.counter.value == 8 and scratch.value == 32 and note.value == 'plain-native'
    return result


def plain_string(value: svtypes.Ref[svtypes.String]):
    sink.prefix(value)
    return value.value


def forward_pair(first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int],
                 note: svtypes.Ref[svtypes.String]):
    assert first.value == 10 and second.value == 20
    second.value += 1
    assert second.value == 21
    second.value -= 1
    scratch = svtypes.Int(5)
    result = sink.mix(first, second, scratch, first, note)
    assert first.value == 30 and second.value == 21
    assert scratch.value == 35
    return result


def rooted_field(value: svtypes.Ref[svtypes.Int], count: svtypes.Ref[svtypes.Int]):
    scratch = svtypes.Int(5)
    note = svtypes.String('root')
    result = sink.mix(value, count, scratch, value, note)
    assert sink.root_count(count) == 8
    assert value.value == 27 and count.value == 8 and scratch.value == 32
    assert note.value == 'root-native'
    return result


def rooted_words_field(value: svtypes.Ref[svtypes.Int], words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                       count: svtypes.Ref[svtypes.Int]):
    result = rooted_field(value, count)
    assert sink.inspect(words, count) == 11
    return result


@svx.inheritance_class()
class Hooks:
    def __init__(self):
        raise RuntimeError('static source instances must not be constructed')

    @staticmethod
    @svx.inheritance_method
    def rooted_words(words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                     count: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return rooted_words_field(owner.words[1], words, count)

    @staticmethod
    @svx.inheritance_method
    def rooted(count: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return rooted_field(owner.words[1], count)

    @staticmethod
    @svx.inheritance_method
    def rooted_again(count: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return rooted_field(owner.words[1], count)

    @staticmethod
    @svx.inheritance_method
    def plain(mode: svtypes.Int) -> svx.Function[svtypes.Int]:
        return plain_field(mode)

    @staticmethod
    @svx.inheritance_method
    def bare() -> svx.Function[svtypes.Int]:
        return plain_field(1)

    @staticmethod
    @svx.inheritance_method
    def rename() -> svx.Function[svtypes.String]:
        return plain_string(owner.names[0])


@svx.inheritance_class()
class Worker:
    @svx.inheritance_method
    def edit(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int],
             note: svtypes.Ref[svtypes.String], observed: svtypes.Output[svtypes.Int],
             total: svtypes.Inout[svtypes.Int], depth: svtypes.Int) -> svx.Function[svtypes.Int]:
        if depth.value:
            return second_worker.edit(first, second, note, observed, total, 0)
        result = forward_pair(first, second, note)
        observed.value = second.value
        total.value += result
        return result

    @svx.inheritance_method
    def wait_pair(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int],
                  note: svtypes.Ref[svtypes.String], observed: svtypes.Output[svtypes.Int],
                  total: svtypes.Inout[svtypes.Int], depth: svtypes.Int) -> svx.Task:
        marker = Marker()
        view_markers.append(weakref.ref(marker))
        try:
            if depth.value:
                second_worker.wait_pair(first, second, note, observed, total, 0)
            else:
                scratch = svtypes.Int(5)
                sink.wait_mix(first, second, scratch, first, note)
                observed.value = second.value
                total.value += first.value + second.value
        finally:
            view_finished.append(depth.value)


class PythonDriver(Driver):
    def multi_view(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                   names: svtypes.Ref[svtypes.Queue[svtypes.String]]) -> svx.Function[svtypes.Int]:
        observed = svtypes.Int(0)
        total = svtypes.Int(4)
        result = worker.edit(words[0], words[1], names[0], observed, total, 1)
        assert observed.value == 21 and total.value == 55
        assert words.value == [30, 21, 30] and names.value == ['view-native']
        return result

    def multi_view_task(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                        names: svtypes.Ref[svtypes.Queue[svtypes.String]]) -> svx.Task:
        observed = svtypes.Int(0)
        total = svtypes.Int(4)
        try:
            worker.wait_pair(words[0], words[1], names[0], observed, total, 1)
            assert observed.value == 21 and total.value == 55
        finally:
            view_outputs.append((observed.value, total.value))

    def multi(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function[svtypes.Int]:
        scratch = svtypes.Int(5)
        result = sink.mix(words[0], words[1], scratch, words[0], owner.names[0])
        assert words.value == [30, 21, 30] and scratch.value == 35
        return result

    def multi_task(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                   external_write: svtypes.Bit[1]) -> svx.Task:
        global task_exits
        marker = Marker()
        task_markers.append(weakref.ref(marker))
        scratch = svtypes.Int(5)
        try:
            sink.wait_mix(words[0], words[1], scratch, words[0], owner.names[0])
        finally:
            task_exits += 1
        if external_write.value:
            assert words.value == [32, 23, 30] and scratch.value == 37
        else:
            assert words.value == [30, 21, 30] and scratch.value == 35

    def keyed(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
              counts: svtypes.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]],
              names: svtypes.Ref[svtypes.Queue[svtypes.String]]) -> svx.Function[svtypes.Int]:
        return forward_pair(words[0], counts['selected'], names[0])

    def string_pair(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                    names: svtypes.Ref[svtypes.Queue[svtypes.String]]) -> svx.Function:
        sink.prefix_pair(words[0], names[0], names[1])

    def directions(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function[svtypes.Int]:
        observed = svtypes.Int()
        total = svtypes.Int(4)
        result = sink.directions(words[2], observed, total, words[0], words[1], words[0], owner.names[0])
        assert observed.value == 51 and total.value == 34
        return result

    def plain(self, mode: svtypes.Int, observed: svtypes.Output[svtypes.Int],
              total: svtypes.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        result = plain_field(mode)
        observed.value = owner.counter.value
        total.value += result
        return result

    def bare(self) -> svx.Function[svtypes.Int]:
        return plain_field(1)

    def rename(self) -> svx.Function[svtypes.String]:
        return plain_string(owner.names[0])

    def work(self, count: svtypes.Ref[svtypes.Int], note: svtypes.Ref[svtypes.String]) -> svx.Function[svtypes.Int]:
        result = modify(owner.words[1], count, note)
        # Dispatch original-root-only native calls through the source receiver.
        assert self.root_value(count) == 8
        modify_string(owner.names[0])
        try:
            fail(self.stored[1])
        except ValueError as error:
            assert str(error) == 'expected field failure'
        assert self.stored.value == [10, 77, 30]
        return result

    def work_named(self, tally: svtypes.Ref[svtypes.Int],
                   message: svtypes.Ref[svtypes.String]) -> svx.Function[svtypes.Int]:
        initial = tally.value
        assert self.root_value(tally) == initial
        tally.value += 2
        message.value += '-forwarded'
        return int(self.root_value(tally))

    def roots(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]], count: svtypes.Ref[svtypes.Int],
              note: svtypes.Ref[svtypes.String]) -> svx.Function[svtypes.Int]:
        result = modify_roots(owner.words[1], words, count, note)
        assert self.root_value(count) == 8
        return result


@svx.export(name='ref-function-field.prepare')
def prepare():
    global sink, owner, other_owner, worker, second_worker
    from svx_mirror.ref_function_field_pkg import Owner, Sink
    from svx_py.tests.integration.ref_function_field_entry import Worker as BoundWorker
    worker = BoundWorker()
    second_worker = BoundWorker()
    sink = Sink()
    owner = Owner()
    other_owner = Owner()
    owner.words.value = [10, 20, 30]
    owner.names.value = ['original']
    driver = PythonDriver()
    driver.stored.value = [10, 20, 30]
    svx.publish_object('ref-function-field.driver', driver)
    svx.publish_object('ref-function-field.owner', owner)
    svx.publish_object('ref-function-field.sink', sink)
    svx.publish_object('ref-function-field.other', other_owner)


@svx.export(name='ref-function-field.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert len(markers) == 2
    for marker in markers:
        assert marker() is None
    assert task_exits == 4 and len(task_markers) == 4
    for marker in task_markers:
        assert marker() is None
    assert len(view_markers) == 6 and view_finished == [0, 1, 0, 1, 0, 1]
    assert view_outputs == [(21, 55), (0, 4), (21, 55)]
    for marker in view_markers:
        assert marker() is None
    assert not owner._svx_field_storage._borrows and not owner._svx_field_storage._field_borrows
    assert not other_owner._svx_field_storage._borrows and not other_owner._svx_field_storage._field_borrows
    assert_no_other_ref_frames()
    print('REF_FUNCTION_FIELD_CLEANUP_PASS', flush=True)
