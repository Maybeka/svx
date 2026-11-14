import svx
from svtypes import (
    Array, AssocArray, Bit, DynArray, Enum, Int, Logic, LogicValue,
    Object, Queue, Real, RemoteRef, RemoteRefValue, String,
    SvObject, get_package, svobj,
)

registry = get_package("svx_channel_type_matrix")


class MatrixMode(Enum[Bit[8]]):
    MATRIX_FIRST = 1
    MATRIX_SECOND = 2


@svobj(registry=registry)
class MatrixNode(SvObject):
    number = Int(rand=False, cov=False)
    link = Object["MatrixNode"](registry=registry)


@svobj(registry=registry)
class MatrixValue(SvObject):
    packed_value = Bit[13](rand=False, cov=False)
    four_state = Logic[9](rand=False, cov=False)
    mode = MatrixMode(rand=False, cov=False)
    text = String(rand=False, cov=False)
    real_value = Real(rand=False, cov=False)
    fixed = Array[Int, 3](rand=False, cov=False)
    dynamic = DynArray[Int](rand=False, cov=False)
    queue_value = Queue[Int](rand=False, cov=False)
    nested = Queue[Queue[Int]](rand=False, cov=False)
    lookup = AssocArray[String, Int](rand=False, cov=False)
    first = Object["MatrixNode"](registry=registry)
    shared_node = Object["MatrixNode"](registry=registry)
    reference = RemoteRef["sv://matrix/Opaque"](rand=False, cov=False)


def make_value(index: int, *, session=None) -> MatrixValue:
    value = MatrixValue(session=session)
    value.packed_value.value = 0x1234
    value.four_state.value = LogicValue(9, 0x15, 0x40, 0x100)
    value.mode.value = MatrixMode.MATRIX_SECOND
    value.text.value = f"iteration-{index}"
    value.real_value.value = 1.25
    value.fixed.value = [1, -2, 3]
    value.dynamic.value = [index, -7]
    value.queue_value.value = [8, 9]
    value.nested.value = [[1, 2], [3]]
    value.lookup.value = {"beta": -4, "alpha": 17}
    if index:
        node = MatrixNode(session=session)
        node.number.value = index
        node.link.value = node
        value.first.value = node
        value.shared_node.value = node
    else:
        value.first.value = None
        value.shared_node.value = None
    value.reference.value = RemoteRefValue("sv://matrix/Opaque", 0)
    return value


def verify_value(value: MatrixValue, index: int) -> None:
    record = value.value
    assert record.packed_value.value == 0x1234
    assert record.four_state.value == LogicValue(9, 0x15, 0x40, 0x100)
    assert record.mode.value == MatrixMode.MATRIX_SECOND
    assert record.text.value == f"iteration-{index}"
    assert record.real_value.value == 1.25
    assert record.fixed.value == [1, -2, 3]
    assert record.dynamic.value == [index, -7]
    assert record.queue_value.value == [8, 9]
    assert record.nested.value == [[1, 2], [3]]
    assert record.lookup.value == {"alpha": 17, "beta": -4}
    if index:
        node = record.first.value
        assert node is record.shared_node.value
        assert node.link.value is node
        assert node.number.value == index
    else:
        assert record.first.value is None and record.shared_node.value is None
    assert record.reference.value == RemoteRefValue("sv://matrix/Opaque", 0)


@svx.export(name="channel_matrix.run")
def run() -> None:
    for index in range(3):
        svx.channel("matrix.req").put(make_value(index))
        verify_value(svx.channel("matrix.rsp").get(MatrixValue), index)
    svx.display("SVX_CHANNEL_TYPE_MATRIX_PASS")
