"""Scoped native actuals for generated Python-to-SV Ref calls."""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass

import svtypes

from .errors import SVXInheritanceError
from .field_storage import FieldStorageKey, SVXFieldStorage, _field_operation_wire, _path_wire


def _control(method, payload):
    from . import _native
    return _native.inheritance_call_sv_static('svx://ref-slots', method, payload, function=True)


class _SlotStorage:
    value_arguments_by_path = True

    def read(self, key, descriptor, path):
        return _control('operate', svtypes.LongInt().pack(key) +
                        _field_operation_wire(_path_wire(path), 'read', None))

    def write(self, key, descriptor, path, operation, payload):
        result = _control('operate', svtypes.LongInt().pack(key) +
                          _field_operation_wire(_path_wire(path), operation.value, payload))
        return result if operation == svtypes.FieldOperation.POP else None


class _EncodingStorage:
    payload = None

    def read(self, key, descriptor, path):
        raise SVXInheritanceError('Ref initializer encoding is write-only')

    def write(self, key, descriptor, path, operation, payload):
        if len(path) or operation != svtypes.FieldOperation.SET:
            raise SVXInheritanceError('Ref initializer must be one whole value')
        self.payload = payload


def _encode(codec, value):
    from .runtime import codec_session
    storage = _EncodingStorage()
    view = svtypes.bind_external_value(codec, storage, 'value', session=codec_session())
    try:
        svtypes.write_value(view, value)
        return storage.payload
    finally:
        view.close()


def root_route(contract, method_id, values, receiver_id):
    if not contract.ref_root_self and not method_id.startswith('py://'):
        raise SVXInheritanceError(f'{method_id}: pure-virtual SV member has no native base implementation')
    from ._ref_continuation import current_ref_frame, RefOperation

    frame = current_ref_frame()
    receiver_calls = frame is not None and getattr(frame, 'ref_receiver_calls', False)
    if not contract.ref_root_calls and not receiver_calls:
        return None
    if (frame is None
            or not receiver_calls and getattr(frame, 'root_receiver_id', None) != receiver_id
            or method_id not in getattr(frame, 'root_method_ids',
                                        (getattr(frame, 'root_method_id', None),))):
        return None
    names = [name for name, direction, _ in contract.parameters
             if direction in {'ref', 'const ref'}]
    readonly_formals = {name for name, direction, _ in contract.parameters if direction == 'const ref'}
    root_names = getattr(frame, 'root_names', names)
    source_receiver_id = frame.root_receiver_id
    root_fields = getattr(frame, 'root_field_ids', contract.ref_native_fields)
    root_paths = getattr(frame, 'root_member_paths', ())
    rank = max((path.count('*') for _, _, path in root_paths), default=0)
    selectors = []
    indices = []
    local_names, auxiliary_names = [], []
    field_keys, field_paths = {}, {}
    for name in names:
        location = svtypes.external_storage_location(values[name])
        if location is None:
            selectors.append(-1 - len(auxiliary_names))
            local_names.append(name)
            auxiliary_names.append(name)
            indices.extend([0] * rank)
            continue
        if location.readonly and name not in readonly_formals:
            raise svtypes.ExternalStorageError(f'{method_id}.{name}: external Ref slot is read-only')
        storage = location.storage
        if location.kind == 'field':
            key, descriptor, path = location.key, location.descriptor, location.path
        elif (location.kind == 'borrow' and isinstance(storage, (type(frame), SVXFieldStorage))
              and location.token in storage._borrows):
            key, descriptor, path = storage._borrow_location(location.token)
        else:
            return None
        if (isinstance(storage, SVXFieldStorage) and isinstance(key, FieldStorageKey)
                and (key.object_id != source_receiver_id or key.field_id not in root_fields)):
            if not contract.ref_lease_calls:
                return None
            selected = descriptor
            for segment in path:
                if (not isinstance(segment, (svtypes.FieldMember, svtypes.FieldIndex))
                        or not isinstance(selected.codec, (svtypes.SvStruct, svtypes.Array))):
                    return None
                selected = selected.resolve_path(svtypes.FieldPath((segment,)))
            storage._check_borrow_access(key)
            selectors.append(-1 - len(auxiliary_names))
            auxiliary_names.append(name)
            field_keys[name], field_paths[name] = key, path
            indices.extend([0] * rank)
            continue
        if len(path):
            if not all(isinstance(segment, (svtypes.FieldMember, svtypes.FieldIndex)) for segment in path):
                return None
            if storage is frame and key in root_names:
                origin = ('root', key)
            elif (isinstance(storage, SVXFieldStorage) and isinstance(key, FieldStorageKey)
                  and key.object_id == source_receiver_id and key.field_id in root_fields):
                storage._check_borrow_access(key)
                origin = ('field', key.field_id)
            else:
                return None
            identity = (*origin, tuple(segment.name if isinstance(segment, svtypes.FieldMember) else '*'
                                       for segment in path))
            if identity not in root_paths:
                return None
            selectors.append(len(root_names) + len(root_fields) + root_paths.index(identity))
            selected_indices = [segment.index for segment in path if isinstance(segment, svtypes.FieldIndex)]
            indices.extend(selected_indices + [0] * (rank - len(selected_indices)))
        elif storage is frame and key in root_names:
            selectors.append(root_names.index(key))
            indices.extend([0] * rank)
        elif (isinstance(storage, SVXFieldStorage) and isinstance(key, FieldStorageKey)
              and key.object_id == source_receiver_id and key.field_id in root_fields):
            storage._check_borrow_access(key)
            selectors.append(len(root_names) + root_fields.index(key.field_id))
            indices.extend([0] * rank)
        else:
            return None
    if len(auxiliary_names) == len(names):
        return None
    prefix = svtypes.Queue[svtypes.Int]().pack(selectors + indices)
    if receiver_calls:
        prefix += svtypes.Bit[64]().pack(receiver_id or 0)

    slot = ('_svx__invoke' if method_id == frame.root_method_id and not method_id.startswith('py://')
            else '_svx__invoke:' + method_id)
    if auxiliary_names:
        return _RootCall(frame, slot, method_id, prefix, tuple(local_names), tuple(names),
                         auxiliary_names=tuple(auxiliary_names), receiver_id=receiver_id,
                         field_keys=tuple(field_keys.get(name) for name in names),
                         field_paths=tuple(field_paths.get(name, svtypes.FieldPath()) for name in names))

    def invoke(request):
        return frame._exchange(RefOperation(slot, None, svtypes.FieldPath(),
                                            '_svx__invoke', prefix + request))
    return invoke


