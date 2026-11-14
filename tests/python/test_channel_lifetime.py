import gc
import struct
import weakref
from dataclasses import replace

import pytest
import svtypes
import svx
from svx import runtime
from svx.channel import _pack_svtypes
from tests.integration.channel_type_matrix import MatrixValue, make_value, verify_value


@pytest.fixture
def sessions(monkeypatch):
    source = svtypes.CodecSession(origin=3, retain_objects=False)
    received = svtypes.CodecSession(retain_objects=False)
    monkeypatch.setattr(runtime, '_state', runtime.RuntimeState.READY)
    monkeypatch.setattr(runtime, '_codec_session', received)
    yield source, received
    source.close()
    received.close()


def supply(monkeypatch, value):
    payload = _pack_svtypes(value)
    for operation in ('get_payload', 'peek_payload', 'try_get_payload'):
        monkeypatch.setattr(svx.Channel, operation, lambda self: payload)
    return payload


@pytest.mark.parametrize('operation', ['get', 'peek', 'try_get'])
def test_live_channel_objects_keep_shared_identity(sessions, monkeypatch, operation):
    source, session = sessions
    sent = make_value(1, session=source)
    supply(monkeypatch, sent)
    channel = svx.channel('lifetime.graph')
    received = getattr(channel, operation)(MatrixValue)
    verify_value(received, 1)
    assert received.codec_session is session
    assert channel.get(MatrixValue) is received
    child = received.first.value
    assert child is received.shared_node.value and child.link.value is child
    reference, number = weakref.ref(child), child.svtypes_object_number
    del child
    gc.collect()
    assert reference() is session.get(number) is received.first.value


def test_channel_stream_reclaims_detached_children_without_manual_cleanup(sessions, monkeypatch):
    source, session = sessions
    channel = svx.mon_channel('lifetime.stream', MatrixValue)
    references = []
    for index in range(1, 101):
        sent = make_value(index, session=source)
        supply(monkeypatch, sent)
        received = channel.get()
        child = received.first.value
        references.extend((weakref.ref(received), weakref.ref(child)))
        received.first.value = None
        received.shared_node.value = None
        del sent, received, child
    gc.collect()
    assert all(reference() is None for reference in references)


def test_unreachable_graph_can_be_decoded_again_but_stale_reference_cannot(sessions, monkeypatch):
    source, session = sessions
    sent = make_value(1, session=source)
    payload = supply(monkeypatch, sent)
    channel = svx.channel('lifetime.redecode')
    received = channel.get(MatrixValue)
    number, reference = received.svtypes_object_number, weakref.ref(received)
    del received
    gc.collect()
    assert reference() is None and session.get(number) is None
    reference_only = replace(payload, data=b'\x02' + struct.pack('<Q', number))
    monkeypatch.setattr(svx.Channel, 'get_payload', lambda self: reference_only)
    with pytest.raises(svx.SVXChannelError, match='unresolved object reference'):
        channel.get(MatrixValue)
    monkeypatch.setattr(svx.Channel, 'get_payload', lambda self: payload)
    verify_value(channel.get(MatrixValue), 1)


def test_application_owned_registry_is_not_changed_by_channel_reclamation(sessions, monkeypatch):
    with_registry = svtypes.CodecSession()
    retained = make_value(1, session=with_registry)
    number, reference = retained.svtypes_object_number, weakref.ref(retained)
    supply(monkeypatch, retained)
    received = svx.channel('lifetime.separate').get(MatrixValue)
    received_ref = weakref.ref(received)
    del retained, received
    gc.collect()
    assert received_ref() is None
    assert reference() is with_registry.get(number)
    with_registry.close()
