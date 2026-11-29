"""Native entry points for synchronous SV-owned ref callback frames."""

import json

from ._ref_continuation import RefCalls
from .errors import SVXInheritanceError


_calls = RefCalls()
_EXPORT_PREFIX = '_svx__export:'


def start(object_id, method_id, payload, function_context=False, protect_native=False):
    identity = _start(object_id, method_id, payload, function_context)
    _calls._frames[identity].protect_native = protect_native and not function_context
    return identity


def start_child(target):
    """Start an actual fork branch; its callable has no SV formals to bind."""
    from .runtime import codec_session

    def invoke(_bindings):
        target()
        return b''

    identity = _calls.start(invoke, {}, session=codec_session(), owner_fields=True)
    _calls._frames[identity].protect_native = True
    return identity


def _start(object_id, method_id, payload, function_context=False):
    from . import inheritance as bridge
    from .runtime import codec_session

    if method_id.startswith(_EXPORT_PREFIX):
        if object_id != 0 or function_context or payload:
            raise SVXInheritanceError('SVX export frame requires an empty task request')
        from . import _registry
        import svtypes

        target = _registry.resolve(method_id.removeprefix(_EXPORT_PREFIX))

        def invoke_export(bindings):
            with svtypes.checked_library_sources(*bridge._checked_bridge_sources(None)):
                svtypes.run_with_variable_calls(target)
            return b''

        return _calls.start(invoke_export, {}, session=codec_session(), owner_fields=True)

    contract_id = method_id
    if contract_id.startswith(bridge._PYTHON_CALLBACK_METHOD_PREFIX):
        route = json.loads(contract_id.removeprefix(bridge._PYTHON_CALLBACK_METHOD_PREFIX))
        contract_id = route['method']
    for prefix in (bridge._PYTHON_STATIC_METHOD_PREFIX, bridge._PYTHON_BASE_METHOD_PREFIX):
        if contract_id.startswith(prefix):
            contract_id = contract_id.removeprefix(prefix)
    contract = bridge._method_contracts.get(contract_id)
    if contract is None:
        raise SVXInheritanceError(f'no generated SvTypes contract registered for {contract_id}')
    root_contract = bridge._method_contracts.get(method_id, contract)
    slots = {
        name: (bridge._svtypes_codec(spec), direction == 'const ref')
        for name, direction, spec in contract.parameters
        if direction in {'ref', 'const ref'}
    }
    field_frame = (not function_context and contract.timing == 'task'
                   or function_context and contract.ref_function_borrows)
    if not slots and not field_frame:
        raise SVXInheritanceError(f'ref callback {contract_id} has no ref parameters')

    def invoke(bindings):
        if function_context:
            from .callback_context import blocking_operations_disallowed

            with blocking_operations_disallowed(f'executing SV function callback {method_id}', allow_detach=True):
                return bridge._dispatch_python_call(object_id, method_id, payload,
                                                    ref_bindings=bindings if slots else None, checked_body=True)
        if slots:
            return bridge._dispatch_python_call(object_id, method_id, payload, ref_bindings=bindings)
        return bridge._dispatch_python_call(object_id, method_id, payload, checked_body=True)

    identity = _calls.start(invoke, slots, session=codec_session(), method_id=contract_id,
                            live_borrows=(contract.ref_task_borrows and not function_context
                                          or contract.ref_function_borrows and function_context),
                            owner_fields=not function_context or contract.ref_function_borrows)
    frame = _calls._frames[identity]
    frame.root_names = tuple(slots)
    if root_contract.ref_root_calls:
        frame.root_receiver_id = object_id
        frame.root_method_id = contract_id
        frame.root_method_ids = ((contract_id,) if root_contract.ref_root_self else ()) + root_contract.ref_native_methods
        frame.root_field_ids = root_contract.ref_native_fields
        frame.root_member_paths = root_contract.ref_native_paths
        frame.ref_receiver_calls = root_contract.ref_receiver_calls
    return identity


def advance(identity, reply=None, error=None):
    if error:
        from .errors import SVXCancellationError
        reply = (SVXCancellationError('SVX execution cancelled') if error.startswith('SVX1|cancelled|')
                 else RuntimeError(error))
    return _calls.advance(identity, reply)


def execute_native(identity):
    _calls._frames[identity].execute_native()


def close(identity):
    _calls.close(identity)
