import re
from pathlib import Path

import pytest
import svtypes

from svx import inheritance, _native, runtime
from svx._ref_continuation import RefFrame, RefOperation, RefResult
from svx.declarations import _svtypes_binding


class RefRootPacket(svtypes.SvStruct):
    count = svtypes.Int()


def test_native_root_typedef_alias_uses_codec_identity_not_source_spelling():
    from dataclasses import replace
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_roots import _same_native_type, bind_native_methods

    binding = _type_binding(_svtypes_binding(svtypes.Queue[svtypes.Int], where='queue'),
                            'queue', allow_void=False)
    alias = replace(binding, sv='types_pkg::Words')
    assert _same_native_type(binding, alias)
    other = _type_binding(_svtypes_binding(svtypes.Queue[svtypes.String], where='strings'),
                          'strings', allow_void=False)
    assert not _same_native_type(binding, other)
    source = Method('py://source/Hooks#run', 'run', (Parameter('words', binding, 'ref'),),
                    None, None, 'function', virtual=False, pure_virtual=False, is_static=True)
    target = Method('sv://types_pkg/Sink#inspect', 'inspect', (Parameter('words', alias, 'ref'),),
                    None, None, 'function', False, False, False)
    assert bind_native_methods((source,), targets=(target,))[0].ref_native_methods == (target,)
    readonly = replace(source, parameters=(replace(source.parameters[0], direction='const ref'),))
    assert not bind_native_methods((readonly,), targets=(target,))[0].ref_native_methods


@pytest.mark.parametrize('kind,identity,native', [
    ('sv_class', 'sv://handles/Item', 'handles::Item'),
    ('virtual_interface', 'sv-vif://ProbeBus/full', 'virtual ProbeBus'),
])
def test_handle_element_binding_checks_endpoint_not_wire_native_spelling(kind, identity, native):
    from dataclasses import replace
    from svx.generated_names import sv_name_scope
    from svx.inheritance import HandleBinding, Method, Parameter, _type_binding
    from svx.ref_layout import declared_ref_layout
    from svx.ref_roots import native_layout_member, native_path_binding, _same_native_type, _same_handle

    scalar = svtypes.RemoteRef[identity]
    scalar_binding = _type_binding(_svtypes_binding(scalar, where='scalar handle'), 'scalar handle', allow_void=False)
    queue_binding = _type_binding(_svtypes_binding(svtypes.Queue[scalar], where='handle queue'),
                                  'handle queue', allow_void=False)
    handle = HandleBinding(kind, identity, native)
    queue_handle = replace(handle, collection_binding=queue_binding)
    layout = declared_ref_layout(svtypes.Queue[scalar](), where='handle queue', handle_type=native)
    import json
    source = Parameter('values', queue_binding, 'ref', queue_handle,
                       ref_layout_json=json.dumps(layout))
    target = Parameter('value', scalar_binding, 'ref', handle)
    method = Method('sv://handles/Driver#edit', 'edit', (source,), None, None,
                    'function', True, False, False)
    held = native_layout_member(source, layout['element'], scalar())
    assert held.sv == native and scalar_binding.sv == 'svtypes_pkg::remote_ref'
    assert _same_native_type(held, scalar_binding) and _same_handle(held.handle, handle)
    assert held.handle.collection_binding is None
    with sv_name_scope():
        bind = native_path_binding(method, source)
        text = '\n'.join(bind(target, 'values', 'path', lambda actual: [f'consume({actual});'], lambda error: [error]))
        assert 'consume(values[path.path_index[0]]);' in text
        assert bind(replace(target, handle=replace(handle, sv_type='other::Type')),
                    'values', 'path', lambda _: [], lambda _: []) is None
        assert bind(replace(target, handle=replace(handle, target_type_name='sv://other/Type')),
                    'values', 'path', lambda _: [], lambda _: []) is None
        readonly = native_path_binding(method, replace(source, direction='const ref'))
        assert readonly(target, 'values', 'path', lambda _: [], lambda _: []) is None


@pytest.mark.parametrize('kind,identity,native', [
    ('sv_class', 'sv://fixed/Item', 'fixed::Item'),
    ('virtual_interface', 'sv-vif://FixedBus/full', 'virtual FixedBus'),
])
def test_fixed_handle_subslots_preserve_endpoint_for_root_and_field_routes(kind, identity, native):
    import json
    from dataclasses import replace
    from svx.inheritance import Field, HandleBinding, Method, Parameter, _type_binding
    from svx.ref_layout import declared_ref_layout
    from svx.ref_roots import fixed_member_actuals, bind_native_methods, _same_handle

    scalar = svtypes.RemoteRef[identity]
    array = svtypes.Array[scalar, 2]
    binding = _type_binding(_svtypes_binding(array, where='fixed handles'), 'fixed handles', allow_void=False)
    leaf = _type_binding(_svtypes_binding(scalar, where='handle'), 'handle', allow_void=False)
    endpoint = HandleBinding(kind, identity, native)
    container_endpoint = replace(endpoint, collection_binding=binding)
    layout = json.dumps(declared_ref_layout(array(), where='fixed handles', handle_type=native))
    source = Method('sv://fixed/Driver#run', 'run',
                    (Parameter('items', binding, 'ref', container_endpoint, ref_layout_json=layout),),
                    None, None, 'function', True, False, False)
    target = Method('sv://fixed/Driver#update', 'update',
                    (Parameter('item', leaf, 'ref', endpoint),), None, None,
                    'function', False, False, False)
    children = fixed_member_actuals(source)
    assert len(children) == 1
    assert _same_handle(children[0][2].handle, endpoint)
    assert children[0][2].handle.collection_binding is None
    assert [method.canonical_id for method in bind_native_methods((source, target))[0].ref_native_methods] == [target.canonical_id]
    field = Field('items', binding, container_endpoint, ref_layout_json=layout)
    field_source = replace(source, parameters=(), ref_native_fields=(('sv://fixed/Driver.items', field),))
    fields = fixed_member_actuals(field_source)
    assert len(fields) == 1 and _same_handle(fields[0][2].handle, endpoint)
    assert fields[0][1].startswith('this.items[')


