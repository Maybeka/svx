import struct

import pytest
import svtypes

from svx._ref_continuation import RefCalls, RefFrame, RefOperation, RefResult
from svx.errors import SVXInheritanceError

pytestmark = pytest.mark.usefixtures('dynamic_element_refs')


@pytest.mark.parametrize('order', ['forward', 'reverse', 'interleaved'])
def test_many_aliases_share_one_lease_and_release_only_the_last_user(order, monkeypatch):
    codec = svtypes.Queue[svtypes.Int]()
    descriptor = svtypes.FieldDescriptor(codec)
    path = svtypes.FieldPath().index(0)

    def work(slots):
        with monkeypatch.context() as purpose:
            purpose.setattr(svtypes, 'current_borrow_purpose', lambda: svtypes.BorrowPurpose.EXPLICIT)
            tokens = [frame.acquire_borrow('words', descriptor, path) for _ in range(128)]
        lease = frame._live_borrow(tokens[0])
        assert lease.users == len(tokens)
        assert all(frame._live_borrow(token) is lease for token in tokens)
        if order == 'reverse':
            tokens.reverse()
        elif order == 'interleaved':
            tokens = tokens[::2] + tokens[1::2]
        for remaining, token in zip(range(128, 0, -1), tokens):
            assert lease.users == remaining
            frame.release_borrow(token)
        assert lease.users == 0
        assert not frame._live_borrows

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    try:
        assert frame.advance().operation == '_svx__borrow'
        step = frame.advance(struct.pack('<Q', 101))
        assert step.operation == '_svx__release' and step.slot == '_svx__lease:101'
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()


def test_failed_last_release_preserves_lease_for_retry():
    codec = svtypes.Queue[svtypes.Int]()

    def work(slots):
        token = frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(0))
        lease = frame._live_borrow(token)
        with pytest.raises(SVXInheritanceError, match='unexpected payload'):
            frame.release_borrow(token)
        assert lease.users == 1 and frame._live_borrow(token) is lease
        frame.release_borrow(token)
        assert lease.users == 0 and not frame._live_borrows

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    try:
        assert frame.advance().operation == '_svx__borrow'
        assert frame.advance(struct.pack('<Q', 101)).operation == '_svx__release'
        assert frame.advance(b'invalid').operation == '_svx__release'
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()


def test_close_retires_all_alias_bookkeeping_before_worker_finally(monkeypatch):
    codec = svtypes.Queue[svtypes.Int]()
    finalizers = []

    def work(slots):
        with monkeypatch.context() as purpose:
            purpose.setattr(svtypes, 'current_borrow_purpose', lambda: svtypes.BorrowPurpose.EXPLICIT)
            tokens = [frame.acquire_borrow('words', svtypes.FieldDescriptor(codec),
                                           svtypes.FieldPath().index(0)) for _ in range(32)]
        try:
            frame.read_borrow(tokens[0])
        finally:
            assert frame.closed and not frame._live_borrows
            for token in tokens:
                frame.release_borrow(token)
            finalizers.append('closed')

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    assert frame.advance().operation == '_svx__borrow'
    assert frame.advance(struct.pack('<Q', 101)).operation == 'read'
    frame.close()
    assert finalizers == ['closed'] and not frame._worker.is_alive()


def test_independent_ref_actual_uses_stable_root_path_without_second_capture(monkeypatch):

    codec = svtypes.Queue[svtypes.Int]()
    descriptor = svtypes.FieldDescriptor(codec)
    first_path = svtypes.FieldPath().index(0)
    second_path = svtypes.FieldPath().index(1)

    def work(slots):
        with monkeypatch.context() as purpose:
            purpose.setattr(svtypes, 'current_borrow_purpose', lambda: svtypes.BorrowPurpose.REF)
            first = frame.acquire_borrow('words', descriptor, first_path)
            second = frame.acquire_borrow('words', descriptor, second_path)
        assert first in frame._live_borrows and second in frame._borrows
        assert frame.read_borrow(second) == svtypes.Int().pack(20)
        frame.write_borrow(second, svtypes.Int().pack(21))
        frame.release_borrow(second)
        frame.release_borrow(first)

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    try:
        assert frame.advance().operation == '_svx__borrow'
        step = frame.advance(struct.pack('<Q', 101))
        assert step.slot == 'words' and step.path == second_path and step.operation == 'read'
        step = frame.advance(svtypes.Int().pack(20))
        assert step.slot == 'words' and step.path == second_path
        assert step.operation is svtypes.FieldOperation.SET
        assert frame.advance(b'').operation == '_svx__release'
        assert frame.advance(b'') == RefResult(None)
        assert not frame._borrows and not frame._live_borrows
    finally:
        frame.close()


