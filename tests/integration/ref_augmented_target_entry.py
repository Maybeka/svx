import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)
from svx_mirror.ref_augmented_target_pkg import Driver
from tests.integration.ref_assertions import assert_no_other_ref_frames

_driver = None


class PythonDriver(Driver):
    def update(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]],
               target_kind: svtypes.Int) -> svx.Task:
        if target_kind.value == 0:
            words[self.index_once()].value += self.insert_rhs()
            assert words.value == [88, 10, 21, 30]
        else:
            words.value[self.index_once()] += self.insert_rhs()
            assert words.value == [88, 21, 20, 30]


@svx.export(name='ref-augmented-target.prepare')
def prepare():
    global _driver
    _driver = PythonDriver()
    svx.publish_object('ref-augmented-target-driver', _driver)


@svx.export(name='ref-augmented-target.check')
def check():
    from svx import _ref_dispatch

    assert_no_other_ref_frames()
