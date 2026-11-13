import svtypes
import svx
import weakref
from svx_mirror.ref_fixed_members_pkg import Driver, DerivedDriver, Sink, packet_t

markers = []
finished = []
target = None
sink = None


class Marker:
    pass


def forward(driver, value: svtypes.Ref[svtypes.Int]):
    driver.update(value, value)


class PythonDriver(Driver):
    def apply_remote(self, packet: svtypes.Ref[packet_t]) -> svx.Function:
        Driver.update(target, packet.count, packet.count)
        Driver.update_meta(target, packet.nested)
        Driver.update(target, self.stored.count, self.stored.count)
        sink.update(packet.count, packet.count)

    def foreign_task(self, packet: svtypes.Ref[packet_t]) -> svx.Task:
        marker = Marker()
        markers.append(weakref.ref(marker))
        try:
            sink.advance(packet.nested.count)
            sink.update(self.stored.count, self.stored.count)
        finally:
            finished.append(True)

    def remote_task(self, packet: svtypes.Ref[packet_t]) -> svx.Task:
        marker = Marker()
        markers.append(weakref.ref(marker))
        try:
            Driver.wait_update(target, packet.nested.count)
            Driver.update(target, self.grid[0][2], self.grid[0][2])
        finally:
            finished.append(True)

    def apply(self, packet: svtypes.Ref[packet_t]) -> svx.Function:
        self.update(packet.count, packet.count)
        forward(self, packet.nested.count)
        self.update(self.stored.count, self.stored.count)
        forward(self, self.stored.nested.count)
        self.update_meta(packet.nested)
        self.update_meta(self.stored.nested)
        self.update(packet.samples[-1], packet.samples[2])
        forward(self, packet.records[1].count)
        forward(self, self.stored.samples[1])
        self.update(self.grid[1][2], self.grid[1][2])
        self.update_row(packet.samples)
        self.update_row(self.grid[0])

    def apply_array(self, words: svtypes.Ref[svtypes.Array[svtypes.Int, 4]]) -> svx.Function:
        self.update(words[3], words[-1])
        forward(self, words[0])

    def array_task(self, words: svtypes.Ref[svtypes.Array[svtypes.Int, 4]]) -> svx.Task:
        marker = Marker()
        markers.append(weakref.ref(marker))
        try:
            self.wait_update(words[3])
            forward(self, self.grid[0][1])
        finally:
            finished.append(True)

    def apply_task(self, packet: svtypes.Ref[packet_t]) -> svx.Task:
        marker = Marker()
        markers.append(weakref.ref(marker))
        try:
            self.wait_update(packet.nested.count)
            forward(self, self.stored.nested.count)
        finally:
            finished.append(True)


@svx.export(name='ref-fixed-members.prepare')
def prepare():
    global target, sink
    target = DerivedDriver()
    svx.publish_object('ref-fixed-members.target', target)
    sink = Sink()
    svx.publish_object('ref-fixed-members.sink', sink)
    svx.publish_object('ref-fixed-members', PythonDriver())


@svx.export(name='ref-fixed-members.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert finished == [True] * 8
    for marker in markers:
        assert marker() is None
    assert_no_other_ref_frames()
    print('REF_FIXED_MEMBERS_CLEANUP_PASS', flush=True)
