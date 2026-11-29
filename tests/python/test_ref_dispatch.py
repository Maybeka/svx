import svtypes
import pytest
import json

from svx import _native, inheritance, runtime
from svx import _ref_dispatch
from svx._ref_continuation import RefCalls


def test_fork_branch_task_handoff_keeps_python_context_and_service_errors(monkeypatch):
    from contextvars import ContextVar
    from svx._ref_continuation import current_ref_frame

    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    tag = ContextVar('tag', default=None)
    observed = []

    def child():
        tag.set('branch')
        frame = current_ref_frame()
        observed.append(frame.invoke_sv_task(71, 'native', b'first'))
        with pytest.raises(RuntimeError, match='unknown_static_class'):
            frame.invoke_sv_task('missing', 'static', b'second')
        observed.append(tag.get())

    identity = _ref_dispatch.start_child(child)
    try:
        done, slot, request, (receiver, method, context) = _ref_dispatch.advance(identity)
        assert (done, slot, request, receiver, method) == (False, '_svx__projected_task', b'first', 71, 'native')
        assert context.run(tag.get) == 'branch' and context.run(current_ref_frame) is None
        _, _, request, (receiver, method, _) = _ref_dispatch.advance(identity, b'result')
        assert (request, receiver, method) == (b'second', 'missing', 'static')
        assert _ref_dispatch.advance(identity, None, 'SVX1|unknown_static_class|0|static|missing') == (True, '', b'')
        assert observed == [b'result', 'branch'] and tag.get() is None
    finally:
        _ref_dispatch.close(identity)


def test_no_ref_function_callback_keeps_user_locals_in_python(monkeypatch):
    method = 'sv://checked_body/Driver#noop'
    events = []

    class Driver:
        def noop(self):
            value = svtypes.Int(13)
            events.append(value)

    actual = Driver()
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((), (), (), timing='function')})
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: actual)
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    assert inheritance.dispatch_python_call(7, method, b'') == b''
    assert len(events) == 1 and events[0].value == 13


def test_callback_frame_uses_boundary_fields_but_keeps_original_signature(monkeypatch):
    from dataclasses import replace
    from svx.declarations import _svtypes_binding

    method = 'sv://context/Base#apply'
    route = inheritance._callback_method_id('sv://context/Derived', method)
    spec = _svtypes_binding(svtypes.Int, where='callback field context')
    original = inheritance._CallContract((('count', 'ref', spec),), (), (), ref_root_calls=True,
                                         ref_native_fields=('sv://context/Base.base_field',))
    contextual = replace(original, ref_native_fields=('sv://context/Derived.child_field',),
                         ref_receiver_calls=True, ref_native_methods=('sv://other/Sink#update',))
    monkeypatch.setattr(inheritance, '_method_contracts', {method: original, route: contextual})
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    identity = _ref_dispatch.start(7, route, b'', True)
    try:
        frame = _ref_dispatch._calls._frames[identity]
        assert frame.root_method_id == method
        assert frame.root_receiver_id == 7
        assert frame.root_field_ids == contextual.ref_native_fields
        assert frame.root_method_ids == (method, 'sv://other/Sink#update')
        assert frame.ref_receiver_calls
        assert set(frame._bindings) == {'count'}
        assert inheritance._method_contracts[method] is original
    finally:
        _ref_dispatch.close(identity)


def test_root_ref_task_enables_owner_fields_without_replacing_ref_slots(monkeypatch):
    from svx.declarations import _svtypes_binding

    method = 'sv://root_owner/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='test')
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ())})
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    identity = _ref_dispatch.start(1, method, b'')
    frame = _ref_dispatch._calls._frames[identity]
    assert frame._owner_fields_enabled
    assert set(frame._bindings) == {'count'}
    _ref_dispatch.close(identity)


def test_export_frame_runs_checked_body_and_discards_ordinary_return(monkeypatch):
    from svx import _registry

    observed = []

    def business():
        value = svtypes.Int()
        value.value = 7
        observed.append(value.value)
        return 91

    monkeypatch.setattr(_registry, '_registry', {'business': business})
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    identity = _ref_dispatch.start(0, '_svx__export:business', b'')
    assert _ref_dispatch.advance(identity) == (True, '', b'')
    assert observed == [7] and not _ref_dispatch._calls._frames