@pytest.mark.parametrize('field_actual', [False, True])
def test_other_receiver_route_keeps_source_actual_and_full_width_receiver(monkeypatch, field_actual):
    from svx._ref_outbound import root_route
    from svx.field_storage import FieldStorageKey, SVXFieldStorage

    target = 'sv://root/Driver#update'
    receiver = (1 << 40) + 9
    spec = _svtypes_binding(svtypes.Int, where='other receiver')
    contract = inheritance._CallContract((('value', 'ref', spec),), (), (), ref_root_calls=True)
    view = svtypes.bind_external_value(svtypes.Int(), SVXFieldStorage(), FieldStorageKey(7, 'sv://root/Driver.count'))

    def callback(slots):
        invoke = root_route(contract, target, {'value': view if field_actual else slots['count']}, receiver)
        assert invoke is not None
        invoke(b'')

    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    frame.root_receiver_id = 7
    frame.root_method_id = 'sv://root/Driver#apply'
    frame.root_method_ids = (target,)
    frame.root_names = ('count',)
    frame.root_field_ids = ('sv://root/Driver.count',)
    frame.ref_receiver_calls = True
    try:
        operation = frame.advance()
        selectors, consumed = svtypes.Queue[svtypes.Int]().unpack(operation.payload)
        actual_receiver, width = svtypes.Bit[64]().unpack(operation.payload[consumed:])
        assert selectors == [1 if field_actual else 0]
        assert actual_receiver == receiver and consumed + width == len(operation.payload)
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()
        view.close()


@pytest.mark.parametrize('value,root_calls,reason', [('yes', True, 'must be a boolean'),
                                                 (True, False, 'requires ref_root_calls')])
def test_receiver_contract_errors_keep_distinct_reasons_and_method_context(value, root_calls, reason):
    spec = _svtypes_binding(svtypes.Int, where='receiver validation')
    with pytest.raises(inheritance.SVXInheritanceError, match='sv://root/Driver#work ref_receiver_calls ' + reason):
        inheritance.register_contract({'sv://root/Driver#work': {
            'timing': 'function', 'parameters': (('value', 'ref', spec),), 'request': (), 'response': (),
            'ref_root_calls': root_calls, 'ref_receiver_calls': value}})


def test_fixed_array_candidates_scale_with_shape_not_array_length():
    import json
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_layout import declared_ref_layout
    from svx.ref_roots import bind_native_methods, fixed_member_actuals, emit_root_call

    integer = _type_binding(_svtypes_binding(svtypes.Int, where='fixed array'), 'fixed array', allow_void=False)
    target = Method('sv://root/Driver#update', 'update', (Parameter('value', integer, 'ref'),),
                    None, None, 'function', False, False, False)
    lengths = []
    for size in (4, 2048):
        annotation = svtypes.Array[svtypes.Int, size]
        binding = _type_binding(_svtypes_binding(annotation, where='fixed array'), 'fixed array', allow_void=False)
        source = Method('sv://root/Driver#apply', 'apply',
                        (Parameter('words', binding, 'ref', ref_layout_json=json.dumps(
                            declared_ref_layout(annotation(), where='fixed array'))),),
                        None, None, 'function', True, True, False)
        source = bind_native_methods((source,), targets=(target,))[0]
        candidates = fixed_member_actuals(source)
        assert len(candidates) == 1 and candidates[0][0] == ('root', 'words', ('*',))
        lines = emit_root_call(source, source.ref_native_methods[0])
        assert any(f'selectors[1] < {size}' in line for line in lines)
        lengths.append(len(lines))
    assert lengths[0] == lengths[1]


def test_fixed_multidimensional_borrow_encodes_indices_after_selectors(monkeypatch):
    from svx._ref_outbound import root_route

    codec = svtypes.Array[svtypes.Array[svtypes.Int, 3], 2]()
    spec = _svtypes_binding(svtypes.Int, where='fixed matrix')
    contract = inheritance._CallContract((('value', 'ref', spec),), (), (), ref_root_calls=True)
    target = 'sv://root/Driver#update'

    def callback(slots):
        token = frame.acquire_borrow('matrix', svtypes.FieldDescriptor(codec),
                                     svtypes.FieldPath().index(1).index(2))
        location = svtypes.ExternalStorageLocation('borrow', frame, svtypes.FieldDescriptor(svtypes.Int()),
                                                   _token=token)
        monkeypatch.setattr(svtypes, 'external_storage_location', lambda variable: location)
        invoke = root_route(contract, target, {'value': None}, 7)
        assert invoke is not None
        invoke(b'')
        frame.release_borrow(token)

    frame = RefFrame(callback, {'matrix': (codec, False)})
    frame.root_receiver_id = 7
    frame.root_method_id = 'sv://root/Driver#apply'
    frame.root_method_ids = (target,)
    frame.root_names = ('matrix',)
    frame.root_field_ids = ()
    frame.root_member_paths = (('root', 'matrix', ('*',)), ('root', 'matrix', ('*', '*')))
    try:
        operation = frame.advance()
        selectors, consumed = svtypes.Queue[svtypes.Int]().unpack(operation.payload)
        assert selectors == [2, 1, 2] and consumed == len(operation.payload)
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()


