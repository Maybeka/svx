import svtypes
import svx
from svx_mirror.ref_route_sharing_pkg import Derived, Driver, Parent

svx.enable_dynamic_element_refs(assume_stable=True)

Words = svtypes.Queue[svtypes.Int]
ByteWords = svtypes.Queue[svtypes.Bit[8]]
HalfWords = svtypes.Queue[svtypes.Bit[16]]
visited = []
receiver_peer = None
receiver_active = None
scope_active = None
scope_peer = None


def held_receiver(held: svtypes.Ref[svtypes.Int], original: svtypes.Ref[svtypes.Int], which: int):
    assert held.value == 100
    held.value += 1
    if which == 0:
        assert Driver.receiver(receiver_peer, original) == 20
        assert original.value == 21
        assert Driver.receiver(receiver_active, original) == 3
        assert original.value == 24
        assert Driver.receiver_other(receiver_active, original) == 6
        assert original.value == 30
    else:
        assert Driver.receiver_other(receiver_active, original) == 6
        assert original.value == 8
        assert Driver.receiver(receiver_peer, original) == 20
        assert original.value == 28
        assert Driver.receiver(receiver_active, original) == 3
        assert original.value == 31


def held_scope(held: svtypes.Ref[svtypes.Int], original: svtypes.Ref[svtypes.Int], which: int):
    assert held.value == 100
    held.value += 1
    if which == 0:
        Parent.a(scope_peer, original)
        assert original.value == 2
        Derived.a(scope_active, original)
        assert original.value == 102
        Parent.b(scope_active, original)
        assert original.value == 112
    else:
        Parent.b(scope_active, original)
        assert original.value == 122
        Derived.a(scope_active, original)
        assert original.value == 222
        Parent.a(scope_peer, original)
        assert original.value == 223


