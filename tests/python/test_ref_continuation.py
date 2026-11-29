import pytest
import svtypes

from svx._ref_continuation import RefCalls, RefFrame, RefOperation, RefResult
from svx.errors import SVXInheritanceError


@pytest.mark.parametrize('protected', [False, True])
def test_native_none_result_is_delivered_once(protected):
    from svx._ref_continuation import native_call, _NativeCall

    frame = RefFrame(lambda slots: native_call(lambda: None, _svx_blocking=protected), {})
    frame.protect_native = protected
    result = frame.advance()
    if protected:
        assert isinstance(result, _NativeCall)
        frame.execute_native()
        result = frame.advance()
    assert result == RefResult(None)
    assert frame.closed and not frame._worker.is_alive()


def test_binding_cleanup_failure_reaches_owner_after_context_reset():
    from svx._ref_continuation import current_ref_frame

    class FailedBinding:
        def close(self):
            assert current_ref_frame() is None
            raise RuntimeError('binding cleanup failed')

    frame = RefFrame(lambda slots: 7, {})
    frame._bindings['test'] = FailedBinding()
    with pytest.raises(RuntimeError, match='binding cleanup failed'):
        frame.advance()
    assert frame.closed and not frame._worker.is_alive()
    frame.close()


def test_cancel_drains_cleanup_after_a_handled_native_failure():
    from threading import get_ident
    from svx._ref_continuation import native_call, _NativeCall

    observed = []
    owner = get_ident()

    def fail():
        assert get_ident() == owner
        raise ValueError('cleanup failure')

    def callback(slots):
        try:
            native_call(lambda: None, _svx_blocking=True)
        finally:
            try:
                native_call(fail)
            except ValueError as error:
                observed.append(str(error))
            observed.append(native_call(get_ident))

    frame = RefFrame(callback, {})
    frame.protect_native = True
    assert isinstance(frame.advance(), _NativeCall)
    frame.close()
    assert observed == ['cleanup failure', owner]
    assert frame.closed and not frame._worker.is_alive()


@pytest.mark.parametrize('swallow_stop', [False, True])
def test_cancel_reclaims_callback_locals_without_automatic_gc(swallow_stop):
    import gc
    import weakref

    class Marker:
        pass

    observed = []
    cleaned = []

    def callback(slots):
        marker = Marker()
        observed.append(weakref.ref(marker))
        try:
            return slots['count'].value
        except BaseException:
            if swallow_stop:
                return None
            raise
        finally:
            cleaned.append('finally')

    enabled = gc.isenabled()
    gc.disable()
    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    try:
        assert isinstance(frame.advance(), RefOperation)
        frame.close()
        assert cleaned == ['finally']
        assert observed[0]() is None
    finally:
        frame.close()
        if enabled:
            gc.enable()


@pytest.mark.parametrize('failed', [False, True])
def test_protected_native_call_runs_only_on_executor_and_resumes_once(failed):
    from svx._ref_continuation import native_call, _NativeCall
    called = []
    cleaned = []

    def native():
        called.append('native')
        if failed:
            raise ValueError('native failed')
        return 23

    def callback(slots):
        try:
            return native_call(native, _svx_blocking=True)
        finally:
            cleaned.append('finally')

    frame = RefFrame(callback, {})
    frame.protect_native = True
    assert isinstance(frame.advance(), _NativeCall)
    assert called == [] and cleaned == []
    frame.execute_native()
    assert called == ['native'] and cleaned == []
    with pytest.raises(SVXInheritanceError, match='no pending'):
        frame.execute_native()
    if failed:
        with pytest.raises(ValueError, match='native failed'):
            frame.advance()
    else:
        assert frame.advance() == RefResult(23)
    assert cleaned == ['finally'] and frame.closed


def test_cancel_queued_native_call_never_executes_it():
    from svx._ref_continuation import native_call, _NativeCall
    cleaned = []

    def callback(slots):
        try:
            native_call(lambda: pytest.fail('cancelled call executed'), _svx_blocking=True)
        finally:
            cleaned.append('finally')

    frame = RefFrame(callback, {})
    frame.protect_native = True
    assert isinstance(frame.advance(), _NativeCall)
    frame.close()
    assert cleaned == ['finally']
    assert frame._pending_native is None and not frame._worker.is_alive()


