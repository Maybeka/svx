import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from contextvars import ContextVar
from svx_mirror.ref_export_pkg import Driver, packet_t, packed_t, state_t
from svx_vif.ref_export_if.full import Full
from tests.integration.ref_assertions import assert_no_other_ref_frames

DriverRef = svtypes.RemoteRef['sv://ref_export_pkg/Driver']
VifRef = svtypes.RemoteRef['sv-vif://ref_export_if/full']
_driver = None
_pop_descriptor = svtypes.FieldDescriptor(svtypes.Array[svtypes.Queue[svtypes.Int], 1]())
_user_context = ContextVar('ref_export_user_context', default='missing')


def increment(value: svx.Ref[svtypes.Int]):
    value.value += 2


def hold_fixed(value: svx.Ref[svtypes.Int]):
    assert value.value == 5
    svx.delay(2)
    assert value.value == 41
    value.value = 42


def hold_projected(value: svx.Ref[svtypes.Int]):
    assert value.value == 5
    value.value = 7
    svx.delay(2)
    assert value.value == 41
    value.value = 42


def edit_borrowed_queue(queue: svx.Ref[svtypes.Queue[svtypes.Int]]):
    queue.value.append(9)
    queue.value.insert(0, 4)
    removed = queue.value.pop()
    queue.value[0] += 3
    queue.value[1] = 8
    return removed


def replace_fixed_handle(value: svx.Ref[DriverRef], replacement: DriverRef):
    value.value = replacement.value


def observe_iterated_packet(value: svtypes.Ref[packet_t]):
    assert value.count.value == 4 and value.values.value[1] == 8
    svx.delay(2)
    assert value.count.value == 4 and value.values.value[1] == 80