def test_independent_stable_path_ref_still_requires_explicit_permission(monkeypatch):
    from svx import ref_policy

    monkeypatch.setattr(ref_policy, '_dynamic_element_refs_enabled', False)
    codec = svtypes.Queue[svtypes.Int]()
    descriptor = svtypes.FieldDescriptor(codec)

    def work(slots):
        with monkeypatch.context() as purpose:
            purpose.setattr(svtypes, 'current_borrow_purpose', lambda: svtypes.BorrowPurpose.REF)
            with pytest.raises(svtypes.ExternalStorageError, match='disabled by default'):
                frame.acquire_borrow('words', descriptor, svtypes.FieldPath().index(0))

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    try:
        assert frame.advance() == RefResult(None)
        assert not frame._borrows and not frame._live_borrows
    finally:
        frame.close()


@pytest.mark.parametrize('checked_actual', [False, True])
def test_repeated_stable_element_borrows_share_until_last_alias_retires(checked_actual, monkeypatch):

    codec = svtypes.Queue[svtypes.Int]()
    path = svtypes.FieldPath().index(1)

    def work(slots):
        with monkeypatch.context() as purpose:
            purpose.setattr(svtypes, 'current_borrow_purpose', lambda:
                           svtypes.BorrowPurpose.REF if checked_actual else svtypes.BorrowPurpose.EXPLICIT)
            first = frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), path)
            second = frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), path)
        assert first is not second
        assert frame.read_borrow(first) == svtypes.Int().pack(20)
        frame.release_borrow(first)
        frame.write_borrow(second, svtypes.Int().pack(27))
        assert frame.read_borrow(second) == svtypes.Int().pack(27)
        frame.release_borrow(second)

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    try:
        step = frame.advance()
        assert step.operation == '_svx__borrow'
        step = frame.advance(struct.pack('<Q', 101))
        assert step.operation == 'read' and step.slot == '_svx__lease:101'
        step = frame.advance(svtypes.Int().pack(20))
        assert step.operation is svtypes.FieldOperation.SET
        assert step.payload == svtypes.Int().pack(27)
        step = frame.advance(b'')
        assert step.operation == 'read'
        step = frame.advance(svtypes.Int().pack(27))
        assert step.operation == '_svx__release'
        assert frame.advance(b'') == RefResult(None)
        assert not frame._live_borrows
    finally:
        frame.close()


@pytest.mark.parametrize('second_temporary', [False, True])
def test_temporary_value_access_is_never_reused_as_a_stable_ref_actual(second_temporary, monkeypatch):

    codec = svtypes.Queue[svtypes.Int]()
    descriptor = svtypes.FieldDescriptor(codec)
    path = svtypes.FieldPath().index(0)

    def work(slots):
        with monkeypatch.context() as purpose:
            purpose.setattr(svtypes, 'current_borrow_purpose', lambda: svtypes.BorrowPurpose.OPERATION)
            first = frame.acquire_borrow('words', descriptor, path)
        with monkeypatch.context() as purpose:
            purpose.setattr(svtypes, 'current_borrow_purpose', lambda:
                           svtypes.BorrowPurpose.OPERATION if second_temporary else svtypes.BorrowPurpose.EXPLICIT)
            second = frame.acquire_borrow('words', descriptor, path)
        frame.release_borrow(second)
        frame.release_borrow(first)

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    try:
        assert frame.advance().operation == '_svx__borrow'
        assert frame.advance(struct.pack('<Q', 101)).operation == '_svx__borrow'
        step = frame.advance(struct.pack('<Q', 102))
        assert step.operation == '_svx__release' and step.slot == '_svx__lease:102'
        step = frame.advance(b'')
        assert step.operation == '_svx__release' and step.slot == '_svx__lease:101'
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()


def test_dynamic_element_uses_live_token_until_helper_returns():
    operations = []
    actual = 20

    def increment(value: svtypes.Ref[svtypes.Int]):
        value.value += 3

    def work(words: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
        increment(words[1])

    frame = RefFrame(lambda slots: svtypes.run_checked(work, slots['words']),
                     {'words': (svtypes.Queue[svtypes.Int](), False)}, live_borrows=True)
    step = frame.advance()
    while isinstance(step, RefOperation):
        operations.append(step)
        if step.operation == '_svx__borrow':
            assert step.slot == 'words' and step.path == svtypes.FieldPath().index(1)
            assert step.encode()[5] == 7
            reply = struct.pack('<Q', 101)
        elif step.operation == '_svx__release':
            assert step.slot == '_svx__lease:101' and not len(step.path)
            assert step.encode()[5] == 8
            reply = b''
        elif step.slot == 'words':
            assert step.operation == 'read'
            reply = svtypes.Queue[svtypes.Int]().pack([10,20,30])
        else:
            assert step.slot == '_svx__lease:101' and not len(step.path)
            if step.operation == 'read':
                reply = svtypes.Int().pack(actual)
            else:
                assert step.operation is svtypes.FieldOperation.SET
                actual, consumed = svtypes.Int().unpack(step.payload)
                assert consumed == len(step.payload)
                reply = b''
        step = frame.advance(reply)
    assert isinstance(step, RefResult) and actual == 23
    assert operations[-1].operation == '_svx__release'
    assert not frame._live_borrows


def test_child_acquisition_is_relative_to_the_parent_token():
    codec = svtypes.Queue[svtypes.Array[svtypes.Int, 2]]()

    def work(slots):
        root = frame.acquire_borrow('rows', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(1))
        child = frame.acquire_borrow_child(root, svtypes.FieldPath().index(0))
        alias = frame.acquire_borrow_child(root, svtypes.FieldPath().index(0))
        assert child is not alias
        frame.release_borrow(child)
        frame.release_borrow(root)
        assert frame.read_borrow(alias) == svtypes.Int().pack(42)
        frame.release_borrow(alias)

    frame = RefFrame(work, {'rows': (codec, False)}, live_borrows=True)
    step = frame.advance()
    assert step.operation == '_svx__borrow' and step.slot == 'rows'
    step = frame.advance(struct.pack('<Q', 1))
    assert step.operation == '_svx__borrow' and step.slot == '_svx__lease:1'
    assert step.path == svtypes.FieldPath().index(0)
    step = frame.advance(struct.pack('<Q', 2))
    assert step.operation == '_svx__release' and step.slot == '_svx__lease:1'
    step = frame.advance(b'')
    assert step.operation == 'read' and step.slot == '_svx__lease:2'
    step = frame.advance(svtypes.Int().pack(42))
    assert step.operation == '_svx__release' and step.slot == '_svx__lease:2'
    assert isinstance(frame.advance(b''), RefResult)


@pytest.mark.parametrize('reply', [None, b'', b'bad', struct.pack('<Q', 0)])
def test_invalid_control_tokens_close_the_frame(reply):
    codec = svtypes.Queue[svtypes.Int]()

    def work(slots):
        frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(0))

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    assert frame.advance().operation == '_svx__borrow'
    with pytest.raises(SVXInheritanceError, match='control token'):
        frame.advance(reply)
    assert frame.closed and not frame._live_borrows