def test_cancel_drains_nonblocking_native_cleanup_on_simulator_thread():
    from svx._ref_continuation import native_call, _NativeCall
    from threading import get_ident
    observed = []
    simulator = get_ident()

    def callback(slots):
        try:
            native_call(lambda: pytest.fail('cancelled operation executed'), _svx_blocking=True)
        finally:
            observed.append(native_call(get_ident))

    frame = RefFrame(callback, {})
    frame.protect_native = True
    assert isinstance(frame.advance(), _NativeCall)
    frame.close()
    assert observed == [simulator]
    assert frame.closed and not frame._worker.is_alive()


def test_cancel_does_not_run_blocking_native_cleanup():
    from svx._ref_continuation import native_call, _NativeCall
    executed = []

    def callback(slots):
        try:
            native_call(lambda: None, _svx_blocking=True)
        finally:
            native_call(lambda: executed.append('incorrect'), _svx_blocking=True)

    frame = RefFrame(callback, {})
    frame.protect_native = True
    assert isinstance(frame.advance(), _NativeCall)
    frame.close()
    assert executed == []
    assert frame.closed and not frame._worker.is_alive()


def test_nonblocking_native_call_does_not_enter_protected_queue():
    from svx._ref_continuation import native_call
    from threading import get_ident
    simulator_thread = get_ident()
    frame = RefFrame(lambda slots: native_call(get_ident), {})
    frame.protect_native = True
    assert frame.advance() == RefResult(simulator_thread)


@pytest.mark.parametrize('name,args,blocking', [
    ('delay', (1, 0), True), ('fork_join', ((),), True),
    ('fork_join_any', ((),), True),
    ('group_await', (None,), True), ('channel_get_payload', ('channel',), True),
    ('channel_peek_payload', ('channel',), True),
    ('channel_put_payload', ('channel', 'bytes', '', 'raw', '', '', 0, b''), True),
    ('inheritance_call_sv', (1, 'check', b'', False), True),
    ('inheritance_call_sv', (1, 'check', b'', True), False),
    ('display', ('message',), False), ('signal_read', ('top.value',), False),
])
def test_native_proxy_classifies_task_bridges(name, args, blocking):
    from types import SimpleNamespace
    from svx._native import _RefNativeProxy
    from svx._ref_continuation import _GroupWait, _MailboxCall, _NativeCall, _ProjectedTask, _SimulationDelay
    proxy = _RefNativeProxy(SimpleNamespace(channel_try_put_payload=lambda *args: False, fork_join_none=lambda *args: 'group',
                                            **{name: lambda *args: b'result'}))
    frame = RefFrame(lambda slots: getattr(proxy, name)(*args), {})
    frame.protect_native = True
    result = frame.advance()
    if name == 'delay':
        assert result == _SimulationDelay(*args)
        assert frame.advance() == RefResult(None)
        return
    if name in {'fork_join', 'fork_join_any', 'group_await'}:
        starts_children = name != 'group_await'
        assert result == _GroupWait('group' if starts_children else args[0], name == 'fork_join_any')
        assert frame.advance() == RefResult('group' if starts_children else None)
        return
    if name.startswith('channel_'):
        assert result == _MailboxCall(name.split('_')[1], args)
        result = frame.advance(b'result')
    elif name == 'inheritance_call_sv' and blocking:
        assert isinstance(result, _ProjectedTask)
        assert (result.receiver, result.method, result.request) == args[:3]
        result = frame.advance(b'result')
    elif blocking:
        assert isinstance(result, _NativeCall)
        frame.execute_native()
        result = frame.advance()
    assert result == RefResult(b'result')


