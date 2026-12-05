"""Use a native interface enum without exposing a private SV bridge."""

import svtypes
import svx
from svx_mirror.local_enum_api import Owner
from svx_mirror.local_enum_bus import Message, Mode, Packet, Sample


@svx.export(name="vif_local_enum.run")
def run():
    bus = Owner.get_bus()
    assert not hasattr(bus, "hidden")
    assert not hasattr(bus, "_svx__vif_call_4_view_update")
    reader, writer = Owner.get_reader(), Owner.get_writer()
    assert not hasattr(reader, "write_state") and not hasattr(reader, "update")
    assert not hasattr(writer, "read_state") and not hasattr(writer, "update")
    assert reader.read_state() == Mode.IDLE
    writer.write_state(Mode.ACTIVE)
    assert bus.read_state() == Mode.ACTIVE
    bus.write_state(Mode.IDLE)
    assert reader.read_state() == Mode.IDLE
    previous = svx.Output()
    assert bus.update(Mode.ACTIVE, previous) == Mode.ACTIVE
    assert previous.value == Mode.IDLE
    changed = svx.Inout(Mode.IDLE)
    bus.delayed(changed)
    assert changed.value == Mode.ACTIVE
    packet = Packet()
    packet.data.value = svtypes.LogicValue.from_string("10ZX0101")
    packet.mode.value = Mode.ACTIVE
    echoed = bus.echo_packet(packet)
    assert echoed == {"data": packet.data.value, "mode": Mode.ACTIVE}
    echoed["data"] = svtypes.LogicValue.from_string("00000000")
    assert str(packet.data.value) == "10zx0101"
    assert not hasattr(reader, "write_packet_state")
    assert not hasattr(writer, "read_sample_state")
    writer.write_packet_state(packet)
    readback = reader.read_packet_state()
    assert readback == svtypes.read_value(packet)
    readback["mode"] = Mode.IDLE
    assert bus.read_packet_state()["mode"] == Mode.ACTIVE
    message = Message()
    message.value = {"packet": svtypes.read_value(packet), "label": "original"}
    copy = svx.Output()
    bus.copy_message(message, copy)
    assert copy.value == {"packet": svtypes.read_value(packet), "label": "copied"}
    assert message.label.value == "original"
    sample = Sample()
    sample.value = {"packet": svtypes.read_value(packet), "count": 31}
    bus.write_sample_state(sample)
    assert reader.read_sample_state() == svtypes.read_value(sample)
    writer.write_sample_state({"packet": svtypes.read_value(packet), "count": 32})
    assert bus.read_sample_state()["count"] == 32
    bus.write_modes([Mode.ACTIVE, Mode.IDLE])
    assert bus.read_modes() == [Mode.ACTIVE, Mode.IDLE]
    value = svtypes.read_value(packet)
    echoed_pair = bus.echo_pair([value, value])
    assert echoed_pair == [value, value]
    echoed_pair[0]["mode"] = Mode.IDLE
    assert echoed_pair[1]["mode"] == Mode.ACTIVE and value["mode"] == Mode.ACTIVE
    assert bus.echo_queue([]) == []
    assert bus.echo_queue([Mode.IDLE, Mode.ACTIVE]) == [Mode.IDLE, Mode.ACTIVE]
    bus.write_mode_queue([Mode.ACTIVE, Mode.IDLE])
    assert bus.read_mode_queue() == [Mode.ACTIVE, Mode.IDLE]
    bus.write_message_state(copy.value)
    assert bus.read_message_state() == copy.value
    assert not hasattr(reader, "read_mode_queue") and not hasattr(writer, "write_message_state")
    previous_list, current_list = svx.Output(), svx.Inout([value])
    bus.exchange_list([value, value], previous_list, current_list)
    assert previous_list.value == [value] and current_list.value == [value, value]
    assert bus.echo_map({}) == {}
    assert bus.echo_map({"one": {"packet": value, "count": 8}}) == {"one": {"packet": value, "count": 8}}
    item = bus.get_item()
    assert item.object_number != 0
    previous = svx.Output()
    assert bus.update_item(Mode.ACTIVE, None, previous).object_number == 0
    assert previous.value == item and reader.read_state() == Mode.ACTIVE
    assert bus.update_item(Mode.IDLE, item, previous) == item
    assert previous.value.object_number == 0 and bus.get_item() == item
    leaf = bus.get_link()
    assert leaf.read_sample() == 51 and not hasattr(leaf, "read_hidden")
    previous = svx.Output()
    assert bus.update_link(Mode.ACTIVE, None, previous).object_number == 0
    assert previous.value.read_sample() == 51 and reader.read_state() == Mode.ACTIVE
    returned = bus.update_link(Mode.IDLE, leaf, previous)
    assert returned._svx_remote_object_id == leaf._svx_remote_object_id
    assert previous.value.object_number == 0
    returned.write_sample(52)
    links = svx.Output()
    assert bus.copy_links([leaf, previous.value], links) == Mode.IDLE
    assert links.value[0].read_sample() == 52 and links.value[1].object_number == 0
    items = bus.copy_items(Mode.IDLE, [item, item])
    assert items == [item, item]
    svx.display("VIF_LOCAL_ENUM_PYTHON_PASS")
