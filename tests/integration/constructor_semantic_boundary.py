"""Controls for the SV-owned C -> Python B -> SV A constructor."""

import os

import svx
from tests.integration.natural_constructor_bridge import B


def setup():
    mode = os.environ['SVX_TEST_CTOR_BOUNDARY']
    assert mode in {'local', 'omit', 'delay', 'delay_after'}
    svx.set_exception_policy(svx.REPORT)
    original = B.__init__

    def attempt_delay():
        try:
            svx.delay(1, 'ns')
        except BaseException:
            print('CTOR_ILLEGAL_WAIT_CAUGHT', flush=True)

    def initialize(self, *args, **kwargs):
        if mode == 'omit':
            return
        if mode == 'local':
            try:
                int('not a number')
            except ValueError:
                print('CTOR_LOCAL_EXCEPTION_HANDLED', flush=True)
        if mode == 'delay':
            attempt_delay()
        original(self, *args, **kwargs)
        if mode == 'delay_after':
            attempt_delay()

    B.__init__ = initialize


setup()
