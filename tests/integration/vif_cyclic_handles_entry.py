"""Referencing a cyclic VIF type graph does not imply recursive calls."""

import svx
from svx_mirror.vif_cycle_api import left, right


@svx.export(name="vif_cyclic_handles.run")
def run():
    first, second = left(), right()
    assert first.read_tag() == 10 and second.read_tag() == 20
    assert hasattr(first, "read_hidden") and not hasattr(second, "read_hidden")
    assert first.echo(first)._svx_remote_object_id == first._svx_remote_object_id
    assert first.echo(None).object_number == 0
    assert first.peer(second)._svx_remote_object_id == second._svx_remote_object_id
    assert second.peer(first)._svx_remote_object_id == first._svx_remote_object_id
    result = svx.Output()
    first.cycle_queue([first, None, first], result)
    assert [value.read_tag() for value in (result.value[0], result.value[2])] == [10, 10]
    assert result.value[1].object_number == 0
    svx.display("VIF_CYCLE_PYTHON_PASS")
