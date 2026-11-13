"""Stable borrow tokens for non-moving, declaration-owned SV slots."""

import svtypes


class FixedSlotBorrows:
    """Reuse a backend's typed reads/writes, never resolve a movable element.

    The backend owns `_closed` and `_borrows`, and validates acquisition through
    `_check_borrow_access`. Its root must retain the same declaration identity
    until close: a live ref activation or a registered object's field.
    """

    def acquire_borrow(self, key, descriptor, path):
        self._check_borrow_access(key)
        label = self._borrow_label(key)
        selected = descriptor
        for position, segment in enumerate(path):
            codec = selected.codec
            if isinstance(codec, (svtypes.DynArray, svtypes.AssocArray)):
                raise svtypes.ExternalStorageError(
                    f'{label}, path segment {position}: '
                    'dynamic-container elements require a live SV element binding; '
                    'an index/key path cannot preserve their identity')
            if not isinstance(codec, (svtypes.SvStruct, svtypes.Array)):
                raise svtypes.ExternalStorageError(
                    f'{label}, path segment {position}: '
                    'stable path borrowing requires fixed struct/array storage')
            if isinstance(codec, svtypes.Array) and isinstance(segment, svtypes.FieldIndex):
                if segment.index >= len(codec):
                    raise IndexError(f'{label}: fixed array index {segment.index} is out of range')
            selected = selected.resolve_path(svtypes.FieldPath((segment,)))
        token = object()
        self._borrows[token] = key, descriptor, path
        return token

    def _acquire_stable_path_borrow(self, key, descriptor, path):
        from .ref_policy import require_element_ref

        self._check_borrow_access(key)
        require_element_ref(descriptor, path, where=self._borrow_label(key))
        descriptor.resolve_path(path)
        token = object()
        self._borrows[token] = key, descriptor, path
        return token

    def _borrow_location(self, token):
        if self._closed or token not in self._borrows:
            raise svtypes.ExternalStorageClosedError('SVX fixed-slot borrow is closed')
        return self._borrows[token]

    def acquire_borrow_child(self, token, path):
        return self.acquire_borrow(*self._borrow_path(token, path))

    def _borrow_path(self, token, path):
        key, descriptor, parent = self._borrow_location(token)
        return key, descriptor, svtypes.FieldPath((*parent.segments, *path.segments))

    def read_borrow_path(self, token, path):
        return self.read(*self._borrow_path(token, path))

    def write_borrow_path(self, token, path, operation, payload):
        return self.write(*self._borrow_path(token, path), operation, payload)

    def read_borrow(self, token):
        return self.read(*self._borrow_location(token))

    def write_borrow(self, token, payload):
        self.write(*self._borrow_location(token), svtypes.FieldOperation.SET, payload)

    def release_borrow(self, token):
        if self._closed:
            return
        self._borrow_location(token)
        del self._borrows[token]
