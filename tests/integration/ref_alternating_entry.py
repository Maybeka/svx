import weakref
import svtypes
import svx

instance = None
constructed = []
stopped = []
markers = []
introduced_markers = []
introduced_finished = []
field_mode = 0


class Marker:
    pass


@svx.sv_mirror('sv://ref_alternating_pkg/A')
class AStub(svx.SVMirror):
    pass


@svx.inheritance_class()
class B(AStub):
    b_value = svtypes.Int()

    def __init__(self):
        super().__init__()
        self.b_value.value = 20
        constructed.append(self)

    @svx.inheritance_method
    def forward(self, count: svtypes.Ref[svtypes.Int], mode: svtypes.Int) -> svx.Function[svtypes.Int]:
        if mode.value == 1:
            result = super().step(self.b_value, 2, 0)
            self.b_value.value += 10
        else:
            result = super().step(count, 2, 0)
            count.value += 10
        return result + 10

    @svx.inheritance_method
    def forward_task(self, count: svtypes.Ref[svtypes.Int], mode: svtypes.Int) -> svx.Task:
        marker = Marker()
        introduced_markers.append(weakref.ref(marker))
        try:
            super().advance(count, 2, mode.value)
            count.value += 10
        finally:
            introduced_finished.append(mode.value)

    @svx.inheritance_method
    def step(self, count: svtypes.Ref[svtypes.Int], amount: svtypes.Int,
             mode: svtypes.Int) -> svx.Function[svtypes.Int]:
        result = super().step(count, amount.value, mode.value)
        count.value += 10
        return result + 10

    @svx.inheritance_method
    def edit_queue(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function:
        super().edit_queue(words)
        words.value.append(10)

    @svx.inheritance_method
    def clear(self, peer: svtypes.Ref[svtypes.RemoteRef['sv://ref_alternating_pkg/A']]) -> svx.Function:
        super().clear(peer)
        assert peer.value.is_null

    @svx.inheritance_method
    def mixed(self, count: svtypes.Ref[svtypes.Int], amount: svtypes.Int,
              previous: svtypes.Output[svtypes.Int], total: svtypes.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        result = super().mixed(count, amount.value, previous, total)
        count.value += 10
        previous.value += 10
        total.value += 10
        return result + 10

    @svx.inheritance_method
    def mixed_task(self, count: svtypes.Ref[svtypes.Int], amount: svtypes.Int,
                   previous: svtypes.Output[svtypes.Int], total: svtypes.Inout[svtypes.Int]) -> svx.Task:
        super().mixed_task(count, amount.value, previous, total)
        count.value += 10
        previous.value += 10
        total.value += 10

    @svx.inheritance_method
    def advance(self, count: svtypes.Ref[svtypes.Int], amount: svtypes.Int,
                mode: svtypes.Int) -> svx.Task:
        marker = Marker()
        if mode.value == 9:
            markers.append(weakref.ref(marker))
        try:
            super().advance(count, amount.value, mode.value)
            count.value += 10
        finally:
            if mode.value == 9:
                stopped.append('B')


@svx.sv_mirror('sv://ref_alternating_pkg/C')
class CStub(svx.SVMirror):
    pass


@svx.inheritance_class()
class D(CStub, B):
    d_value = svtypes.Int()

    def __init__(self):
        super().__init__()
        self.d_value.value = 40

    @svx.inheritance_method
    def step(self, count: svtypes.Ref[svtypes.Int], amount: svtypes.Int,
             mode: svtypes.Int) -> svx.Function[svtypes.Int]:
        from svx_mirror.ref_alternating_pkg import A
        if mode.value == 5:
            result = A.step(self, count, amount.value, mode.value)
        elif mode.value == 6:
            result = B.step(self, count, amount.value, mode.value)
        elif mode.value == 1:
            result = super().step(self.b_value, amount.value, mode.value)
        elif mode.value == 2:
            result = super().step(self.c_value, amount.value, mode.value)
        elif mode.value == 3:
            result = super().step(self.d_value, amount.value, mode.value)
        elif mode.value == 4:
            result = super().step(self.a_value, amount.value, mode.value)
        else:
            result = super().step(count, amount.value, mode.value)
        count.value += 1000
        return result + 1000

    @svx.inheritance_method
    def edit_queue(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function:
        super().edit_queue(words)
        words.value.append(1000)

    @svx.inheritance_method
    def clear(self, peer: svtypes.Ref[svtypes.RemoteRef['sv://ref_alternating_pkg/A']]) -> svx.Function:
        super().clear(peer)
        assert peer.value.is_null

    @svx.inheritance_method
    def mixed(self, count: svtypes.Ref[svtypes.Int], amount: svtypes.Int,
              previous: svtypes.Output[svtypes.Int], total: svtypes.Inout[svtypes.Int]) -> svx.Function[svtypes.Int]:
        result = super().mixed(count, amount.value, previous, total)
        count.value += 1000
        previous.value += 1000
        total.value += 1000
        return result + 1000

    @svx.inheritance_method
    def mixed_task(self, count: svtypes.Ref[svtypes.Int], amount: svtypes.Int,
                   previous: svtypes.Output[svtypes.Int], total: svtypes.Inout[svtypes.Int]) -> svx.Task:
        super().mixed_task(count, amount.value, previous, total)
        count.value += 1000
        previous.value += 1000
        total.value += 1000

    @svx.inheritance_method
    def advance(self, count: svtypes.Ref[svtypes.Int], amount: svtypes.Int,
                mode: svtypes.Int) -> svx.Task:
        from svx_mirror.ref_alternating_pkg import A
        marker = Marker()
        if mode.value in (9, 10, 12):
            markers.append(weakref.ref(marker))
        try:
            if mode.value == 11:
                A.advance(self, count, amount.value, mode.value)
            elif mode.value == 12:
                A.advance(self, count, amount.value, 9)
            elif mode.value == 10:
                super().advance(self.d_value, amount.value, 9)
            elif mode.value == 1:
                super().advance(self.b_value, amount.value, mode.value)
            elif mode.value == 2:
                super().advance(self.c_value, amount.value, mode.value)
            elif mode.value == 3:
                super().advance(self.d_value, amount.value, mode.value)
            elif mode.value == 4:
                super().advance(self.a_value, amount.value, mode.value)
            else:
                super().advance(count, amount.value, mode.value)
            count.value += 1000
        finally:
            if mode.value in (9, 10, 12):
                stopped.append('D')


@svx.export(name='ref-alternating.prepare')
def prepare():
    global instance
    instance = D()
    assert constructed == [instance]
    assert instance.a_value.value == 10 and instance.b_value.value == 20
    assert instance.c_value.value == 30 and instance.d_value.value == 40
    svx.publish_object('ref-alternating', instance)


@svx.export(name='ref-alternating.reset-fields')
def reset_fields():
    global field_mode
    field_mode += 1
    instance.a_value.value = 10
    instance.b_value.value = 20
    instance.c_value.value = 30
    instance.d_value.value = 40


@svx.export(name='ref-alternating.check-fields')
def check_fields():
    expected = {1: (10, 132, 30, 40), 2: (10, 20, 142, 40),
                3: (10, 20, 30, 152), 4: (122, 20, 30, 40),
                5: (10, 151, 30, 40), 6: (10, 20, 151, 40),
                7: (10, 20, 30, 151), 8: (151, 20, 30, 40)}
    assert (instance.a_value.value, instance.b_value.value,
            instance.c_value.value, instance.d_value.value) == expected[field_mode]
    assert svtypes.external_storage_location(instance.a_value).kind == 'field'
    assert svtypes.external_storage_location(instance.b_value).kind == 'field'
    assert svtypes.external_storage_location(instance.c_value).kind == 'field'
    assert svtypes.external_storage_location(instance.d_value) is None
    assert constructed == [instance]
    print('REF_ALTERNATING_FIELD_PASS', field_mode, flush=True)


@svx.export(name='ref-alternating.observe-local')
def observe_local():
    assert instance.d_value.value == 42
    instance.d_value.value = 40
    print('REF_ALTERNATING_LOCAL_LIVE_PASS', flush=True)


@svx.export(name='ref-alternating.check-local-cancel')
def check_local_cancel():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert instance.d_value.value == 40
    assert svtypes.external_storage_location(instance.d_value) is None
    assert sorted(stopped) == ['B', 'D']
    assert len(markers) == 2
    for reference in markers:
        assert reference() is None
    assert_no_other_ref_frames()
    print('REF_ALTERNATING_LOCAL_CANCEL_PASS', flush=True)


@svx.export(name='ref-alternating.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert sorted(stopped) == ['B', 'B', 'D', 'D', 'D']
    assert len(markers) == 5
    for reference in markers:
        assert reference() is None
    assert_no_other_ref_frames()
    print('REF_ALTERNATING_PYTHON_PASS', flush=True)


@svx.export(name='ref-alternating.check-introduced')
def check_introduced():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert introduced_finished == [0, 9]
    assert len(introduced_markers) == 2
    for reference in introduced_markers:
        assert reference() is None
    assert_no_other_ref_frames()
    print('REF_ALTERNATING_PYTHON_NEW_CLEANUP_PASS', flush=True)
