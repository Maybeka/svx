from io import StringIO
import importlib
from types import ModuleType
import sys

import pytest

from svx.cli import main
from svx.declarations import manifest_from_declarations


@pytest.mark.parametrize('outer_static', [False, True])
@pytest.mark.parametrize('timing', ['Function', 'Task'])
def test_python_static_ref_prototype_is_discovered_without_a_receiver(monkeypatch, outer_static, timing):
    module = ModuleType('static_ref_prototype')
    monkeypatch.setitem(sys.modules, module.__name__, module)
    decorators = ('@staticmethod\n    @svx.inheritance_method' if outer_static else
                  '@svx.inheritance_method\n    @staticmethod')
    exec('import svx\nimport svtypes\n@svx.inheritance_class()\nclass Hooks:\n    ' + decorators +
         '\n    def edit(value: svtypes.Ref[svtypes.Int], delta: svtypes.Int) -> svx.' + timing +
         ':\n        pass\n', module.__dict__)
    manifest = manifest_from_declarations(python_modules=[module])
    method = manifest.classes[0].methods[0]
    assert method.is_static and not method.virtual
    assert [(p.name, p.direction) for p in method.parameters] == [('value', 'ref'), ('delta', 'input')]
    assert method.timing == timing.lower()


def test_static_callback_root_routes_keep_original_formals_and_typed_target(tmp_path):
    out = tmp_path/'generated'
    assert main(['export', '--python-module', 'tests.integration.ref_static_entry',
                 '--sv-source', 'tests/integration/ref_static.sv', '--package', 'ref_static_pkg',
                 '--out', str(out)], out=StringIO()) == 0
    sv = (out/'mirrors.sv').read_text()
    assert 'static function int edit(ref int value, ref int alias_value, input int delta)' in sv
    assert 'static function void _svx__root_route_' in sv
    assert 'static task _svx__root_route_' in sv
    assert '_svx__receiver._svx__ref_call_edit_' in sv
    assert 'ref_static_pkg::package_edit(_svx__argument_0, _svx__argument_1' in sv
    assert 'unsupported ref/const ref' not in sv
    manifest = manifest_from_declarations(python_modules=[importlib.import_module('tests.integration.ref_static_entry')],
        sv_source_files=['tests/integration/ref_static.sv'], sv_package_targets=['ref_static_pkg'])
    owner = next(owner for owner in manifest.classes if owner.language == 'python')
    for method in owner.methods:
        assert method.ref_native_fields == ()
        assert method.ref_native_methods
        assert all(target.ref_receiver_id for target in method.ref_native_methods)
        targets = {target.canonical_id for target in method.ref_native_methods}
        assert any(identity.startswith('svpkg://ref_static_pkg#') for identity in targets)
        assert any('/Services#' in identity for identity in targets)
        if method.timing == 'function':
            assert all(target.timing == 'function' for target in method.ref_native_methods)
    assert 'ref_static_pkg::Services::edit(_svx__argument_0, _svx__argument_1' in sv
    assert 'ref_static_pkg::package_edit(_svx__argument_0, _svx__argument_1' in sv


@pytest.mark.parametrize('outer_static', [False, True])
def test_static_explicit_contract_retains_parameter_annotations(monkeypatch, outer_static):
    module = ModuleType('static_ref_explicit')
    monkeypatch.setitem(sys.modules, module.__name__, module)
    declaration = '@svx.inheritance_method(parameters=[svx.inheritance_parameter("value", svtypes.Int, direction="ref")])'
    decorators = '@staticmethod\n    ' + declaration if outer_static else declaration + '\n    @staticmethod'
    exec('import svx\nimport svtypes\n@svx.inheritance_class()\nclass Hooks:\n    ' + decorators +
         '\n    def edit(value):\n        pass\n', module.__dict__)
    method = manifest_from_declarations(python_modules=[module]).classes[0].methods[0]
    assert method.is_static and method.parameters[0].direction == 'ref'
    assert module.Hooks.edit.__annotations__['value'].direction == 'ref'


