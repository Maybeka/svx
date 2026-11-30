from contextlib import contextmanager
import builtins
from pathlib import PurePosixPath
import re

import pytest

from svx.declarations import manifest_from_declarations
from svx.inheritance import emit_sv_mirrors
from svx.generated_layout import with_sv_support


def manifest(tmp_path, count=4, owners=('Driver',), fields=False, timing='task'):
    source = tmp_path / 'routes.sv'
    lines = ['package routes_pkg; typedef int Words[$];']
    for owner in owners:
        lines.append(f'class {owner};')
        if fields:
            lines.append('Words values;')
        kind = 'function void' if timing == 'function' else 'task'
        ending = 'endfunction' if timing == 'function' else 'endtask'
        for index in range(count):
            lines.append(f'virtual {kind} work{index}(ref Words words, const ref int amount); '
                         f'words.push_back(amount); {ending}')
        lines.append('endclass')
    source.write_text('\n'.join([*lines, 'endpackage']))
    return manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('routes_pkg',))


def test_equivalent_routes_share_bodies_but_preserve_operations_and_records(tmp_path, monkeypatch):
    model = manifest(tmp_path)
    actual = emit_sv_mirrors(model)
    from svx import ref_generation

    @contextmanager
    def isolated(**_options):
        yield

    monkeypatch.setattr(ref_generation, 'ref_route_scope', isolated)
    original = emit_sv_mirrors(model)
    core = r'// Core operation: [^\n]+\n.*?(?:endtask|endfunction)'
    assert re.findall(core, actual, re.S) == re.findall(core, original, re.S)
    support = PurePosixPath('support/mirrors_call_records.svh')
    assert with_sv_support({PurePosixPath('mirrors.sv'): actual})[support] == (
        with_sv_support({PurePosixPath('mirrors.sv'): original})[support])
    # Grouped selectors retain a leaf default plus the outer error-only
    # unknown-target guard; isolated generation still repeats that support.
    assert actual.count('no compatible captured/root Ref entry') == 4
    assert original.count('no compatible captured/root Ref entry') == 24
    assert len(actual) < len(original) * 0.65
    entries = re.findall(r'^    task _svx__root_(?:invoke|route)_\w+\([^\n]*input svx_field_operation operation,',
                         actual, re.M)
    assert len(entries) == 1  # One complete typed signature, with target-specific leaves.
    definitions = set(re.findall(r'\b(?:task|function void) (_svx__root_(?:invoke|route)_\w+)\(', actual))
    references = set(re.findall(r'\b(_svx__root_(?:invoke|route)_\w+)\(', actual))
    assert references <= definitions
    for index in range(4):
        assert f'"sv://routes_pkg/Driver#work{index}"' in actual
    assert '{_svx__root_context, ' in actual


def test_shared_route_state_does_not_cross_owner_or_emission_boundaries(tmp_path):
    model = manifest(tmp_path, owners=('First', 'Second'))
    first = emit_sv_mirrors(model)
    second = emit_sv_mirrors(model)
    assert first == second
    assert first.count('no compatible captured/root Ref entry') == 8


@pytest.mark.parametrize('count', [1, 4])
@pytest.mark.parametrize('fields', [False, True])
def test_task_pump_classifies_native_routes_once(tmp_path, count, fields):
    from svx.inheritance import _emit_sv_ref_task_pump
    from svx.ref_roots import root_calls
    model = manifest(tmp_path, count=count, fields=fields)
    for method in model.classes[0].methods:
        pump = '\n'.join(_emit_sv_ref_task_pump(method, root_call=True))
        arguments = tuple(parameter.name for parameter in method.parameters)
        routes = root_calls(method, arguments)
        assert routes
        for slot, _, _ in routes:
            assert pump.count('"' + slot + '"') == 1
        assert 'if (_svx__state.slot ==' not in pump
        assert 'case (_svx__state.slot)' in pump
        assert 'default: begin\n            _svx__state._svx__service_lease(' in pump
        assert 'unknown or released Ref parameter/lease' in pump
        assert pump.count('_svx__state._svx__next_task(') == 1
        assert 'svx_ref_step_task(' not in pump
        plain = '\n'.join(_emit_sv_ref_task_pump(method, root_call=False))
        assert '"_svx__invoke"' not in plain
        assert plain.count('_svx__state._svx__service_lease(') == 1


