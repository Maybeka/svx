import json
from io import StringIO

import pytest
import svtypes

from svx.cli import main
from svx.errors import SVXInheritanceError
from svx.ref_layout import declared_ref_layout, validate_ref_layout, has_moving_elements
from svx.declarations import _svtypes_binding
from svx.inheritance import _parse_parameter, _emit_sv_ref_native_acquisition, _contract_data, _emit_sv_outbound_method
from svx.declarations import manifest_from_declarations


@pytest.mark.parametrize('annotation', [svtypes.Int, svtypes.Bit[65], svtypes.Logic[8],
    svtypes.Real, svtypes.ShortReal, svtypes.String, svtypes.RemoteRef['sv://types/Item']])
def test_atomic_ref_shape_does_not_build_field_schemas(annotation, monkeypatch):
    codec = svtypes.materialize_type_spec(annotation, location='test')

    def unnecessary(*args, **kwargs):
        raise AssertionError('atomic native values have no container subslots')

    monkeypatch.setattr(svtypes, 'FieldDescriptor', unnecessary)
    assert not has_moving_elements(codec)
    layout = declared_ref_layout(codec, where='Driver.work.value')
    assert validate_ref_layout(layout, codec, where='Driver.work.value') == layout
    with pytest.raises(SVXInheritanceError, match='only struct values declare native members'):
        validate_ref_layout(dict(layout, members={}), codec, where='Driver.work.value')


def test_enum_ref_shape_does_not_build_field_schema(monkeypatch):
    class State(svtypes.Enum):
        IDLE = 0
        BUSY = 1

    codec = State()
    monkeypatch.setattr(svtypes, 'FieldDescriptor', lambda *args, **kwargs: pytest.fail('enum schema traversal'))
    assert not has_moving_elements(codec)


def test_ref_shape_keeps_nested_container_recursion_and_handle_boundary():
    class Fixed(svtypes.SvStruct):
        values = svtypes.Array[svtypes.Int, 2]()

    class Moving(svtypes.SvStruct):
        values = svtypes.Array[svtypes.Queue[svtypes.Int], 2]()

    assert not has_moving_elements(Fixed())
    assert has_moving_elements(Moving())
    assert has_moving_elements(svtypes.DynArray[svtypes.Int]())
    assert has_moving_elements(svtypes.AssocArray[svtypes.String, svtypes.Int]())
    assert not has_moving_elements(svtypes.Array[svtypes.RemoteRef['sv://types/Item'], 2]())


def test_unknown_ref_codec_still_uses_descriptor_fallback(monkeypatch):
    from types import SimpleNamespace
    codec = object()
    visited = []

    def describe(value):
        visited.append(value)
        return SimpleNamespace(schema_descriptor=SimpleNamespace(schema={'kind': 'struct', 'fields': []}))

    monkeypatch.setattr(svtypes, 'FieldDescriptor', describe)
    assert not has_moving_elements(codec)
    assert visited == [codec]


@pytest.mark.parametrize('annotation,native,child', [
    (svtypes.Int, 'int', None),
    (svtypes.Queue[svtypes.Int], 'int [$]', 'int'),
    (svtypes.DynArray[svtypes.Int], 'int []', 'int'),
    (svtypes.Array[svtypes.Int, 3], 'int [3]', 'int'),
    (svtypes.Queue[svtypes.DynArray[svtypes.Int]], 'int [$][]', 'int []'),
    (svtypes.AssocArray[svtypes.String, svtypes.Queue[svtypes.Int]], 'int [string][$]', 'int [$]'),
])
def test_python_declared_ref_layout_uses_real_declarator_dimension_order(annotation, native, child):
    codec = svtypes.materialize_type_spec(annotation, location='test')
    layout = declared_ref_layout(codec, where='Driver.work.values')
    assert layout['sv'] == native
    if child is not None:
        assert layout['element']['sv'] == child