def test_export_frame_can_store_local_variable_and_closes_frame(monkeypatch):
    from svx import _registry

    saved = []

    def business():
        value = svtypes.Int()
        saved.append(value)

    monkeypatch.setattr(_registry, '_registry', {'business': business})
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    identity = _ref_dispatch.start(0, '_svx__export:business', b'')
    assert _ref_dispatch.advance(identity) == (True, '', b'')
    saved[0].value = 8
    assert saved[0].value == 8 and not _ref_dispatch._calls._frames


@pytest.mark.parametrize('object_id,payload,function_context', [
    (1, b'', False), (0, b'nonempty', False), (0, b'', True),
])
def test_export_frame_rejects_non_task_or_nonempty_request(object_id, payload, function_context):
    with pytest.raises(inheritance.SVXInheritanceError, match='empty task request'):
        _ref_dispatch.start(object_id, '_svx__export:business', payload, function_context)


@pytest.mark.parametrize('function', [False, True], ids=['task', 'function-with-field-borrows'])
def test_slotless_frame_keeps_legacy_direction_prototype_and_raw_input(monkeypatch, function):
    from svx.declarations import _svtypes_binding

    method = 'sv://ordinary_frame/Driver#exchange'
    spec = _svtypes_binding(svtypes.Int, where='test')
    contract = inheritance._CallContract(
        (('step', 'input', spec), ('before', 'output', spec), ('total', 'inout', spec)),
        (('step', spec), ('total', spec)), (('before', spec), ('total', spec)),
        timing='function' if function else 'task', ref_function_borrows=function)
    monkeypatch.setattr(inheritance, '_method_contracts', {method: contract})
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)

    class Driver:
        def exchange(self, step, before, total):
            assert type(step) is int
            before.value = total.value
            total.value += step

    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: Driver())
    schema = inheritance._contract_schema(contract, method, 'request')
    request = inheritance._pack_call_record(schema, inheritance._record_value(
        schema, contract.request_fields, {'step': 3, 'total': 4}))
    identity = _ref_dispatch.start(1, method, request, function_context=function)
    done, slot, payload = _ref_dispatch.advance(identity)
    assert done and slot == '' and not _ref_dispatch._calls._frames
    schema = inheritance._contract_schema(contract, method, 'response')
    result = inheritance._unpack_call_record(schema, payload)
    assert inheritance._record_field(result, 'before') == 4
    assert inheritance._record_field(result, 'total') == 7


def test_ordinary_task_frame_keeps_detached_element_alias(monkeypatch):
    method = 'sv://ordinary_frame/Driver#save'
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((), (), ())})
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)

    class Driver(svtypes.SvObject):
        words = svtypes.Array[svtypes.Int, 2]()

        def save(self):
            self.saved = self.words[0]

    driver = Driver()
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: driver)
    identity = _ref_dispatch.start(1, method, b'')
    assert _ref_dispatch.advance(identity) == (True, '', b'')
    driver.saved.value = 21
    assert driver.words[0].value == 21 and not _ref_dispatch._calls._frames


def test_explicit_ref_declaration_is_also_a_checked_python_parameter_contract(monkeypatch):
    from svx.declarations import inheritance_method, inheritance_parameter, _svtypes_binding

    method = 'sv://ref_test/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='test')
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ()),
    })
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)

    class Driver:
        @inheritance_method(parameters=[inheritance_parameter('count', svtypes.Int, direction='ref')],
                            timing='function')
        def update(self, count):
            count.value += 4

    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: Driver())
    identity = _ref_dispatch.start(1, method, b'', True)
    assert _ref_dispatch.advance(identity)[:2] == (False, 'count')
    done, slot, request = _ref_dispatch.advance(identity, svtypes.Int().pack(3))
    assert not done and slot == 'count'
    assert request[-4:] == svtypes.Int().pack(7)
    assert _ref_dispatch.advance(identity) == (True, '', b'')


