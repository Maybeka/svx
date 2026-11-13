"""Explicit process-wide consent for references into movable SV containers."""

import svtypes


_dynamic_element_refs_enabled = False


def enable_dynamic_element_refs(*, assume_stable: bool):
    """Allow SV-backed dynamic element Ref after accepting path stability.

    Call during Python setup, before using element Ref. For every outstanding
    element reference, all SV/Python processes must keep its containing path
    stable: no removal, reindexing, resizing or replacement of that path.
    SVX cannot reliably detect violations performed by arbitrary SV code.
    This permission lasts until the interpreter exits; it is not validation.
    """
    if assume_stable is not True:
        raise ValueError('enable_dynamic_element_refs requires assume_stable=True; '
                         'all SV/Python processes must keep referenced element paths stable')
    global _dynamic_element_refs_enabled
    _dynamic_element_refs_enabled = True


def require_element_ref(descriptor, path, *, where, allow_temporary=False):
    if _dynamic_element_refs_enabled:
        return
    if allow_temporary:
        if svtypes.current_borrow_purpose() == svtypes.BorrowPurpose.OPERATION:
            return
    selected = descriptor
    for position, segment in enumerate(path):
        if isinstance(selected.codec, (svtypes.DynArray, svtypes.AssocArray)):
            raise svtypes.ExternalStorageError(
                f'{where}, path {path!r}, segment {position} ({type(selected.codec).__name__}): '
                'SV-backed dynamic-element Ref is disabled by default. Call '
                'svx.enable_dynamic_element_refs(assume_stable=True) during setup only if '
                'all SV/Python processes keep the referenced element path stable until '
                'every forwarded Ref returns; structural changes cannot be reliably detected.')
        selected = selected.resolve_path(svtypes.FieldPath((segment,)))


def require_argument_refs(contract, method_id, values):
    if _dynamic_element_refs_enabled:
        return
    for name, direction, _ in contract.parameters:
        if direction not in {'ref', 'const ref'}:
            continue
        location = svtypes.external_storage_location(values[name])
        if location is not None and location.kind == 'field':
            require_element_ref(location.descriptor, location.path, where=f'{method_id}.{name}')
        elif location is not None and location.kind == 'borrow':
            validate = getattr(location.storage, 'validate_ref_borrow', None)
            if validate is not None:
                validate(location.token)