class PythonDriver(Driver):
    cancellation_count = 0
    nested_cancellation_count = 0
    fixed_cancellation_count = 0
    projected_cancellation_count = 0

    def __init__(self, seed=0):
        super().__init__()
        self.count.value = seed
        if seed < 0:
            self.saved_count = self.count

    def update(self, count: svx.Ref[svtypes.Int]) -> svx.Function:
        count.value += 1

    def peek(self, count: svx.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return count.value + 1

    def mixed(self, step: svtypes.Int, count: svx.Ref[svtypes.Int],
              previous: svx.Output[svtypes.Int], total: svx.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        previous.value = count.value
        count.value += step.value
        total.value += count.value
        return count.value

    def directions(self, seed: svtypes.Int, observed: svx.Output[svtypes.Int],
                   total: svx.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        observed.value = seed.value
        seed.value = 100
        total.value += observed.value
        return total.value

    def directions_timed(self, seed: svtypes.Int, observed: svx.Output[svtypes.Int],
                         total: svx.Inout[svtypes.Int]) -> svx.Task:
        observed.value = seed.value
        total.value += seed.value
        svx.delay(2)
        assert total.value == 13
        total.value += 5

    def fixed_borrow(self, words: svx.Ref[svtypes.Array[svtypes.Int, 2]]) -> svx.Task:
        hold_fixed(words[0])

    def fixed_cancelled(self, words: svx.Ref[svtypes.Array[svtypes.Int, 2]]) -> svx.Task:
        try:
            hold_fixed(words[0])
        finally:
            self.fixed_cancellation_count += 1

    def projected_borrow(self, actual: svx.Ref[svtypes.Int]) -> svx.Task:
        assert edit_borrowed_queue(self.rows[0]) == 9
        hold_projected(self.samples[0])
        actual.value += 1

    def projected_cancelled(self, actual: svx.Ref[svtypes.Int]) -> svx.Task:
        try:
            hold_projected(self.samples[0])
        finally:
            self.projected_cancellation_count += 1

    def borrow_queue(self, rows: svx.Ref[svtypes.Array[svtypes.Queue[svtypes.Int], 1]]) -> svx.Function:
        assert edit_borrowed_queue(rows[0]) == 9

    def const_borrow_queue(self, rows: svx.Ref[svtypes.Array[svtypes.Queue[svtypes.Int], 1]]) -> svx.Function[svtypes.Int]:
        if svx.plusargs.CONST_WRITE == 'queue':
            edit_borrowed_queue(rows[0])
            raise AssertionError('returned after a const queue edit')
        return len(rows.value[0])

    def timed(self, count: svx.Ref[svtypes.Int]) -> svx.Task:
        count.value = 9
        svx.delay(2)
        assert count.value == 41
        count.value = 42

    def aggregate(self, packet: svx.Ref[packet_t], words: svx.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function:
        increment(packet.count)
        increment(packet.values[0])
        packet.values.value[1] = 20
        words.value[0] = packet.count.value
        words.value.append(9)

    def read_packet(self, packet: svx.Ref[packet_t]) -> svx.Function[svtypes.Int]:
        return packet.count.value

    def typed_values(self, flags: svx.Ref[svtypes.Logic[8]],
                     keyed: svx.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]]) -> svx.Function:
        assert flags.value == svtypes.LogicValue.from_string('10xz0011')
        flags.value = svtypes.LogicValue.from_string('zx101001')
        assert keyed.value['keep'] == 4
        keyed.value['keep'] += 3
        keyed.value['new'] = 12
        del keyed.value['remove']

    def enum_packed(self, state: svx.Ref[state_t],
                    word: svx.Ref[svtypes.Bit[16, svtypes.Signed]],
                    packet: svx.Ref[packed_t]) -> svx.Function:
        assert state.value == state_t.STATE_IDLE
        state.value = state_t.STATE_BUSY
        word.value = -7
        packet.data.value = svtypes.LogicValue.from_string('1xz0')
        packet.valid.value = 1

    def scalar_values(self, label: svx.Ref[svtypes.String], voltage: svx.Ref[svtypes.Real]) -> svx.Function:
        label.value += '-python'
        voltage.value += 0.25

    def handles(self, target: svx.Ref[DriverRef], replacement: DriverRef) -> svx.Function:
        original = target.value
        assert original.object_number != 0
        target.value = replacement.value
        assert target.value == replacement.value

    def clear_handle(self, target: svx.Ref[DriverRef]) -> svx.Function:
        target.value = None
        assert target.value.object_number == 0

    def observe_handle(self, target: svx.Ref[DriverRef]) -> svx.Function[svtypes.Int]:
        if svx.plusargs.CONST_WRITE == 'handle':
            target.value = None
            raise AssertionError('returned after a const handle slot replacement')
        self.modify_handle(target.value)
        return self.handle_count(target.value)

    def handle_queue(self, targets: svx.Ref[svtypes.Queue[DriverRef]],
                     replacement: DriverRef) -> svx.Function:
        targets.value[0] = replacement.value
        targets.value.append(replacement.value)
        targets.value[1] = None

    def read_handles(self, targets: svx.Ref[svtypes.Queue[DriverRef]]) -> svx.Function[svtypes.Int]:
        assert targets.value[1].object_number == 0
        return len(targets.value)

    def iterate_values(self, packets: svx.Ref[svtypes.Queue[packet_t]],
                       targets: svx.Ref[svtypes.Queue[DriverRef]]) -> svx.Task:
        before = [item['count'] + sum(item['values']) for item in packets.value]
        identities = [target.object_number for target in targets.value]
        assert before == [13, 19]
        assert identities[0] == identities[1] != 0 and identities[2] == 0
        for target in targets.value:
            if target.object_number:
                self.modify_handle(target)
        observe_iterated_packet(packets[1])
        assert before == [13, 19]
        assert [item['count'] + sum(item['values']) for item in packets.value] == [99, 23]
        assert [target.object_number for target in targets.value] == [0, identities[0], identities[0]]
        for target in targets.value:
            if target.object_number:
                assert self.handle_count(target) == 12

    def handle_shapes(self, fixeds: svx.Ref[svtypes.Array[DriverRef, 2]],
                      dynamics: svx.Ref[svtypes.DynArray[DriverRef]],
                      keyed: svx.Ref[svtypes.AssocArray[svtypes.String, DriverRef]],
                      replacement: DriverRef) -> svx.Function:
        replace_fixed_handle(fixeds[0], replacement)
        fixeds.value[1] = None
        dynamics.value = [replacement.value, None, replacement.value]
        assert dynamics.value.pop(1).object_number == 0
        keyed.value['keep'] = replacement.value
        keyed.value['new'] = None
        del keyed.value['remove']

    def alias_handles(self, first: svx.Ref[DriverRef], second: svx.Ref[DriverRef],
                      replacement: DriverRef) -> svx.Function:
        assert first.value == second.value
        first.value = replacement.value
        assert second.value == replacement.value

    def swap_vifs(self, first: svx.Ref[VifRef], second: svx.Ref[VifRef]) -> svx.Function:
        saved = first.value
        first.value = second.value
        second.value = saved

    def clear_vif(self, target: svx.Ref[VifRef]) -> svx.Function:
        target.value = None
        assert target.value.is_null

    def assign_vif(self, target: svx.Ref[VifRef], replacement: VifRef) -> svx.Function:
        target.value = replacement.value

    def vif_queue(self, targets: svx.Ref[svtypes.Queue[VifRef]], replacement: VifRef) -> svx.Function:
        saved = targets.value[1]
        targets.value[0] = replacement.value
        targets.value.append(saved)
        targets.value[1] = None

    def read_vifs(self, targets: svx.Ref[svtypes.Queue[VifRef]]) -> svx.Function[svtypes.Int]:
        assert targets.value[1].is_null
        return len(targets.value)

    def observe_vif(self, target: svx.Ref[VifRef]) -> svx.Function[svtypes.Int]:
        if svx.plusargs.CONST_WRITE == 'vif':
            target.value = None
            raise AssertionError('returned after a const VIF slot replacement')
        view = Full(target.value)
        view.set_ready(1)
        return view.get_ready()

    def nested(self, actual: svx.Ref[svtypes.Int]) -> svx.Task:
        actual.value = 10
        constructed = PythonDriver(17)
        assert constructed.count.value == 17
        other = PythonDriver(-1)
        other.saved_count.value = -2
        assert other.count.value == -2
        svx.close_instance(other)
        try:
            _ = other.saved_count.value
        except svtypes.ExternalStorageError:
            pass
        else:
            raise AssertionError('saved field regained access after owner close')
        assert constructed.count.value == 17
        svx.display('REF_EXPORT_CONSTRUCTION_PASS')
        token = _user_context.set('ref-parent')
        try:
            self.host_ordinary_context()
        finally:
            _user_context.reset(token)
        self.host_update()
        assert actual.value == 11
        actual.value = 12

    def cycle(self, actual: svx.Ref[svtypes.Int]) -> svx.Task:
        self.host_cycle()

    def mixed_cycle(self, actual: svx.Ref[svtypes.Int]) -> svx.Task:
        self.host_ordinary_cycle()

    def ordinary_cycle(self) -> svx.Task:
        self.host_mixed_cycle()

    def ordinary_context(self) -> svx.Task:
        assert _user_context.get() == 'ref-parent', 'ordinary callback lost its causal Ref context'
        token = _user_context.set('ordinary-parent')
        try:
            self.host_ref_context()
        finally:
            _user_context.reset(token)
        assert _user_context.get() == 'ref-parent'

    def ref_context(self, actual: svx.Ref[svtypes.Int]) -> svx.Task:
        assert _user_context.get() == 'ordinary-parent', 'Ref callback lost its causal ordinary context'
        actual.value = 99

    def nested_cancelled(self, actual: svx.Ref[svtypes.Int]) -> svx.Task:
        try:
            actual.value = 8
            self.host_nested_cancelled()
        finally:
            self.nested_cancellation_count += 1

    def detached(self, count: svx.Ref[svtypes.Int]) -> svx.Task:
        count.value = 9
        svx.delay(2)
        assert count.value == 9
        count.value = 42

    def cancelled(self, count: svx.Ref[svtypes.Int]) -> svx.Task:
        try:
            count.value = 9
            svx.delay(10)
        finally:
            self.cancellation_count += 1


@svx.export(name='ref_export.prepare')
def prepare():
    global _driver
    driver = PythonDriver()
    _driver = driver
    svx.publish_object('ref-driver', driver)


@svx.export(name='ref_export.check_cancel')
def check_cancel():
    from svx import _ref_dispatch
    assert _driver.cancellation_count == 1
    assert_no_other_ref_frames()


@svx.export(name='ref_export.check_fixed_cancel')
def check_fixed_cancel():
    from svx import _ref_dispatch
    assert _driver.fixed_cancellation_count == 1
    assert_no_other_ref_frames()


@svx.export(name='ref_export.check_projected_cancel')
def check_projected_cancel():
    from svx import _ref_dispatch
    assert _driver.projected_cancellation_count == 1
    assert not _driver._svx_field_storage._borrows
    assert_no_other_ref_frames()
    assert _driver.samples.value == [7, 6]


@svx.export(name='ref_export.check_field_pop_reply')
def check_field_pop_reply():
    from svx.field_storage import FieldStorageKey

    # Internal transport qualification, not a user-facing value API.
    key = FieldStorageKey(_driver._svx_remote_object_id, 'sv://ref_export_pkg/Driver.rows')
    descriptor = _pop_descriptor
    reply = _driver._svx_field_storage.write(key, descriptor,
        svtypes.FieldPath().index(0).index(2), svtypes.FieldOperation.POP, None)
    assert reply == b'\x02\x00\x00\x00'
    assert _driver.rows.value == [[7, 8]]
    _driver.rows.value[0].append(2)


@svx.export(name='ref_export.check_kill')
def check_kill():
    from svx._ref_continuation import current_ref_frame
    active_survivors = []

    def run_survivor():
        active_survivors.append(current_ref_frame())
        _driver.host_survivor()

    group = svx.fork_join_none([_driver.host_cancelled])
    survivor = svx.fork_join_none([run_survivor])
    svx.delay(1)
    group.kill()
    group.await_()
    assert _driver.cancellation_count == 2
    assert _driver.count.value == 9
    assert len(active_survivors) == 1 and active_survivors[0] is not None
    assert_no_other_ref_frames(*active_survivors)
    assert _driver.normal_count.value == 0
    survivor.await_()
    assert_no_other_ref_frames()
    assert _driver.normal_count.value == 1
    _driver.launch_background()
    svx.delay(4)
    assert _driver.normal_count.value == 11
    assert _driver.unwanted_count.value == 0


@svx.export(name='ref_export.check_nested_kill')
def check_nested_kill():
    from svx import _ref_dispatch
    group = svx.fork_join_none([_driver.host_outer_cancelled])
    svx.delay(1)
    group.kill()
    group.await_()
    assert _driver.cancellation_count == 3
    assert _driver.nested_cancellation_count == 1
    assert _driver.count.value == 9
    assert_no_other_ref_frames()
    svx.delay(6)
    assert _driver.unwanted_count.value == 0
    assert_no_other_ref_frames()