def test_explicit_ref_runtime_declaration_does_not_load_the_sv_parser(monkeypatch):
    from svx.declarations import inheritance_method, inheritance_parameter

    def forbidden(*args, **kwargs):
        pytest.fail('runtime parameter declarations must not invoke the SV parser')

    from svx import sv_scan
    monkeypatch.setattr(sv_scan, '_pyslang', forbidden)
    monkeypatch.setattr(inheritance, '_sv_type_syntax_error', forbidden)

    @inheritance_method(parameters=[inheritance_parameter('count', svtypes.Int, direction='ref')])
    def update(self, count):
        count.value += 1

    assert update.__annotations__['count'].direction == 'ref'


@pytest.mark.parametrize('bad, message', [
    (None, 'parameter declaration object'),
    ({'type': {}}, '.name must be an identifier'),
    ({'name': 'other', 'direction': 'bad', 'type': {}}, '.direction is invalid'),
    ({'name': 'other', 'type': {}}, '.type requires a SvTypes type identity'),
])
def test_explicit_ref_runtime_declaration_errors_identify_the_parameter(bad, message):
    from svx.declarations import inheritance_method, inheritance_parameter

    def update(self, count, other):
        pass

    with pytest.raises(inheritance.SVXInheritanceError) as error:
        inheritance_method(parameters=[
            inheritance_parameter('count', svtypes.Int, direction='ref'), bad])(update)
    assert 'update.parameters[1]' in str(error.value)
    assert message in str(error.value)


def test_explicit_ref_metadata_preserves_function_identity_and_all_parameter_positions(monkeypatch):
    import inspect
    from svx.declarations import inheritance_method, inheritance_parameter, _svtypes_binding

    def exchange(self, seed, previous, count, total):
        previous.value = count.value
        count.value += seed.value
        seed.value = 100
        total.value += count.value

    prototype = tuple((item.name, item.kind) for item in inspect.signature(exchange).parameters.values())
    declarations = [inheritance_parameter(name, svtypes.Int, direction=direction) for name, direction in
                    [('seed', 'input'), ('previous', 'output'), ('count', 'ref'), ('total', 'inout')]]
    decorated = inheritance_method(parameters=declarations, timing='function')(exchange)
    assert decorated is exchange
    assert tuple((item.name, item.kind) for item in inspect.signature(exchange).parameters.values()) == prototype
    assert exchange.__svx_inheritance_method__['parameters'] == declarations
    assert {name: value.direction for name, value in exchange.__annotations__.items()} == {
        'seed': 'input', 'previous': 'output', 'count': 'ref', 'total': 'inout'}

    method = 'sv://explicit_ref/Driver#exchange'
    spec = _svtypes_binding(svtypes.Int, where='test')
    contract = inheritance._CallContract(
        tuple((item['name'], item['direction'], spec) for item in declarations),
        (('seed', spec), ('total', spec)), (('previous', spec), ('total', spec)))
    monkeypatch.setattr(inheritance, '_method_contracts', {method: contract})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    instance = type('Driver', (), {'exchange': exchange})()
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: instance)
    schema = inheritance._contract_schema(contract, method, 'request')
    request = inheritance._pack_call_record(schema, inheritance._record_value(
        schema, contract.request_fields, {'seed': 3, 'total': 10}))
    actual = svtypes.Int(5)
    payload = inheritance._dispatch_python_call(1, method, request, ref_bindings={'count': actual})
    response = inheritance._unpack_call_record(inheritance._contract_schema(contract, method, 'response'), payload)
    assert actual.value == 8
    assert inheritance._record_field(response, 'previous') == 5
    assert inheritance._record_field(response, 'total') == 18


def test_explicit_ref_metadata_does_not_hide_a_different_native_declaration(monkeypatch):
    from svx.declarations import inheritance_method, inheritance_parameter, _svtypes_binding

    class Driver:
        @inheritance_method(parameters=[inheritance_parameter('count', svtypes.LongInt, direction='ref')])
        def update(self, count):
            pytest.fail('mismatched Ref body must not execute')

    method = 'sv://explicit_ref/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='test')
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ())})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: Driver())
    actual = svtypes.Int(5)
    with pytest.raises(svtypes.CheckedAccessError, match='Ref declaration does not match'):
        inheritance._dispatch_python_call(1, method, b'', ref_bindings={'count': actual})
    assert actual.value == 5


