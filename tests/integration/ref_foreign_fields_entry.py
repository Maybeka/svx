import weakref
import svtypes
import svx

owners = []
sink = None
target = None
source = None
markers = []
finished = []
completed = []


class Marker:
    pass


@svx.sv_mirror('sv://ref_foreign_fields_pkg/Source')
class Source(svx.SVMirror):
    pass


def reset():
    owners[0].fixeds.value = [20, 30]
    owners[0].words.value = [1, 2]
    owners[1].packet.count.value = 40
    owners[1].label.value = 'base'


@svx.inheritance_class()
class Hooks:
    @staticmethod
    @svx.inheritance_method
    def fields_only(original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        reset()
        target.touch(original, owners[0].fixeds[0], alias_value)
        assert owners[0].fixeds[0].value == 22
        target.grow(original, owners[0].words, alias_value)
        assert owners[0].words.value == [1, 2, original.value]
        return original.value

    @staticmethod
    @svx.inheritance_method
    def apply(original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        reset()
        local_value = svtypes.Int(10)
        observed = svtypes.Int(0)
        total = svtypes.Int(1)
        result = target.apply(original, owners[0].fixeds[1], owners[0].fixeds[1], owners[1].packet.count,
                            local_value, owners[1].label, alias_value, observed, total)
        assert local_value.value == 14 and observed.value == 32 and total.value == 58
        assert owners[0].fixeds.value == [20, 32] and owners[1].packet.count.value == 43
        assert owners[1].label.value == 'base-sv'
        return result

    @staticmethod
    @svx.inheritance_method
    def wait_fields(original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                    mode: svtypes.Int) -> svx.Task:
        reset()
        local_value = svtypes.Int(10)
        observed = svtypes.Int(0)
        total = svtypes.Int(1)
        marker = Marker()
        markers.append(weakref.ref(marker))
        try:
            target.wait_fields(original, owners[0].fixeds[1], owners[0].fixeds[1], owners[1].packet.count,
                             local_value, owners[1].label, alias_value, observed, total)
            assert local_value.value == 14
            if mode.value == 1:
                assert observed.value == 102 and total.value == 218
                assert owners[1].label.value == 'external-sv'
            else:
                assert observed.value == 32 and total.value == 58
            svx.delay(1)
            completed.append(True)
        finally:
            finished.append(local_value.value)


class PythonSource(Source):
    def apply(self, original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return Hooks.apply(original, alias_value)

    def wait_fields(self, original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int],
                    mode: svtypes.Int) -> svx.Task:
        Hooks.wait_fields(original, alias_value, mode)


@svx.export(name='ref-foreign-fields.prepare')
def prepare():
    global sink, source, target
    from svx_mirror.ref_foreign_fields_pkg import Owner, Sink
    owners.extend([Owner(), Owner()])
    sink = Sink()
    target = sink
    source = PythonSource()
    svx.publish_object('ref-foreign-first', owners[0])
    svx.publish_object('ref-foreign-second', owners[1])


@svx.export(name='ref-foreign-fields.static')
def select_static():
    global target
    from svx_mirror.ref_foreign_fields_pkg import Services
    target = Services


@svx.export(name='ref-foreign-fields.package')
def select_package():
    global target
    from svx_mirror import ref_foreign_fields_pkg
    target = ref_foreign_fields_pkg


@svx.export(name='ref-foreign-fields.run')
def run():
    assert source.exercise() == 110
    result = svtypes.Int(0)
    source.exercise_wait(result)
    assert result.value == 11
    local_value = svtypes.Int(5)
    target.grow(local_value, owners[0].words, local_value)
    target.touch(local_value, owners[0].fixeds[0], local_value)
    assert local_value.value == 7 and owners[0].words.value == [1, 2, 6]
    assert owners[0].fixeds[0].value == 22


@svx.export(name='ref-foreign-fields.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
    assert len(markers) == 9 and finished == [14] * 9 and completed == [True] * 6
    for marker in markers:
        assert marker() is None
    assert owners[0].fixeds.value == [20, 32] and owners[1].packet.count.value == 43
    assert owners[1].label.value == 'base-sv'
    print('REF_FOREIGN_FIELDS_CLEANUP_PASS', flush=True)