@pytest.mark.parametrize('annotation', [svtypes.DynArray[svtypes.Int], svtypes.Queue[svtypes.Int],
                                      svtypes.AssocArray[svtypes.String, svtypes.Int],
                                      svtypes.DynArray[svtypes.Array[svtypes.Int, 2]]])
def test_fixed_array_candidates_never_traverse_a_moving_container(annotation):
    import json
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_layout import declared_ref_layout
    from svx.ref_roots import fixed_member_actuals

    binding = _type_binding(_svtypes_binding(annotation, where='moving boundary'), 'moving boundary', allow_void=False)
    source = Method('sv://root/Driver#apply', 'apply',
                    (Parameter('words', binding, 'ref', ref_layout_json=json.dumps(
                        declared_ref_layout(annotation(), where='moving boundary'))),),
                    None, None, 'function', True, False, False)
    assert fixed_member_actuals(source) == ()


def test_original_root_call_uses_frame_selectors_without_native_allocation(monkeypatch):
    method_id = 'sv://root_calls/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='root test')
    contract = inheritance._CallContract((('first', 'ref', spec), ('second', 'ref', spec)),
                                         (), (), ref_root_calls=True)
    monkeypatch.setattr(inheritance, '_method_contracts', {method_id: contract})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    monkeypatch.setattr(_native, 'inheritance_call_sv',
                        lambda *a, **k: pytest.fail('root forwarding allocated or called a copied slot'))

    def callback(slots):
        return inheritance.invoke_sv(7, method_id, {'first': slots['second'], 'second': slots['first']})

    frame = RefFrame(callback, {'first': (svtypes.Int(), False), 'second': (svtypes.Int(), False)})
    frame.root_receiver_id = 7
    frame.root_method_id = method_id
    try:
        operation = frame.advance()
        assert isinstance(operation, RefOperation)
        assert operation.slot == '_svx__invoke'
        assert operation.encode()[5] == 9
        selectors, consumed = svtypes.Queue[svtypes.Int]().unpack(operation.payload)
        assert selectors == [1, 0] and consumed == len(operation.payload)
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()


def test_export_emits_paired_native_struct_member_selectors(tmp_path):
    from pathlib import Path
    from io import StringIO
    from svx.cli import main

    root = Path(__file__).resolve().parents[2]
    output = StringIO()
    assert main(['export', '--sv-source', str(root/'tests/integration/ref_fixed_members.sv'),
                 '--class', 'ref_fixed_members_pkg::Driver', '--class', 'ref_fixed_members_pkg::DerivedDriver',
                 '--class', 'ref_fixed_members_pkg::Sink',
                 '--out', str(tmp_path)], out=output) == 0, output.getvalue()
    source = (tmp_path/'mirrors.sv').read_text()
    assert '_svx__root_0.nested.count, _svx__receiver_id, _svx__target_index, selectors, local_ids, fields, request, ok, response, error);' in source
    assert 'this.stored.nested.count, _svx__receiver_id, _svx__target_index, selectors, local_ids, fields, request, ok, response, error);' in source
    python = (tmp_path/'python/svx_support/svx_mirror/ref_fixed_members_pkg.py').read_text()
    assert 'ref_native_paths' in python


def test_const_struct_members_only_bind_const_native_ref_targets():
    import json
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_layout import declared_ref_layout
    from svx.ref_roots import bind_native_methods

    record = _type_binding(_svtypes_binding(RefRootPacket, where='const members'), 'const members', allow_void=False)
    integer = _type_binding(_svtypes_binding(svtypes.Int, where='const members'), 'const members', allow_void=False)
    source = Method('sv://root/Driver#work', 'work',
                    (Parameter('packet', record, 'const ref', ref_layout_json=json.dumps(
                        declared_ref_layout(RefRootPacket(), where='const members'))),),
                    None, None, 'function', True, True, False)
    mutable = Method('sv://root/Driver#write', 'write', (Parameter('value', integer, 'ref'),),
                     None, None, 'function', False, False, False)
    readonly = Method('sv://root/Driver#observe', 'observe', (Parameter('value', integer, 'const ref'),),
                      None, None, 'function', False, False, False)
    bound = bind_native_methods((source,), targets=(mutable, readonly))[0]
    assert tuple(target.canonical_id for target in bound.ref_native_methods) == (readonly.canonical_id,)


@pytest.mark.parametrize('paths', [
    [('root', 'packet', ('count',))],
    ((['root'], 'packet', ('count',)),),
    (('unknown', 'packet', ('count',)),),
    (('root', '', ('count',)),),
    (('root', 'packet', ()),),
    (('root', 'packet', ('count', 2)),),
    (('root', 'packet', ('count',)), ('root', 'packet', ('count',))),
])
def test_generated_member_path_metadata_rejects_invalid_shapes_with_method_context(paths):
    spec = _svtypes_binding(svtypes.Int, where='path validation')
    with pytest.raises(inheritance.SVXInheritanceError, match=r'sv://root/Driver#work ref_native_paths'):
        inheritance.register_contract({'sv://root/Driver#work': {
            'timing': 'function', 'parameters': (('value', 'ref', spec),),
            'request': (), 'response': (), 'ref_root_calls': True, 'ref_native_paths': paths}})


