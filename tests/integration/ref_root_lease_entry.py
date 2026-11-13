import weakref
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_root_lease_pkg import Driver, Sink, Owner, packet_t

sink = None
owner = None
markers = []
results = []


class Marker:
    pass


def forward(value: svtypes.Ref[svtypes.Int], count: svtypes.Ref[svtypes.Int],
            packet: svtypes.Ref[packet_t], note: svtypes.Ref[svtypes.String],
            alias_count: svtypes.Ref[svtypes.Int]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    scratch = svtypes.Int(5)
    try:
        assert sink.observe(value, count) == 20
        assert count.value == 25
        assert alias_count.value == 25
        count.value = 5
        sink.mix(value, count, packet.samples[-2], alias_count, note, scratch)
        assert scratch.value == 88
    finally:
        results.append(scratch.value)


def forward_field(value: svtypes.Ref[svtypes.Int], count: svtypes.Ref[svtypes.Int]):
    marker = Marker()
    markers.append(weakref.ref(marker))
    scratch = svtypes.Int(5)
    try:
        sink.mix(value, count, owner.count, count, owner.note, scratch)
        assert scratch.value == 88
    finally:
        results.append(scratch.value)


def rebuild(value: svtypes.Ref[svtypes.Int], words: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
    sink.rebuild(words, value)
    assert value.value == 29
    assert words.value == [99, 10, 30, 55]


class PythonDriver(Driver):
    def work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]], count: svtypes.Ref[svtypes.Int],
             packet: svtypes.Ref[packet_t], note: svtypes.Ref[svtypes.String],
             count_alias: svtypes.Ref[svtypes.Int]) -> svx.Task:
        forward(words[1], count, packet, note, count_alias)

    def read_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                  count: svtypes.Ref[svtypes.Int]) -> svx.Task:
        assert sink.observe(words[1], count) == 20
        assert count.value == 25

    def field_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
                   count: svtypes.Ref[svtypes.Int]) -> svx.Task:
        forward_field(words[1], count)

    def rebuild_work(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Task:
        rebuild(words[1], words)

    def self_work(self, count: svtypes.Ref[svtypes.Int], packet: svtypes.Ref[packet_t],
                  note: svtypes.Ref[svtypes.String], count_alias: svtypes.Ref[svtypes.Int]) -> svx.Task:
        forward(self.stored[1], count, packet, note, count_alias)

    def owner_work(self, count: svtypes.Ref[svtypes.Int], packet: svtypes.Ref[packet_t],
                   note: svtypes.Ref[svtypes.String], count_alias: svtypes.Ref[svtypes.Int]) -> svx.Task:
        forward(owner.words[1], count, packet, note, count_alias)


@svx.export(name='ref-root-lease.prepare')
def prepare():
    global sink, owner
    sink = Sink()
    svx.publish_object('ref-root-lease.sink', sink)
    svx.publish_object('ref-root-lease.driver', PythonDriver())
    owner = Owner()
    svx.publish_object('ref-root-lease.owner', owner)


@svx.export(name='ref-root-lease.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert results == [88, 19, 88, 19, 88, 19, 88, 19]
    assert len(markers) == 8
    for marker in markers:
        assert marker() is None
    assert_no_other_ref_frames()
    print('REF_ROOT_LEASE_CLEANUP_PASS', flush=True)
