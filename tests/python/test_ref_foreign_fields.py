from contextlib import contextmanager
from io import StringIO
import re

import pytest
import svtypes

from svx import inheritance, _ref_outbound
from svx._ref_continuation import RefFrame, RefOperation, RefResult
from svx.cli import main
from svx.declarations import _svtypes_binding
from svx.field_storage import FieldStorageKey, SVXFieldStorage


def test_root_and_foreign_fields_share_existing_field_wire_without_relocating_fields(monkeypatch):
    target = 'sv://foreign/Sink#apply'
    spec = _svtypes_binding(svtypes.Int, where='foreign fields')
    names = ('original', 'foreign', 'foreign_alias', 'local')
    contract = inheritance._CallContract(tuple((name, 'ref', spec) for name in names), (), (),
                                         ref_root_calls=True, ref_lease_calls=True)
    storage = SVXFieldStorage(lambda *args, **kwargs: pytest.fail('field was read or copied'))
    monkeypatch.setattr(storage, '_check_borrow_access', lambda key: None)
    key = FieldStorageKey((1 << 42) + 7, 'sv://foreign/Owner.values')
    view = svtypes.bind_external_value(svtypes.Array[svtypes.Int, 2](), storage, key)
    prepared = []
    local_id = (1 << 41) + 9

    @contextmanager
    def arguments(actual_contract, method_id, values, prepare, *, skip):
        assert actual_contract is contract and method_id == target
        assert skip == frozenset({'original', 'foreign', 'foreign_alias'})
        prepare()
        prepared.append('enter')
        try:
            yield svtypes.Queue[svtypes.LongInt]().pack([local_id])
        finally:
            prepared.append('exit')

    monkeypatch.setattr(_ref_outbound, 'arguments', arguments)

    def callback(slots):
        local = svtypes.Int(10)
        values = dict(zip(names, (slots['source'], view[1], view[1], local)))
        route = _ref_outbound.root_route(contract, target, values, 11)
        assert route is not None and route.local_names == ('local',)
        assert route.auxiliary_names == ('foreign', 'foreign_alias', 'local')
        with route.bind(contract, values, lambda: prepared.append('prepare')):
            route(b'record')
        assert route.local_ids is None

    frame = RefFrame(callback, {'source': (svtypes.Int(), False)})
    frame.root_method_id = 'sv://foreign/Source#callback'
    frame.root_method_ids = (target,)
    frame.root_receiver_id = 7
    frame.root_names = ('source',)
    frame.ref_receiver_calls = True
    try:
        operation = frame.advance()
        assert isinstance(operation, RefOperation)
        offset = 0

        def unpack(codec):
            nonlocal offset
            result, consumed = codec.unpack(operation.payload[offset:])
            offset += consumed
            return result

        assert unpack(svtypes.Queue[svtypes.Int]()) == [0, -1, -2, -3]
        assert unpack(svtypes.Bit[64]()) == 11
        assert unpack(svtypes.Queue[svtypes.LongInt]()) == [-1, -1, local_id]
        assert unpack(svtypes.String()) == target
        assert unpack(svtypes.Bit[64]()) == 11
        assert unpack(svtypes.Queue[svtypes.LongInt]()) == [1, -1, -1, local_id]
        assert unpack(svtypes.Queue[svtypes.Bit[64]]()) == [0, key.object_id, key.object_id, 0]
        assert unpack(svtypes.Queue[svtypes.String]()) == ['', key.field_id, key.field_id, '']
        paths = unpack(svtypes.Queue[svtypes.Queue[svtypes.Bit[8]]]())
        assert paths[0] == paths[3] == [] and paths[1] == paths[2] and paths[1]
        assert operation.payload[offset:] == b'record'
        assert frame.advance(b'') == RefResult(None)
        assert prepared == ['prepare', 'enter', 'exit']
    finally:
        frame.close()
        view.close()


