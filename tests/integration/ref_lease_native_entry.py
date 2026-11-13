import weakref
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_lease_native_pkg import Driver, Sink, Owner

sink = None
markers = []
finished = []
local_results = []
note_results = []
string_results = []
field_results = []
subfield_results = []
direct_results = []
nested_results = []
nested_sink = None
other_sink = None
first_owner = None
second_owner = None


class Marker:
    pass


def operate(value: svtypes.Ref[svtypes.Int]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    local_value = svtypes.Int(5)
    note = svtypes.String('initial')
    previous = svx.Output()
    total = svx.Inout(7)
    try:
        sink.mix(value, local_value, value, note, previous, total)
        assert previous.value == 20 and total.value == 13
        assert local_value.value == 6
        assert note.value == 'initial-function'
        assert sink.observe(value) == 25
        sink.advance_mix(value, local_value, note, 2)
        assert local_value.value == 24
        assert note.value == 'initial-function-begin-end'
        assert value.value == 43
        sink.edit(value, value)
        assert value.value == 48
    finally:
        local_results.append(local_value.value)
        note_results.append(note.value)
        finished.append(True)


class PythonDriver(Driver):
    def work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Task:
        operate(words[1])

    def field_work(self) -> svx.Task:
        operate(self.stored[1])

    def dynamic_work(self, words: svtypes.Ref[svtypes.DynArray[svtypes.Int]]) -> svx.Task:
        operate(words[1])

    def assoc_work(self, words: svtypes.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]]) -> svx.Task:
        operate(words['target'])

    def read_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Task:
        read_only(words[1])

    def string_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.String]]) -> svx.Task:
        operate_string(words[1])

    def fields_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Task:
        operate_fields(words[1])

    def subfields_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Task:
        operate_subfields(words[1])

    def field_function(self) -> svx.Function[svtypes.Int]:
        return sink.observe_update(first_owner.packet.samples[2], second_owner.grid[1][2])

    def field_function_task(self) -> svx.Function:
        local_value = svtypes.Int(5)
        sink.field_mix(first_owner.packet.count, first_owner.packet.samples[2], second_owner.grid[1][2],
                       first_owner.packet.samples[2], second_owner.label, local_value)

    def direct_fields(self) -> svx.Task:
        operate_direct()

    def nested_fields(self) -> svx.Task:
        nested_sink.nested(first_owner.count)


class PythonSink(Sink):
    def notify(self) -> svx.Task:
        marker = Marker()
        markers.append(weakref.ref(marker))
        local_value = svtypes.Int(5)
        try:
            if first_owner.count.value == -99:
                nested_sink.nested(first_owner.count)
            other_sink.advance_mix(first_owner.count, local_value, second_owner.label, 2)
        finally:
            nested_results.append(local_value.value)


def read_only(value: svtypes.Ref[svtypes.Int]):
    assert sink.observe(value) == 20
    local_value = svtypes.Int(3)
    assert sink.observe_update(value, local_value) == 20
    assert local_value.value == 23
    first_owner.count.value = 0
    assert sink.observe_update(value, first_owner.count) == 20
    assert first_owner.count.value == 20


def operate_string(value: svtypes.Ref[svtypes.String]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    local_value = svtypes.Int(5)
    previous = svx.Output()
    total = svx.Inout(7)
    try:
        sink.mix(local_value, local_value, local_value, value, previous, total)
        assert previous.value == 5 and total.value == 18 and local_value.value == 11
        sink.advance_mix(local_value, local_value, value, 2)
        assert value.value == 'external-end' and local_value.value == 34
    finally:
        string_results.append(local_value.value)


def operate_fields(value: svtypes.Ref[svtypes.Int]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    local_value = svtypes.Int(5)
    try:
        sink.field_mix(value, first_owner.count, second_owner.count, first_owner.count,
                       second_owner.label, local_value)
        assert local_value.value == 88
    finally:
        field_results.append(local_value.value)


def operate_subfields(value: svtypes.Ref[svtypes.Int]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    local_value = svtypes.Int(5)
    try:
        assert sink.observe_update(value, first_owner.packet.count) == 20
        sink.field_mix(value, first_owner.packet.samples[-1], second_owner.grid[1][2],
                       first_owner.packet.samples[2], second_owner.label, local_value)
        assert local_value.value == 88
    finally:
        subfield_results.append(local_value.value)


def operate_direct():
    marker = Marker()
    markers.append(weakref.ref(marker))
    local_value = svtypes.Int(5)
    try:
        sink.field_mix(first_owner.packet.count, first_owner.packet.samples[2], second_owner.grid[1][2],
                       first_owner.packet.samples[2], second_owner.label, local_value)
        assert local_value.value == 88
    finally:
        direct_results.append(local_value.value)


@svx.export(name='ref-lease-native.prepare')
def prepare():
    global sink, first_owner, second_owner, nested_sink, other_sink
    sink = Sink()
    svx.publish_object('ref-lease-native.sink', sink)
    svx.publish_object('ref-lease-native.driver', PythonDriver())
    first_owner = Owner()
    second_owner = Owner()
    svx.publish_object('ref-lease-native.first', first_owner)
    svx.publish_object('ref-lease-native.second', second_owner)
    nested_sink = PythonSink()
    other_sink = Sink()
    svx.publish_object('ref-lease-native.nested', nested_sink)
    svx.publish_object('ref-lease-native.other', other_sink)


@svx.export(name='ref-lease-native.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert len(finished) == 8
    assert local_results == [24, 24, 24, 24, 13, 13, 13, 13]
    assert note_results == ['initial-function-begin-end'] * 4 + ['initial-function-begin'] * 4
    assert string_results == [34, 20]
    assert field_results == [88, 19]
    assert subfield_results == [88, 19]
    assert direct_results == [88, 19]
    assert nested_results == [23, 12]
    for marker in markers:
        assert marker() is None
    assert_no_other_ref_frames()
    print('REF_LEASE_NATIVE_CLEANUP_PASS', flush=True)
