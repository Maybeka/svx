from contextlib import contextmanager
from io import StringIO

import pytest
import svtypes

from svx import inheritance
from svx._ref_continuation import RefFrame, RefOperation, RefResult
from svx import _ref_outbound
from svx.cli import main
from svx.declarations import _svtypes_binding
from svx.ref_roots import bind_native_methods


def test_partial_native_match_keeps_heterogeneous_local_ref_candidates():
    integer = inheritance._type_binding(_svtypes_binding(svtypes.Int, where='mixed test'), 'mixed test', allow_void=False)
    string = inheritance._type_binding(_svtypes_binding(svtypes.String, where='mixed test'), 'mixed test', allow_void=False)
    source = inheritance.Method('sv://mixed/Source#apply', 'apply',
                                (inheritance.Parameter('original', integer, 'ref'),),
                                None, None, 'function', True, False, False)
    target = inheritance.Method('sv://mixed/Sink#apply', 'apply',
                                (inheritance.Parameter('value', integer, 'ref'),
                                 inheritance.Parameter('label', string, 'ref')),
                                None, None, 'function', False, False, False)
    unrelated = inheritance.Method('sv://mixed/Sink#unrelated', 'unrelated',
                                   (inheritance.Parameter('label', string, 'ref'),),
                                   None, None, 'function', False, False, False)
    bound = bind_native_methods((source,), targets=(target, unrelated))[0]
    assert tuple(method.canonical_id for method in bound.ref_native_methods) == (target.canonical_id,)


@pytest.mark.parametrize('receiver', [None, (1 << 42) + 1])
def test_mixed_root_route_prepares_only_locals_and_keeps_full_width_alias_ids(monkeypatch, receiver):
    target = 'svpkg://mixed#apply' if receiver is None else 'sv://mixed/Sink#apply'
    spec = _svtypes_binding(svtypes.Int, where='mixed test')
    parameters = tuple((name, 'ref', spec) for name in ('original', 'local', 'local_alias'))
    contract = inheritance._CallContract(parameters, (), (), ref_root_calls=True)
    prepared = []
    local_id = (1 << 41) + 9

    @contextmanager
    def arguments(actual_contract, method, values, prepare, *, skip):
        assert actual_contract is contract and method == target
        assert skip == frozenset({'original'})
        assert values['local'] is values['local_alias']
        prepare()
        prepared.append('enter')
        try:
            yield svtypes.Queue[svtypes.LongInt]().pack([local_id, local_id])
        finally:
            prepared.append('exit')

    monkeypatch.setattr(_ref_outbound, 'arguments', arguments)

    def callback(slots):
        local = svtypes.Int(10)
        values = {'original': slots['source'], 'local': local, 'local_alias': local}
        route = _ref_outbound.root_route(contract, target, values, receiver)
        assert route is not None
        with pytest.raises(inheritance.SVXInheritanceError, match='not prepared'):
            route(b'')
        with route.bind(contract, values, lambda: prepared.append('prepare')):
            route(b'record')
        assert route.local_ids is None

    frame = RefFrame(callback, {'source': (svtypes.Int(), False)})
    frame.root_method_id = 'sv://mixed/Source#callback'
    frame.root_method_ids = (target,)
    frame.root_receiver_id = 7
    frame.root_names = ('source',)
    frame.ref_receiver_calls = True
    try:
        operation = frame.advance()
        assert isinstance(operation, RefOperation)
        selectors, offset = svtypes.Queue[svtypes.Int]().unpack(operation.payload)
        assert selectors == [0, -1, -2]
        native_receiver, consumed = svtypes.Bit[64]().unpack(operation.payload[offset:])
        offset += consumed
        assert native_receiver == (receiver or 0)
        local_ids, consumed = svtypes.Queue[svtypes.LongInt]().unpack(operation.payload[offset:])
        assert local_ids == [local_id, local_id]
        assert operation.payload[offset + consumed:] == b'record'
        assert frame.advance(b'') == RefResult(None)
        assert prepared == ['prepare', 'enter', 'exit']
    finally:
        frame.close()


def test_mixed_root_binding_unwinds_locals_when_native_call_is_cancelled(monkeypatch):
    events = []

    @contextmanager
    def arguments(*args, **kwargs):
        events.append('enter')
        try:
            yield svtypes.Queue[svtypes.LongInt]().pack([9])
        finally:
            events.append('release')

    monkeypatch.setattr(_ref_outbound, 'arguments', arguments)
    route = _ref_outbound._RootCall(None, '_svx__invoke', 'svpkg://mixed#apply', b'', ('local',), ('root', 'local'))
    with pytest.raises(RuntimeError, match='cancelled'):
        with route.bind(None, {}, lambda: None):
            raise RuntimeError('cancelled')
    assert events == ['enter', 'release'] and route.local_ids is None


def test_mixed_root_export_uses_real_roots_and_existing_typed_local_store(tmp_path):
    assert main(['export', '--python-module', 'tests.integration.ref_mixed_roots_entry',
                 '--sv-source', 'tests/integration/ref_mixed_roots.sv', '--package', 'ref_mixed_roots_pkg',
                 '--out', str(tmp_path)], out=StringIO()) == 0
    source = (tmp_path/'mirrors.sv').read_text()
    assert 'input longint local_ids[$]' in source
    assert '_svx__root_0, _svx__receiver_id, selectors, local_ids' in source
    assert 'local_slot.value' in source
    assert 'ref_mixed_roots_pkg::mix(_svx__argument_0, _svx__argument_1' in source
    assert 'truncated retained Ref local identities' in source