@pytest.mark.parametrize('any_child', [False, True])
def test_closing_join_cannot_launch_children_before_wait_is_refused(any_child):
    from svx._ref_continuation import current_ref_frame, _SimulationDelay

    launched = []

    def callback(slots):
        frame = current_ref_frame()
        try:
            frame.delay(1, 0)
        finally:
            frame.fork_group(launched.append, ('unexpected',), any_child=any_child)

    frame = RefFrame(callback, {})
    frame.protect_native = True
    assert isinstance(frame.advance(), _SimulationDelay)
    frame.close()
    assert launched == []


def serve(frame, storage):
    step = frame.advance()
    while isinstance(step, RefOperation):
        if step.operation == 'read':
            reply = storage.read(step.slot, step.descriptor, step.path)
        else:
            reply = storage.write(step.slot, step.descriptor, step.path, step.operation, step.payload)
        step = frame.advance(reply)
    assert isinstance(step, RefResult)
    return step.value


def test_ref_frame_reads_and_writes_through_public_svtypes_binding():
    storage = svtypes.MemoryExternalFieldStorage()
    storage.seed('count', svtypes.Int(), 3)

    def callback(slots):
        slots['count'].value += 4
        return slots['count'].value

    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    assert serve(frame, storage) == 7
    assert frame.closed
    with pytest.raises(SVXInheritanceError, match='closed'):
        frame.advance()


def test_ref_frame_invokes_real_checked_ref_contract_without_copyback():
    storage = svtypes.MemoryExternalFieldStorage()
    storage.seed('count', svtypes.Int(), 3)

    def user_method(count: svtypes.Ref[svtypes.Int]):
        count.value += 4
        return count.value

    frame = RefFrame(
        lambda slots: svtypes.run_checked(user_method, slots['count']),
        {'count': (svtypes.Int(), False)},
    )
    assert serve(frame, storage) == 7
    assert frame.closed


def test_ref_frame_aggregate_leaf_uses_svtypes_field_path():
    class Packet(svtypes.SvStruct):
        count = svtypes.Int()

    storage = svtypes.MemoryExternalFieldStorage()
    initial = Packet()
    svtypes.write_value(initial, {'count': 3})
    storage.seed('packet', Packet(), initial)

    def user_method(packet: svtypes.Ref[Packet]):
        packet.count.value += 4
        return packet.count.value

    frame = RefFrame(
        lambda slots: svtypes.run_checked(user_method, slots['packet']),
        {'packet': (Packet(), False)},
    )
    assert serve(frame, storage) == 7
    assert frame.closed


@pytest.mark.parametrize('readonly', [False, True])
def test_ref_frame_public_location_query_needs_no_transport_and_expires(readonly):
    retained = []
    session = svtypes.CodecSession()

    def callback(slots):
        location = svtypes.external_storage_location(slots['count'])
        retained.append(location)  # Framework metadata, not a user alias.
        assert location.storage is frame
        assert location.key == 'count'
        assert location.path == svtypes.FieldPath()
        assert location.readonly is readonly
        assert location.session is session
        return 'located'

    frame = RefFrame(callback, {'count': (svtypes.Int(), readonly)}, session=session)
    assert frame.advance() == RefResult('located')
    assert frame.closed
    with pytest.raises(svtypes.ExternalStorageClosedError):
        retained[0].require_open()


def test_ref_frame_member_location_preserves_endpoint_until_cancel():
    class Packet(svtypes.SvStruct):
        count = svtypes.Int()

    retained = []

    def callback(slots):
        selected = slots['packet'].value.count  # Framework slot selection.
        location = svtypes.external_storage_location(selected)
        retained.append(location)
        assert location.storage is frame
        assert location.key == 'packet'
        assert location.path == svtypes.FieldPath().member('count')
        return selected.value

    frame = RefFrame(callback, {'packet': (Packet(), False)})
    step = frame.advance()
    assert isinstance(step, RefOperation)
    assert step.path == svtypes.FieldPath()
    storage = svtypes.MemoryExternalFieldStorage()
    initial = Packet()
    svtypes.write_value(initial, {'count': 3})
    storage.seed('packet', Packet(), initial)
    step = frame.advance(storage.read(step.slot, step.descriptor, step.path))
    assert isinstance(step, RefOperation)
    assert step.path == svtypes.FieldPath().member('count')
    retained[0].require_open()
    frame.close()
    with pytest.raises(svtypes.ExternalStorageClosedError):
        retained[0].require_open()