def test_foreign_field_preparation_is_required_even_without_python_locals():
    key = FieldStorageKey(9, 'sv://foreign/Owner.value')
    route = _ref_outbound._RootCall(None, '_svx__invoke', 'sv://foreign/Sink#apply', b'', (),
                                   ('original', 'foreign'), auxiliary_names=('foreign',),
                                   field_keys=(None, key), field_paths=(svtypes.FieldPath(),) * 2)
    with pytest.raises(inheritance.SVXInheritanceError, match='native field Ref preparation is unavailable'):
        with route.bind(None, {}, None):
            pytest.fail('unprepared native field call entered')


def test_foreign_readonly_field_is_rejected_before_binding_or_transport(monkeypatch):
    spec = _svtypes_binding(svtypes.Int, where='readonly foreign field')
    contract = inheritance._CallContract((('original', 'ref', spec), ('foreign', 'ref', spec)), (), (),
                                         ref_root_calls=True, ref_lease_calls=True)
    storage = SVXFieldStorage(lambda *args, **kwargs: pytest.fail('readonly field reached native transport'))
    monkeypatch.setattr(storage, '_check_borrow_access', lambda key: pytest.fail('readonly field reached binding'))
    view = svtypes.bind_external_value(svtypes.Int(), storage, FieldStorageKey(9, 'sv://foreign/Owner.value'), readonly=True)

    def callback(slots):
        _ref_outbound.root_route(contract, 'sv://foreign/Sink#apply',
                                 {'original': slots['source'], 'foreign': view}, 11)

    frame = RefFrame(callback, {'source': (svtypes.Int(), False)})
    frame.root_method_id = 'sv://foreign/Source#callback'
    frame.root_method_ids = ('sv://foreign/Sink#apply',)
    frame.root_receiver_id = 7
    frame.root_names = ('source',)
    frame.ref_receiver_calls = True
    try:
        with pytest.raises(svtypes.ExternalStorageError, match='sv://foreign/Sink#apply.foreign: external Ref slot is read-only'):
            frame.advance()
        assert frame.closed
    finally:
        frame.close()
        view.close()


def test_foreign_field_export_reuses_field_binder_and_native_call_decoder(tmp_path):
    assert main(['export', '--python-module', 'tests.integration.ref_foreign_fields_entry',
                 '--sv-source', 'tests/integration/ref_foreign_fields.sv', '--package', 'ref_foreign_fields_pkg',
                 '--out', str(tmp_path)], out=StringIO()) == 0
    source = (tmp_path/'mirrors.sv').read_text()
    assert '_svx__ref_decode_call(field_request, fields, ok, error);' in source
    assert '_svx__provider._svx__bind_fields_' in source
    assert 'field binding target does not match retained Ref receiver %0d' in source
    assert 'field route method mismatch, got %s' in source
    assert 'field route expected 7 Ref arguments, got %0d' in source
    assert 'field route payload contains no foreign field selectors' in source
    assert 'fields.target != _svx__target' in source
    assert '_svx__ref_lookup_receiver(' in source
    assert 'local_ids[local_index] == -1' in source
    assert 'field_value' in source
    dispatchers = re.findall(r'class ServicesStaticDispatcher implements(.*?)endclass', source, re.S)
    assert dispatchers
    for dispatcher in dispatchers:
        assert 'svx_dispatchable' in dispatcher
        assert 'virtual function void _svx__ref_call_touch_' in dispatcher
        assert 'virtual task _svx__ref_call_wait_fields_' in dispatcher


def test_package_only_ref_export_gets_typed_static_dispatch_without_fake_class(tmp_path):
    from svx.declarations import manifest_from_declarations
    from svx.inheritance import emit_sv_mirrors
    path = tmp_path/'package.sv'
    path.write_text('package only_pkg; function automatic void edit(ref int value); value++; endfunction endpackage', encoding='utf-8')
    manifest = manifest_from_declarations(sv_source_files=[path], sv_callable_targets=['only_pkg::edit'])
    assert not manifest.classes
    method = manifest.callables[0].method
    assert method.ref_receiver_id is not None
    source = emit_sv_mirrors(manifest)
    assert 'interface class ' + method.ref_receiver_id in source
    assert 'implements svx_static_dispatchable, svx_static_function_dispatchable, svx_dispatchable' in source
    assert 'only_pkg::edit(_svx__argument_0)' in source
    assert 'this._svx__ref_call_' not in source
