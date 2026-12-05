"""Send distinct owner-local value schemas to closed native unit classes."""

import svx
from svtypes import LogicValue
from svx_mirror_unit.unit_0 import Narrow, Wide


@svx.export(name="parameterized_unit_values.run")
def run():
    assert int(Narrow.State.ACTIVE) == 8
    assert int(Wide.State.ACTIVE) == 128
    assert Narrow.Payload is not Wide.Payload
    for cls, name, flags in ((Narrow, "narrow", "10xz"), (Wide, "wide", "10xz0101")):
        receiver = cls()
        payload = {"state": cls.State.ACTIVE, "flags": LogicValue.from_string(flags)}
        receiver.replace_payload(payload)
        assert receiver.payload.state.value == payload["state"]
        assert receiver.payload.flags.value == payload["flags"]
        assert receiver.replace_payload(payload) == payload
        svx.publish_object("unit_values." + name, receiver)
    svx.display("PARAMETERIZED_UNIT_VALUES_PYTHON_PASS")
