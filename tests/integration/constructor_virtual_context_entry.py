import svx
from svx_mirror.constructor_virtual_context_pkg import Driver


class CustomDriver(Driver):
    def observe(self):
        return super().observe() + 1


@svx.export(name='constructor_virtual_context.run')
def run():
    for seed in (13, 21):
        value = CustomDriver(seed)
        assert value.seed.value == seed
        assert value.observe() == seed + 1
        svx.close_instance(value)
    svx.display('CONSTRUCTOR_VIRTUAL_CONTEXT_PYTHON_PASS')