def test_explicit_ref_metadata_allows_names_but_does_not_extend_ref_scope(monkeypatch):
    from svx.declarations import inheritance_method, inheritance_parameter, _svtypes_binding

    class Driver:
        @inheritance_method(parameters=[inheritance_parameter('count', svtypes.Int, direction='ref')])
        def update(self, count):
            self.saved = count
            self.saved.value = 100

    method = 'sv://explicit_ref/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='test')
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ())})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    driver = Driver()
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: driver)
    actual = svtypes.Int(5)
    assert inheritance._dispatch_python_call(1, method, b'', ref_bindings={'count': actual}) == b''
    assert actual.value == 100
    with pytest.raises(svtypes.CheckedAccessError, match='scope has closed'):
        driver.saved.value = 101
    assert actual.value == 100


def test_missing_python_ref_declaration_is_not_inferred_from_sv_contract(monkeypatch):
    from svx.declarations import _svtypes_binding

    class Driver:
        def update(self, count):
            pytest.fail('undeclared Ref body must not execute')

    method = 'sv://explicit_ref/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='test')
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ())})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: Driver())
    with pytest.raises(inheritance.SVXInheritanceError, match='direction is undeclared'):
        inheritance._dispatch_python_call(1, method, b'', ref_bindings={'count': svtypes.Int(5)})


@pytest.mark.parametrize('mutate', [False, True])
def test_explicit_const_ref_metadata_keeps_backend_readonly_permission(monkeypatch, mutate):
    from svx.declarations import inheritance_method, inheritance_parameter, _svtypes_binding

    class Driver:
        @inheritance_method(parameters=[inheritance_parameter('count', svtypes.Int, direction='const ref')])
        def update(self, count):
            assert count.value == 5
            if mutate:
                count.value = 6

    method = 'sv://explicit_ref/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='test')
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'const ref', spec),), (), ())})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: Driver())
    storage = svtypes.MemoryExternalFieldStorage()
    storage.seed('count', svtypes.Int(), 5)
    actual = svtypes.bind_external_value(svtypes.Int(), storage, 'count', readonly=True)
    try:
        if mutate:
            with pytest.raises(svtypes.ExternalStorageError, match='read-only'):
                inheritance._dispatch_python_call(1, method, b'', ref_bindings={'count': actual})
        else:
            assert inheritance._dispatch_python_call(1, method, b'', ref_bindings={'count': actual}) == b''
        assert actual.value == 5
    finally:
        actual.close()


def test_static_explicit_ref_contract_uses_the_same_checked_parameter_path(monkeypatch):
    from svx.declarations import inheritance_method, inheritance_parameter, _svtypes_binding

    @inheritance_method(parameters=[inheritance_parameter('count', svtypes.Int, direction='ref')])
    def update(count):
        count.value += 7

    method = 'py://explicit_ref/Driver#update'
    spec = _svtypes_binding(svtypes.Int, where='test')
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ())})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    monkeypatch.setattr(inheritance, '_python_static_methods', {method: (None, update)})
    actual = svtypes.Int(5)
    assert inheritance._dispatch_python_call(0, inheritance._PYTHON_STATIC_METHOD_PREFIX + method,
                                            b'', ref_bindings={'count': actual}) == b''
    assert actual.value == 12


@pytest.mark.parametrize('enabled,function_context', [(True, False), (False, False), (True, True)])
def test_dispatch_enables_live_elements_only_for_registered_task_capability(monkeypatch, enabled, function_context):
    method = 'sv://ref_capability/Driver#visit'
    from svx.declarations import _svtypes_binding

    spec = _svtypes_binding(svtypes.Queue[svtypes.Int], where='test')
    monkeypatch.setattr(inheritance, '_method_contracts', {})
    inheritance.register_contract({method: {'timing': 'task', 'ref_task_borrows': enabled,
        'parameters': (('items', 'ref', spec),), 'request': (), 'response': ()}})
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    calls = RefCalls()
    monkeypatch.setattr(_ref_dispatch, '_calls', calls)
    identity = _ref_dispatch.start(1, method, b'', function_context)
    assert calls._frames[identity]._live_borrows_enabled is (enabled and not function_context)
    _ref_dispatch.close(identity)


