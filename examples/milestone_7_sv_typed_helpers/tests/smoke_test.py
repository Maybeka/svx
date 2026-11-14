import svx

from svtypes import clear_object_registry

from .types import M7BusObs, M7BusOp, M7BusReq, M7BusRsp


def _req(tx_id: int, op: M7BusOp, addr: int, data: int = 0) -> M7BusReq:
    req = M7BusReq()
    req.id.value = tx_id
    req.op.value = op.value
    req.addr.value = addr
    req.data.value = data
    return req


def _check_rsp(rsp: M7BusRsp, tx_id: int, data: int) -> None:
    response = rsp.value
    assert response.id.value == tx_id, f"rsp id mismatch: {response.id.value} != {tx_id}"
    assert response.ok.value == 1, f"rsp not ok for id {tx_id}"
    assert response.data.value == data, f"rsp data mismatch: 0x{response.data.value:08x} != 0x{data:08x}"


def _check_obs(obs: M7BusObs, req: M7BusReq, data: int) -> None:
    observation, request = obs.value, req.value
    assert observation.id.value == request.id.value, f"obs id mismatch: {observation.id.value} != {request.id.value}"
    assert observation.op.value == request.op.value, f"obs op mismatch for id {request.id.value}"
    assert observation.addr.value == request.addr.value, f"obs addr mismatch for id {request.id.value}"
    assert observation.data.value == data, f"obs data mismatch: 0x{observation.data.value:08x} != 0x{data:08x}"


@svx.test
def test_smoke():
    clear_object_registry()

    bus = svx.reqrsp_channel("m7.bus", M7BusReq, M7BusRsp)
    mon = svx.mon_channel("m7.bus.mon", M7BusObs)

    program = [
        (_req(1, M7BusOp.M7_OP_WRITE, 0x50, 0x77778888), 0x77778888),
        (_req(2, M7BusOp.M7_OP_READ, 0x50), 0x77778888),
    ]

    for req, expected in program:
        rsp = bus.request(req)
        _check_rsp(rsp, req.id.value, expected)
        obs = mon.get()
        _check_obs(obs, req, expected)

    svx.display(f"M7 SV typed helpers checked {len(program)} transactions")
