import svtypes
import svx
from svx_mirror.ref_holder_families_pkg import First, Scalar, Second

svx.enable_dynamic_element_refs(assume_stable=True)
Words = svtypes.Queue[svtypes.Int]
first_peer = None
second_peer = None


def held(value: svtypes.Ref[svtypes.Int]):
    original = value.value
    other = svtypes.Int(7)
    increment = svtypes.Int(3)
    assert second_peer.combine(value, other, increment) == original + 16
    assert value.value == original + 3 and other.value == 13 and increment.value == 3
    value.value -= 3
    assert second_peer.combine(value, value, increment) == 2 * (original + 9)
    assert value.value == original + 9 and increment.value == 3
    value.value -= 9
    first_peer.adjust(value)
    second_peer.adjust(value)
    value.value += 1


class PythonFirst(First):
    def alpha(self, tag: svtypes.Int, values: svtypes.Ref[Words]) -> svx.Function:
        assert tag.value == 9
        reported = svx.Output()
        marker = svx.Inout(2)
        assert super().alpha(tag, values) == 10
        assert super().beta(reported, values) == 20 and reported.value == 20
        assert Second.gamma(second_peer, marker, values) == 30 and marker.value == 9
        held(values[0])
        return 501

    def beta(self, reported: svx.Output[svtypes.Int], values: svtypes.Ref[Words]) -> svx.Function:
        assert super().beta(reported, values) == 20
        assert reported.value == 20
        assert super().alpha(9, values) == 10
        assert Second.delta(second_peer, values) == 40
        held(values[0])
        return 502


class PythonSecond(Second):
    def gamma(self, marker: svx.Inout[svtypes.Int], values: svtypes.Ref[Words]) -> svx.Function:
        assert marker.value == 2
        assert super().gamma(marker, values) == 30
        assert marker.value == 9
        assert super().delta(values) == 40
        assert First.alpha(first_peer, 9, values) == 10
        held(values[0])
        return 503

    def delta(self, values: svtypes.Ref[Words]) -> svx.Function:
        reported = svx.Output()
        marker = svx.Inout(2)
        assert super().delta(values) == 40
        assert super().gamma(marker, values) == 30 and marker.value == 9
        assert First.beta(first_peer, reported, values) == 20 and reported.value == 20
        held(values[0])
        return 504


class PythonScalar(Scalar):
    def first(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        assert super().first(value) == 10
        assert super().second(value) == 20
        first_peer.adjust(value)
        return 601

    def second(self, value: svtypes.Ref[svtypes.Int]) -> svx.Function:
        assert super().second(value) == 20
        assert super().first(value) == 10
        second_peer.adjust(value)
        return 602


@svx.export(name='ref-holder-families.run')
def run():
    global first_peer, second_peer
    first_peer = First()
    second_peer = Second()
    first = PythonFirst()
    second = PythonSecond()
    scalar = PythonScalar()
    assert first.exercise_alpha() == 30618
    assert first.exercise_beta() == 31521
    assert second.exercise_gamma() == 31616
    assert second.exercise_delta() == 31628
    assert scalar.exercise_first() == 10609
    assert scalar.exercise_second() == 20612
    for instance in (first, second, scalar, first_peer, second_peer):
        svx.close_instance(instance)
    first_peer = second_peer = None
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
    svx.display('REF_HOLDER_FAMILIES_PYTHON_PASS')
