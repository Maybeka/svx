import svtypes
import svx
from svx_mirror.ref_packed_containers_pkg import Driver

Bits8 = svtypes.Bit[8]
Bits4 = svtypes.Bit[4]
Matrix = svtypes.Bit[(2, 4), svtypes.Unsigned]
_driver = None


class PythonDriver(Driver):
    def update(self, high: svx.Ref[svtypes.Queue[Bits8]], normal: svx.Ref[svtypes.Queue[Bits8]],
               dynamic_values: svx.Ref[svtypes.DynArray[Bits4]],
               fixed_values: svx.Ref[svtypes.Array[Bits4, 2]],
               keyed: svx.Ref[svtypes.AssocArray[svtypes.String, Matrix]],
               nested: svx.Ref[svtypes.Array[svtypes.Queue[Bits8], 2]],
               four_state: svx.Ref[svtypes.Queue[svtypes.Logic[8]]]) -> svx.Task:
        assert high.value == [0xA5] and normal.value == [0x33]
        assert dynamic_values.value == [3] and fixed_values.value == [1, 2]
        assert four_state.value == [svtypes.LogicValue.from_string('10xz0011')]
        svx.delay(1)
        high.value[0] = 0x5A
        high.value.append(0x11)
        normal.value[0] = 0x44
        dynamic_values.value = [9, 10, 11]
        fixed_values.value[0] = 6
        fixed_values.value[1] = 7
        keyed.value['keep'] = 0xA5
        nested.value[0].append(0x44)
        nested.value[1][0] = 0x55
        assert nested.value == [[0x10, 0x44], [0x55]], nested.value
        four_state.value[0] = svtypes.LogicValue.from_string('zx101001')


@svx.export(name='ref_packed_containers.prepare')
def prepare():
    global _driver
    _driver = PythonDriver()
    svx.publish_object('packed-container-driver', _driver)