@pytest.mark.parametrize('receiver,method', [(8, 'update'), (7, 'other')])
def test_root_route_does_not_reuse_another_receiver_or_method(receiver, method):
    from svx._ref_outbound import root_route

    canonical = 'sv://root_calls/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='root test')
    contract = inheritance._CallContract((('count', 'ref', spec),), (), (), ref_root_calls=True)

    def callback(slots):
        assert root_route(contract, 'sv://root_calls/Driver#' + method,
                          {'count': slots['count']}, receiver) is None

    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    frame.root_receiver_id = 7
    frame.root_method_id = canonical
    try:
        assert frame.advance() == RefResult(None)
    finally:
        frame.close()


def test_retained_core_receives_real_ref_formals_not_temporary_slot_values():
    from svx.inheritance import Method, Parameter, _type_binding, _emit_sv_core_method

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='root test'), 'root test', allow_void=False)
    method = Method('sv://root/Driver#work', 'work', (Parameter('count', binding, 'ref'),),
                    None, None, 'function', True, False, False)
    text = '\n'.join(_emit_sv_core_method(method, 'super.', '_svx__root_work', ref_actuals=('actual',)))
    assert 'inout string error, ref int actual);' in text
    assert 'super.work(actual);' in text
    assert '_svx__typed_ref_slot' not in text and 'decode_request' not in text


def test_root_request_has_no_native_payload_to_abandon_during_disable():
    from svx.inheritance import Method, Parameter, _type_binding, _emit_sv_core_method

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='root test'), 'root test', allow_void=False)
    method = Method('sv://root/Driver#work', 'work',
                    (Parameter('count', binding, 'ref'), Parameter('seed', binding, 'input')),
                    None, None, 'task', True, False, False)
    text = '\n'.join(_emit_sv_core_method(method, 'super.', '_svx__root_work',
                                          ref_actuals=('actual',), request_bytes=True))
    assert 'ref byte unsigned request[$]' in text
    assert 'req.unpack(request, _svx__request_offset)' in text
    before_call = text.split('// Native operation.', 1)[0]
    assert 'svx_payload_from_byte_queue' not in before_call
    assert 'svx_payload_to_byte_queue' not in before_call


@pytest.mark.parametrize('direction', ['input', 'ref'])
def test_all_task_frames_register_and_retire_their_native_watch(direction):
    from svx.inheritance import Method, Parameter, _type_binding, _emit_sv_outbound_method

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='root test'), 'root test', allow_void=False)
    method = Method('sv://root/Driver#work', 'work', (Parameter('count', binding, direction),),
                    None, None, 'task', True, False, False)
    text = '\n'.join(_emit_sv_outbound_method(method))
    assert '_svx__ref_lease::begin_call(' in text
    assert '_svx__ref_lease::finish_call(_svx__ref_state, 0);' in text
    runtime = Path('sv/svx_inheritance.sv').read_text()
    assert 'if (state.ok && !function_context) _svx__ref_service_context::_svx__watch_frame(state.frame);' in runtime
    assert 'if (!function_context) _svx__ref_service_context::_svx__unwatch_frame(state.frame);' in runtime


def test_typed_root_binder_does_not_expand_the_argument_permutation_product():
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_roots import emit_root_call

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='root test'), 'root test', allow_void=False)
    method = Method('sv://root/Driver#many', 'many',
                    tuple(Parameter(f'value_{i}', binding, 'ref') for i in range(8)),
                    None, None, 'function', True, False, False)
    text = '\n'.join(emit_root_call(method))
    assert text.count('case (selectors[') == 8
    assert text.count('incompatible retained Ref selector') == 8
    assert len(text.splitlines()) < 260
    assert text.count('int local_index;') == 8
    assert text.count('local_index = -1 - selectors[') == 8
    assert not re.search(r'default: begin\s+_svx__typed_ref_slot', text)


@pytest.mark.parametrize('flag', [1, 'yes', None])
def test_root_capability_requires_boolean_metadata(flag):
    with pytest.raises(inheritance.SVXInheritanceError, match='ref_root_calls must be a boolean'):
        inheritance.register_contract({'sv://root/Driver#work': {
            'parameters': (), 'request': (), 'response': (), 'ref_root_calls': flag}})


def test_root_capability_cannot_advertise_a_method_without_ref_parameters():
    with pytest.raises(inheritance.SVXInheritanceError, match='ref_root_calls requires ref parameters'):
        inheritance.register_contract({'sv://root/Driver#work': {
            'parameters': (), 'request': (), 'response': (), 'ref_root_calls': True}})


@pytest.mark.parametrize('object_id,field_id,expected', [
    (7, 'sv://root_calls/Driver.count', [1]),
    (8, 'sv://root_calls/Driver.count', None),
    (7, 'sv://root_calls/Driver.hidden', None),
])
def test_member_root_route_uses_only_matching_receiver_and_declared_field(object_id, field_id, expected):
    from svx._ref_outbound import root_route
    from svx.field_storage import FieldStorageKey, SVXFieldStorage

    method = 'sv://root_calls/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='field root test')
    contract = inheritance._CallContract((('count', 'ref', spec),), (), (),
        ref_root_calls=True, ref_native_fields=('sv://root_calls/Driver.count',))
    storage = SVXFieldStorage()
    view = svtypes.bind_external_value(svtypes.Int(), storage, FieldStorageKey(object_id, field_id))

    def callback(slots):
        invoke = root_route(contract, method, {'count': view}, 7)
        if expected is None:
            assert invoke is None
        else:
            invoke(b'')

    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    frame.root_receiver_id = 7
    frame.root_method_id = method
    try:
        operation = frame.advance()
        if expected is None:
            assert operation == RefResult(None)
        else:
            assert isinstance(operation, RefOperation)
            selectors, consumed = svtypes.Queue[svtypes.Int]().unpack(operation.payload)
            assert selectors == expected and consumed == len(operation.payload)
            assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()
        view.close()