def test_function_families_share_definitions_without_merging_source_identities(tmp_path):
    from svx.ref_function_fields import controller_name, route_name
    from svx.ref_field_roots import capture_name
    from svx.ref_roots import emit_receiver_interfaces
    from svx.inheritance import _emit_sv_outbound_method
    model = manifest(tmp_path, fields=True, timing='function')
    methods = model.classes[0].methods
    assert len({controller_name(method) for method in methods}) == 1
    assert len({method.ref_capture_id for method in methods}) == 4
    for method in methods:
        assert method.ref_controller_sources == tuple(sorted(item.canonical_id for item in methods))
        assert method.ref_controller_sources is methods[0].ref_controller_sources
        entry = '\n'.join(_emit_sv_outbound_method(method, callback_boundary='py://example/PythonDriver'))
        assert f'"{method.canonical_id}", request, 1);' in entry
        assert 'py://example/PythonDriver' in entry
    text = emit_sv_mirrors(model)
    assert len(re.findall(rf'^    virtual function void {route_name(methods[0])}\(', text, re.M)) == 1
    assert f'route = {{"_svx__invoke:", state._svx__source_method}};' in text
    assert 'if (slot == {"_svx__invoke:", state._svx__source_method}) begin' in text
    assert 'state.error = {state._svx__source_method, ": unknown original-root route ", slot};' in text
    interfaces = '\n'.join(emit_receiver_interfaces(model))
    assert interfaces.count('interface class ' + controller_name(methods[0]) + '#(') == 1
    assert len({capture_name(method) for method in methods}) == 1
    assert interfaces.count('interface class ' + capture_name(methods[0]) + '#(') == 1
    assert len(re.findall(r'^    function void _svx__function_pump_work\w*\(', text, re.M)) == 1
    assert text.count('::next_function(_svx__inline, _svx__operation)') == 5
    assert '_svx__root_slot = {"_svx__invoke:", _svx__inline._svx__source_method};' in text
    assert 'else if (_svx__inline.slot == {"_svx__invoke:", _svx__inline._svx__source_method}) begin' in text
    for method in methods:
        assert f'"{method.canonical_id}", request, 1);' in text
        assert f'// Core operation: {method.canonical_id}' in text


@pytest.mark.parametrize('native_target', [False, True])
def test_field_only_callbacks_share_services_without_merging_public_signatures(tmp_path, native_target):
    source = tmp_path / 'field_only.sv'
    declaration = '''package field_only_pkg;
typedef int Words[$];
class Driver;
  Words values;
  virtual function int first(input int tag); return tag; endfunction
  virtual function void second(input string label, output int result); result = 7; endfunction
  function void bump(ref int value); value++; endfunction
endclass
endpackage
'''
    if not native_target:
        declaration = declaration.replace('  function void bump(ref int value); value++; endfunction\n', '')
    source.write_text(declaration)
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('field_only_pkg',))
    callbacks = [method for method in model.classes[0].methods if method.virtual]
    assert callbacks[0].ref_function_family == callbacks[1].ref_function_family
    assert callbacks[0].ref_function_family is not None
    assert callbacks[0].ref_controller_id == callbacks[1].ref_controller_id
    assert callbacks[0].ref_capture_id != callbacks[1].ref_capture_id
    text = emit_sv_mirrors(model)
    assert len(re.findall(r'^    function void _svx__function_pump_\w+\(', text, re.M)) == 1
    assert text.count('::next_function(_svx__inline, _svx__operation)') == 3
    assert 'virtual function int first(input int tag)' in text
    assert 'virtual function void second(input string label, output int result)' in text
    assert ('class _svx__field_Driver_ref_calls;' in text) == native_target
    for method in callbacks:
        assert f'"{method.canonical_id}", request, 1);' in text
        assert f'// Core operation: {method.canonical_id}' in text
    assert text == emit_sv_mirrors(model)