def test_ref_frame_closes_retained_bindings_on_exception():
    retained = []

    def callback(slots):
        retained.append(slots['count'])  # Framework probe, not permitted user code.
        raise ValueError('callback failed')

    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    with pytest.raises(ValueError, match='callback failed'):
        frame.advance()
    assert frame.closed
    with pytest.raises(Exception, match='closed'):
        svtypes.read_value(retained[0])


def test_ref_frame_const_write_rejected_before_transport():
    def callback(slots):
        slots['count'].value = 9

    frame = RefFrame(callback, {'count': (svtypes.Int(), True)})
    with pytest.raises(Exception, match='read.only'):
        frame.advance()
    assert frame.closed


def test_ref_frame_cancel_unwinds_python_finally_and_invalidates_bindings():
    cleanup = []
    retained = []

    def callback(slots):
        retained.append(slots['count'])
        try:
            return slots['count'].value
        finally:
            cleanup.append('done')

    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    assert isinstance(frame.advance(), RefOperation)
    frame.close()
    frame.close()
    assert cleanup == ['done']
    with pytest.raises(Exception, match='closed'):
        svtypes.read_value(retained[0])


def test_ref_frames_cannot_access_another_suspended_frame():
    retained = []

    def outer(slots):
        retained.append(slots['count'])
        return slots['count'].value

    first = RefFrame(outer, {'count': (svtypes.Int(), False)})
    assert isinstance(first.advance(), RefOperation)

    def inner(slots):
        return retained[0].value

    second = RefFrame(inner, {})
    with pytest.raises(svtypes.ExternalStorageError) as caught:
        second.advance()
    assert 'another active' in str(caught.value.__cause__)
    assert first.advance(svtypes.Int().pack(12)).value == 12
    assert first.closed and second.closed


def test_ref_transport_error_preserves_user_finally():
    cleanup = []

    def callback(slots):
        try:
            return slots['count'].value
        finally:
            cleanup.append('done')

    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    frame.advance()
    with pytest.raises(svtypes.ExternalStorageError) as caught:
        frame.advance(RuntimeError('native ref failed'))
    assert isinstance(caught.value.__cause__, RuntimeError)
    assert 'native ref failed' in str(caught.value.__cause__)
    assert cleanup == ['done']
    assert frame.closed


def test_ref_frame_rejects_unencoded_read_reply():
    frame = RefFrame(lambda slots: slots['count'].value, {'count': (svtypes.Int(), False)})
    frame.advance()
    with pytest.raises(svtypes.ExternalStorageError) as caught:
        frame.advance(7)
    assert 'encoded bytes' in str(caught.value.__cause__)
    assert frame.closed


def test_ref_frame_unstarted_close_does_not_run_user_code():
    frame = RefFrame(lambda slots: pytest.fail('must not execute'), {})
    frame.close()
    assert frame.closed


def test_ref_frame_inherits_function_context_without_leaking_it_to_caller():
    from svx.callback_context import blocking_operations_disallowed, require_blocking_operations_allowed
    from svx.errors import SVXContextError

    def callback(slots):
        require_blocking_operations_allowed('delay')

    with blocking_operations_disallowed('executing ref function'):
        frame = RefFrame(callback, {})
    with pytest.raises(SVXContextError, match='executing ref function'):
        frame.advance()
    require_blocking_operations_allowed('caller delay')


def test_ref_operation_reuses_existing_field_envelope_with_leaf_payload():
    from svx.field_storage import _field_operation_wire, _path_wire

    path = svtypes.FieldPath().member('words').index(2)
    payload = svtypes.Int().pack(7)
    operation = RefOperation('packet', svtypes.FieldDescriptor(svtypes.Int()), path,
                             svtypes.FieldOperation.SET, payload)
    assert operation.encode() == _field_operation_wire(_path_wire(path), 'set', payload)