@pytest.mark.parametrize('fields', [[], ('',), ('x', 'x'), (1,)])
def test_native_field_capability_rejects_malformed_id_list(fields):
    with pytest.raises(inheritance.SVXInheritanceError, match='ref_native_fields.*unique field IDs'):
        inheritance.register_contract({'sv://root/Driver#work': {
            'parameters': (), 'request': (), 'response': (),
            'ref_root_calls': True, 'ref_native_fields': fields}})


def test_native_field_binder_uses_real_member_lvalues_and_filters_incompatible_types():
    from svx.inheritance import Field, Method, Parameter, _type_binding
    from svx.ref_roots import emit_root_call

    integer = _type_binding(_svtypes_binding(svtypes.Int, where='field root test'),
                            'field root test', allow_void=False)
    string = _type_binding(_svtypes_binding(svtypes.String, where='field root test'),
                           'field root test', allow_void=False)
    method = Method('sv://root/Driver#work', 'work', (Parameter('value', integer, 'ref'),),
                    None, None, 'function', True, False, False,
                    ref_native_fields=(('sv://root/Driver.count', Field('count', integer)),
                                       ('sv://root/Driver.label', Field('label', string))))
    text = '\n'.join(emit_root_call(method))
    assert 'this.count, selectors, local_ids, request, ok, response, error);' in text
    assert 'this.label' not in text
    assert '_svx__ref_slot_store::next_id' not in text
    assert '_svx__ref_slot_store::slots.exists(local_ids[local_index])' in text


def test_cross_method_route_uses_source_root_names_not_target_formal_names():
    from svx._ref_outbound import root_route

    target = 'sv://root_calls/Driver#observe'
    spec = _svtypes_binding(svtypes.Int, where='cross root test')
    contract = inheritance._CallContract((('value', 'ref', spec),), (), (), ref_root_calls=True)

    def callback(slots):
        invoke = root_route(contract, target, {'value': slots['second']}, 7)
        assert invoke is not None
        return invoke(b'ordinary target request')

    frame = RefFrame(callback, {'first': (svtypes.Int(), False), 'second': (svtypes.Int(), False)})
    frame.root_receiver_id = 7
    frame.root_method_id = 'sv://root_calls/Driver#update'
    frame.root_method_ids = (frame.root_method_id, target)
    frame.root_names = ('first', 'second')
    try:
        operation = frame.advance()
        assert operation.slot == '_svx__invoke:' + target
        selectors, consumed = svtypes.Queue[svtypes.Int]().unpack(operation.payload)
        assert selectors == [1]
        assert operation.payload[consumed:] == b'ordinary target request'
        assert frame.advance(b'reply') == RefResult(b'reply')
    finally:
        frame.close()


def test_cross_method_candidates_preserve_timing_and_const_permissions():
    from dataclasses import replace
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_roots import bind_native_methods

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='cross root test'),
                            'cross root test', allow_void=False)
    source = Method('sv://root/Driver#read', 'read', (Parameter('count', binding, 'const ref'),),
                    None, None, 'function', True, False, False)
    writable = replace(source, name='write', canonical_id='sv://root/Driver#write',
                       parameters=(Parameter('value', binding, 'ref'),))
    timed = replace(writable, name='wait_value', canonical_id='sv://root/Driver#wait_value', timing='task')
    read, write, wait_value = bind_native_methods((source, writable, timed))
    assert read.ref_native_methods == ()
    assert tuple(m.name for m in write.ref_native_methods) == ('read',)
    assert tuple(m.name for m in wait_value.ref_native_methods) == ('read', 'write')


def test_cross_method_binder_has_target_signature_and_source_native_roots():
    from dataclasses import replace
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_roots import emit_root_call, root_call_name

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='cross root test'),
                            'cross root test', allow_void=False)
    source = Method('sv://root/Driver#start', 'start',
                    (Parameter('first', binding, 'ref'), Parameter('second', binding, 'ref')),
                    None, None, 'task', True, False, False)
    target = replace(source, name='observe', canonical_id='sv://root/Driver#observe',
                     parameters=(Parameter('value', binding, 'ref'),), timing='function')
    text = '\n'.join(emit_root_call(source, target))
    assert 'super.observe(_svx__selected_0);' in text
    assert 'selectors.size() != 1' in text
    assert 'ref int _svx__root_0, ref int _svx__root_1' in text
    assert 'task ' not in text
    assert root_call_name(source, target) != root_call_name(
        replace(source, name='start_to_observe'))


@pytest.mark.parametrize('methods', [[], ('',), ('x', 'x'), (1,)])
def test_native_method_capability_rejects_malformed_id_list(methods):
    with pytest.raises(inheritance.SVXInheritanceError, match='ref_native_methods.*unique method IDs'):
        inheritance.register_contract({'sv://root/Driver#work': {
            'parameters': (), 'request': (), 'response': (),
            'ref_root_calls': True, 'ref_native_methods': methods}})