@pytest.mark.parametrize('timing,direction,flag,reason', [
    ('function', 'ref', True, 'requires task ref'),
    ('task', 'input', True, 'requires task ref'),
    ('task', 'ref', 1, 'must be a boolean'),
])
def test_registration_rejects_inconsistent_live_borrow_capabilities(monkeypatch, timing, direction, flag, reason):
    method = 'sv://ref_capability/Driver#bad'
    from svx.declarations import _svtypes_binding

    monkeypatch.setattr(inheritance, '_method_contracts', {})
    spec = _svtypes_binding(svtypes.Int, where='test')
    with pytest.raises(inheritance.SVXInheritanceError, match=reason) as caught:
        inheritance.register_contract({method: {'timing': timing, 'ref_task_borrows': flag,
            'parameters': (('count', direction, spec),), 'request': (), 'response': ()}})
    assert method in str(caught.value)
    assert method not in inheritance._method_contracts


def test_checked_bridge_sources_do_not_trust_user_subclass_source(tmp_path, monkeypatch):
    import sys
    from types import ModuleType
    from svtypes._checked_callbacks import is_library_source

    path = tmp_path / 'generated_mirror.py'
    path.write_text('# generated fixture\n', encoding='utf-8')
    module = ModuleType('svx_mirror.ref_source_scope')
    module.__file__ = str(path)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    generated = type('Base', (), {
        '__module__': module.__name__, '__svx_foreign_class_id__': 'sv://scope/Base',
    })
    user = type('User', (generated,), {'__module__': __name__})
    sources = inheritance._checked_bridge_sources(user())
    assert path in sources
    with svtypes.checked_library_sources(*sources):
        assert is_library_source(str(path))
        assert not is_library_source(__file__)
    assert not is_library_source(str(path))


def test_ref_dispatch_uses_existing_method_resolution_and_checked_body(monkeypatch):
    method = 'sv://ref_test/Driver#update'
    spec = {'python': {'module': 'svtypes', 'symbol': 'Int'}}
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ()),
    })
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)

    class Driver:
        def update(self, count: svtypes.Ref[svtypes.Int]):
            count.value += 4

    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: Driver())
    identity = _ref_dispatch.start(1, method, b'', True)
    done, slot, request = _ref_dispatch.advance(identity)
    assert not done and slot == 'count' and request[:6] == b'SVXF\x01\x00'
    done, slot, request = _ref_dispatch.advance(identity, svtypes.Int().pack(3))
    assert not done and request[:6] == b'SVXF\x01\x01'
    assert request[-4:] == svtypes.Int().pack(7)
    assert _ref_dispatch.advance(identity) == (True, '', b'')


def test_ref_dispatch_rejects_missing_contract_without_retaining_session(monkeypatch):
    monkeypatch.setattr(inheritance, '_method_contracts', {})
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    with pytest.raises(inheritance.SVXInheritanceError, match='no generated'):
        _ref_dispatch.start(1, 'sv://missing/Driver#update', b'')


def test_ref_dispatch_checks_original_python_portion_not_generated_sv_forwarder(monkeypatch):
    method = 'py://ref_test/Original#update'
    spec = {'python': {'module': 'svtypes', 'symbol': 'Int'}}
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ()),
    })
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)

    class Original:
        def update(self, count: svtypes.Ref[svtypes.Int]):
            count.value += 6

    class GeneratedView(Original):
        __svx_foreign_python_class__ = Original

        def update(self, count):
            pytest.fail('generated SV forwarder must not be called recursively')

        def __svx_dispatch_foreign__(self, name, *args):
            pytest.fail('untyped dynamic dispatcher cannot receive protected ref carriers')

    instance = GeneratedView()
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: instance)
    identity = _ref_dispatch.start(1, method, b'', True)
    assert _ref_dispatch.advance(identity)[:2] == (False, 'count')
    done, slot, request = _ref_dispatch.advance(identity, svtypes.Int().pack(3))
    assert not done and slot == 'count'
    assert request[-4:] == svtypes.Int().pack(9)
    assert _ref_dispatch.advance(identity) == (True, '', b'')