@dataclass
class _RootCall:
    frame: object
    slot: str
    method_id: str
    prefix: bytes
    local_names: tuple[str, ...]
    names: tuple[str, ...]
    local_ids: bytes | None = None
    auxiliary_names: tuple[str, ...] = ()
    receiver_id: int | None = None
    field_keys: tuple[FieldStorageKey | None, ...] = ()
    field_paths: tuple = ()

    @contextmanager
    def bind(self, contract, values, prepare):
        fields = {name for name, key in zip(self.names, self.field_keys) if key is not None}
        if fields:
            if prepare is None:
                raise SVXInheritanceError(f'{self.method_id}: native field Ref preparation is unavailable')
            prepare()
            prepare = lambda: None
        with arguments(contract, self.method_id, values, prepare,
                       skip=frozenset(self.names) - frozenset(self.local_names)) as identities:
            if fields:
                local_ids = iter(svtypes.Queue[svtypes.LongInt]().unpack(identities)[0] if identities else ())
                self.local_ids = svtypes.Queue[svtypes.LongInt]().pack(
                    [-1 if name in fields else next(local_ids) for name in self.auxiliary_names])
            else:
                self.local_ids = identities
            try:
                yield self
            finally:
                self.local_ids = None

    def __call__(self, request):
        from ._ref_continuation import RefOperation

        if self.local_ids is None:
            raise SVXInheritanceError(f'{self.method_id}: mixed original/local Ref slots are not prepared')
        if any(self.field_keys):
            identities = dict(zip(self.auxiliary_names, svtypes.Queue[svtypes.LongInt]().unpack(self.local_ids)[0]))
            # Already-selected native roots need no slot ID. The field binder
            # skips these positive markers and retains their real ref actuals.
            request = (svtypes.String().pack(self.method_id) + svtypes.Bit[64]().pack(self.receiver_id or 0)
                       + svtypes.Queue[svtypes.LongInt]().pack([identities.get(name, 1) for name in self.names])
                       + _field_selectors_wire(self.field_keys, self.field_paths) + request)
        return self.frame._exchange(RefOperation(
            self.slot, None, svtypes.FieldPath(), '_svx__invoke', self.prefix + self.local_ids + request))