def test_cancel_does_not_send_a_release_to_an_already_cancelled_sv_frame():
    finalizers = []

    def helper(value: svtypes.Ref[svtypes.Int]):
        try:
            return value.value
        finally:
            finalizers.append('helper')

    def work(words: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
        return helper(words[0])

    frame = RefFrame(lambda slots: svtypes.run_checked(work, slots['words']),
                     {'words': (svtypes.Queue[svtypes.Int](), False)}, live_borrows=True)
    step = frame.advance()
    while step.operation != '_svx__borrow':
        step = frame.advance(svtypes.Queue[svtypes.Int]().pack([10]))
    assert frame.advance(struct.pack('<Q', 1)).slot == '_svx__lease:1'
    frame.close()
    assert finalizers == ['helper'] and not frame._live_borrows


def test_const_live_borrow_rejects_writes_before_exchange():
    codec = svtypes.Queue[svtypes.Int]()

    def work(slots):
        token = frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(0))
        try:
            frame.write_borrow(token, svtypes.Int().pack(9))
        finally:
            frame.release_borrow(token)

    frame = RefFrame(work, {'words': (codec, True)}, live_borrows=True)
    assert frame.advance().operation == '_svx__borrow'
    assert frame.advance(struct.pack('<Q', 1)).operation == '_svx__release'
    with pytest.raises(svtypes.ExternalStorageError, match='read-only'):
        frame.advance(b'')


def test_ref_calls_transports_control_requests_without_encoding_values_itself():
    calls = RefCalls()
    codec = svtypes.Queue[svtypes.Int]()

    def work(slots):
        # Framework-side protocol probe; user code uses checked Ref formals.
        with svtypes.borrow_element(slots['words'], 0):
            pass
        return b''

    identity = calls.start(work, {'words': (codec, False)}, live_borrows=True)
    done, slot, payload = calls.advance(identity)
    assert not done and slot == 'words' and payload[5] == 7
    done, slot, payload = calls.advance(identity, struct.pack('<Q', 55))
    assert not done and slot == '_svx__lease:55' and payload[5] == 8
    assert calls.advance(identity, b'') == (True, '', b'')


def test_duplicate_simultaneous_control_token_is_rejected():
    codec = svtypes.Queue[svtypes.Int]()

    def work(slots):
        descriptor = svtypes.FieldDescriptor(codec)
        frame.acquire_borrow('words', descriptor, svtypes.FieldPath().index(0))
        frame.acquire_borrow('words', descriptor, svtypes.FieldPath().index(1))

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    frame.advance()
    assert frame.advance(struct.pack('<Q', 1)).operation == '_svx__borrow'
    with pytest.raises(SVXInheritanceError, match='duplicate live control token'):
        frame.advance(struct.pack('<Q', 1))
    assert frame.closed and not frame._live_borrows


def test_release_error_is_not_silently_treated_as_success():
    codec = svtypes.Queue[svtypes.Int]()

    def work(slots):
        token = frame.acquire_borrow('words', svtypes.FieldDescriptor(codec), svtypes.FieldPath().index(0))
        frame.release_borrow(token)

    frame = RefFrame(work, {'words': (codec, False)}, live_borrows=True)
    frame.advance()
    assert frame.advance(struct.pack('<Q', 1)).operation == '_svx__release'
    with pytest.raises(SVXInheritanceError, match='release returned an unexpected payload'):
        frame.advance(b'not a release acknowledgement')
    assert frame.closed and not frame._live_borrows
