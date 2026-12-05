"""Dispatch to the static class of each matching interface owner."""

import svx
from svx_mirror_instance.instance_owner_type_parameters_tb.a.classes import Driver as DriverA
from svx_mirror_instance.instance_owner_type_parameters_tb.b.classes import Driver as DriverB
from svx_mirror_instance.instance_owner_type_parameters_tb.c.classes import Driver as DriverC


@svx.export(name="instance_owner_type_parameters.run")
def run():
    assert DriverA.echo(21) == 21
    assert DriverB.echo("typed") == "typed"
    assert DriverC.echo(73) == 73
    assert DriverA.saved() == 21 and DriverC.saved() == 73
    assert DriverB.saved() == "typed"
    svx.display("INSTANCE_OWNER_TYPES_PYTHON_PASS")
