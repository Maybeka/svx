import svx
import svtypes
from svx_mirror.output_default_pkg import Packet, Port


class Override(Port):
    def typed_read(self, data: svtypes.Output[svtypes.Bit[8]]):
        return int(data.value)

    def plain_read(self, data):
        return int(data.value)

    def untouched(self, data):
        pass

    def logic_untouched(self, data: svtypes.Output[svtypes.Logic[8]]):
        pass

    def partial_packet(self, seed: svtypes.Bit[8], packet: svtypes.Output[Packet]):
        svx.delay(1)
        packet.tag.value = seed.value


@svx.export(name='output.create')
def create():
    svx.publish_object('output.port', Override())