def test_direct_root_helper_names_do_not_collide_with_method_suffixes():
    from dataclasses import replace
    import re
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_roots import emit_root_call

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='root names'), 'root names', allow_void=False)
    method = Method('sv://root/Driver#probe', 'probe', (Parameter('value', binding, 'ref'),),
                    None, None, 'function', True, False, False)
    declarations = []
    for name in ('probe', 'probe_call', 'probe_0', 'probe_1'):
        text = '\n'.join(emit_root_call(replace(method, name=name, canonical_id='sv://root/Driver#' + name)))
        declarations.extend(re.findall(r'function void (\w+)\(', text))
    assert len(declarations) == 16
    assert len(set(declarations)) == len(declarations)


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_pure_source_routes_only_to_concrete_native_implementations(timing):
    from dataclasses import replace
    from svx.inheritance import Method, Parameter, _type_binding, _contract_data, _emit_sv_outbound_method
    from svx.ref_roots import bind_native_methods, root_routes

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='pure source'), 'pure source', allow_void=False)
    source = Method('sv://root/Driver#abstract_work', 'abstract_work',
                    (Parameter('value', binding, 'ref'),), None, None, timing, True, True, False)
    target = replace(source, name='concrete', canonical_id='sv://root/Driver#concrete', pure_virtual=False)
    source, target = bind_native_methods((source, target))
    assert _contract_data(source)['ref_root_calls'] is True
    assert _contract_data(source)['ref_root_self'] is False
    assert tuple(slot for slot, _ in root_routes(source)) == ('_svx__invoke:' + target.canonical_id,)
    text = '\n'.join(_emit_sv_outbound_method(source))
    assert 'super.abstract_work(' not in text
    assert 'super.concrete(' in text
    assert '"_svx__invoke":' not in text


def test_pure_native_base_rejects_without_allocating_or_copying_a_ref():
    from svx._ref_outbound import root_route

    contract = inheritance._CallContract((), (), (), ref_root_calls=True, ref_root_self=False)
    with pytest.raises(inheritance.SVXInheritanceError,
                       match='sv://root/Driver#abstract_work: pure-virtual SV member has no native base'):
        root_route(contract, 'sv://root/Driver#abstract_work', {}, 7)


@pytest.mark.parametrize('flag', [1, 'no', None])
def test_native_self_capability_requires_boolean_metadata(flag):
    with pytest.raises(inheritance.SVXInheritanceError, match='ref_root_self must be a boolean'):
        inheritance.register_contract({'sv://root/Driver#work': {
            'parameters': (), 'request': (), 'response': (), 'ref_root_self': flag}})


def test_lineage_native_routes_share_canonical_declarations_and_visible_fields():
    from dataclasses import replace
    from svx.inheritance import ForeignClass, Field, Manifest, Method, Parameter, _type_binding, _all_manifest_classes
    from svx.ref_roots import bind_lineage_methods

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='lineage root'), 'lineage root', allow_void=False)

    def method(owner, name):
        return Method(f'sv://root/{owner}#{name}', name, (Parameter('value', binding, 'ref'),),
                      None, None, 'function', True, False, False)

    base = ForeignClass('sv://root/Base', 'sv', 'root::Base',
                        (method('Base', 'inherited'), method('Base', 'override_me')), None,
                        fields=(Field('count', binding), Field('base_only', binding)))
    middle = ForeignClass('sv://root/Middle', 'sv', 'root::Middle',
                          (method('Middle', 'override_me'), method('Middle', 'work')), None,
                          fields=(Field('count', binding), Field('middle_only', binding)))
    leaf = ForeignClass('sv://root/Leaf', 'sv', 'root::Leaf', (method('Leaf', 'leaf_work'),), None,
                        base_lineage=(base, middle))
    manifest = Manifest('test', '2.0.0', 1, (), (replace(middle, base_lineage=(base,)), leaf))
    result = bind_lineage_methods(manifest, {base.canonical_id: (), middle.canonical_id: (base,),
                                            leaf.canonical_id: (base, middle)})
    declarations = {cls.canonical_id: cls for cls in _all_manifest_classes(result)}
    assert len(result.classes) == 2
    assert declarations[middle.canonical_id].methods == result.classes[1].base_lineage[1].methods
    work = declarations[leaf.canonical_id].methods[0]
    routes = {target.name: target.canonical_id for target in work.ref_native_methods}
    assert routes['inherited'] == 'sv://root/Base#inherited'
    assert routes['override_me'] == 'sv://root/Middle#override_me'
    qualified = {target.canonical_id: target.ref_native_receiver for target in work.ref_native_methods}
    assert qualified['sv://root/Base#override_me'] == 'root::Base'
    assert qualified['sv://root/Middle#override_me'] == 'root::Middle'
    fields = dict(work.ref_native_fields)
    assert 'sv://root/Middle.count' in fields and 'sv://root/Base.count' not in fields
    assert 'sv://root/Base.base_only' in fields and 'sv://root/Middle.middle_only' in fields