@pytest.mark.parametrize('kind,native', [('sv_class', 'handles::Item'),
                                        ('virtual_interface', 'virtual bus.master')])
def test_python_declared_ref_handle_tree_keeps_native_handle_type(kind, native):
    target = 'sv://handles/Item' if kind == 'sv_class' else 'sv-vif://bus/master'
    codec = svtypes.materialize_type_spec(svtypes.Queue[svtypes.RemoteRef[target]], location='test')
    layout = declared_ref_layout(codec, where='Driver.work.items', handle_type=native)
    assert layout == {'sv': native + ' [$]', 'element': {'sv': native}}


def test_python_declared_ref_struct_keeps_nested_members_and_explicit_native_alias():
    class Header(svtypes.SvPackedStruct):
        code = svtypes.Bit[8]()

    class Packet(svtypes.SvStruct):
        header = Header()
        values = svtypes.Queue[svtypes.Int]()

    layout = declared_ref_layout(Packet(), where='Driver.work.packet', native_type='native::Packet')
    assert layout['sv'] == 'native::Packet'
    assert layout['members']['values'] == {'sv': 'int [$]', 'element': {'sv': 'int'}}
    assert layout['members']['header']['members']['code']['sv'] == 'bit [7:0]'


def test_python_declaration_discovers_native_ref_layout_without_mutating_decorator_metadata():
    from types import ModuleType

    module = ModuleType('checks.ref_python_origin')
    exec('import svx, svtypes\n'
         '@svx.inheritance_class()\n'
         'class Driver:\n'
         ' @svx.inheritance_method\n'
         ' def work(self, values: svtypes.Ref[svtypes.Queue[svtypes.Queue[svtypes.Int]]]) -> svx.Task:\n'
         '  pass\n', module.__dict__)
    original = module.Driver.__svx_inheritance_class__['methods'][0]['parameters'][0]
    assert 'ref_layout' not in original
    manifest = manifest_from_declarations(python_modules=[module])
    method = manifest.classes[0].methods[0]
    assert json.loads(method.parameters[0].ref_layout_json) == {
        'sv': 'int [$][$]', 'element': {'sv': 'int [$]', 'element': {'sv': 'int'}}}
    assert _contract_data(method)['ref_task_borrows'] is True
    assert '_svx__capture_work_values' in '\n'.join(_emit_sv_outbound_method(method))
    assert 'ref_layout' not in original


@pytest.mark.parametrize('timing', ['task', 'function'])
def test_python_explicit_const_ref_gets_layout_without_enabling_function_services(timing):
    from types import ModuleType

    module = ModuleType('checks.ref_explicit_origin')
    exec('import svx, svtypes\n'
         '@svx.inheritance_class()\n'
         'class Driver:\n'
         ' @svx.inheritance_method(parameters=[svx.inheritance_parameter("values", '
         f'svtypes.Queue[svtypes.Int], direction="const ref")], timing="{timing}")\n'
         ' def work(self, values):\n'
         '  pass\n', module.__dict__)
    method = manifest_from_declarations(python_modules=[module]).classes[0].methods[0]
    assert json.loads(method.parameters[0].ref_layout_json) == {'sv': 'int [$]', 'element': {'sv': 'int'}}
    assert _contract_data(method).get('ref_task_borrows', False) == (timing == 'task')