def _field_selectors_wire(keys, paths, roots=()):
    roots = roots or (None,) * len(keys)
    return (svtypes.Queue[svtypes.Bit[64]]().pack([key.object_id if key else 0 for key in keys])
            + svtypes.Queue[svtypes.String]().pack([key.field_id if key else root or ''
                                                   for key, root in zip(keys, roots)])
            + svtypes.Queue[svtypes.Queue[svtypes.Bit[8]]]().pack([
                list(_field_operation_wire(_path_wire(path), 'read', None)) if key or root else []
                for key, root, path in zip(keys, roots, paths)]))


@dataclass
class _LeaseCall:
    frame: object
    identity: int | None
    method_id: str
    receiver_id: int | None
    names: tuple[str, ...]
    held_names: frozenset[str]
    ref_ids: tuple[int, ...] = ()
    field_keys: tuple[FieldStorageKey | None, ...] = ()
    field_paths: tuple = ()
    function: bool = False
    root_keys: tuple[str | None, ...] = ()

    def __call__(self, request):
        from ._ref_continuation import RefOperation

        if not self.ref_ids and self.held_names != frozenset(self.names):
            raise SVXInheritanceError(f'{self.method_id}: mixed captured/local Ref slots are not prepared')
        prefix = (svtypes.String().pack(self.method_id) + svtypes.Bit[64]().pack(self.receiver_id or 0)
                  + svtypes.Queue[svtypes.LongInt]().pack(self.ref_ids or (0,) * len(self.names)))
        if any(self.field_keys) or any(self.root_keys):
            roots = self.root_keys or (None,) * len(self.names)
            paths = self.field_paths or (svtypes.FieldPath(),) * len(self.names)
            prefix += _field_selectors_wire(self.field_keys, paths, roots)
        if self.identity is None:
            from . import _native
            if not self.function:
                from .callback_context import require_blocking_operations_allowed
                require_blocking_operations_allowed(f'SV task {self.method_id}')
            route_id = f'invoke_fields:{self.receiver_id}:{self.method_id}'
            return _native.inheritance_call_sv_static('svx://ref-slots', route_id, prefix + request,
                                                      function=self.function)
        return self.frame._exchange(RefOperation(self.frame._live_slot(self.identity), None, svtypes.FieldPath(),
                                                 '_svx__invoke', prefix + request))

    @contextmanager
    def bind(self, contract, values, prepare):
        if prepare is None:
            raise SVXInheritanceError(f'{self.method_id}: captured-slot Ref preparation is unavailable')
        prepare()
        fields = {name: key for name, key in zip(self.names, self.field_keys) if key is not None}
        roots = {name: root for name, root in zip(self.names, self.root_keys) if root is not None}
        with arguments(contract, self.method_id, values, lambda: None,
                       skip=self.held_names | fields.keys() | roots.keys()) as payload:
            slots = iter(svtypes.Queue[svtypes.LongInt]().unpack(payload)[0] if payload else ())
            self.ref_ids = tuple(0 if name in self.held_names else -1 if name in fields else
                                 -2 - self.frame.root_names.index(roots[name]) if name in roots else next(slots)
                                 for name in self.names)
            try:
                yield self
            finally:
                self.ref_ids = ()


