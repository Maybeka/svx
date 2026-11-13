import svtypes
import svx
import weakref

sink = None
source = None
markers = []
finished = []


class Marker:
    pass


@svx.sv_mirror('sv://ref_mixed_roots_pkg/Source')
class Source(svx.SVMirror):
    pass


def check_aggregate(original: svtypes.Ref[svtypes.Int]):
    from svx_mirror.ref_mixed_roots_pkg import aggregate, packet_t, state_t
    packet = packet_t()
    state = state_t()
    fixeds = svtypes.Array[svtypes.Int, 2]()
    fixeds.value = [1, 2]
    samples = svtypes.DynArray[svtypes.Real]()
    words = svtypes.Queue[svtypes.String]()
    words.value = ['python']
    names = svtypes.AssocArray[svtypes.String, svtypes.Int]()
    names.value = {'python': 1}
    aggregate(original, packet, state, fixeds, samples, words, names)
    assert packet.count.value == original.value and packet.text.value == 'sv'
    assert state.value == 5 and fixeds.value == [2, original.value]
    assert samples.value == [1.5, 2.5] and words.value == ['python', 'sv']
    assert names.value == {'python': 1, 'sv': original.value}


@svx.inheritance_class()
class Hooks:
    @staticmethod
    @svx.inheritance_method
    def value_directions(original: svtypes.Ref[svtypes.Int], input_value: svtypes.Int,
                         output_value: svtypes.Output[svtypes.Int],
                         inout_value: svtypes.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        from svx_mirror.ref_mixed_roots_pkg import mix
        label = svtypes.String('x')
        observed = svtypes.Int(0)
        total = svtypes.Int(1)
        output_value.value = 10
        mix(original, input_value, input_value, original, label, observed, total)
        mix(original, output_value, output_value, original, label, observed, total)
        mix(original, inout_value, inout_value, original, label, observed, total)
        assert input_value.value == 12 and output_value.value == 12 and inout_value.value == 6
        return original.value + input_value.value + output_value.value + inout_value.value

    @staticmethod
    @svx.inheritance_method
    def apply(original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        from svx_mirror.ref_mixed_roots_pkg import Services, mix
        check_aggregate(original)
        local_value = svtypes.Int(10)
        label = svtypes.String('x')
        observed = svtypes.Int(0)
        total = svtypes.Int(1)
        result = sink.apply(original, local_value, local_value, alias_value, label, observed, total)
        assert local_value.value == 12 and label.value == 'x+'
        assert observed.value == original.value and total.value == 13
        result = Services.apply(original, local_value, local_value, alias_value, label, observed, total)
        assert local_value.value == 14 and label.value == 'x++'
        assert observed.value == original.value and total.value == 27
        result = mix(original, local_value, local_value, alias_value, label, observed, total)
        assert local_value.value == 16 and label.value == 'x+++'
        assert observed.value == alias_value.value and total.value == 43
        return result

    @staticmethod
    @svx.inheritance_method
    def wait_value(original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int]) -> svx.Task:
        from svx_mirror.ref_mixed_roots_pkg import Services, mix_wait
        local_value = svtypes.Int(10)
        label = svtypes.String('x')
        marker = Marker()
        markers.append(weakref.ref(marker))
        try:
            sink.wait_value(original, local_value, local_value, alias_value, label)
            assert local_value.value == 12 and label.value == 'x+'
            Services.wait_value(original, local_value, local_value, alias_value, label)
            assert local_value.value == 14 and label.value == 'x++'
            mix_wait(original, local_value, local_value, alias_value, label)
            assert local_value.value == 16 and label.value == 'x+++'
        finally:
            finished.append((local_value.value, label.value))


class PythonSource(Source):
    def apply(self, original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int]) -> svx.Function[svtypes.Int]:
        return Hooks.apply(original, alias_value)

    def wait_value(self, original: svtypes.Ref[svtypes.Int], alias_value: svtypes.Ref[svtypes.Int]) -> svx.Task:
        Hooks.wait_value(original, alias_value)


@svx.export(name='ref-mixed-roots.prepare')
def prepare():
    global sink, source
    from svx_mirror.ref_mixed_roots_pkg import Sink
    sink = Sink()
    source = PythonSource()


@svx.export(name='ref-mixed-roots.run')
def run():
    assert source.exercise() == 55
    result = svtypes.Int(0)
    source.exercise_wait(result)
    assert result.value == 13
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
    print('REF_MIXED_ROOTS_CLEANUP_PASS', flush=True)


@svx.export(name='ref-mixed-roots.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
    assert finished == [(16, 'x+++'), (16, 'x+++'), (12, 'x+')]
    assert len(markers) == 3
    for marker in markers:
        assert marker() is None
    print('REF_MIXED_ROOTS_CANCEL_PASS', flush=True)
