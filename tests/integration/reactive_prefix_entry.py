"""Python arm of the native/bridged SV program scheduling comparison."""

import svx
from svx_mirror.detach_pkg import child as sv_child, mark


@svx.export(name="probe.child")
def child():
    try:
        expected = b'' if svx.plusargs.EMPTY is not None else b'\x25'
        if svx.plusargs.MAIL_GET is not None or svx.plusargs.MAIL_PEEK is not None:
            channel = svx.channel("probe")
            payload = channel.get_payload() if svx.plusargs.MAIL_GET is not None else channel.peek_payload()
            assert payload == svx.Payload(expected, "bytes", "audit", "application/octet-stream", "audit", "demo", 7), payload
        if svx.plusargs.MAIL_PUT is not None:
            svx.channel("probe").put_payload(svx.Payload(expected, "bytes", "audit", "application/octet-stream", "audit", "demo", 7))
        if svx.plusargs.SV_TASK_PREFIX is not None:
            sv_child()
        else:
            mark(0)
            svx.delay(0 if svx.plusargs.ZERO is not None else 1, "ns")
            mark(1)
    finally:
        svx.display("PREFIX_PY_FINALLY")