@pytest.mark.parametrize('route, increment', [('base', 2), ('portion', 5)])
def test_ref_dispatch_preserves_explicit_base_and_callback_boundary(monkeypatch, route, increment):
    class_id = 'py://ref_test/Base'
    method = class_id + '#update'
    boundary = 'sv://ref_test/Boundary'
    spec = {'python': {'module': 'svtypes', 'symbol': 'Int'}}
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ()),
    })
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)

    class Base:
        def update(self, count: svtypes.Ref[svtypes.Int]):
            count.value += 2

    class Portion(Base):
        def update(self, count: svtypes.Ref[svtypes.Int]):
            count.value += 5

    class Final(Portion):
        __svx_python_base_classes__ = {class_id: Base, 'portion': Portion}
        __svx_python_callback_portions__ = {boundary: 'portion'}

        def update(self, count):
            pytest.fail('most-derived Python view is not the requested callback portion')

    instance = Final()
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: instance)
    route_id = (inheritance._PYTHON_BASE_METHOD_PREFIX + method if route == 'base' else
                inheritance._PYTHON_CALLBACK_METHOD_PREFIX + json.dumps({'boundary': boundary, 'method': method}))
    identity = _ref_dispatch.start(1, route_id, b'', True)
    assert _ref_dispatch.advance(identity)[:2] == (False, 'count')
    done, slot, request = _ref_dispatch.advance(identity, svtypes.Int().pack(3))
    assert not done and slot == 'count'
    assert request[-4:] == svtypes.Int().pack(3 + increment)
    assert _ref_dispatch.advance(identity) == (True, '', b'')


def test_ref_dispatch_static_callback_uses_no_receiver(monkeypatch):
    method = 'py://ref_test/Static#update'
    spec = {'python': {'module': 'svtypes', 'symbol': 'Int'}}
    monkeypatch.setattr(inheritance, '_method_contracts', {
        method: inheritance._CallContract((('count', 'ref', spec),), (), ()),
    })
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)

    def update(count: svtypes.Ref[svtypes.Int]):
        count.value += 7

    monkeypatch.setattr(inheritance, '_python_static_methods', {method: (None, update)})
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: pytest.fail('static receiver lookup'))
    identity = _ref_dispatch.start(0, inheritance._PYTHON_STATIC_METHOD_PREFIX + method, b'', True)
    assert _ref_dispatch.advance(identity)[:2] == (False, 'count')
    done, slot, request = _ref_dispatch.advance(identity, svtypes.Int().pack(3))
    assert not done and slot == 'count'
    assert request[-4:] == svtypes.Int().pack(10)
    assert _ref_dispatch.advance(identity) == (True, '', b'')


def test_ref_callback_input_vif_stays_a_svtypes_value_not_a_legacy_view(monkeypatch):
    from svx.declarations import _svtypes_binding

    method = 'sv://ref_test/Driver#replace'
    target = 'sv-vif://ref_test_if/full'
    int_spec = _svtypes_binding(svtypes.Int, where='test')
    vif_spec = _svtypes_binding(svtypes.RemoteRef[target], where='test')
    contract = inheritance._CallContract(
        (('count', 'ref', int_spec), ('replacement', 'input', vif_spec)),
        (('replacement', vif_spec),), ())
    monkeypatch.setattr(inheritance, '_method_contracts', {method: contract})
    monkeypatch.setattr(inheritance, '_external_handle_targets', {target})
    monkeypatch.setattr(_ref_dispatch, '_calls', RefCalls())
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    monkeypatch.setattr(inheritance, '_decode_vif_view', lambda value: pytest.fail('typed contract cannot receive a legacy VIF view'))
    schema = inheritance._contract_schema(contract, method, 'request')
    record = inheritance._record_value(schema, contract.request_fields, {
        'replacement': svtypes.RemoteRefValue(target, 7),
    })
    request = inheritance._pack_call_record(schema, record)

    class Driver:
        def replace(self, count: svtypes.Ref[svtypes.Int], replacement: svtypes.RemoteRef[target]):
            count.value = replacement.value.object_number

    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: Driver())
    identity = _ref_dispatch.start(1, method, request, True)
    done, slot, operation = _ref_dispatch.advance(identity)
    assert not done and slot == 'count'
    assert operation[-4:] == svtypes.Int().pack(7)
    assert _ref_dispatch.advance(identity) == (True, '', b'')
