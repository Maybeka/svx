import threading

import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_nonintegral_pkg import Driver
from tests.integration.ref_assertions import assert_no_other_ref_frames


_driver = None


def modify(word: svtypes.Ref[svtypes.String], sample: svtypes.Ref[svtypes.Real],
           fixed: svtypes.Ref[svtypes.ShortReal], receiver):
    assert word.value == 'hello'
    assert sample.value == 1.5
    assert fixed.value == 2.25
    receiver.ready.value = 1
    svx.delay(1)
    assert word.value == 'updated'
    assert sample.value == 2.5
    word.value += '!'
    sample.value += 2.0
    fixed.value *= 2.0


class PythonDriver(Driver):
    def work(self, words: svtypes.Ref[svtypes.Queue[svtypes.String]],
             samples: svtypes.Ref[svtypes.DynArray[svtypes.Real]],
             fixeds: svtypes.Ref[svtypes.Array[svtypes.ShortReal, 2]]) -> svx.Task:
        modify(words[1], samples[1], fixeds[0], self)


@svx.export(name='nonintegral.prepare')
def prepare():
    global _driver
    _driver = PythonDriver()
    svx.publish_object('nonintegral-driver', _driver)


@svx.export(name='nonintegral.check')
def check():
    from svx import _ref_dispatch

    assert_no_other_ref_frames()
