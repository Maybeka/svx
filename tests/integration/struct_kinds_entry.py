"""Native struct-kind integration; requires the real SvTypes capability."""
import svx
from svtypes import LogicValue
from svx_mirror.struct_kinds_pkg import Data, Driver


class PythonDriver(Driver):
    def transform(self, value: Data) -> svx.Function[Data]:
        result = super().transform(value)
        result['label'] = 'python-callback'
        return result

    def exchange(self, value: Data, previous: svx.Output[Data], current: svx.Inout[Data]) -> svx.Task:
        super().exchange(value, previous, current)
        current.value = {**current.value, 'label': 'task-callback'}


@svx.export(name='struct_kinds.run')
def run():
    driver = Driver()
    original = driver.read()
    driver.data.payload.value = [-128, -1, 127]
    assert driver.read()['payload'] == [-128, -1, 127]
    assert original['payload'] == [1, 2]
    assert original['label'] == 'initial'
    assert original['header']['tag'] == 0x12
    assert original['header']['flags'] == LogicValue.from_string('10xz')
    assert original['gain'] == 1.5
    original['label'] = 'python'
    original['header']['tag'] = 0x45
    assert driver.read()['label'] == 'initial'
    echoed = driver.echo(original)
    assert echoed['label'] == 'python'
    echoed['label'] = 'copy'
    assert original['label'] == 'python'
    previous, current = svx.Output(), svx.Inout(driver.read())
    driver.exchange(original, previous, current)
    assert previous.value['label'] == 'initial'
    assert current.value['label'] == 'python'
    assert driver.read()['label'] == 'python'
    driver.data.label.value = 'local-write'
    assert driver.read()['label'] == 'local-write'
    assert driver.read()['header']['tag'] == 0x45
    driver.data.value = previous.value
    restored = driver.read()
    assert restored['label'] == 'initial'
    assert restored['header']['flags'] == LogicValue.from_string('10xz')
    handles = driver.read_handles()
    first = handles['item']
    assert first.object_number != 0
    assert handles['same_item'] == first
    assert driver.handles_match(handles)
    returned = driver.echo_handles(handles)
    assert returned['item'] == first and driver.handles_match(returned)
    child = PythonDriver()
    transformed = child.invoke_transform(original)
    assert transformed['label'] == 'python-callback'
    assert original['label'] == 'python'
    previous, current = svx.Output(), svx.Inout(child.read())
    child.invoke_exchange(original, previous, current)
    assert previous.value['label'] == 'initial'
    assert current.value['label'] == 'task-callback'
    svx.display('STRUCT_KINDS_PYTHON_PASS')
