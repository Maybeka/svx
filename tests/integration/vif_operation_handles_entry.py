"""Only the static modport travels across a nested VIF call boundary."""

import svx
from svx_mirror.nested_vif_api import Owner


@svx.export(name="vif_operation_handles.run")
def run():
    outer = Owner.get_bus()
    leaf = outer.get_leaf()
    assert leaf.read_data() == 42
    assert not hasattr(leaf, "read_hidden")
    leaf.write_data(43)

    previous = svx.Output()
    null = outer.exchange(None, previous)
    assert null.object_number == 0 and outer.get_leaf().object_number == 0
    assert previous.value.read_data() == 43

    previous = svx.Output()
    changed = svx.Inout(leaf)
    outer.swap(previous, changed)
    assert previous.value.object_number == 0 and changed.value.object_number == 0
    assert outer.get_leaf().read_data() == 43
    previous = svx.Output()
    result = outer.exchange(leaf, previous)
    result.write_data(44)
    assert previous.value.read_data() == 44 and leaf.read_data() == 44
    echoed = svx.Output()
    outer.echo_pair([leaf, null], echoed)
    pair = echoed.value
    assert pair[0].read_data() == 44 and pair[1].object_number == 0
    assert not hasattr(pair[0], "read_hidden")
    pair[0].write_data(44)
    outer.echo_queue([leaf, null, leaf], echoed)
    queue = echoed.value
    assert len(queue) == 3 and queue[1].object_number == 0
    queue[2].write_data(44)
    assert queue[0].read_data() == 44 and not hasattr(queue[2], "read_hidden")
    outer.echo_queue([], echoed)
    assert echoed.value == []
    svx.display("VIF_OPERATION_HANDLES_PYTHON_PASS")