def test_ref_calls_serialize_read_and_completion_and_retire_identity():
    calls = RefCalls()
    identity = calls.start(lambda slots: svtypes.Int().pack(slots['count'].value + 1),
                           {'count': (svtypes.Int(), False)})
    done, slot, payload = calls.advance(identity)
    assert not done and slot == 'count'
    assert payload.startswith(b'SVXF\x01\x00')
    done, slot, payload = calls.advance(identity, svtypes.Int().pack(7))
    assert done and slot == ''
    assert svtypes.Int().unpack(payload)[0] == 8
    with pytest.raises(SVXInheritanceError, match='unknown or closed'):
        calls.advance(identity)


def test_ref_calls_exception_retires_frame_and_finally_runs():
    calls = RefCalls()
    cleanup = []

    def callback(slots):
        try:
            slots['count'].value
            raise ValueError('failed')
        finally:
            cleanup.append('done')

    identity = calls.start(callback, {'count': (svtypes.Int(), False)})
    calls.advance(identity)
    with pytest.raises(ValueError, match='failed'):
        calls.advance(identity, svtypes.Int().pack(7))
    assert cleanup == ['done']
    with pytest.raises(SVXInheritanceError, match='unknown or closed'):
        calls.advance(identity)


def test_ref_calls_close_all_unwinds_all_pending_callbacks():
    calls = RefCalls()
    cleanup = []

    def callback(slots):
        try:
            return slots['count'].value
        finally:
            cleanup.append('done')

    identities = [calls.start(callback, {'count': (svtypes.Int(), False)}) for _ in range(2)]
    for identity in identities:
        calls.advance(identity)
    calls.close_all()
    assert cleanup == ['done', 'done']
    for identity in identities:
        with pytest.raises(SVXInheritanceError, match='unknown or closed'):
            calls.advance(identity)


def test_ref_calls_cleanup_failure_does_not_leave_other_frames_pending():
    calls = RefCalls()
    cleanup = []

    def failing(slots):
        try:
            return slots['count'].value
        finally:
            cleanup.append('failed cleanup')
            raise ValueError('cleanup failed')

    def normal(slots):
        try:
            return slots['count'].value
        finally:
            cleanup.append('normal cleanup')

    ids = [calls.start(callback, {'count': (svtypes.Int(), False)}) for callback in (failing, normal)]
    for identity in ids:
        calls.advance(identity)
    with pytest.raises(ValueError, match='cleanup failed'):
        calls.close_all()
    assert cleanup == ['failed cleanup', 'normal cleanup']
    for identity in ids:
        with pytest.raises(SVXInheritanceError, match='unknown or closed'):
            calls.advance(identity)


def test_native_calls_execute_on_parent_stack_and_return_into_same_worker():
    from threading import current_thread as getcurrent
    from svx._ref_continuation import native_call, native_frame_active

    parent = getcurrent()
    workers = []

    def native(value):
        assert getcurrent() is parent
        assert not native_frame_active()
        return value + 1

    def callback(slots):
        workers.append(getcurrent())
        assert native_frame_active()
        value = native_call(native, 7)
        assert getcurrent() is workers[0] and getcurrent() is not parent
        return value

    frame = RefFrame(callback, {})
    assert frame.advance() == RefResult(8)
    assert not native_frame_active()


def test_native_calls_preserve_callback_context_without_inheriting_its_stack_marker():
    from contextvars import ContextVar
    from svx._ref_continuation import native_call, native_frame_active

    context = ContextVar('ref_test_context', default='caller')

    def native():
        assert context.get() == 'callback'
        assert not native_frame_active()
        nested = RefFrame(lambda slots: context.get(), {})
        assert nested.advance() == RefResult('callback')
        context.set('native-local')
        return 8

    def callback(slots):
        context.set('callback')
        assert native_call(native) == 8
        assert context.get() == 'callback'
        assert native_frame_active()
        return context.get()

    assert RefFrame(callback, {}).advance() == RefResult('callback')
    assert context.get() == 'caller'


