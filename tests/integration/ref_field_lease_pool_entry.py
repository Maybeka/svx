import svtypes
import svx
from svx_mirror.ref_field_lease_pool_pkg import Driver

svx.enable_dynamic_element_refs(assume_stable=True)
peer = None


def held8(value: svtypes.Ref[svtypes.Int], root: svtypes.Ref[svtypes.Bit[8]],
          increment: svtypes.Ref[svtypes.Int]):
    peer.bump8(root, value, increment)
    peer.bump(value)


def held9(value: svtypes.Ref[svtypes.Int], root: svtypes.Ref[svtypes.Bit[9]],
          increment: svtypes.Ref[svtypes.Int]):
    peer.bump9(root, value, increment)
    peer.bump(value)


def held13(value: svtypes.Ref[svtypes.Int], root: svtypes.Ref[svtypes.Bit[13]],
           increment: svtypes.Ref[svtypes.Int]):
    peer.bump13(root, value, increment)
    peer.bump(value)


def held65(value: svtypes.Ref[svtypes.Int], root: svtypes.Ref[svtypes.Bit[65]],
           increment: svtypes.Ref[svtypes.Int]):
    peer.bump65(root, value, increment)
    peer.bump(value)


def held8_task(value: svtypes.Ref[svtypes.Int], root: svtypes.Ref[svtypes.Bit[8]],
               increment: svtypes.Ref[svtypes.Int]):
    peer.bump8_task(root, value, increment)
    peer.bump(value)


def held65_task(value: svtypes.Ref[svtypes.Int], root: svtypes.Ref[svtypes.Bit[65]],
                increment: svtypes.Ref[svtypes.Int]):
    peer.bump65_task(root, value, increment)
    peer.bump(value)


class PythonDriver(Driver):
    def work8(self, value: svtypes.Ref[svtypes.Bit[8]], increment: svtypes.Ref[svtypes.Int]) -> svx.Function:
        held8(self.values[0], value, increment)
        held8(peer.values[1], value, increment)
        return self.values[0].value + peer.values[1].value

    def work9(self, value: svtypes.Ref[svtypes.Bit[9]], increment: svtypes.Ref[svtypes.Int]) -> svx.Function:
        held9(self.values[0], value, increment)
        held9(peer.values[1], value, increment)
        return self.values[0].value + peer.values[1].value

    def work13(self, value: svtypes.Ref[svtypes.Bit[13]], increment: svtypes.Ref[svtypes.Int]) -> svx.Function:
        held13(self.values[0], value, increment)
        held13(peer.values[1], value, increment)
        return self.values[0].value + peer.values[1].value

    def work65(self, value: svtypes.Ref[svtypes.Bit[65]], increment: svtypes.Ref[svtypes.Int]) -> svx.Function:
        held65(self.values[0], value, increment)
        held65(peer.values[1], value, increment)
        return self.values[0].value + peer.values[1].value

    def work8_task(self, value: svtypes.Ref[svtypes.Bit[8]], increment: svtypes.Ref[svtypes.Int]) -> svx.Task:
        held8_task(self.values[0], value, increment)
        held8_task(peer.values[1], value, increment)

    def work65_task(self, value: svtypes.Ref[svtypes.Bit[65]], increment: svtypes.Ref[svtypes.Int]) -> svx.Task:
        held65_task(self.values[0], value, increment)
        held65_task(peer.values[1], value, increment)


@svx.export(name='ref-field-lease-pool.run')
def run():
    global peer
    peer = Driver()
    for width in (8, 9, 13, 65):
        peer.values.value = [10, 20]
        driver = PythonDriver()
        assert getattr(driver, f'exercise{width}')() == 249
        assert driver.values.value == [118, 20] and peer.values.value == [10, 131]
        svx.close_instance(driver)
    for width in (8, 65):
        peer.values.value = [10, 20]
        driver = PythonDriver()
        result = svx.Output()
        getattr(driver, f'exercise{width}_task')(result)
        assert result.value == 118
        assert driver.values.value == [118, 20] and peer.values.value == [10, 131]
        svx.close_instance(driver)
    svx.close_instance(peer)
    peer = None
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
    svx.display('REF_FIELD_LEASE_POOL_PYTHON_PASS')
