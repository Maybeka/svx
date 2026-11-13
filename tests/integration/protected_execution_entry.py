import gc
import weakref

import svx
from svx._ref_continuation import current_ref_frame
from tests.integration.ref_assertions import assert_no_other_ref_frames

events = []
references = []


class Sentinel:
    pass


def immediate():
    pass


def leaf(label):
    held = Sentinel()
    references.append(weakref.ref(held))
    try:
        events.append(label + '-start')
        svx.delay(100)
        events.append(label + '-unexpected-return')
    finally:
        events.append(label + '-finally')


def nested():
    try:
        def grandchild():
            leaf('grandchild')
        group = svx.fork_join_none((grandchild,))
        leaf('child')
    finally:
        events.append('nested-finally')


@svx.export(name='protected-execution.detached')
def detached():
    references.append(weakref.ref(current_ref_frame()))
    try:
        group = svx.fork_join_none((nested,))
        svx.delay(100)
    finally:
        events.append('detached-finally')
        svx.display('PROTECTED_DETACHED_FINALLY')


@svx.export(name='protected-execution.joined')
def joined():
    references.append(weakref.ref(current_ref_frame()))
    try:
        group = svx.fork_join((nested,))
    finally:
        events.append('joined-finally')
        svx.display('PROTECTED_JOINED_FINALLY')


@svx.export(name='protected-execution.survivor')
def survivor():
    svx.delay(3)
    events.append('survivor')


@svx.export(name='protected-execution.check')
def check():
    assert events.count('child-finally') == 2, events
    assert events.count('grandchild-finally') == 2, events
    assert events.count('nested-finally') == 2, events
    assert events.count('detached-finally') == 1, events
    assert events.count('joined-finally') == 1, events
    assert events.count('survivor') == 1, events
    for item in events:
        assert 'unexpected-return' not in item, events
    group = svx.fork_join((immediate,))
    del group
    gc.collect()
    for reference in references:
        assert reference() is None
    assert_no_other_ref_frames()


@svx.export(name='protected-execution.normal-detach')
def normal_detach():
    def child():
        svx.delay(1)
        events.append('normal-child')
    group = svx.fork_join_none((child,))


@svx.export(name='protected-execution.check-normal')
def check_normal():
    assert events.count('normal-child') == 1, events
