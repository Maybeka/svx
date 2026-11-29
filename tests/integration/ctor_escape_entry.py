import svx
from svtypes import ExternalStorageError
from svx import _native
from svx_mirror.ctor_escape_pkg import Driver

escaped = []
failure = ValueError("deliberate constructor abort")


class Probe(Driver):
    def __init__(self, seed):
        super().__init__(seed)
        if seed != 70:
            return
        self.count.value += 1
        svx.publish_object('ctor.failed', self)
        escaped.append((self, self._svx_remote_object_id, self.codec_session, self.svtypes_object_number))
        raise failure

    def identify(self):
        return 902


@svx.export(name='ctor.fail')
def fail():
    try:
        Probe(70)
    except ValueError as error:
        assert error is failure
    else:
        raise AssertionError('failed constructor returned')
    failed, number, session, codec_id = escaped[-1]
    assert _native.inheritance_get(number) is None
    assert session.get(codec_id) is None
    try:
        _ = failed.count.value
    except ExternalStorageError:
        pass
    else:
        raise AssertionError('failed receiver retained live storage')
    svx.display('ESCAPE_PY_RETIRED')


@svx.export(name='ctor.retry')
def retry():
    healthy = Probe(81)
    assert healthy._svx_remote_object_id != escaped[-1][1]
    svx.publish_object('ctor.healthy', healthy)
