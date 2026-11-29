"""Synchronous callback frames serviced by the SV stack that owns ref formals."""

from contextvars import Context, ContextVar, copy_context
from dataclasses import dataclass
from functools import partial
from queue import SimpleQueue
import struct
from threading import Thread, current_thread
from typing import Any, Callable

import svtypes

from .errors import SVXCancellationError, SVXInheritanceError
from ._fixed_slot_borrow import FixedSlotBorrows


_active_frame = ContextVar('svx_ref_frame', default=None)
_REF_CONTROL_CODES = {'_svx__borrow': 7, '_svx__release': 8, '_svx__invoke': 9}


@dataclass(frozen=True)
class _NativeCall:
    function: Callable
    args: tuple
    kwargs: dict
    context: Context
    blocking: bool = False

    def execute(self):
        def invoke():
            token = _active_frame.set(None)
            try:
                return self.function(*self.args, **self.kwargs)
            finally:
                _active_frame.reset(token)

        try:
            return self.context.run(invoke)
        except BaseException as error:
            return error


def native_call(function, *args, _svx_blocking=False, **kwargs):
    frame = _active_frame.get()
    if frame is None:
        return function(*args, **kwargs)
    return frame._exchange(_NativeCall(function, args, kwargs, copy_context(), _svx_blocking))


def native_frame_active():
    return _active_frame.get() is not None


def current_ref_frame():
    return _active_frame.get()


@dataclass(frozen=True)
class RefOperation:
    slot: str
    descriptor: Any
    path: Any
    operation: Any
    payload: bytes | None = None

    def encode(self):
        from .field_storage import _field_operation_wire, _path_wire

        operation = getattr(self.operation, 'value', self.operation)
        if operation in _REF_CONTROL_CODES:
            envelope = bytearray(_field_operation_wire(_path_wire(self.path), 'read', self.payload))
            envelope[5] = _REF_CONTROL_CODES[operation]
            return bytes(envelope)
        return _field_operation_wire(_path_wire(self.path), operation, self.payload)


@dataclass(frozen=True)
class RefResult:
    value: Any


@dataclass(frozen=True)
class _ProjectedTask:
    receiver: int | str
    method: str
    request: bytes
    context: Context


@dataclass(frozen=True)
class _SimulationDelay:
    duration: float
    unit: int


@dataclass(frozen=True)
class _MailboxCall:
    operation: str
    arguments: tuple


@dataclass(frozen=True)
class _GroupWait:
    group: object
    any_child: bool


class _FrameStopped(BaseException):
    pass


@dataclass(slots=True)
class _LiveLease:
    identity: int
    descriptor: Any
    readonly: bool
    source: tuple
    users: int = 0


@dataclass(slots=True)
class _LiveBorrow:
    lease: _LiveLease
    origin: tuple