def test_field_only_sharing_does_not_add_services_without_moving_fields(tmp_path):
    source = tmp_path / 'no_capture.sv'
    source.write_text('''package no_capture_pkg;
class Driver;
  int counter;
  virtual function void first(input int value); endfunction
  virtual function void second(input string label); endfunction
endclass
endpackage
''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('no_capture_pkg',))
    assert all(method.ref_function_family is None and method.ref_capture_id is None
               for method in model.classes[0].methods)
    assert 'svx_ref_step(' not in emit_sv_mirrors(model)


def test_shared_function_pump_names_are_local_to_the_actual_generated_class(tmp_path):
    source = tmp_path / 'local_pumps.sv'
    source.write_text('''package local_pumps_pkg;
typedef int Words[$];
class First;
  virtual function void alpha(ref Words values); endfunction
  virtual function void beta(ref Words values); endfunction
endclass
class Second;
  virtual function void gamma(ref Words values); endfunction
  virtual function void delta(ref Words values); endfunction
endclass
endpackage
''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('local_pumps_pkg',))
    families = {method.ref_function_family for owner in model.classes for method in owner.methods}
    assert len(families) == 1 and None not in families
    assert all(method.ref_capture_id is None and method.ref_controller_id is None
               for owner in model.classes for method in owner.methods)
    text = emit_sv_mirrors(model)
    definitions = re.findall(r'^    function void (_svx__function_pump_\w+)\(', text, re.M)
    assert sorted(definitions) == ['_svx__function_pump_alpha', '_svx__function_pump_gamma']
    assert text == emit_sv_mirrors(model)


def test_shared_function_field_type_keeps_the_actual_field_diagnostic_context(tmp_path):
    from svx.ref_field_roots import emit_providers
    model = manifest(tmp_path, fields=True, timing='function')
    from dataclasses import replace
    owner = model.classes[0]
    owner = replace(owner, fields=(*owner.fields, replace(owner.fields[0], name='other_values')))
    helpers, entries, interfaces = emit_providers((owner,), 'Driver')
    body, routes = '\n'.join(helpers), '\n'.join(entries)
    assert len(interfaces) == 1
    assert len(re.findall(r'^  class \w+_function_slots;', body, re.M)) == 1
    assert 'this.values, operation, ' in routes and 'this.other_values, operation, ' in routes
    assert routes.count('state, controller, field_id);') == 2
    assert '{_svx__field_context, "@", _svx__inline._svx__source_method}' in body
    assert '::operate(value, operation, ok, error, _svx__source_context, 0)' in body


def test_pure_virtual_root_only_functions_share_without_a_native_self_route(tmp_path):
    source = tmp_path / 'pure_roots.sv'
    source.write_text('''package pure_roots_pkg;
typedef int Words[$];
virtual class Driver;
  pure virtual function void first(ref Words values);
  pure virtual function void second(ref Words values);
  function void bump(ref Words values); values.push_back(1); endfunction
endclass
endpackage
''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('pure_roots_pkg',))
    methods = [method for method in model.classes[0].methods if method.pure_virtual]
    assert len(methods) == 2
    assert methods[0].ref_function_family is not None
    assert methods[0].ref_function_family == methods[1].ref_function_family
    assert all(method.ref_capture_id is None and method.ref_controller_id is None for method in methods)
    text = emit_sv_mirrors(model)
    assert len(re.findall(r'^    function void _svx__function_pump_\w+\(', text, re.M)) == 1
    assert 'string _svx__root_slot;' not in text
    assert '"_svx__invoke:sv://pure_roots_pkg/Driver#bump"' in text


def test_fixed_scalar_shared_pump_does_not_enable_field_or_moving_borrows(tmp_path):
    from svx.inheritance import _contract_data
    source = tmp_path / 'scalar_roots.sv'
    source.write_text('''package scalar_roots_pkg;
class Driver;
  virtual function void first(ref int value); value++; endfunction
  virtual function void second(ref int value); value += 2; endfunction
endclass
endpackage
''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('scalar_roots_pkg',))
    methods = model.classes[0].methods
    assert len(methods) == 2
    assert methods[0].ref_function_family is not None
    assert methods[0].ref_function_family == methods[1].ref_function_family
    for method in methods:
        assert method.ref_capture_id is None and method.ref_controller_id is None
        assert 'ref_function_borrows' not in _contract_data(method)
    text = emit_sv_mirrors(model)
    assert len(re.findall(r'^    function void _svx__function_pump_\w+\(', text, re.M)) == 1
    assert text.count('::next_function(_svx__inline, _svx__operation)') == 1
    assert 'field owner lacks a function Ref entry' not in text
    assert 'ref _svx__ref_function_state _svx__inline' in text
    assert text.count('_svx__ref_function_state _svx__ref_state;') == 2
    assert '_svx__ref_state = new();' not in text


