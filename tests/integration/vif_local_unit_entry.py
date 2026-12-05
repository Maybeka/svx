"""A class at compilation-unit scope consumes an owner-local VIF bridge."""

import svx
from svx_mirror.scoped_local_bus import Mode


@svx.export(name="vif_local_unit.run")
def run():
    if svx.plusargs.SCOPED_VIF_SECOND_UNIT is not None:
        from svx_mirror_unit.unit_1 import ScopedOwner
    else:
        from svx_mirror_unit.unit_0 import ScopedOwner
    bus = ScopedOwner.get_bus()
    assert bus.read_state() == Mode.IDLE
    assert not hasattr(bus, "write_state") and not hasattr(bus, "read_hidden")
    assert bus.update(Mode.ACTIVE) == Mode.ACTIVE
    leaf = bus.get_leaf(Mode.ACTIVE)
    assert leaf.read_count() == 56 and not hasattr(leaf, "write_count")
    assert bus.get_leaf(Mode.IDLE).object_number == 0
    result = svx.Output()
    bus.get_leaves(Mode.ACTIVE, result)
    leaves = result.value
    assert len(leaves) == 3 and leaves[1].object_number == 0
    assert leaves[0]._svx_remote_object_id == leaves[2]._svx_remote_object_id == leaf._svx_remote_object_id
    bus.get_leaves(Mode.IDLE, result)
    assert result.value == []
    if svx.plusargs.SCOPED_VIF_CYCLE is not None:
        from svx_mirror.scoped_local_leaf import CycleMode

        assert leaf.bounce(CycleMode.DROP, bus).object_number == 0
        assert leaf.bounce(CycleMode.PASS, None).object_number == 0
        assert leaf.bounce(CycleMode.PASS, bus)._svx_remote_object_id == bus._svx_remote_object_id
        assert bus.reflect(Mode.ACTIVE, bus).get_leaf(Mode.ACTIVE)._svx_remote_object_id == leaf._svx_remote_object_id
    if svx.plusargs.MODULE_OWNER is not None:
        from svx_mirror_instance.vif_local_unit_tb.classes import ModuleOwner

        module_bus = ModuleOwner.get_bus()
        assert module_bus._svx_remote_object_id == bus._svx_remote_object_id
        assert module_bus.read_state() == Mode.ACTIVE
        assert module_bus.get_leaf(Mode.ACTIVE)._svx_remote_object_id == leaf._svx_remote_object_id
        assert not hasattr(module_bus, "read_hidden")
    if svx.plusargs.PACKAGE_OWNER is not None:
        from svx_mirror.scoped_local_api import get_bus

        package_bus = get_bus()
        assert package_bus._svx_remote_object_id == bus._svx_remote_object_id
        assert package_bus.read_state() == Mode.ACTIVE
        assert package_bus.get_leaf(Mode.ACTIVE)._svx_remote_object_id == leaf._svx_remote_object_id
    svx.display("VIF_LOCAL_UNIT_PYTHON_PASS")