class RefFrame(FixedSlotBorrows):
    """Own temporary SvTypes bindings until the synchronous callback unwinds.

    Python runs on a private synchronous worker stack. The owner thread services
    each request before allowing Python to continue; only that owner enters DPI.
    No address of a DPI argument is retained, and no Python coroutine is used.
    """

    value_arguments_by_path = True

    def __init__(self, callback: Callable, slots: dict[str, tuple[Any, bool]], *, session=None,
                 live_borrows=False, owner_fields=False, method_id=None):
        self._closed = False
        self._started = False
        self.protect_native = False
        self._pending_native = None
        self._native_reply = None
        self._native_ready = False
        self._closing = False
        self._stop_errors = []
        self._bindings = {}
        self._borrows = {}
        self._live_borrows = {}
        # Only an SV dispatcher implementing lease controls may enable this.
        self._live_borrows_enabled = live_borrows
        self._owner_fields_enabled = owner_fields
        self._field_storages = set()
        self._slot_readonly = {name: readonly for name, (_, readonly) in slots.items()}
        self._method_id = method_id
        self._requests = SimpleQueue()
        self._replies = SimpleQueue()
        context = copy_context()
        self._worker = Thread(target=context.run, args=(self._run,), name='svx-ref', daemon=True)
        self._callback = callback
        try:
            for name, (codec, readonly) in slots.items():
                options = {}
                if readonly and method_id is not None:
                    from ._native import reject_const_ref_write
                    options['on_readonly_write'] = partial(reject_const_ref_write, f'{method_id}.{name}')
                self._bindings[name] = svtypes.bind_external_value(
                    codec, self, name, readonly=readonly, session=session, **options,
                )
        except BaseException:
            self._close_bindings()
            raise

    @property
    def closed(self):
        return self._closed

    def _close_bindings(self):
        self._closed = True
        self._borrows.clear()
        self._live_borrows.clear()
        for storage in self._field_storages:
            storage._close_frame_borrows(self)
        self._field_storages.clear()
        for binding in self._bindings.values():
            binding.close()

    def _run(self):
        try:
            token = _active_frame.set(self)
            try:
                result = RefResult(self._callback(self._bindings))
            finally:
                _active_frame.reset(token)
                self._close_bindings()
        except BaseException as error:
            result = error
        self._requests.put(result)

    def _check_access(self):
        if self._closed:
            raise SVXInheritanceError('ref callback frame has closed')
        if current_thread() is not self._worker:
            raise SVXInheritanceError('ref access belongs to another active callback frame')

    def _exchange(self, request):
        if self._closing and current_thread() is self._worker:
            if not isinstance(request, _NativeCall) or request.blocking:
                raise self._stop_signal()
        else:
            self._check_access()
        self._requests.put(request)
        reply = self._replies.get()
        if isinstance(request, _ProjectedTask) and isinstance(reply, _FrameStopped):
            reply = SVXCancellationError('SVX execution cancelled')
            self._stop_errors.append(reply)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    def invoke_sv_task(self, receiver, method, request):
        context = copy_context()
        context.run(_active_frame.set, None)
        return self._exchange(_ProjectedTask(receiver, method, request, context))

    def delay(self, duration, unit):
        self._exchange(_SimulationDelay(duration, unit))

    def mailbox(self, operation, *arguments):
        return self._exchange(_MailboxCall(operation, arguments))

    def wait_group(self, group, *, any_child=False):
        self._exchange(_GroupWait(group, any_child))

    def fork_group(self, launch, callables, *, any_child):
        # A composite join must not start children before noticing that the
        # wait itself is forbidden during unwinding.
        if self._closing:
            raise self._stop_signal()
        group = native_call(launch, callables)
        self.wait_group(group, any_child=any_child)
        return group

    def _stop_signal(self):
        error = _FrameStopped()
        self._stop_errors.append(error)
        return error

    def read(self, key, descriptor, path):
        reply = self._exchange(RefOperation(key, descriptor, path, 'read'))
        if not isinstance(reply, bytes):
            raise SVXInheritanceError('ref read reply must be SvTypes encoded bytes')
        return reply

    def write(self, key, descriptor, path, operation, payload):
        reply = self._exchange(RefOperation(key, descriptor, path, operation, payload))
        if reply == b'' and getattr(operation, 'value', operation) != 'pop':
            return None
        return reply

    def _check_borrow_access(self, key):
        self._check_access()
        if key not in self._bindings:
            raise SVXInheritanceError(f'unknown ref callback slot {key!r}')

    def acquire_borrow(self, key, descriptor, path):
        self._check_borrow_access(key)
        from .ref_policy import require_element_ref
        require_element_ref(descriptor, path, where=self._borrow_label(key), allow_temporary=True)
        if self._live_borrows_enabled:
            selected = descriptor
            for segment in path:
                if isinstance(selected.codec, (svtypes.DynArray, svtypes.AssocArray)):
                    if self._use_stable_path(key, path, self._slot_readonly[key]):
                        return self._acquire_stable_path_borrow(key, descriptor, path)
                    return self._acquire_live_borrow(key, descriptor, path, self._slot_readonly[key])
                selected = selected.resolve_path(svtypes.FieldPath((segment,)))
        return super().acquire_borrow(key, descriptor, path)

    def _use_stable_path(self, slot, path, readonly):
        source = slot, path, readonly, True
        return bool(svtypes.current_borrow_purpose() == svtypes.BorrowPurpose.REF and self._live_borrows and
                    not any(borrow.lease.source == source
                            for borrow in self._live_borrows.values()))

    def _acquire_live_borrow(self, slot, descriptor, path, readonly):
        from .ref_policy import require_element_ref
        require_element_ref(descriptor, path, where=f'SVX Ref slot {slot!r}', allow_temporary=True)
        leaf = descriptor.resolve_path(path)
        origin = descriptor, path, f'SVX Ref slot {slot!r}'
        stable_ref = svtypes.current_borrow_purpose() != svtypes.BorrowPurpose.OPERATION
        source = slot, path, readonly, stable_ref
        # Under the explicit stable-path promise, repeated actual expressions
        # share one native activation until their final Python borrow retires.
        lease = None if not stable_ref else next((borrow.lease for borrow in self._live_borrows.values()
                                                 if borrow.lease.source == source), None)
        if lease is None:
            reply = self._exchange(RefOperation(slot, descriptor, path, '_svx__borrow'))
            if not isinstance(reply, bytes) or len(reply) != 8:
                raise SVXInheritanceError('SV Ref borrow must return an eight-byte control token')
            identity, = struct.unpack('<Q', reply)
            if identity == 0 or any(borrow.lease.identity == identity for borrow in self._live_borrows.values()):
                raise SVXInheritanceError('SV Ref borrow returned a zero or duplicate live control token')
            lease = _LiveLease(identity, leaf, readonly, source)
        token = object()
        self._live_borrows[token] = _LiveBorrow(lease, origin)
        lease.users += 1
        return token

    def validate_ref_borrow(self, token):
        if token not in self._live_borrows:
            from .ref_policy import require_element_ref
            key, descriptor, path = self._borrow_location(token)
            require_element_ref(descriptor, path, where=self._borrow_label(key))
            return
        self._live_borrow(token)
        from .ref_policy import require_element_ref
        descriptor, path, where = self._live_borrows[token].origin
        require_element_ref(descriptor, path, where=where)

    def acquire_field_borrow(self, key, descriptor, path, storage):
        self._check_access()
        if not self._owner_fields_enabled:
            raise SVXInheritanceError(
                f'SVX field {key.field_id!r} on object {key.object_id}: '
                'this callback frame has no native field borrowing route')
        if any(character.isspace() for character in key.field_id):
            raise SVXInheritanceError(f'invalid native field borrow identity {key.field_id!r}')
        token = self._acquire_live_borrow(
            f'_svx__field:{key.object_id}:{key.field_id}', descriptor, path, False)
        self._field_storages.add(storage)
        return token

    def _live_borrow(self, token):
        self._check_access()
        try:
            return self._live_borrows[token].lease
        except KeyError as error:
            raise svtypes.ExternalStorageClosedError('SVX live-slot borrow is closed') from error

    @staticmethod
    def _live_slot(identity):
        # A colon cannot occur in an SV formal identifier.
        return f'_svx__lease:{identity}'

    def acquire_borrow_child(self, token, path):
        if token not in self._live_borrows:
            return super().acquire_borrow_child(token, path)
        lease = self._live_borrow(token)
        child = self._acquire_live_borrow(self._live_slot(lease.identity), lease.descriptor, path, lease.readonly)
        root_descriptor, parent, where = self._live_borrows[token].origin
        self._live_borrows[child].origin = root_descriptor, svtypes.FieldPath((*parent.segments, *path.segments)), where
        return child

    def read_borrow_path(self, token, path):
        if token not in self._live_borrows:
            return super().read_borrow_path(token, path)
        lease = self._live_borrow(token)
        lease.descriptor.resolve_path(path)
        return self.read(self._live_slot(lease.identity), lease.descriptor, path)

    def write_borrow_path(self, token, path, operation, payload):
        if token not in self._live_borrows:
            return super().write_borrow_path(token, path, operation, payload)
        lease = self._live_borrow(token)
        if lease.readonly:
            if self._method_id is not None:
                from ._native import reject_const_ref_write
                reject_const_ref_write(f'{self._method_id}: {self._live_borrows[token].origin[2]}')
            raise svtypes.ExternalStorageError('external value binding is read-only')
        lease.descriptor.resolve_path(path)
        return self.write(self._live_slot(lease.identity), lease.descriptor, path, operation, payload)

    def read_borrow(self, token):
        return self.read_borrow_path(token, svtypes.FieldPath())

    def write_borrow(self, token, payload):
        self.write_borrow_path(token, svtypes.FieldPath(), svtypes.FieldOperation.SET, payload)

    def release_borrow(self, token):
        if self._closed:
            return
        if token not in self._live_borrows:
            return super().release_borrow(token)
        lease = self._live_borrow(token)
        if lease.users == 1:
            reply = self._exchange(RefOperation(self._live_slot(lease.identity), lease.descriptor,
                                               svtypes.FieldPath(), '_svx__release'))
            if reply not in (None, b''):
                raise SVXInheritanceError('SV Ref release returned an unexpected payload')
        lease.users -= 1
        del self._live_borrows[token]

    @staticmethod
    def _borrow_label(key):
        return f'Ref slot {key!r}'

    def advance(self, reply=None):
        if self._closed:
            raise SVXInheritanceError('cannot resume a closed ref callback frame')
        if not self._started and reply is not None:
            raise SVXInheritanceError('initial ref callback resume cannot contain a reply')
        if self._native_ready:
            reply, self._native_reply = self._native_reply, None
            self._native_ready = False
        if not self._started:
            self._started = True
            self._worker.start()
        else:
            self._replies.put(reply)
        result = self._requests.get()
        # Only the owning simulator thread may enter native services. Python
        # waits on an independent host stack, never on a simulator-owned stack.
        while isinstance(result, _NativeCall):
            if self.protect_native and result.blocking:
                self._pending_native = result
                return result
            self._replies.put(result.execute())
            result = self._requests.get()
        if isinstance(result, (RefResult, BaseException)):
            self._worker.join()
        if isinstance(result, BaseException):
            raise result
        return result

    def execute_native(self):
        call, self._pending_native = self._pending_native, None
        if call is None:
            raise SVXInheritanceError('ref callback has no pending native operation')
        self._native_reply = call.execute()
        self._native_ready = True

    def close(self):
        """Unwind a suspended worker; never interrupt an executing Python stack."""
        if self._closed:
            if self._started and current_thread() is not self._worker:
                self._worker.join()
            return
        if current_thread() is self._worker:
            raise SVXInheritanceError('cannot close an executing ref callback frame')
        self._closing = True
        self._close_bindings()
        try:
            if self._started:
                self._replies.put(self._stop_signal())
                result = self._requests.get()
                # Cleanup may log or use function-only native services. Drain
                # those requests on the simulator thread before joining Python.
                while isinstance(result, _NativeCall):
                    self._replies.put(self._stop_signal() if result.blocking else result.execute())
                    result = self._requests.get()
                self._worker.join()
                if isinstance(result, _FrameStopped):
                    self._stop_errors.append(result)
                if isinstance(result, BaseException) and not any(result is stop for stop in self._stop_errors):
                    raise result
        finally:
            # Internal stop signals are not exposed as user exceptions. Their
            # tracebacks can cycle through _exchange.reply even when caught.
            for error in self._stop_errors:
                error.__traceback__ = None
                error.__context__ = None
                error.__cause__ = None
            self._stop_errors.clear()
            self._pending_native = None
            self._native_reply = None
            self._closing = False
            self._close_bindings()