def test_shared_function_family_visits_native_helper_targets_once(tmp_path, monkeypatch):
    from svx import ref_roots
    model = manifest(tmp_path, count=8, fields=True, timing='function')
    original = ref_roots.emit_root_call
    calls = []

    def counted(source, target=None):
        calls.append((source.canonical_id, (target or source).canonical_id))
        return original(source, target)

    monkeypatch.setattr(ref_roots, 'emit_root_call', counted)
    first = emit_sv_mirrors(model)
    assert len(calls) == 8
    assert len({target for _, target in calls}) == 8
    calls.clear()
    assert emit_sv_mirrors(model) == first
    assert len(calls) == 8


@pytest.mark.parametrize('change', ['const', 'targets', 'held_targets', 'fields'])
def test_function_controller_profiles_keep_direction_targets_and_field_identity(tmp_path, change):
    from dataclasses import replace
    from svx.ref_roots import bind_receiver_ids
    model = manifest(tmp_path, fields=True, timing='function')
    owner = model.classes[0]
    first = owner.methods[0]
    if change == 'const':
        first = replace(first, parameters=(replace(first.parameters[0], direction='const ref'),
                                            *first.parameters[1:]))
    elif change == 'targets':
        first = replace(first, ref_native_methods=first.ref_native_methods[1:])
    elif change == 'held_targets':
        first = replace(first, ref_native_candidates=first.ref_native_candidates[1:])
    else:
        first = replace(first, ref_native_fields=())
    rebound = bind_receiver_ids(replace(model, classes=(replace(owner, methods=(first, *owner.methods[1:])),)))
    assert rebound.classes[0].methods[0].ref_controller_id is None
    assert rebound.classes[0].methods[1].ref_controller_id is not None
    assert rebound.classes[0].methods[0].ref_function_family is None


def test_function_controller_profiles_do_not_cross_native_field_owners(tmp_path):
    from svx.ref_function_fields import controller_name
    model = manifest(tmp_path, owners=('First', 'Second'), fields=True, timing='function')
    first = {controller_name(method) for method in model.classes[0].methods}
    second = {controller_name(method) for method in model.classes[1].methods}
    assert len(first) == len(second) == 1 and first.isdisjoint(second)


def test_controller_only_scope_does_not_enable_other_ref_sharing():
    from svx.ref_generation import ref_route_scope, route_cache
    with ref_route_scope(controllers_only=True):
        assert route_cache('function_controllers') == set()
        assert route_cache('roots') is None and route_cache('leases') is None
        assert route_cache('root_bodies') is None and route_cache('fixed_members') is None
    assert route_cache('function_controllers') is None


def test_receiver_binding_reuses_exact_targets_only_within_one_pass(tmp_path, monkeypatch):
    from collections import Counter
    from svx import ref_roots
    model = manifest(tmp_path, fields=True, timing='function')
    expected = emit_sv_mirrors(model)
    targets = {id(target) for owner in model.classes for method in owner.methods
               for target in (*method.ref_native_methods, *method.ref_native_candidates)}
    calls = Counter()
    original = ref_roots.replace

    def counted(value, **changes):
        if changes.keys() == {'ref_receiver_id'}:
            calls[id(value)] += 1
        return original(value, **changes)

    monkeypatch.setattr(ref_roots, 'replace', counted)
    rebound = ref_roots.bind_receiver_ids(model)
    assert targets and set(calls) == targets and set(calls.values()) == {1}
    candidates = [method.ref_native_candidates for owner in rebound.classes for method in owner.methods]
    assert candidates and all(items is candidates[0] for items in candidates)
    assert emit_sv_mirrors(rebound) == expected
    calls.clear()
    assert emit_sv_mirrors(ref_roots.bind_receiver_ids(model)) == expected
    assert set(calls) == targets and set(calls.values()) == {1}


