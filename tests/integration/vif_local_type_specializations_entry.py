"""Round-trip packed and unpacked values across distinct native type arguments."""

import svx
from svtypes import LogicValue
from svx_mirror.typed_local_api import get_ints, get_leaf, get_strings, narrow, wide


@svx.export(name="vif_local_type_specializations.run")
def run():
    first, second = narrow(), wide()
    small = {"data": 13, "flag": LogicValue.from_string("x")}
    large = {"data": LogicValue.from_string("1xz000001"), "flag": LogicValue.from_string("z")}
    for bus, expected, active in ((first, small, 8), (second, large, 256)):
        assert not hasattr(bus, "write_live")
        prior = bus.read_live()
        assert bus.echo(expected) == expected
        changed = svx.Inout(expected)
        bus.exchange(changed)
        assert changed.value == prior
        assert bus.read_live() == expected
        mode = type(bus.read_state())
        assert int(mode.ACTIVE) == active
        assert bus.set_mode(mode.ACTIVE) == bus.read_state() == mode.ACTIVE
    leaf = get_leaf()
    for bus, data, initial, offset in ((get_ints(), 42, 11, 2), (get_strings(), "svx", "initial", 5)):
        state = type(bus.read_live()["header"]["state"])
        ready = {"data": data, "state": state.READY}
        idle = {"data": initial, "state": state.IDLE}
        incoming = {"header": {**ready, "data": initial}, "label": "value", "trail": [ready, idle]}
        old = {"header": idle, "label": "start", "trail": [idle, idle]}
        assert bus.read_live() == old
        assert bus.echo_queue([]) == []
        roundtrip = bus.echo_queue([incoming, old])
        assert roundtrip == [incoming, old]
        assert bus.echo_array([incoming, old]) == [incoming, old]
        assert bus.echo_map({"sent": incoming, "old": old}) == {"sent": incoming, "old": old}
        received = bus.echo_handle(incoming, leaf)
        assert received._svx_remote_object_id == leaf._svx_remote_object_id
        assert received.read_state() == 23
        assert not hasattr(received, "write_state")
        assert bus.echo_handle(old, leaf).object_number == 0
        assert bus.echo_handle(incoming, None).object_number == 0
        roundtrip[0]["trail"][0]["data"] = initial
        assert incoming["trail"][0]["data"] == data
        previous, current = svx.Output(), svx.Inout(old)
        bus.exchange(10, data, incoming, previous, current)
        assert previous.value == old and current.value == incoming
        assert bus.read_live() == {**incoming, "header": ready, "label": f"value:{10 + offset}"}
    svx.display("VIF_LOCAL_TYPE_SPECIALIZATIONS_PYTHON_PASS")