class PythonDerived(Derived):
    def a(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        self.values.value = [100]
        held_scope(self.values[0], value, 0)
        assert self.values.value == [101]

    def b(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        self.values.value = [100]
        held_scope(self.values[0], value, 1)
        assert self.values.value == [101]


class PythonDriver(Driver):
    def receiver(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        held_receiver(self.values[0], value, 0)
        return 203

    def receiver_other(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        held_receiver(self.values[0], value, 1)
        return 307

    def child_task(self, items: svtypes.Ref[ByteWords]) -> svx.Task:
        local = HalfWords()
        local.value = [100]
        super().visit_halves(local, self.records[0].count)
        assert list(local.value) == [100, 15]
        super().visit_bytes(items, self.records[0].count)

    def child_sync(self, items: svtypes.Ref[ByteWords]) -> svx.Function:
        local = HalfWords()
        local.value = [100]
        super().visit_halves_sync(local, self.records[1].count)
        assert list(local.value) == [100, 17]
        super().visit_bytes_sync(items, self.records[1].count)

    def first(self, words: svtypes.Ref[Words], amount: svtypes.Ref[svtypes.Int]) -> svx.Task:
        visited.append('first')
        super().bump_record(self.records[0])
        assert self.records[0].count.value == 1
        super().second(words, amount)
        super().first(self.values, amount)
        assert list(words.value) == [4]
        assert list(self.values.value) == [3]

    def second(self, words: svtypes.Ref[Words], amount: svtypes.Ref[svtypes.Int]) -> svx.Task:
        visited.append('second')
        super().first(words, amount)
        super().second(self.values, amount)
        assert list(words.value) == [4, 3]
        assert list(self.values.value) == [3, 4]

    def third(self, words: svtypes.Ref[Words], amount: svtypes.Ref[svtypes.Int]) -> svx.Task:
        visited.append('third')
        super().third(words, amount)
        super().third(self.values, amount)
        assert list(words.value) == [4, 3, 5]
        assert list(self.values.value) == [3, 4, 5]

    def first_sync(self, words: svtypes.Ref[Words], amount: svtypes.Ref[svtypes.Int]) -> svx.Function:
        visited.append('first_sync')
        super().bump_record(self.records[1])
        assert self.records[1].count.value == 1
        super().second_sync(words, amount)
        super().first_sync(self.values, amount)
        assert list(words.value) == [4]
        assert list(self.values.value) == [3]

    def second_sync(self, words: svtypes.Ref[Words], amount: svtypes.Ref[svtypes.Int]) -> svx.Function:
        visited.append('second_sync')
        super().first_sync(words, amount)
        super().second_sync(self.values, amount)
        assert list(words.value) == [4, 3]
        assert list(self.values.value) == [3, 4]

    def third_sync(self, words: svtypes.Ref[Words], amount: svtypes.Ref[svtypes.Int]) -> svx.Function:
        visited.append('third_sync')
        super().third_sync(words, amount)
        super().third_sync(self.values, amount)
        assert list(words.value) == [4, 3, 5]
        assert list(self.values.value) == [3, 4, 5]


    def visit_bytes(self, items: svtypes.Ref[ByteWords], amount: svtypes.Ref[svtypes.Int]) -> svx.Task:
        local = HalfWords()
        local.value = [100]
        super().visit_halves(local, amount)
        assert list(local.value) == [100, 15]
        super().visit_bytes(items, amount)

    def visit_halves(self, items: svtypes.Ref[HalfWords], amount: svtypes.Ref[svtypes.Int]) -> svx.Task:
        local = ByteWords()
        local.value = [50]
        super().visit_bytes(local, amount)
        assert list(local.value) == [50, 7]
        super().visit_halves(items, amount)

    def visit_bytes_sync(self, items: svtypes.Ref[ByteWords], amount: svtypes.Ref[svtypes.Int]) -> svx.Function:
        local = HalfWords()
        local.value = [100]
        super().visit_halves_sync(local, amount)
        assert list(local.value) == [100, 21]
        super().visit_bytes_sync(items, amount)

    def visit_halves_sync(self, items: svtypes.Ref[HalfWords], amount: svtypes.Ref[svtypes.Int]) -> svx.Function:
        local = ByteWords()
        local.value = [50]
        super().visit_bytes_sync(local, amount)
        assert list(local.value) == [50, 13]
        super().visit_halves_sync(items, amount)


@svx.export(name='ref_route_sharing.run')
def run():
    global receiver_peer, receiver_active, scope_peer, scope_active
    scope_peer = Parent()
    scope_active = PythonDerived()
    assert scope_active.execute_scope() == 223
    svx.close_instance(scope_active)
    svx.close_instance(scope_peer)
    scope_active = scope_peer = None
    receiver_peer = Driver()
    receiver_peer.receiver_tag.value = 20
    receiver_driver = PythonDriver()
    receiver_active = receiver_driver
    receiver_driver.receiver_tag.value = 3
    receiver_driver.values.value = [100]
    assert receiver_driver.execute_receiver() == 233
    assert receiver_driver.values.value == [101]
    receiver_driver.values.value = [100]
    assert receiver_driver.execute_receiver_other() == 338
    assert receiver_driver.values.value == [101]
    svx.close_instance(receiver_driver)
    svx.close_instance(receiver_peer)
    receiver_peer = None
    receiver_active = None
    driver = PythonDriver()
    result = svx.Output()
    driver.execute(result)
    assert result.value == 24
    assert visited == ['first', 'second', 'third']
    svx.close_instance(driver)
    visited.clear()
    sync_driver = PythonDriver()
    assert sync_driver.execute_sync() == 24
    assert visited == ['first_sync', 'second_sync', 'third_sync']
    svx.close_instance(sync_driver)
    heterogeneous = PythonDriver()
    result = svx.Output()
    heterogeneous.execute_heterogeneous(result)
    assert result.value == 22
    assert heterogeneous.execute_heterogeneous_sync() == 34
    svx.close_instance(heterogeneous)
    child = PythonDriver()
    result = svx.Output()
    child.execute_child(result)
    assert result.value == 5
    assert child.execute_child_sync() == 7
    svx.close_instance(child)
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
    svx.display('REF_ROUTE_SHARING_PYTHON_PASS')
