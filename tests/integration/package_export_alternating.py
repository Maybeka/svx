"""One package combines an alternating chain and an ordinary SV class family."""

import svx
from svtypes import Int, LogicValue

constructed = []


@svx.sv_mirror('sv://export_chain_pkg/A')
class AStub(svx.SVMirror):
    pass


@svx.inheritance_class()
class B(AStub):
    bonus = Int()

    def __init__(self):
        super().__init__()
        self.seed.value = 12
        self.bonus.value = 23
        constructed.append(self)

    def check(self):
        return super().check() + self.bonus.value

    def mark(self, next_mode):
        from svx_mirror.export_chain_pkg import Mode

        return super().mark(Mode.ACTIVE if next_mode == Mode.IDLE else next_mode)

    def update_sample(self, next_sample):
        return super().update_sample(next_sample)


@svx.export(name='package_chain.run')
def run():
    from svx_mirror.export_chain_pkg import A, C, CLeaf, NativeBase, NativeDriver

    class PythonDriver(NativeDriver):
        def check(self):
            return super().check() + 100

    assert issubclass(B, A) and issubclass(C, B)
    assert CLeaf.__bases__ == (C,)
    assert issubclass(NativeDriver, NativeBase)
    base = A()
    assert base.seed.value == 11 and base.check() == 11
    assert not constructed
    svx.close_instance(base)
    chain = CLeaf()
    assert constructed == [chain]
    assert chain.check() == 142
    assert chain.seed.value == 12 and chain.bonus.value == 23 and chain.extra.value == 100
    assert chain.leaf.value == 7
    from svx_mirror.export_chain_pkg import Mode

    assert chain.mode.value == Mode.IDLE
    assert chain.mark(Mode.IDLE) == Mode.ACTIVE and chain.mode.value == Mode.ACTIVE
    chain.mode.value = Mode.IDLE
    sample = {'mode': Mode.ACTIVE, 'flags': LogicValue.from_string('10xz')}
    assert chain.update_sample(sample) == sample
    chain.sample.mode.value = Mode.IDLE
    assert chain.sample.flags.value == sample['flags']
    driver = PythonDriver()
    assert isinstance(driver, NativeBase)
    assert driver.value.value == 41 and driver.check() == 142
    assert NativeBase.check(driver) == 41
    driver.value.value = 42
    assert driver.check() == 143
    svx.publish_object('package_chain.native', driver)
    svx.publish_object('package_chain.chain', chain)
    from svx_mirror.export_chain_pkg import Mode, advance, echo_mode, echo_sample, exchange_token, scale

    assert scale(9) == 18
    assert echo_mode(Mode.ACTIVE) == Mode.ACTIVE
    flags = LogicValue.from_string('10xz')
    assert echo_sample({'mode': Mode.IDLE, 'flags': flags}) == {'mode': Mode.IDLE, 'flags': flags}
    token = exchange_token(None)
    assert token.target_type_name == 'sv://export_chain_handles/Token' and token.object_number != 0
    assert exchange_token(token).object_number == 0
    assert exchange_token(token) == token
    from svx_mirror.export_chain_pkg import echo_buses, exchange_bus, get_bus

    bus = get_bus()
    assert chain.echo_bus(bus)._svx_remote_object_id == bus._svx_remote_object_id
    assert chain.echo_bus(None).object_number == 0
    selected = svx.Output()
    chain.select_buses(bus, selected)
    assert selected.value[0]._svx_remote_object_id == bus._svx_remote_object_id
    assert selected.value[1].object_number == 0
    assert not hasattr(bus, 'write_state')
    state = type(bus.read_state())
    assert bus.set_state(state.ACTIVE) == state.ACTIVE
    previous = svx.Output()
    exchange_bus(None, previous)
    assert previous.value._svx_remote_object_id == bus._svx_remote_object_id
    assert get_bus().object_number == 0
    exchange_bus(previous.value, previous)
    assert previous.value.object_number == 0
    assert get_bus().read_state() == state.ACTIVE
    buses = svx.Output()
    echo_buses([bus, None, bus], buses)
    first, empty, last = buses.value
    assert first._svx_remote_object_id == last._svx_remote_object_id == bus._svx_remote_object_id
    assert empty.object_number == 0 and last.read_state() == state.ACTIVE
    echo_buses([], buses)
    assert buses.value == []
    value = svx.Inout(13)
    advance(5, value)
    assert value.value == 18
    svx.display('PACKAGE_CHAIN_PYTHON_PASS')


@svx.export(name='package_chain.cross_package')
def cross_package():
    from svx_mirror.export_chain_pkg import CLeaf, Mode
    from svx_mirror.export_chain_derived_pkg import Late, RemoteLeaf, echo_late

    assert issubclass(RemoteLeaf, CLeaf)
    leaf = RemoteLeaf()
    assert constructed == [leaf]
    assert leaf.check() == 142 and leaf.mode.value == Mode.IDLE
    assert leaf.mark(Mode.IDLE) == Mode.ACTIVE
    assert leaf.mode.value == Mode.ACTIVE
    sample = {'mode': Mode.ACTIVE, 'flags': LogicValue.from_string('zx01')}
    assert leaf.update_sample(sample) == sample
    leaf.sample.mode.value = Mode.IDLE
    late = {'state': Late.HIGH, 'flags': LogicValue.from_string('x1z')}
    assert echo_late(late) == leaf.put_late(late) == late
    assert leaf.late_state.value == Late.HIGH and leaf.late_sample.flags.value == late['flags']
    assert leaf.sample.flags.value == sample['flags']
    svx.publish_object('package_chain.cross_package', leaf)
    svx.display('PACKAGE_CHAIN_CROSS_PACKAGE_PYTHON_PASS')