def test_inherited_callback_rebinds_fields_and_rediscovers_compatible_native_targets():
    from dataclasses import replace
    from svx.inheritance import ForeignClass, Field, Method, Parameter, _effective_virtual_methods, _type_binding
    from svx.ref_roots import bind_native_methods

    integer = _type_binding(_svtypes_binding(svtypes.Int, where='callback'), 'callback', allow_void=False)
    string = _type_binding(_svtypes_binding(svtypes.String, where='callback'), 'callback', allow_void=False)
    original = Method('sv://context/Base#apply', 'apply', (Parameter('value', integer, 'ref'),),
                      None, None, 'function', True, False, False)
    target = replace(original, canonical_id='sv://other/Sink#update', name='update', virtual=False,
                     parameters=(Parameter('text', string, 'ref'),), ref_receiver_id='_svx__ref_update_1')
    original = bind_native_methods((original,), targets=(target,))[0]
    assert not original.ref_native_methods
    base = ForeignClass('sv://context/Base', 'sv', 'context::Base', (original,), None,
                        fields=(Field('count', integer),))
    derived = ForeignClass('sv://context/Derived', 'sv', 'context::Derived', (), None,
                           fields=(Field('count', string),))
    contextual, = _effective_virtual_methods(derived, (base,))
    assert contextual.canonical_id == original.canonical_id
    assert contextual.parameters == original.parameters
    assert tuple(identity for identity, _ in contextual.ref_native_fields) == ('sv://context/Derived.count',)
    assert tuple(method.canonical_id for method in contextual.ref_native_methods) == (target.canonical_id,)
    assert not original.ref_native_fields and not original.ref_native_methods


def test_lineage_python_override_keeps_explicit_sv_ancestor_qualified():
    from svx.inheritance import ForeignClass, Manifest, Method, Parameter, _type_binding
    from svx.ref_roots import bind_lineage_methods

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='lineage root'), 'lineage root', allow_void=False)
    base_method = Method('sv://root/Base#watch', 'watch', (Parameter('value', binding, 'ref'),),
                         None, None, 'function', True, False, False)
    base = ForeignClass('sv://root/Base', 'sv', 'root::Base', (base_method,), None)
    python_method = Method('py://entry/Middle#watch', 'watch', base_method.parameters,
                           None, None, 'function', True, False, False)
    middle = ForeignClass('py://entry/Middle', 'python', 'entry.Middle', (python_method,), None)
    work = Method('sv://root/Leaf#work', 'work', base_method.parameters,
                  None, None, 'function', True, False, False)
    leaf = ForeignClass('sv://root/Leaf', 'sv', 'root::Leaf', (work,), None, base_lineage=(base, middle))
    manifest = Manifest('test', '2.0.0', 1, (), (leaf,))
    result = bind_lineage_methods(manifest, {leaf.canonical_id: (base, middle)})
    targets = result.classes[0].methods[0].ref_native_methods
    assert {target.canonical_id for target in targets} == {base_method.canonical_id, python_method.canonical_id}
    native = next(target for target in targets if target.canonical_id == base_method.canonical_id)
    assert native.ref_native_receiver == 'root::Base'
    from svx.ref_roots import emit_root_call
    text = '\n'.join(emit_root_call(result.classes[0].methods[0], native))
    assert 'typedef root::Base _svx__base;' in text
    assert '_svx__base::watch(_svx__selected_0);' in text
    assert 'super.watch(' not in text and 'root::Base::watch(' not in text


def test_ancestor_method_field_selector_uses_source_callback_field_universe():
    from svx._ref_outbound import root_route
    from svx.field_storage import FieldStorageKey, SVXFieldStorage

    target = 'sv://root/Base#watch'
    spec = _svtypes_binding(svtypes.Int, where='lineage root')
    contract = inheritance._CallContract((('value', 'ref', spec),), (), (), ref_root_calls=True,
                                         ref_native_fields=('sv://root/Base.base_only',))
    view = svtypes.bind_external_value(svtypes.Int(), SVXFieldStorage(), FieldStorageKey(7, 'sv://root/Child.child_only'))

    def callback(slots):
        invoke = root_route(contract, target, {'value': view}, 7)
        assert invoke is not None
        invoke(b'')

    frame = RefFrame(callback, {'child': (svtypes.Int(), False)})
    frame.root_receiver_id = 7
    frame.root_method_id = 'sv://root/Child#work'
    frame.root_method_ids = (frame.root_method_id, target)
    frame.root_names = ('child',)
    frame.root_field_ids = ('sv://root/Child.child_only', 'sv://root/Base.base_only')
    try:
        operation = frame.advance()
        selectors, consumed = svtypes.Queue[svtypes.Int]().unpack(operation.payload)
        assert selectors == [1] and consumed == len(operation.payload)
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()
        view.close()


@pytest.mark.parametrize('change,compatible', [
    ({'svtypes_identity_json': None, 'python_module': 'unimportable_codec_origin', 'python_symbol': 'IntCodec'}, True),
    ({'sv': 'int unsigned'}, False),
    ({'sv': 'other_pkg::NamedValue'}, False),
    ({'unified_type_name': 'different.NominalType'}, False),
    ({'encoding_descriptor': (('binary_format_version', 99),)}, False),
])
def test_native_ref_type_match_uses_native_and_wire_contract_not_python_origin(change, compatible):
    from dataclasses import replace
    from svx.inheritance import _type_binding
    from svx.ref_roots import _same_native_type

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='codec origins'), 'codec origins', allow_void=False)
    assert _same_native_type(binding, replace(binding, **change)) is compatible


