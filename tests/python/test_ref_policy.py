from types import SimpleNamespace

import pytest
import svtypes
import svx

from svx import ref_policy
from svx._ref_continuation import RefFrame, RefOperation, RefResult


@pytest.fixture(autouse=True)
def default_policy(monkeypatch):
    monkeypatch.setattr(ref_policy, '_dynamic_element_refs_enabled', False)


@pytest.mark.parametrize('codec,path', [
    (svtypes.Queue[svtypes.Int](), svtypes.FieldPath().index(0)),
    (svtypes.DynArray[svtypes.Int](), svtypes.FieldPath().index(0)),
    (svtypes.AssocArray[svtypes.String, svtypes.Int](), svtypes.FieldPath().key(svtypes.String(), 'key')),
    (svtypes.Array[svtypes.Queue[svtypes.Int], 2](), svtypes.FieldPath().index(0).index(1)),
    (svtypes.Queue[svtypes.Array[svtypes.Int, 2]](), svtypes.FieldPath().index(0).index(1)),
])
@pytest.mark.parametrize('readonly', [False, True])
def test_dynamic_element_ref_rejected_before_any_sv_acquisition(codec, path, readonly):
    descriptor = svtypes.FieldDescriptor(codec)

    def callback(slots):
        frame.acquire_borrow('words', descriptor, path)

    frame = RefFrame(callback, {'words': (codec, readonly)}, live_borrows=True)
    with pytest.raises(svtypes.ExternalStorageError) as caught:
        frame.advance()
    message = str(caught.value)
    assert 'words' in message and 'path' in message and 'segment' in message
    assert 'disabled by default' in message and 'assume_stable=True' in message
    assert 'cannot be reliably detected' in message
    assert frame.closed and not frame._live_borrows


def test_foreign_field_default_rejection_contains_owner_and_field_before_transport(monkeypatch):
    from svx.field_storage import SVXFieldStorage, FieldStorageKey
    storage = SVXFieldStorage(lambda *args, **kwargs: pytest.fail('transport ran before policy check'))
    monkeypatch.setattr(storage, '_check_borrow_access', lambda key: None)
    key = FieldStorageKey(91, 'sv://policy/Owner.words')
    with pytest.raises(svtypes.ExternalStorageError) as caught:
        storage.acquire_borrow(key, svtypes.FieldDescriptor(svtypes.Queue[svtypes.Int]()),
                               svtypes.FieldPath().index(0))
    assert '91' in str(caught.value) and 'Owner.words' in str(caught.value)


@pytest.mark.parametrize('codec,path', [
    (svtypes.Int(), svtypes.FieldPath()),
    (svtypes.Array[svtypes.Int, 2](), svtypes.FieldPath().index(0)),
    (svtypes.Queue[svtypes.Int](), svtypes.FieldPath()),
    (svtypes.DynArray[svtypes.Int](), svtypes.FieldPath()),
    (svtypes.AssocArray[svtypes.String, svtypes.Int](), svtypes.FieldPath()),
])
def test_default_policy_keeps_fixed_elements_and_whole_container_refs(codec, path):
    def callback(slots):
        token = frame.acquire_borrow('value', svtypes.FieldDescriptor(codec), path)
        frame.release_borrow(token)

    frame = RefFrame(callback, {'value': (codec, False)}, live_borrows=True)
    assert isinstance(frame.advance(), RefResult)


@pytest.mark.parametrize('acknowledgement', [False, None, 0, 1, 'True', 'assume_stable'])
def test_permission_requires_literal_true(acknowledgement):
    with pytest.raises(ValueError, match='requires assume_stable=True'):
        svx.enable_dynamic_element_refs(assume_stable=acknowledgement)
    assert ref_policy._dynamic_element_refs_enabled is False


def test_permission_cannot_be_enabled_without_the_acknowledgement():
    with pytest.raises(TypeError, match='assume_stable'):
        svx.enable_dynamic_element_refs()
    assert not ref_policy._dynamic_element_refs_enabled


