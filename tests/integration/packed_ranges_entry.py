import svtypes
import svx
from svx_mirror.packed_ranges_pkg import Item, Record
from svx_mirror.class_alias_pkg import Child


@svx.export(name='packed_ranges.run')
def run():
    item = Item()
    for value in range(16):
        item.offset.value = value
        item.ascending.value = value
        item.negative.value = value
        item.matrix.value = (value << 4) | (15 - value)
        assert item.offset.value == item.ascending.value == item.negative.value == value
        matrix = (value << 4) | (15 - value)
        assert item.matrix.value == matrix
        expected = (((value >> 3) << 1) | (value & 1)) * 0x54
        expected |= ((matrix >> 7) << 1) | (matrix & 1)
        assert item.edges() == expected
        update = svx.Inout(value)
        copy = svx.Output()
        assert item.echo(matrix, update, copy) == matrix
        assert update.value == (value ^ 10) and copy.value == value
        record = Record()
        record.offset.value = value
        record.ascending.value = 15 - value
        record.negative.value = value ^ 10
        record.matrix.value = matrix
        returned = item.echo_record(record)
        assert returned.offset.value == value and returned.ascending.value == 15 - value
        assert returned.negative.value == (value ^ 10) and returned.matrix.value == matrix
    item.signed_value.value = -3
    assert item.signed_value.value == -3
    item.four_state.value = svtypes.LogicValue.from_string('10xz')
    assert str(item.four_state.value) == '10xz'
    child = Child()
    assert child.get_tag() == 9 and child.extra.value == 11
    child.tag.value = 42
    child.value.value = 255
    assert child.get_tag() == 42 and child.value.value == 255
    svx.close_instance(child)
    svx.close_instance(item)
    svx.display('PACKED_RANGES_PYTHON_PASS')
