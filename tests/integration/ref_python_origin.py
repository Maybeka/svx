import svtypes
import svx
svx.enable_dynamic_element_refs(assume_stable=True)

_driver = None


def increment(value: svtypes.Ref[svtypes.Int]):
    assert value.value == 20
    svx.delay(2)
    assert value.value == 20
    value.value = 21


def edit_row(row: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
    increment(row[1])


def observe_leaf(value: svtypes.Ref[svtypes.Int]):
    assert value.value == 20
    svx.delay(2)
    assert value.value == 21


def observe_row(row: svtypes.Ref[svtypes.Queue[svtypes.Int]]):
    observe_leaf(row[1])


@svx.inheritance_class()
class Driver:
    @svx.inheritance_method
    def work(self, values: svtypes.Ref[svtypes.Queue[svtypes.Queue[svtypes.Int]]]) -> svx.Task:
        edit_row(values[1])

    @svx.inheritance_method(parameters=[svx.inheritance_parameter(
        'values', svtypes.AssocArray[svtypes.String, svtypes.Queue[svtypes.Int]], direction='ref')])
    def work_map(self, values):
        edit_row(values['selected'])

    @svx.inheritance_method(parameters=[svx.inheritance_parameter(
        'values', svtypes.AssocArray[svtypes.String, svtypes.Queue[svtypes.Int]], direction='const ref')])
    def observe_map(self, values):
        observe_row(values['selected'])


@svx.export(name='ref-python-origin.prepare')
def prepare():
    global _driver
    from svx_py.tests.integration.ref_python_origin import Driver as BoundDriver

    _driver = BoundDriver()
    svx.publish_object('ref-python-origin-driver', _driver)


@svx.export(name='ref-python-origin.check')
def check():
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