class RefCalls:
    """Own stacks for native calls, which must retain their evaluator states."""

    def __init__(self):
        self._next_id = 1
        self._frames = {}

    def start(self, callback, slots, *, session=None, live_borrows=False, owner_fields=False, method_id=None):
        frame = RefFrame(callback, slots, session=session, live_borrows=live_borrows,
                         owner_fields=owner_fields, method_id=method_id)
        identity = self._next_id
        self._next_id += 1
        self._frames[identity] = frame
        return identity

    def advance(self, identity, reply=None):
        try:
            frame = self._frames[identity]
        except KeyError as error:
            raise SVXInheritanceError(f'unknown or closed ref callback {identity}') from error
        try:
            result = frame.advance(reply)
            if isinstance(result, _ProjectedTask):
                return False, '_svx__projected_task', result.request, (result.receiver, result.method, result.context)
            if isinstance(result, _SimulationDelay):
                return False, '_svx__delay', b'', (result.duration, result.unit)
            if isinstance(result, _MailboxCall):
                return False, '_svx__mailbox', b'', (result.operation, *result.arguments)
            if isinstance(result, _GroupWait):
                return False, '_svx__group_wait', b'', (result.group, result.any_child)
            if isinstance(result, _NativeCall):
                return False, '_svx__native', b''
            if isinstance(result, RefOperation):
                return False, result.slot, result.encode()
            if not isinstance(result, RefResult) or not isinstance(result.value, bytes):
                raise SVXInheritanceError('ref callback must return a SvTypes encoded response')
            del self._frames[identity]
            return True, '', result.value
        except BaseException:
            self._frames.pop(identity, None)
            frame.close()
            raise

    def close(self, identity):
        frame = self._frames.pop(identity, None)
        if frame is not None:
            frame.close()

    def close_all(self):
        failure = None
        for identity in tuple(self._frames):
            try:
                self.close(identity)
            except BaseException as error:
                if failure is None:
                    failure = error
                else:
                    failure.add_note(f'additional ref callback cleanup failed: {error}')
        if failure is not None:
            raise failure
