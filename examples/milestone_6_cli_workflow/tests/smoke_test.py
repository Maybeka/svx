import svx

from svtypes import clear_object_registry

from .types import M6BusObs, M6BusOp, M6BusReq, M6BusRsp


def _req(tx_id: int, op: M6BusOp, addr: int, data: int = 0) -> M6BusReq:
    req = M6BusReq()
    req.id.value = tx_id
    req.op.value = op.value
    req.addr.value = addr
    req.data.value = data
    return req


def _check_rsp(rsp: M6BusRsp, tx_id: int, data: int) -> None:
    response = rsp.value
    assert response.id.value == tx_id, f"rsp id mismatch: {response.id.value} != {tx_id}"
    assert response.ok.value == 1, f"rsp not ok for id {tx_id}"
    assert response.data.value == data, f"rsp data mismatch: 0x{response.data.value:08x} != 0x{data:08x}"


def _check_obs(obs: M6BusObs, req: M6BusReq, data: int) -> None:
    observation, request = obs.value, req.value
    assert observation.id.value == request.id.value, f"obs id mismatch: {observation.id.value} != {request.id.value}"
    assert observation.op.value == request.op.value, f"obs op mismatch for id {request.id.value}"
    assert observation.addr.value == request.addr.value, f"obs addr mismatch for id {request.id.value}"
    assert observation.data.value == data, f"obs data mismatch: 0x{observation.data.value:08x} != 0x{data:08x}"


@svx.test
def test_smoke():
    clear_object_registry()

    bus = svx.reqrsp_channel("m6.bus", M6BusReq, M6BusRsp)
    mon = svx.mon_channel("m6.bus.mon", M6BusObs)

    program = [
        (_req(1, M6BusOp.M6_OP_WRITE, 0x40, 0xCAFE1234), 0xCAFE1234),
        (_req(2, M6BusOp.M6_OP_READ, 0x40), 0xCAFE1234),
    ]

    for req, expected in program:
        rsp = bus.request(req)
        _check_rsp(rsp, req.id.value, expected)
        obs = mon.get()
        _check_obs(obs, req, expected)

    svx.display(f"M6 role-helper smoke checked {len(program)} transactions")
