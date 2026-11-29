import os
from unittest.mock import patch

import svtypes
import svx
from svx import inheritance
from svx_mirror.alias_commit_pkg import Driver


class Override(Driver):
    def mixed(self, live: svtypes.Ref[svtypes.Int], deferred: svtypes.Inout[svtypes.Int]):
        live.value = 21
        assert deferred.value in (10, 12)
        deferred.value = 31
        assert live.value == 21
        assert self.peek() == 21
        if os.environ['MODE'].startswith('error'):
            raise RuntimeError('alias failure after writes')
        if os.environ['MODE'].startswith('wire'):
            arm_corruption()

    def outputs(self, first: svtypes.Output[svtypes.Int], last: svtypes.Output[svtypes.Int]):
        last.value = 42
        first.value = 41
        assert self.peek() == 10
        if os.environ['MODE'].startswith('error'):
            raise RuntimeError('alias failure after writes')
        if os.environ['MODE'].startswith('wire'):
            arm_corruption()


@svx.export(name='alias.prepare')
def prepare():
    svx.publish_object('alias.driver', Override())


@svx.export(name='alias.outbound')
def outbound():
    driver = Driver()
    live = svtypes.Int(10)
    other = svtypes.Int(12)
    driver.mixed(live, live)
    assert live.value == 31
    live.value = 10
    driver.mixed(live, other)
    assert (live.value, other.value) == (21, 31)
    driver.outputs(live, live)
    assert live.value == 42
    driver.outputs(live, other)
    assert (live.value, other.value) == (41, 42)
    for kind in ('mixed', 'outputs'):
        for shared in (True, False):
            live.value = 10
            other.value = 12
            with patch.object(inheritance, '_unpack_call_record', corrupt_response):
                try:
                    if kind == 'mixed':
                        driver.mixed(live, live if shared else other)
                    else:
                        driver.outputs(live, live if shared else other)
                except inheritance.SVXInheritanceError as error:
                    assert 'trailing bytes' in str(error)
                else:
                    raise AssertionError('corruption unexpectedly accepted')
            assert (live.value, other.value) == (21 if kind == 'mixed' else 10, 12)
    svx.display('OUTBOUND_PASS')


_unpack = inheritance._unpack_call_record
_pack = inheritance._pack_call_record


def arm_corruption():
    inheritance._pack_call_record = corrupt_next_pack


def corrupt_next_pack(schema, record):
    inheritance._pack_call_record = _pack
    return _pack(schema, record) + b'x'


def corrupt_response(schema, payload):
    return _unpack(schema, payload + b'x')
