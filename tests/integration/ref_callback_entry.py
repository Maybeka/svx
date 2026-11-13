"""Low-level native frame qualification before generated Ref is enabled."""
import svtypes
import svx
from contextvars import ContextVar
from svx import _native, inheritance

_callback_context = ContextVar('ref_callback_isolation', default='clean')


class Driver:
    def update(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int]):
        first.value = 9
        assert second.value == 9
        second.value += 1
        assert first.value == 10

    def timed(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int]):
        assert _callback_context.get() == 'clean', 'independent Ref callbacks shared a context'
        token = _callback_context.set('active-timed-callback')
        try:
            first.value = 9
            svx.delay(2)
            assert _callback_context.get() == 'active-timed-callback'
            assert second.value == 41
            second.value = 42
        finally:
            _callback_context.reset(token)

    def const_read(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int]):
        second.value = first.value + 1

    def function_delay(self, first: svtypes.Ref[svtypes.Int], second: svtypes.Ref[svtypes.Int]):
        try:
            svx.delay(1)
        except svx.SVXContextError:
            first.value = 77
        else:
            raise AssertionError('function callback delay was not rejected')


@svx.export(name='ref_callback.prepare')
def prepare():
    from ref_callback_contract import CONTRACT

    inheritance.register_contract(CONTRACT)
    _native.inheritance_bind(900, Driver())


@svx.export(name='ref_callback.context_owner')
def context_owner():
    token = _callback_context.set('ordinary-python-entry')
    try:
        svx.delay(4)
        assert _callback_context.get() == 'ordinary-python-entry'
    finally:
        _callback_context.reset(token)
