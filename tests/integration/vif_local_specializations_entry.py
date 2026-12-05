"""Two native specializations keep distinct codecs and exact typedefs."""

import svx
from svtypes import LogicValue
from svx_mirror.specialized_api import narrow, wide


@svx.export(name="vif_local_specializations.run")
def run():
    first, second = narrow(), wide()
    first_mode, second_mode = type(first.read_state()), type(second.read_state())
    assert first_mode is not second_mode
    assert int(first_mode.HIGH) == 8 and int(second_mode.HIGH) == 256
    for bus, mode, bits in ((first, first_mode, "10xz"), (second, second_mode, "xz0000001")):
        assert not hasattr(bus, "write_state") and not hasattr(bus, "read_hidden")
        value = {"mode": mode.HIGH, "bits": LogicValue.from_string(bits)}
        assert bus.echo(value) == value
        changed = svx.Inout(mode.HIGH)
        bus.update(changed)
        assert changed.value == mode.LOW and bus.read_state() == mode.HIGH
    svx.display("VIF_LOCAL_SPECIALIZATIONS_PYTHON_PASS")