def test_fresh_import_does_not_enable_dynamic_element_refs():
    import subprocess
    import sys
    result = subprocess.run([sys.executable, '-c', 'import svx; from svx import ref_policy; '
                             'assert ref_policy._dynamic_element_refs_enabled is False'],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_explicit_permission_reaches_existing_native_capture():
    import struct
    codec = svtypes.Queue[svtypes.Int]()
    svx.enable_dynamic_element_refs(assume_stable=True)

    def callback(slots):
        token = frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(0))
        frame.release_borrow(token)

    frame = RefFrame(callback, {'words': (codec, False)}, live_borrows=True)
    step = frame.advance()
    assert isinstance(step, RefOperation) and step.operation == '_svx__borrow'
    step = frame.advance(struct.pack('<Q', 1))
    assert step.operation == '_svx__release'
    assert isinstance(frame.advance(b''), RefResult)


def test_temporary_value_access_does_not_authorize_a_ref_or_its_child(monkeypatch):
    import struct
    codec = svtypes.Queue[svtypes.Array[svtypes.Int, 2]]()

    def callback(slots):
        with monkeypatch.context() as purpose:
            purpose.setattr(svtypes, 'current_borrow_purpose', lambda: svtypes.BorrowPurpose.OPERATION)
            parent = frame.acquire_borrow('rows', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(0))
            child = frame.acquire_borrow_child(parent, svtypes.FieldPath().index(1))
            for token in (parent, child):
                with pytest.raises(svtypes.ExternalStorageError, match='disabled by default'):
                    frame.validate_ref_borrow(token)
            frame.release_borrow(child)
            frame.release_borrow(parent)

    frame = RefFrame(callback, {'rows': (codec, False)}, live_borrows=True)
    assert frame.advance().operation == '_svx__borrow'
    assert frame.advance(struct.pack('<Q', 1)).operation == '_svx__borrow'
    assert frame.advance(struct.pack('<Q', 2)).operation == '_svx__release'
    assert frame.advance(b'').operation == '_svx__release'
    assert isinstance(frame.advance(b''), RefResult)
    assert not frame._live_borrows


@pytest.mark.parametrize('direction', ['ref', 'const ref'])
def test_direct_external_path_cannot_bypass_policy_via_native_route(monkeypatch, direction):
    from svx.inheritance import _exchange_sv_call
    location = SimpleNamespace(kind='field', readonly=False, descriptor=svtypes.FieldDescriptor(svtypes.Queue[svtypes.Int]()),
                               path=svtypes.FieldPath().index(0))
    monkeypatch.setattr(svtypes, 'external_storage_location', lambda value: location)
    contract = SimpleNamespace(parameters=(('item', direction, {}),))
    with pytest.raises(svtypes.ExternalStorageError, match='sv://policy/Sink#edit.item'):
        _exchange_sv_call(contract, 'sv://policy/Sink#edit', {'item': object()}, {},
                          lambda payload: pytest.fail('native call bypassed default policy'))


@pytest.mark.parametrize('consent', [False, True])
@pytest.mark.parametrize('source', ['sv://policy/Source#caller', None])
def test_const_forward_uses_host_fatal_only_for_real_sv_binding(monkeypatch, consent, source):
    from svx import _native

    calls = []
    monkeypatch.setattr(ref_policy, '_dynamic_element_refs_enabled', consent)
    monkeypatch.setattr(_native, 'reject_const_ref_write', lambda *args: calls.append(args))
    target = 'sv://policy/Sink#read'

    def callback(slots):
        for direction in ('const ref', 'ref'):
            contract = SimpleNamespace(parameters=(('dst', direction, {}),))
            if direction == 'ref':
                with pytest.raises(svtypes.ExternalStorageError, match='read-only'):
                    ref_policy.require_argument_refs(contract, target, {'dst': slots['src']})
            else:
                ref_policy.require_argument_refs(contract, target, {'dst': slots['src']})

    frame = RefFrame(callback, {'src': (svtypes.Int(), True)}, method_id=source)
    try:
        assert frame.advance() == RefResult(None)
    finally:
        frame.close()
    assert calls == ([(source + '.src', target + '.dst')] if source else [])
