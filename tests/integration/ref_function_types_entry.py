import gc
from operator import attrgetter
import weakref
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx._ref_continuation import current_ref_frame
from svx_mirror.ref_function_types_pkg import Driver, packed_t, packet_t, state_t
from tests.integration.ref_assertions import assert_no_other_ref_frames


ItemRef = svtypes.RemoteRef['sv://ref_function_types_pkg/Item']
PortRef = svtypes.RemoteRef['sv-vif://ref_function_bus/full']
_drivers = []
_calls = []
_frames = []


def increment(value: svtypes.Ref[svtypes.Int]):
    value.value += 1


def keep_member(packet: svtypes.Ref[packet_t], saved):
    saved['formal'] = packet
    saved['member'] = packet.count
    saved['dynamic'] = getattr(packet, 'count')
    saved['opaque'] = attrgetter('count')(packet)
    saved['field'] = svtypes.field(packet, 'count')
    saved['snapshot'] = packet.count.value
    assert svtypes.read_value(packet)['count'] == saved['snapshot']
    svtypes.write_value(saved['field'], saved['snapshot'])


class PythonDriver(Driver):
    def handle_directions(self, incoming: ItemRef, produced: svtypes.Output[ItemRef],
                          changing: svtypes.Inout[ItemRef], live: svtypes.Ref[ItemRef],
                          incoming_port: PortRef, produced_port: svtypes.Output[PortRef],
                          changing_port: svtypes.Inout[PortRef], live_port: svtypes.Ref[PortRef]) -> svx.Function:
        produced.value = incoming.value
        changing.value = None
        live.value = incoming.value
        produced_port.value = incoming_port.value
        changing_port.value = None
        live_port.value = incoming_port.value
        incoming.value = None
        incoming_port.value = None
        assert self.observe_handle_directions()
        _calls.append('handle-directions')

    def fixed_handles(self, items: svtypes.Ref[svtypes.Array[ItemRef, 2]],
                      ports: svtypes.Ref[svtypes.Array[PortRef, 1]]) -> svx.Function:
        _frames.append(weakref.ref(current_ref_frame()))
        self.change_handles(items[0], items[1], ports[0], items[0])
        assert items[0].value.object_number > 0 and items[1].value.object_number == 0
        assert ports[0].value.object_number == 0
        _calls.append('fixed-roots')

    def fixed_fields(self) -> svx.Function:
        self.change_handles(self.fixed_items[0], self.fixed_items[1], self.fixed_ports[0], self.fixed_items[0])
        assert self.fixed_items[0].value.object_number > 0 and self.fixed_items[1].value.object_number == 0
        assert self.fixed_ports[0].value.object_number == 0
        _calls.append('fixed-fields')

    def mixed_elements(self, states: svtypes.Ref[svtypes.Queue[state_t]],
                       packed_values: svtypes.Ref[svtypes.Queue[packed_t]],
                       packets: svtypes.Ref[svtypes.Queue[packet_t]],
                       samples: svtypes.Ref[svtypes.DynArray[svtypes.Real]],
                       fractions: svtypes.Ref[svtypes.DynArray[svtypes.ShortReal]],
                       items: svtypes.Ref[svtypes.Queue[ItemRef]],
                       ports: svtypes.Ref[svtypes.Queue[PortRef]], order: svtypes.Int) -> svx.Function:
        _frames.append(weakref.ref(current_ref_frame()))
        if order.value == 0:
            self.change_elements(states[0], states[0], packed_values[0], packets[0], samples[0],
                                 fractions[0], items[0], items[1], ports[0])
        elif order.value == 1:
            self.change_elements(first=items[0], second=items[1], port=ports[0], state=states[0],
                                 alias_state=states[0], packed_value=packed_values[0], packet=packets[0],
                                 sample=samples[0], fraction=fractions[0])
        else:
            self.change_elements(port=ports[0], first=items[0], second=items[1], state=states[0],
                                 alias_state=states[0], packed_value=packed_values[0], packet=packets[0],
                                 sample=samples[0], fraction=fractions[0])
        assert states.value == [5, 1]
        assert packets[0].count.value == 7 and packets[0].text.value == 'packet-native'
        assert samples.value == [1.75, 3.0] and fractions.value == [2.25, 4.0]
        assert items[0].value.object_number > 0 and items[1].value.object_number == 0
        assert ports[0].value.object_number == 0
        _calls.append(order.value)

    def scalar(self, value: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
               text: svtypes.Ref[svtypes.String], sample: svtypes.Ref[svtypes.Real],
               fraction: svtypes.Ref[svtypes.ShortReal], state: svtypes.Ref[state_t],
               packed_value: svtypes.Ref[packed_t], packet: svtypes.Ref[packet_t]) -> svx.Function:
        _frames.append(weakref.ref(current_ref_frame()))
        assert value.value == alias_value.value == 7
        value.value = 8
        assert alias_value.value == 8
        assert self.observe() == 8
        alias_value.value = 9
        assert value.value == self.observe() == 9
        text.value += '-python'
        sample.value += 0.5
        fraction.value += 0.25
        state.value = 5
        packed_value.data.value = 0xA5
        packed_value.valid.value = 1
        packet.count.value += 4
        packet.text.value += '-changed'
        if svx.plusargs.FORMAL_SCOPE is not None:
            saved = {}
            if svx.plusargs.PARTIAL_SCOPE is None:
                keep_member(packet, saved)
            else:
                from functools import partial
                callback = partial(keep_member, packet)
                callback(saved)
            for name in ('formal', 'member', 'dynamic', 'opaque', 'field'):
                try:
                    _ = saved[name].value
                except (svtypes.CheckedAccessError, svtypes.ExternalStorageClosedError):
                    pass
                else:
                    raise AssertionError(f'{name} still reads through a retired inner formal')
            assert packet.count.value == saved['snapshot']
            svx.display('INNER_FORMAL_SCOPE_PASS')
        _calls.append('scalar')

    def arrays(self, fixeds: svtypes.Ref[svtypes.Array[svtypes.Int, 2]],
               dynamic: svtypes.Ref[svtypes.DynArray[svtypes.Int]],
               words: svtypes.Ref[svtypes.Queue[svtypes.String]],
               lookup: svtypes.Ref[svtypes.AssocArray[svtypes.String, svtypes.Int]]) -> svx.Function:
        _frames.append(weakref.ref(current_ref_frame()))
        fixeds.value = [fixeds.value[1], fixeds.value[0]]
        increment(fixeds[0])
        dynamic.value.append(3)
        words.value.insert(0, 'first')
        lookup.value['new'] = 20
        assert dynamic.value == [1, 2, 3]
        assert lookup.value['old'] == 10
        _calls.append('arrays')

    def handles(self, first: svtypes.Ref[ItemRef], second: svtypes.Ref[ItemRef],
                port: svtypes.Ref[PortRef], readonly_item: svtypes.Ref[ItemRef]) -> svx.Function:
        _frames.append(weakref.ref(current_ref_frame()))
        assert first.value == readonly_item.value
        first.value = second.value
        second.value = None
        assert first.value.object_number > 0 and second.value.object_number == 0
        assert port.value.object_number > 0
        port.value = None
        if svx.plusargs.CONST_WRITE == 'item':
            readonly_item.value = None
            raise AssertionError('returned after a live const ref write')
        assert readonly_item.value.object_number > 0
        _calls.append('handles')


@svx.export(name='function-types.prepare')
def prepare():
    _drivers.append(PythonDriver())
    svx.publish_object('function-types', _drivers[0])


@svx.export(name='function-types.check')
def check():
    assert _calls == ['scalar', 'arrays', 'handles', 0, 1, 2, 'fixed-roots', 'fixed-fields', 'handle-directions']
    assert_no_other_ref_frames()
    gc.collect()
    assert len(_frames) == 7
    for reference in _frames:
        assert reference() is None