def test_projected_python_codec_matches_sv_ref_candidate_without_importing_its_origin():
    from dataclasses import replace
    from svx.inheritance import Field, Method, Parameter, _type_binding
    from svx.ref_roots import bind_native_methods, emit_root_call

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='codec origins'), 'codec origins', allow_void=False)
    declared = replace(binding, svtypes_identity_json=None,
                       python_module='unimportable_codec_origin', python_symbol='IntCodec')
    source = Method('sv://root/C#work', 'work', (Parameter('value', binding, 'ref'),),
                    None, None, 'function', True, False, False,
                    ref_native_fields=(('py://entry/B.b_value', Field('b_value', declared)),))
    target = replace(source, name='accept', canonical_id='sv://root/C#accept',
                     parameters=(Parameter('other', binding, 'ref'),), ref_native_fields=())
    source, target = bind_native_methods((source, target))
    assert tuple(method.canonical_id for method in source.ref_native_methods) == (target.canonical_id,)
    text = '\n'.join(emit_root_call(source, target))
    assert '_svx__root_0, _svx__root_0, selectors' in text
    assert 'this.b_value, selectors' in text


def test_same_named_ancestor_helpers_are_distinct_and_use_qualified_native_receivers():
    from dataclasses import replace
    import re
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_roots import emit_root_call, root_call_name

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='qualified roots'), 'qualified roots', allow_void=False)
    source = Method('sv://root/Leaf#work', 'work', (Parameter('value', binding, 'ref'),),
                    None, None, 'function', True, False, False)
    root = replace(source, name='update', canonical_id='sv://root/Root#update', ref_native_receiver='root_pkg::Root')
    middle = replace(root, canonical_id='sv://root/Middle#update', ref_native_receiver='root_pkg::Middle')
    source = replace(source, ref_native_methods=(root, middle))
    names = []
    for target in source.ref_native_methods:
        text = '\n'.join(emit_root_call(source, target))
        assert f'typedef {target.ref_native_receiver} _svx__base;' in text
        assert '_svx__base::update(_svx__selected_0);' in text
        assert 'super.update(' not in text
        names.extend(re.findall(r'function void (\w+)\(', text))
    assert len(names) == len(set(names)) == 8
    assert root_call_name(source, root) != root_call_name(source, middle)


def test_python_introduced_ref_method_retains_roots_for_sv_ancestor_calls():
    from dataclasses import replace
    from svx.inheritance import ForeignClass, Manifest, Method, Parameter, _type_binding
    from svx.ref_roots import bind_lineage_methods, root_routes

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='Python roots'), 'Python roots', allow_void=False)
    native = Method('sv://root/A#update', 'update', (Parameter('value', binding, 'ref'),),
                    None, None, 'function', True, False, False)
    base = ForeignClass('sv://root/A', 'sv', 'root::A', (native,), None)
    introduced = replace(native, canonical_id='py://entry/B#forward', name='forward')
    middle = ForeignClass('py://entry/B', 'python', 'entry.B', (introduced,), None,
                          base_lineage=(base,))
    result = bind_lineage_methods(Manifest('test', '2.0.0', 1, (), (middle,)),
                                  {middle.canonical_id: (base,)})
    method = result.classes[0].methods[0]
    assert tuple(target.canonical_id for target in method.ref_native_methods) == (native.canonical_id, introduced.canonical_id)
    contract = inheritance._contract_data(method)
    assert contract['ref_root_calls'] and contract['ref_root_self'] is False
    assert all(route != '_svx__invoke' for route, _ in root_routes(method))
    from svx.ref_roots import emit_root_call
    text = '\n'.join(emit_root_call(method, method.ref_native_methods[0]))
    assert 'typedef root::A _svx__base;' in text
    assert '_svx__base::update(_svx__selected_0);' in text
    assert 'super.forward(' not in text


def test_fixed_struct_member_ref_uses_owning_frame_selector_without_allocation(monkeypatch):
    from svx._ref_outbound import root_route

    class Meta(svtypes.SvStruct):
        count = svtypes.Int()

    class Packet(svtypes.SvStruct):
        nested = Meta()

    target = 'sv://root/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='fixed member')
    contract = inheritance._CallContract((('count', 'ref', spec),), (), (), ref_root_calls=True)
    monkeypatch.setattr(inheritance, '_method_contracts', {target: contract})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    monkeypatch.setattr(_native, 'inheritance_call_sv',
                        lambda *a, **k: pytest.fail('member forwarding allocated or copied a slot'))

    def callback(slots):
        token = frame.acquire_borrow('packet', svtypes.FieldDescriptor(Packet()),
                                     svtypes.FieldPath().member('nested').member('count'))
        location = svtypes.ExternalStorageLocation('borrow', frame, svtypes.FieldDescriptor(svtypes.Int()),
                                                   _token=token)
        monkeypatch.setattr(svtypes, 'external_storage_location', lambda variable: location)
        invoke = root_route(contract, target, {'count': None}, 7)
        assert invoke is not None
        invoke(b'')
        frame.release_borrow(token)

    frame = RefFrame(callback,
                     {'packet': (Packet(), False)})
    frame.root_receiver_id = 7
    frame.root_method_id = 'sv://root/Driver#apply'
    frame.root_method_ids = (target,)
    frame.root_names = ('packet',)
    frame.root_field_ids = ()
    frame.root_member_paths = (('root', 'packet', ('nested',)),
                               ('root', 'packet', ('nested', 'count')))
    try:
        operation = frame.advance()
        selectors, consumed = svtypes.Queue[svtypes.Int]().unpack(operation.payload)
        assert selectors == [2] and consumed == len(operation.payload)
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()
