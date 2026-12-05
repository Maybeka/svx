"""Opaque class handles on a restricted VIF, without exporting the class."""

import svx
from svtypes import RemoteRefValue
from svx_mirror.vif_handle_api import Owner


@svx.export(name="vif_class_handles.run")
def run():
    bus = Owner.get_bus()
    assert not hasattr(bus, "hidden")
    original = bus.obtain()
    assert original.target_type_name == "sv://vif_handle_types/Item"
    assert original.object_number != 0
    failure = svx.plusargs.BAD_HANDLE
    if failure == "type":
        bus.exchange(RemoteRefValue("sv://vif_handle_types/Wrong", original.object_number), svx.Output())
        raise AssertionError("wrong VIF class handle type reached the caller")
    if failure == "id":
        bus.exchange(RemoteRefValue(original.target_type_name, 0x7fffffffffffffff), svx.Output())
        raise AssertionError("unknown VIF class handle reached the caller")

    previous = svx.Output()
    assert bus.exchange(original, previous).object_number == original.object_number
    assert previous.value.object_number == original.object_number

    previous = svx.Output()
    null = bus.exchange(None, previous)
    assert null.object_number == 0 and bus.obtain().object_number == 0
    assert previous.value.object_number == original.object_number

    previous = svx.Output()
    changed = svx.Inout(original)
    bus.swap(previous, changed)
    assert previous.value.object_number == 0 and changed.value.object_number == 0
    assert bus.obtain().object_number == original.object_number
    items = bus.echo_items([original, null, original])
    assert [item.object_number for item in items] == [original.object_number, 0, original.object_number]
    assert bus.echo_items([]) == []
    assert bus.echo_queue([]) == []
    assert bus.echo_queue([original, null, original]) == items
    assert bus.read_calls() == 3
    svx.display("VIF_CLASS_HANDLES_PYTHON_PASS")
