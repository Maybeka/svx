def _native():
    import _svx_native
    from ._ref_continuation import native_frame_active

    if native_frame_active():
        return _RefNativeProxy(_svx_native)

    return _svx_native


class _RefNativeProxy:
    def __init__(self, module):
        self._module = module

    def __getattr__(self, name):
        function = getattr(self._module, name)
        if not callable(function):
            return function
        from ._ref_continuation import current_ref_frame, native_call

        def invoke(*args, **kwargs):
            frame = current_ref_frame()
            direct = frame is not None and frame.protect_native
            if direct and name == 'delay':
                return frame.delay(*args)
            if direct and name in {'fork_join', 'fork_join_any'}:
                return frame.fork_group(self._module.fork_join_none, *args, any_child=name == 'fork_join_any')
            if direct and name == 'group_await':
                return frame.wait_group(*args)
            # A ready mailbox put has no suspension. This also lets a child's
            # finally publish cleanup before cancellation retires its frame.
            if name == 'channel_put_payload' and native_call(
                    self._module.channel_try_put_payload, *args, **kwargs):
                return None
            if direct and name in {'channel_get_payload', 'channel_peek_payload', 'channel_put_payload'}:
                return frame.mailbox(name.removeprefix('channel_').removesuffix('_payload'), *args)
            blocking = name in {
                'delay', 'fork_join', 'fork_join_any',
                'group_await', 'channel_put_payload',
                'channel_get_payload', 'channel_peek_payload',
                'waveform_begin', 'waveform_command',
            }
            if name in {'inheritance_call_sv', 'inheritance_call_sv_static'}:
                blocking = not (args[3] if len(args) > 3 else kwargs.get('function', False))
                if direct and blocking:
                    return frame.invoke_sv_task(*args[:3])
            return native_call(function, *args, _svx_blocking=blocking, **kwargs)

        return invoke


def display(message: str) -> None:
    _native().display(str(message))


def simulator_info() -> tuple[str, str, tuple[str, ...]]:
    return _native().simulator_info()


def waveform_available() -> bool:
    return bool(_native().waveform_available())


def waveform_state() -> str:
    return _native().waveform_state()


def waveform_begin(path: str, scopes: tuple[tuple[str, int], ...]) -> None:
    _native().waveform_begin(path, scopes)


def waveform_command(operation: int, path: str, depth: int) -> None:
    _native().waveform_command(operation, path, depth)


def delay(duration: float, unit_code: int) -> None:
    _native().delay(float(duration), int(unit_code))


def check_simulation_wait(operation: str, reason: str) -> None:
    try:
        module = _native()
    except ModuleNotFoundError as error:
        if error.name == '_svx_native':  # Offline API checks do not own an SV frame.
            return
        raise
    module.check_simulation_wait(operation, reason)


def reject_const_ref_write(slot: str, writable_formal: str | None = None) -> None:
    try:
        module = _native()
    except ModuleNotFoundError as error:
        if error.name == '_svx_native':
            return  # Without a simulator the binding still raises its normal error.
        raise
    if writable_formal is None:
        module.reject_const_ref_write(slot)
    else:
        module.reject_const_ref_write(slot, writable_formal)


def fork_join(callables):
    return _native().fork_join(tuple(callables))


def fork_join_any(callables):
    return _native().fork_join_any(tuple(callables))


def fork_join_none(callables):
    return _native().fork_join_none(tuple(callables))


def group_status(capsule):
    return _native().group_status(capsule)


def group_await(capsule) -> None:
    _native().group_await(capsule)


def group_kill(capsule) -> None:
    module = _native()
    module.group_request_kill(capsule)
    module.group_await(capsule)


def set_exception_policy(policy: str) -> None:
    _native().set_exception_policy(policy)


def inheritance_bind(object_id: int, instance) -> None:
    _native().inheritance_bind(object_id, instance)


def inheritance_unbind(object_id: int) -> None:
    _native().inheritance_unbind(object_id)


def inheritance_get(object_id: int):
    return _native().inheritance_get(object_id)


def inheritance_close(object_id: int) -> None:
    _native().inheritance_close(object_id)


def inheritance_call_sv(object_id: int, method_id: str, request: bytes, *, function=False) -> bytes:
    return _native().inheritance_call_sv(object_id, method_id, request, function)


def inheritance_call_sv_static(class_id: str, method_id: str, request: bytes, *, function=False) -> bytes:
    return _native().inheritance_call_sv_static(class_id, method_id, request, function)


def inheritance_create_sv(class_id: str, request: bytes) -> int:
    return int(_native().inheritance_create_sv(class_id, request))


def inheritance_publish(name: str, object_id: int) -> None:
    _native().inheritance_publish(str(name), int(object_id))


def inheritance_stats() -> tuple[int, int]:
    count, nanoseconds = _native().inheritance_stats()
    return int(count), int(nanoseconds)


def inheritance_stats_reset() -> None:
    _native().inheritance_stats_reset()



def signal_declare(
    path: str,
    width: int,
    signed: bool,
    state_domain: str,
    unified_type_name: str,
    encoding_fingerprint: str,
    binary_format_version: int,
) -> None:
    _native().signal_declare(
        path,
        int(width),
        bool(signed),
        state_domain,
        unified_type_name,
        encoding_fingerprint,
        int(binary_format_version),
    )


def signal_read(path: str) -> bytes:
    return _native().signal_read(path)


def signal_subscribe(path: str) -> int:
    return _native().signal_subscribe(path)


def signal_subscription_read(subscription_id: int) -> bytes:
    return _native().signal_subscription_read(subscription_id)


def signal_unsubscribe(subscription_id: int) -> None:
    _native().signal_unsubscribe(subscription_id)


def signal_write(path: str, payload: bytes) -> None:
    _native().signal_write(path, payload)


def signal_force(path: str, payload: bytes) -> None:
    _native().signal_force(path, payload)


def signal_release(path: str) -> None:
    _native().signal_release(path)


def channel_put_payload(
    name: str,
    kind: str,
    type_name: str,
    content_type: str,
    unified_type_name: str,
    encoding_fingerprint: str,
    binary_format_version: int,
    data: bytes,
) -> None:
    _native().channel_put_payload(
        name,
        kind,
        type_name,
        content_type,
        unified_type_name,
        encoding_fingerprint,
        binary_format_version,
        data,
    )


def channel_get_payload(name: str):
    return _native().channel_get_payload(name)


def channel_peek_payload(name: str):
    return _native().channel_peek_payload(name)


def channel_try_put_payload(
    name: str,
    kind: str,
    type_name: str,
    content_type: str,
    unified_type_name: str,
    encoding_fingerprint: str,
    binary_format_version: int,
    data: bytes,
) -> bool:
    return bool(
        _native().channel_try_put_payload(
            name,
            kind,
            type_name,
            content_type,
            unified_type_name,
            encoding_fingerprint,
            binary_format_version,
            data,
        )
    )


def channel_try_get_payload(name: str):
    result = _native().channel_try_get_payload(name)
    if result is None:
        return None
    return result
