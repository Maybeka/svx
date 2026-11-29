import svx
from svx_mirror.object_boundary_pkg import Ledger


class Derived(Ledger):
    def update(self, delta):
        self.history = [delta]
        self.state.count.value += delta
        self.values.value[1] += delta
        return self.state.count.value


_instances = []


@svx.export(name='objects.create')
def create():
    first, second = Derived(), Derived()
    _instances.extend([first, second])
    svx.publish_object('first', first)
    svx.publish_object('alias', first)
    svx.publish_object('second', second)


@svx.export(name='objects.close')
def close():
    first, second = _instances
    assert first.history == [3] and not hasattr(second, 'history')
    assert first.state.tag.value == 4 and second.state.count.value == 7
    svx.close_instance(first)
    try:
        svx.publish_object('retired', first)
    except svx.SVXInheritanceError:
        pass
    else:
        raise AssertionError('retired binding was republished')
    first.history.append(8)
    assert first.history == [3, 8]
    svx.display('OBJECT_PYTHON_AFTER_CLOSE_PASS')
