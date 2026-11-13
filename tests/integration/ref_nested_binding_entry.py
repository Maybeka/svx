"""Allow capture races; require stable identity and writes after capture."""
import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_nested_binding_pkg import Driver

_driver = None


def leaf(value: svtypes.Ref[svtypes.Int]):
    observed = value.value
    assert observed in (10, 20), f'nested Ref captured unexpected value {observed}'
    _driver.selected.value = observed
    svx.delay(1)
    assert value.value == observed, 'nested Ref changed identity after capture'
    value.value = observed + 1


def row(value: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
    leaf(value[_driver.index_once()])


class PythonDriver(Driver):
    def work(self, rows: svtypes.Ref[svtypes.Queue[svtypes.Queue[svtypes.Int]]]) -> svx.Task:
        row(rows[1])


@svx.export(name='nested-binding.prepare')
def prepare():
    global _driver
    _driver = PythonDriver()
    svx.publish_object('nested-binding-driver', _driver)