def test_native_calls_keep_function_context_guard_on_parent_stack():
    from svx._ref_continuation import native_call
    from svx.callback_context import blocking_operations_disallowed, require_blocking_operations_allowed
    from svx.errors import SVXContextError

    def callback(slots):
        with blocking_operations_disallowed('ref function callback'):
            return native_call(require_blocking_operations_allowed, 'delay')

    with pytest.raises(SVXContextError, match='ref function callback'):
        RefFrame(callback, {}).advance()
    require_blocking_operations_allowed('caller delay')


@pytest.mark.parametrize('depth', [1, 3])
def test_nested_native_callbacks_use_independent_python_stacks_and_one_native_thread(depth):
    from threading import get_ident
    from svx._ref_continuation import native_call

    owner = get_ident()
    workers = []

    def native(remaining):
        assert get_ident() == owner
        if remaining:
            return RefFrame(lambda slots: callback(remaining - 1), {}).advance().value
        return 7

    def callback(remaining):
        workers.append(get_ident())
        assert get_ident() != owner
        return native_call(native, remaining)

    assert RefFrame(lambda slots: callback(depth), {}).advance() == RefResult(7)
    assert len(set(workers)) == depth + 1


@pytest.mark.parametrize('cancelled', [False, True])
def test_sv_invocation_failure_unwinds_and_retires_the_suspended_frame(cancelled):
    from svx._ref_continuation import native_call
    from svx.errors import SVXCancellationError

    def inheritance_call_sv(*args):
        if cancelled:
            raise SVXCancellationError('stopped')
        raise RuntimeError('method failed')

    cleanup = []
    calls = RefCalls()

    def callback(slots):
        try:
            return native_call(inheritance_call_sv, 1, 'sv://Driver#run', b'', False)
        finally:
            cleanup.append('closed')

    identity = calls.start(callback, {})
    with pytest.raises(SVXCancellationError if cancelled else RuntimeError, match='stopped|method failed'):
        calls.advance(identity)
    assert cleanup == ['closed']
    assert not calls._frames


def test_native_call_exception_is_raised_on_worker_and_can_be_handled():
    from svx._ref_continuation import native_call

    def fail():
        raise ValueError('native failed')

    def callback(slots):
        try:
            native_call(fail)
        except ValueError as error:
            return str(error)

    frame = RefFrame(callback, {})
    assert frame.advance() == RefResult('native failed')


def test_empty_set_acknowledgement_is_not_decoded_as_a_value():
    frame = RefFrame(lambda slots: setattr(slots['count'], 'value', 9),
                     {'count': (svtypes.Int(), False)})
    assert isinstance(frame.advance(), RefOperation)
    assert frame.advance(b'') == RefResult(None)


def test_cancel_invalidates_ref_before_user_finally_can_suspend_again():
    observed = []

    def callback(slots):
        try:
            return slots['count'].value
        finally:
            try:
                slots['count'].value = 9
            except svtypes.ExternalStorageError:
                observed.append('closed')

    frame = RefFrame(callback, {'count': (svtypes.Int(), False)})
    frame.advance()
    frame.close()
    assert observed == ['closed']
    assert not frame._worker.is_alive()


@pytest.mark.parametrize('cleanup_fails', [False, True])
def test_projected_task_reports_cancellation_without_reopening_retired_frame(cleanup_fails):
    from svx._ref_continuation import _FrameStopped, _ProjectedTask
    from svx.errors import SVXCancellationError

    observed = []

    def callback(_slots):
        try:
            frame.invoke_sv_task(1, 'sv://Driver#run', b'')
        except SVXCancellationError as cancelled:
            observed.append(cancelled)
            with pytest.raises(_FrameStopped):
                frame.invoke_sv_task(1, 'sv://Driver#restart', b'')
            if cleanup_fails:
                raise ValueError('cleanup failed') from cancelled
            raise
        else:
            pytest.fail('cancelled task returned normally')

    frame = RefFrame(callback, {})
    assert isinstance(frame.advance(), _ProjectedTask)
    if cleanup_fails:
        with pytest.raises(ValueError, match='cleanup failed'):
            frame.close()
    else:
        frame.close()
    assert len(observed) == 1
    assert type(observed[0]) is SVXCancellationError
    assert frame.closed and not frame._worker.is_alive()