def lease_route(contract, method_id, values, receiver_id):
    if not contract.ref_lease_calls:
        return None
    from ._ref_continuation import current_ref_frame

    frame = current_ref_frame()
    identity = None
    names, held_names, field_keys, field_paths, root_keys = [], set(), {}, {}, {}

    def root(name, key, path):
        if frame is None or key not in getattr(frame, 'root_names', ()):
            return False
        if not all(isinstance(segment, (svtypes.FieldMember, svtypes.FieldIndex, svtypes.FieldKey)) for segment in path):
            return False
        root_keys[name], field_paths[name] = key, path
        return True
    for name, direction, _ in contract.parameters:
        if direction not in {'ref', 'const ref'}:
            continue
        names.append(name)
        location = svtypes.external_storage_location(values[name])
        if location is None:
            continue
        if location.readonly and direction == 'ref':
            raise svtypes.ExternalStorageError(f'{method_id}.{name}: external Ref slot is read-only')
        if location.kind != 'borrow':
            if isinstance(location.storage, SVXFieldStorage):
                selected = location.descriptor
                for segment in location.path:
                    if not isinstance(selected.codec, (svtypes.SvStruct, svtypes.Array)):
                        return None
                    selected = selected.resolve_path(svtypes.FieldPath((segment,)))
                if not all(isinstance(segment, (svtypes.FieldMember, svtypes.FieldIndex)) for segment in location.path):
                    return None
                location.storage._check_borrow_access(location.key)
                field_keys[name] = location.key
                field_paths[name] = location.path
                continue
            if location.storage is frame:
                if not root(name, location.key, location.path):
                    return None
            continue
        storage, token = location.storage, location.token
        if storage is frame and token in frame._borrows:
            key, _, path = frame._borrow_location(token)
            if not root(name, key, path):
                return None
            continue
        if isinstance(storage, SVXFieldStorage):
            borrowed = storage._field_borrow(token)
            if borrowed is None:
                if token not in storage._borrows:
                    return None
                key, _, path = storage._borrow_location(token)
                storage._check_borrow_access(key)
                field_keys[name] = key
                field_paths[name] = path
                continue
            if borrowed.frame is not frame:
                return None
            storage, token = borrowed.frame, borrowed.token
        if storage is not frame or token not in frame._live_borrows:
            return None
        lease = frame._live_borrow(token)
        if lease.readonly and direction == 'ref':
            raise svtypes.ExternalStorageError(f'{method_id}.{name}: captured Ref slot is read-only')
        if identity is not None and identity != lease.identity:
            return None
        identity = lease.identity
        held_names.add(name)
    if identity is None and not field_keys:
        if not root_keys:
            return None
    if identity is None and frame is not None and frame._live_borrows:
        # A preceding Input actual may own the current SV holding activation.
        # It need not also be a Ref actual of the native call.
        identity = next(iter(frame._live_borrows.values())).lease.identity
    if root_keys and identity is None:
        return None
    return _LeaseCall(frame, identity, method_id, receiver_id, tuple(names), frozenset(held_names),
                      field_keys=tuple(field_keys.get(name) for name in names),
                      field_paths=tuple(field_paths.get(name, svtypes.FieldPath()) for name in names),
                      function=contract.timing == 'function',
                      root_keys=tuple(root_keys.get(name) for name in names))


@contextmanager
def arguments(contract, method_id, values, prepare, *, skip=frozenset()):
    refs = [(name, spec) for name, direction, spec in contract.parameters
            if direction in {'ref', 'const ref'} and name not in skip]
    if not refs:
        yield b''
        return
    if prepare is None:
        raise SVXInheritanceError(f'{method_id}: native Ref preparation is unavailable')
    from .inheritance import _svtypes_codec
    prepare()
    identities = []
    with ExitStack() as stack:
        for name, spec in refs:
            codec = _svtypes_codec(spec)

            def allocate(initial, identity, codec=codec, name=name):
                data = _control('allocate:' + method_id + '.' + name, _encode(codec, initial))
                key, consumed = svtypes.LongInt().unpack(data)
                if consumed != len(data) or key <= 0:
                    raise SVXInheritanceError(f'{method_id}.{name}: invalid native Ref slot identity')
                return _SlotStorage(), key, lambda: _control('release', svtypes.LongInt().pack(key))

            view = stack.enter_context(svtypes.relocated_slot(values[name], allocate))
            identities.append(svtypes.external_storage_location(view).key)
        yield svtypes.Queue[svtypes.LongInt]().pack(identities)