def test_non_ref_emission_does_not_load_route_generation(tmp_path, monkeypatch):
    model = manifest(tmp_path, count=0)
    original = builtins.__import__

    def checked(name, *args, **kwargs):
        assert name not in {'ref_generation', 'svx.ref_generation'}
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', checked)
    assert 'class' in emit_sv_mirrors(model)


def test_shared_native_candidate_sequence_is_walked_once_per_binding(tmp_path):
    from dataclasses import replace
    from svx.ref_roots import bind_receiver_ids

    class Targets(tuple):
        walks = 0

        def __iter__(self):
            self.walks += 1
            return super().__iter__()

    model = manifest(tmp_path, count=16, fields=True, timing='function')
    owner = model.classes[0]
    targets = Targets(owner.methods[0].ref_native_candidates)
    model = replace(model, classes=(replace(owner, methods=tuple(
        replace(method, ref_native_candidates=targets) for method in owner.methods)),))
    first = bind_receiver_ids(model)
    assert targets.walks == 1
    second = bind_receiver_ids(model)
    assert targets.walks == 2
    assert emit_sv_mirrors(first) == emit_sv_mirrors(second)
    assert first.classes[0].methods[0].ref_native_candidates is not second.classes[0].methods[0].ref_native_candidates


@pytest.mark.parametrize('timing', ['task', 'function'])
def test_generated_holders_call_shared_lease_implementation_without_forwarding_wrappers(tmp_path, timing):
    text = emit_sv_mirrors(manifest(tmp_path, fields=True, timing=timing))
    forwarding = (r'^    (?:static )?(?:task|function void) \w+\([^\n]*'
                  r'input _svx__ref_native_call invocation[^\n]*\);\n'
                  r'      \w+\([^\n]*\);\n    end(?:task|function)')
    assert not re.search(forwarding, text, re.M)
    assert 'case (invocation.method_id)' in text
    assert '_svx__root_context' in text
    for index in range(4):
        assert f'"sv://routes_pkg/Driver#work{index}"' in text


def test_callback_field_helpers_share_code_and_pass_caller_identity(tmp_path):
    from svx.ref_field_roots import emit_providers
    model = manifest(tmp_path, fields=True)
    helpers, entries, interfaces = emit_providers(model.classes, 'Driver')
    text = '\n'.join(helpers)
    assert len(re.findall(r'^  class _svx__field_\w+_slots;', text, re.M)) == 1
    assert text.count('class _svx__field_Driver_ref_calls;') == 1
    assert len(interfaces) == 4
    assert 'input string _svx__source_context' in text
    assert '{_svx__source_context, ' in text
    entry_text = '\n'.join(entries)
    for index in range(4):
        body = re.search(rf'virtual task _svx__capture_roots_work{index}_\d+\(.*?endtask',
                         entry_text, re.S)
        assert body is not None
        assert re.findall(r'"sv://routes_pkg/Driver#work\d+"', body[0]) == [
            f'"sv://routes_pkg/Driver#work{index}"']
    assert emit_providers(model.classes, 'Driver') == (helpers, entries, interfaces)