@pytest.mark.parametrize('outer_static', [False, True])
def test_static_parameter_named_self_is_not_removed(monkeypatch, outer_static):
    module = ModuleType('static_ref_self_name')
    monkeypatch.setitem(sys.modules, module.__name__, module)
    decorators = ('@staticmethod\n    @svx.inheritance_method' if outer_static else
                  '@svx.inheritance_method\n    @staticmethod')
    exec('import svx\nimport svtypes\n@svx.inheritance_class()\nclass Hooks:\n    ' + decorators +
         '\n    def edit(self: svtypes.Ref[svtypes.Int]) -> svx.Function:\n        pass\n', module.__dict__)
    method = manifest_from_declarations(python_modules=[module]).classes[0].methods[0]
    assert method.is_static and [p.name for p in method.parameters] == ['self']


@pytest.mark.parametrize('outer_static', [False, True])
def test_static_parameter_contract_does_not_mix_explicit_and_annotations(monkeypatch, outer_static):
    from svx import SVXInheritanceError
    module = ModuleType('static_ref_mixed')
    monkeypatch.setitem(sys.modules, module.__name__, module)
    declaration = '@svx.inheritance_method(parameters=[svx.inheritance_parameter("value", svtypes.Int, direction="ref")])'
    decorators = '@staticmethod\n    ' + declaration if outer_static else declaration + '\n    @staticmethod'
    with pytest.raises(SVXInheritanceError, match='cannot mix parameters='):
        exec('import svx\nimport svtypes\n@svx.inheritance_class()\nclass Hooks:\n    ' + decorators +
             '\n    def edit(value: svtypes.Ref[svtypes.Int]):\n        pass\n', module.__dict__)


@pytest.mark.parametrize('outer_static', [False, True])
def test_static_declaration_cannot_be_pure_virtual(monkeypatch, outer_static):
    from svx import SVXInheritanceError
    module = ModuleType('static_ref_pure')
    monkeypatch.setitem(sys.modules, module.__name__, module)
    declaration = '@svx.inheritance_method(pure_virtual=True)'
    decorators = '@staticmethod\n    ' + declaration if outer_static else declaration + '\n    @staticmethod'
    with pytest.raises(SVXInheritanceError, match='Hooks.edit cannot be pure virtual'):
        exec('import svx\nimport svtypes\n@svx.inheritance_class()\nclass Hooks:\n    ' + decorators +
             '\n    def edit(value: svtypes.Ref[svtypes.Int]):\n        pass\n', module.__dict__)


@pytest.mark.parametrize('outer_static', [False, True])
def test_static_zero_parameter_prototype_is_not_given_a_receiver(monkeypatch, outer_static):
    module = ModuleType('static_ref_zero')
    monkeypatch.setitem(sys.modules, module.__name__, module)
    decorators = ('@staticmethod\n    @svx.inheritance_method' if outer_static else
                  '@svx.inheritance_method\n    @staticmethod')
    exec('import svx\n@svx.inheritance_class()\nclass Hooks:\n    ' + decorators +
         '\n    def reset() -> svx.Task:\n        pass\n', module.__dict__)
    method = manifest_from_declarations(python_modules=[module]).classes[0].methods[0]
    assert method.is_static and method.parameters == ()


@pytest.mark.parametrize('outer_class', [False, True])
@pytest.mark.parametrize('configured', [False, True])
def test_marked_classmethod_is_rejected_instead_of_silently_disappearing(monkeypatch, outer_class, configured):
    from svx import SVXInheritanceError
    module = ModuleType('static_ref_classmethod')
    monkeypatch.setitem(sys.modules, module.__name__, module)
    declaration = '@svx.inheritance_method' + ('()' if configured else '')
    decorators = '@classmethod\n    ' + declaration if outer_class else declaration + '\n    @classmethod'
    with pytest.raises(SVXInheritanceError, match='Hooks.edit: classmethod is unsupported'):
        exec('import svx\nimport svtypes\n@svx.inheritance_class()\nclass Hooks:\n    ' + decorators +
             '\n    def edit(cls, value):\n        pass\n', module.__dict__)