def test_export_retains_native_ref_tree_through_named_container_and_struct(tmp_path):
    source = tmp_path / 'native_refs.sv'
    source.write_text('''package native_refs;
      typedef enum bit [2:0] {IDLE, BUSY} State;
      typedef bit [12:5] Bytes[$];
      typedef struct { State states[2]; Bytes bytes; } Row;
      typedef Row Rows[string];
      class Driver;
        virtual task visit(ref Rows rows, const ref Bytes bytes); endtask
      endclass
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'native_refs::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    manifest = json.loads((output / 'inheritance.json').read_text())
    assert manifest['schema_version'] == '2.11.0'
    declaration = next(cls for cls in manifest['classes'] if cls['symbol'] == 'native_refs::Driver')
    rows, bytes_ = declaration['methods'][0]['parameters']
    layout = rows['ref_layout']
    assert layout['sv'] == 'native_refs::Rows'
    assert layout['key_sv'] == 'string'
    assert layout['element']['sv'] == 'native_refs::Row'
    fields = layout['element']['members']
    assert fields['states']['element']['sv'] == 'native_refs::State'
    assert fields['bytes']['sv'] == 'native_refs::Bytes'
    assert fields['bytes']['element']['sv'] == 'bit[12:5]'
    assert bytes_['ref_layout'] == fields['bytes']


def test_native_handle_ref_tree_stops_at_handle_boundary(tmp_path):
    source = tmp_path / 'native_handles.sv'
    source.write_text('''package native_handles;
      class Item; int field; endclass
      class Driver;
        virtual task visit(ref Item items[$]); endtask
      endclass
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'native_handles::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    manifest = json.loads((output / 'inheritance.json').read_text())
    declaration = next(cls for cls in manifest['classes'] if cls['symbol'] == 'native_handles::Driver')
    layout = declaration['methods'][0]['parameters'][0]['ref_layout']
    assert layout['sv'] == 'native_handles::Item [$]'
    assert layout['element'] == {'sv': 'native_handles::Item'}


@pytest.mark.parametrize('use_type', [False, True])
def test_native_struct_collection_ref_uses_source_alias_and_declarator_dimensions(tmp_path, use_type):
    source = tmp_path / 'struct_refs.sv'
    source.write_text('''package struct_refs;
      typedef struct { int count; int values[2]; } Packet;
      typedef Packet Row[$];
      class Driver;
        virtual task visit(const ref Packet packets[$], ref Row rows[2]); endtask
      endclass
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'struct_refs::Driver',
                 '--out', str(output), *(['--use-type-reference'] if use_type else [])], out=StringIO()) == 0
    manifest = json.loads((output / 'inheritance.json').read_text())
    driver = next(cls for cls in manifest['classes'] if cls['symbol'] == 'struct_refs::Driver')
    packets, rows = driver['methods'][0]['parameters']
    assert packets['ref_layout']['sv'] == 'struct_refs::Packet [$]'
    assert rows['ref_layout']['sv'] == 'struct_refs::Row [2]'
    text = (output / 'mirrors.sv').read_text()
    assert 'const ref struct_refs::Packet value[$]' in text
    assert 'ref struct_refs::Row value[2]' in text
    assert 'const ref Packet_t [$] value' not in text


@pytest.mark.parametrize('layout,match', [
    ({'sv': 'int', 'element': {'sv': 'int'}}, 'non-container'),
    ({'sv': 'int', 'members': {}}, 'only struct'),
    ({'sv': 'int', 'unexpected': 1}, 'unknown.*unexpected'),
    ({'sv': ''}, 'nonempty'),
    (None, 'must be an object'),
])
def test_invalid_leaf_layout_has_context(layout, match):
    with pytest.raises(SVXInheritanceError, match=match) as caught:
        validate_ref_layout(layout, svtypes.Int(), where='Driver.visit.count.ref_layout')
    assert 'Driver.visit.count.ref_layout' in str(caught.value)


@pytest.mark.parametrize('codec,layout,match', [
    (svtypes.Queue[svtypes.Int](), {'sv': 'int[$]'}, 'element'),
    (svtypes.Queue[svtypes.Int](), {'sv': 'int[$]', 'element': {'sv': 'int'}, 'key_sv': 'int'}, 'only associative'),
    (svtypes.AssocArray[svtypes.String, svtypes.Int](),
     {'sv': 'int[string]', 'element': {'sv': 'int'}}, 'key_sv'),
])
def test_invalid_container_layout_is_not_silently_inferred(codec, layout, match):
    with pytest.raises(SVXInheritanceError, match=match):
        validate_ref_layout(layout, codec, where='Driver.visit.values.ref_layout')


def test_layout_parser_keeps_immutable_metadata_separate_from_runtime_contract():
    parameter = _parse_parameter({'name': 'count', 'direction': 'ref',
        'type': _svtypes_binding(svtypes.Int, where='test'), 'ref_layout': {'sv': 'int'}}, 'Driver.visit.count')
    assert json.loads(parameter.ref_layout_json) == {'sv': 'int'}
    assert 'ref_layout' not in parameter.type_binding.runtime_spec()


def test_value_parameter_cannot_claim_a_ref_layout():
    with pytest.raises(SVXInheritanceError, match='requires ref or const ref'):
        _parse_parameter({'name': 'count', 'type': _svtypes_binding(svtypes.Int, where='test'),
                          'ref_layout': {'sv': 'int'}}, 'Driver.visit.count')


@pytest.mark.parametrize('direction', ['ref', 'const ref'])
@pytest.mark.parametrize('shape', ['[$]', '[]', '[2]', '[string]', '[string][2][$]'])
def test_typed_acquisition_generates_exact_leaf_bounds_and_checked_paths(tmp_path, direction, shape):
    import re

    source = tmp_path / 'native.sv'
    source.write_text('package native; class Driver; '
                      f'virtual task visit({direction} bit [12:5] words{shape}); '
                      'endtask endclass endpackage')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['native::Driver'])
    method = manifest.classes[0].methods[0]
    helpers, acquire = _emit_sv_ref_native_acquisition(method, method.parameters[0])
    text = '\n'.join(helpers)
    selection = '\n'.join(acquire('state', 'operation'))
    assert f'{direction} bit[12:5] value,' in text
    assert 'type(' not in text
    assert '_svx__capture_visit_words(words, words, state);' in selection
    assert re.search(r'task _svx__capture_visit_words(?:_item)+\('
                     + re.escape(f'{direction} bit[12:5] _svx__selected,'), text)
    assert '._svx__wait_active(_svx__state.ok, _svx__state.error)' in text
    assert '._svx__register(' in text and '._svx__release(' in text
    assert '_svx__hold_visit_words_item(_svx__selected,' in text
    assert 'fork' not in selection
    assert 'path_kind.size() ==' in selection
    if '[string]' in shape:
        assert 'string _svx__key_0;' in selection
        assert '.exists(_svx__key_0)' in selection
        assert 'path_kind[0] == 3' in selection
    else:
        assert 'path_kind[0] == 2' in selection
        assert 'invalid Ref element index' in selection
    if direction == 'const ref':
        assert 'operation.code == 1 &&' not in text
        assert '.delete(' not in text and '.push_back(' not in text


def test_typed_acquisition_requires_native_discovery_metadata():
    from svx.inheritance import Method

    parameter = _parse_parameter({'name': 'count', 'direction': 'ref',
        'type': _svtypes_binding(svtypes.Int, where='test')}, 'Driver.visit.count')
    method = Method('sv://Driver#visit', 'visit', (parameter,), None, None, 'task', True, False, False)
    with pytest.raises(SVXInheritanceError, match='native Ref layout is missing'):
        _emit_sv_ref_native_acquisition(method, parameter)


def test_struct_acquisition_uses_nominal_member_types_and_avoids_joined_name_collisions(tmp_path):
    import re
    from svx.value_exports import value_modules

    source = tmp_path / 'named.sv'
    source.write_text('''package named;
      typedef enum bit [2:0] {IDLE, BUSY} State;
      typedef struct { State b; } Inner;
      typedef struct { State a_b; Inner a; } Row;
      class Driver;
        virtual task visit(ref Row rows[$]); endtask
      endclass
    endpackage''')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['named::Driver'])
    method = manifest.classes[0].methods[0]
    with value_modules(manifest.value_types, codegen=True):
        helpers, acquire = _emit_sv_ref_native_acquisition(method, method.parameters[0])
    text = '\n'.join(helpers)
    selection = '\n'.join(acquire('state', 'operation'))
    assert 'ref named::State value,' in text
    assert 'ref named::Inner value,' in text
    assert 'ref named::Row value,' in text
    names = re.findall(r'\btask (_svx__\w+)\(', text)
    assert len(names) == len(set(names))
    assert names.count('_svx__hold_visit_rows_item_a_b') == 1
    assert '_svx__hold_visit_rows_item_a_b_2' in names
    assert 'path_member[1]' in selection and 'path_member[2]' in selection
    assert '.a_b' in selection and '.a.b' in selection


@pytest.mark.parametrize('direction', ['ref', 'const ref'])
@pytest.mark.parametrize('kind', ['class', 'vif'])
@pytest.mark.parametrize('shape', ['', '[$]', '[]', '[2]', '[string]', '[string][2][$]'])
def test_handle_holder_tree_preserves_native_slots_and_reuses_original_adapters(tmp_path, kind, shape, direction):
    source = tmp_path / 'handles.sv'
    native = 'handles::Item' if kind == 'class' else 'virtual bus'
    source.write_text('interface bus; int status; endinterface '
                      'package handles; class Item; int member; endclass class Driver; '
                      f'virtual task visit({direction} {native} items{shape}); '
                      'endtask endclass endpackage')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['handles::Driver'])
    method = next(method for cls in manifest.classes if cls.symbol == 'handles::Driver' for method in cls.methods)
    helpers, acquire = _emit_sv_ref_native_acquisition(method, method.parameters[0])
    layout = json.loads(method.parameters[0].ref_layout_json)
    assert layout['sv'] == native + (' ' + shape if shape else '')
    text = '\n'.join(helpers)
    assert f'{direction} {native} value,' in text
    assert f'{direction} remote_ref value' not in text
    if shape:
        assert '::encode' in text
        assert '::native_' in text
    selection = '\n'.join(acquire('state', 'operation'))
    assert '_svx__capture_visit_items(items, items, state);' in selection
    assert '._svx__token_payload(' in text
    if direction == 'const ref':
        assert 'field_native;' not in text
        assert '.delete(' not in text and '.push_back(' not in text


@pytest.mark.parametrize('shape', ['', '[$]', '[string][2][$]'])
def test_ref_only_class_handles_do_not_import_a_missing_call_record_package(tmp_path, shape):
    source = tmp_path / 'only_ref.sv'
    source.write_text('package only_ref; class Item; endclass class Driver; '
                      f'virtual task visit(ref Item items{shape}); endtask endclass endpackage')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'only_ref::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in output.rglob('*') if path.suffix in {'.sv', '.svh'})
    assert 'package svx_external_handles_pkg;' in text
    # Ref-only exports now need the typed receiver interface, not a value record.
    assert 'package svx_call_records_pkg;' in text
    assert 'interface class _svx__ref_visit_' in text
    assert 'import svx_call_records_pkg::*;' in text


def test_relative_holder_reuses_typed_selector_and_keeps_child_independent_of_parent_close(tmp_path):
    source = tmp_path / 'nested.sv'
    source.write_text('package nested; class Driver; '
                      'virtual task visit(ref int rows[$][$]); endtask endclass endpackage')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['nested::Driver'])
    method = manifest.classes[0].methods[0]
    helpers, acquire = _emit_sv_ref_native_acquisition(method, method.parameters[0])
    text = '\n'.join(helpers)
    root = '\n'.join(acquire('state', 'operation'))
    assert 'request.operation.code == 7' in text
    assert 'request.operation.path_index[0]' in text
    assert '_svx__transfer_consumer(previous, continuation)' in text
    assert '_svx__serve_visit_rows_item(value, _svx__endpoint, _svx__leases, _svx__source_0)' in text
    assert 'child, _svx__leases, _svx__source_0);' in text
    assert 'child._svx__close' not in text and '_svx__leases._svx__release' not in text
    assert 'join_none' not in text
    assert '_svx__capture_visit_rows(rows, rows, state);' in root
    assert '_svx__state.leases._svx__drain' in text
    assert '_svx__endpoint, _svx__state.leases, rows);' in text
    assert 'task _svx__capture_child_visit_rows_item(ref int _svx__selected[$],' in text
    assert '_svx__hold_visit_rows_item(_svx__selected, child, _svx__leases, _svx__source_0);' in text


@pytest.mark.parametrize('timing', ['task', 'function'])
def test_discovered_method_capability_matches_emitted_dispatcher(tmp_path, timing):
    source = tmp_path / 'capability.sv'
    body = 'task visit(ref int values[$]); endtask' if timing == 'task' else 'function void visit(ref int values[$]); endfunction'
    source.write_text('package capability; class Driver; virtual ' + body + ' endclass endpackage')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['capability::Driver'])
    method = manifest.classes[0].methods[0]
    contract = _contract_data(method)
    text = '\n'.join(_emit_sv_outbound_method(method))
    if timing == 'task':
        assert contract['ref_task_borrows'] is True
        assert '_svx__hold_visit_values_item' in text
        assert '_svx__transfer_consumer(' in text
        assert 'live Ref acquisition is not generated' not in text
    else:
        assert 'ref_task_borrows' not in contract
        assert contract['ref_function_borrows'] is True
        assert 'function void _svx__hold_visit_values_item(' in text
        assert 'function void _svx__function_pump_visit(' in text
        assert '      fork' not in text and '_svx__transfer_consumer(' not in text


def test_contract_reuses_prepared_types_without_changing_directions(monkeypatch):
    import svx.inheritance as inheritance

    binding = _svtypes_binding(svtypes.Int, where='test')
    parameters = (
        _parse_parameter({'name': 'count', 'direction': 'inout', 'type': binding}, 'Driver.visit.count'),
        _parse_parameter({'name': 'slot', 'direction': 'ref', 'type': binding,
                          'ref_layout': {'sv': 'int'}}, 'Driver.visit.slot'),
    )
    method = inheritance.Method('sv://Driver#visit', 'visit', parameters, None, None, 'function',
                                True, False, False)
    prepare = inheritance.TypeBinding.runtime_spec
    prepared = []

    def track(value):
        prepared.append(value)
        return prepare(value)

    monkeypatch.setattr(inheritance.TypeBinding, 'runtime_spec', track)
    monkeypatch.setattr(inheritance, '_codec_from_spec', lambda *_: pytest.fail('scalar codec reconstruction'))
    contract = _contract_data(method)
    assert [id(value) for value in prepared] == [id(parameter.type_binding) for parameter in parameters]
    assert contract['request'] == contract['response'] == (('count', prepare(parameters[0].type_binding)),)
    assert 'ref_function_borrows' not in contract


def test_missing_layout_keeps_legacy_contract_and_dispatcher_consistent():
    from svx.inheritance import Method

    parameter = _parse_parameter({'name': 'count', 'direction': 'ref',
        'type': _svtypes_binding(svtypes.Int, where='test')}, 'Driver.visit.count')
    method = Method('sv://Driver#visit', 'visit', (parameter,), None, None, 'task', True, False, False)
    assert 'ref_task_borrows' not in _contract_data(method)
    assert 'live Ref acquisition is not generated' in '\n'.join(_emit_sv_outbound_method(method))


def test_cli_node_accessor_does_not_collide_with_another_original_parameter(tmp_path):
    import re

    source = tmp_path / 'names.sv'
    source.write_text('package names; typedef struct { int values[$]; } Packet; '
                      'class Driver; virtual task visit(ref Packet packet, ref int packet_values[$]); '
                      'endtask endclass endpackage')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'names::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in output.rglob('*') if path.suffix in {'.sv', '.svh'})
    names = re.findall(r'function chandle (_svx__ref_\w+)\(', text)
    assert len(names) == len(set(names)), names