def test_function_fields_share_complete_provider_families(tmp_path, monkeypatch):
    from svx.ref_field_roots import emit_providers
    from svx import ref_field_roots, ref_function_fields
    model = manifest(tmp_path, fields=True, timing='function')
    actual = emit_providers(model.classes, 'Driver')
    original_provider = ref_function_fields.emit_provider

    def separate(owners, name, source, **kwargs):
        return original_provider(owners, name, source)

    monkeypatch.setattr(ref_function_fields, 'emit_provider', separate)
    monkeypatch.setattr(ref_field_roots, 'capture_name', lambda method: method.ref_capture_id)
    original = emit_providers(model.classes, 'Driver')
    assert len(actual[2]) == 1 and len(original[2]) == 4
    text, old = '\n'.join(actual[0]), '\n'.join(original[0])
    definitions = r'static function void _svx__hold_\w+_invoke\('
    assert len(re.findall(definitions, text)) == 2
    assert len(re.findall(definitions, old)) == 8
    assert text.count('class _svx__field_Driver_ref_calls;') == 1
    assert text.count('_svx__field_Driver_ref_calls::') >= 2
    assert len(text) < len(old) * 0.6
    assert re.search(r'::\w+\(value, [^\n]+, _svx__inline\._svx__source_method\);', text)
    assert 'input string _svx__field_context' in text
    assert '_svx__field_context, "@", _svx__inline._svx__source_method' in text
    assert '{_svx__source_context, ' in text


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_heterogeneous_field_call_definitions_share_only_identical_typed_stages(tmp_path, monkeypatch, timing):
    from svx.ref_field_roots import emit_providers
    from svx import ref_function_fields
    source = tmp_path / 'heterogeneous_fields.sv'
    kind, ending = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    source.write_text('package heterogeneous_fields_pkg; typedef int Words[$]; class Driver; Words values;\n' +
        '\n'.join(f'virtual {kind} work{i}(ref bit [{7+i}:0] value, const ref int amount); {ending}'
                  for i in range(8)) + '\nendclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('heterogeneous_fields_pkg',))
    actual = emit_providers(model.classes, 'Driver')
    text = '\n'.join(actual[0])
    if timing == 'function':
        original_provider = ref_function_fields.emit_provider

        def isolated(owners, name, method, **kwargs):
            kwargs.pop('lease_definitions', None)
            return original_provider(owners, name, method, **kwargs)

        monkeypatch.setattr(ref_function_fields, 'emit_provider', isolated)
    else:
        from svx import inheritance
        original_provider = inheritance._emit_sv_field_ref_helpers

        def isolated(owners, name, **kwargs):
            kwargs.pop('lease_definitions', None)
            return original_provider(owners, name, **kwargs)

        monkeypatch.setattr(inheritance, '_emit_sv_field_ref_helpers', isolated)
    old = '\n'.join(emit_providers(model.classes, 'Driver')[0])
    pool = re.search(r'class _svx__field_Driver_ref_calls;(.*?)endclass : _svx__field_Driver_ref_calls', text, re.S)[1]
    from pyslang.parsing import Token
    from pyslang.syntax import SyntaxTree

    definitions = []

    def collect(node, scope=()):
        if type(node).__name__ == 'ClassDeclarationSyntax':
            scope += (node.name.valueText,)
        if type(node).__name__ == 'ClassMethodDeclarationSyntax':
            definitions.append((scope, node.declaration.prototype.name.getFirstToken().valueText))
            return
        for child in node:
            if child is not None and not isinstance(child, Token):
                collect(child, scope)

    collect(SyntaxTree.fromText('class _svx__field_Driver_ref_calls;' + pool + 'endclass').root)
    assert len(definitions) == len(set(definitions))
    assert len(text) < len(old) * 0.65
    for method in model.classes[0].methods:
        assert f'"{method.canonical_id}"' in text
    assert text.count('class _svx__field_Driver_ref_calls;') == 1
    assert text.count('::next_function(') == old.count('::next_function(')
    assert 'ref bit [7:0] _svx__actual_0' in text
    assert 'ref bit [14:0] _svx__actual_0' in text


def test_function_field_loops_only_need_slot_names_not_root_helper_names(tmp_path, monkeypatch):
    from svx import ref_function_fields, ref_roots
    model = manifest(tmp_path, fields=True, timing='function')
    owner = model.classes[0]
    source = owner.ref_callback_sources[0]

    def forbidden(*args, **kwargs):
        raise AssertionError('the field loop forwards through its controller, not a root helper')

    monkeypatch.setattr(ref_roots, 'root_call_name', forbidden)
    body, entries = ref_function_fields.emit_provider(model.classes, 'Driver', source)
    assert body and entries
    assert '"_svx__invoke"' in '\n'.join(body)
