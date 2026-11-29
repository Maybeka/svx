"""Pure SvTypes factories used by the field-projection manifest."""

from svtypes import Array, AssocArray, Bit, Int, Queue, String, SvStruct

class DeepFieldRecord(SvStruct):
    rows = AssocArray[String, Queue[Int]](cov=True)
    grid = Array[Bit[1], (2, 2)](cov=True)
    lanes = Array[Queue[Bit[1]], 2](cov=True)


def deep_record():
    return DeepFieldRecord()


def queue_of_int():
    return Queue[Int]()


def int_to_int():
    return AssocArray[Int, Int]()
