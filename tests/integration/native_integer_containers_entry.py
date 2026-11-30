import svx
from svtypes import LogicValue
from svx_mirror.native_integer_containers_pkg import Probe


@svx.export(name='native_integer_containers.run')
def run():
    value = Probe()
    for name in ('s8_queue', 's16_queue', 's32_queue', 's64_queue'):
        getattr(value, name).value = [-7, 3]
        assert getattr(value, name).value == [-7, 3]
        getattr(value, name)[1].value = 5
        assert getattr(value, name).value == [-7, 5]
    for name in ('u8_queue', 'u16_queue', 'u32_queue', 'u64_queue'):
        getattr(value, name).value = [1, 255]
        assert getattr(value, name).value == [1, 255]
        getattr(value, name)[0].value = 2
        assert getattr(value, name).value == [2, 255]
    for name, width in (('four_state_queue', 32), ('time_queue', 64)):
        payload = LogicValue(width, 5, 0x40, 0x100)
        getattr(value, name).value = [payload]
        assert getattr(value, name).value == [payload]
        getattr(value, name)[0].value = LogicValue(width, 9)
        getattr(value, name).value.append(payload)
        assert getattr(value, name).value == [LogicValue(width, 9), payload]
    value.fixed_values.value = [-2, 3]
    value.dynamic_values.value = [-3, 7]
    value.indexed_values.value = {'a': -4, 'b': 9}
    value.aliased_values.value = [-5, 11]
    assert value.signed_total() == 14
    value.dynamic_values[0].value = -8
    value.indexed_values['a'].value = -9
    value.aliased_values.value.append(7)
    assert value.signed_total() == 11
    svx.close_instance(value)
    svx.display('NATIVE_INTEGER_CONTAINERS_PYTHON_PASS')