def test_python_source_ref_contract_is_not_misdiagnosed_as_pure_virtual():
    from svx import inheritance
    from svx._ref_outbound import root_route
    contract = inheritance._CallContract((), (), (), ref_root_calls=True, ref_root_self=False)
    assert root_route(contract, 'py://static/Hooks#edit', {}, None) is None


def test_python_static_proxy_is_a_typed_target_not_a_native_base():
    from svx.ref_roots import has_native_self, has_typed_target
    manifest = manifest_from_declarations(
        python_modules=[importlib.import_module('tests.integration.ref_static_entry')],
        sv_source_files=['tests/integration/ref_static.sv'], sv_package_targets=['ref_static_pkg'])
    hooks = next(owner for owner in manifest.classes if owner.language == 'python')
    by_id = {method.canonical_id: method for method in hooks.methods}
    source = next(owner for owner in manifest.classes if owner.canonical_id == 'sv://ref_static_pkg/Source')
    for method in hooks.methods:
        assert has_typed_target(method) and not has_native_self(method)
        assert method.ref_receiver_id is not None
    for method in source.methods:
        if method.name not in {'closed_ref', 'closed_wait'}:
            continue
        target = next(target for target in method.ref_native_methods if target.canonical_id in by_id)
        assert target.ref_receiver_id == by_id[target.canonical_id].ref_receiver_id
        assert method.timing == 'task' or target.timing == 'function'


def test_python_instance_proxy_has_typed_core_prepare_and_this_dispatch(tmp_path):
    out = tmp_path / 'generated'
    assert main(['export', '--python-module', 'tests.integration.ref_static_entry',
                 '--sv-source', 'tests/integration/ref_static.sv', '--package', 'ref_static_pkg',
                 '--out', str(out)], out=StringIO()) == 0
    source = (out / 'mirrors.sv').read_text()
    worker = source.split('virtual class Worker implements ', 1)[1].split('endclass : Worker', 1)[0]
    assert 'svx_call_records_pkg::_svx__ref_closed_ref_' in worker
    assert 'svx_call_records_pkg::_svx__ref_closed_wait_' in worker
    assert 'this.closed_ref(' in worker and 'this.closed_wait(' in worker
    assert 'super.closed_ref(' not in worker and 'super.closed_wait(' not in worker
    assert 'py://tests/integration/ref_static_entry/Worker#closed_ref@svx_ref_prepare' in worker
    assert 'py://tests/integration/ref_static_entry/Worker#closed_wait@svx_ref_prepare' in worker
    assert 'Python -> SV Ref bridge is not connected yet' not in worker
    assert 'function new(longint unsigned object_id)' in worker


def test_python_same_method_other_receiver_uses_qualified_root_route():
    from svx import inheritance
    from svx._ref_outbound import root_route
    from svx._ref_continuation import RefFrame, RefResult
    from svx.declarations import _svtypes_binding
    import svtypes

    method = 'py://entry/Worker#edit'
    spec = _svtypes_binding(svtypes.Int, where='same Python method')
    contract = inheritance._CallContract((('value', 'ref', spec),), (), (),
                                          ref_root_calls=True, ref_root_self=False)

    def callback(slots):
        call = root_route(contract, method, {'value': slots['value']}, 2)
        assert call is not None
        call(b'')

    frame = RefFrame(callback, {'value': (svtypes.Int(), False)})
    frame.root_receiver_id = 1
    frame.root_method_id = method
    frame.root_method_ids = (method,)
    frame.root_names = ('value',)
    frame.root_field_ids = ()
    frame.ref_receiver_calls = True
    try:
        operation = frame.advance()
        assert operation.slot == '_svx__invoke:' + method
        assert frame.advance(b'') == RefResult(None)
    finally:
        frame.close()
