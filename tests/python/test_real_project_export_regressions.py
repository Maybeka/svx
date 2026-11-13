from collections import Counter
from io import StringIO
import json
from types import SimpleNamespace

import pytest
import svtypes

from svx import _native
from svx.cli import main
from svx.declarations import SVMirror, manifest_from_declarations, manifest_dict
from svx.errors import SVXInheritanceError
from svx.inheritance import _remote_ref_validator
from svx.sv_value_scan import SourceValues
from svx.sv_scan import scan_sv_sources
from pathlib import Path


def test_generic_class_alias_retains_native_type_without_changing_public_identity(tmp_path):
    from svx.inheritance import emit_sv_mirrors, parse_manifest
    source = Path(__file__).parents[1] / 'integration/native_class_alias.sv'
    output = tmp_path / 'generated'
    args = ['export', '--sv-source', str(source), '--class',
            'native_alias_pkg::UnsignedFactory', 'native_alias_pkg::SignedFactory', '--out', str(output)]
    assert main(args, out=StringIO()) == 0
    data = json.loads((output / 'inheritance.json').read_text())
    assert data['schema_version'] == '2.12.0'
    native = {item['symbol']: item['native_type'] for item in data['classes']}
    assert "32'd65535" in native['native_alias_pkg::UnsignedFactory']
    assert "-16'sd3" in native['native_alias_pkg::SignedFactory']
    for item in data['classes']:
        assert item['native_type'].startswith('native_alias_origin_pkg::Factory#(')
        assert item['canonical_id'] == 'sv://' + item['symbol'].replace('::', '/')
    replay = parse_manifest(json.loads(json.dumps(data)))
    assert manifest_dict(replay) == data
    sv = emit_sv_mirrors(replay)
    for item in data['classes']:
        assert f"class {item['symbol'].split('::')[-1]} extends {item['native_type']} " in sv
    assert 'super.new(seed);' in sv and 'super.get_type_name()' in sv
    assert main([*args, '--check'], out=StringIO()) == 0


def test_native_type_metadata_is_checked_against_original_alias(tmp_path):
    from svx.sv_scan import validate_sv_declarations
    source = Path(__file__).parents[1] / 'integration/native_class_alias.sv'
    data = manifest_dict(manifest_from_declarations(sv_source_files=[source],
        sv_class_targets=['native_alias_pkg::UnsignedFactory']))
    item = data['classes'][0]
    item['native_type'] = item['native_type'].replace("32'd65535", "32'd65534")
    with pytest.raises(SVXInheritanceError, match='UnsignedFactory.native_type.*does not match source type'):
        validate_sv_declarations(data['classes'], [source])


@pytest.mark.parametrize('value', ['', 'p::A; int injected', 12])
def test_native_type_metadata_reports_malformed_types_with_class_context(value):
    from svx.inheritance import parse_manifest
    from tests.integration.pure_virtual_schema import manifest_data
    data = manifest_data()
    data['classes'][0]['native_type'] = value
    with pytest.raises(SVXInheritanceError, match='native_type'):
        parse_manifest(data)


def test_cross_package_class_alias_keeps_declaring_base_scope(tmp_path):
    source = tmp_path / 'class_alias.sv'
    source.write_text('''package origin;
      class Base; int tag; endclass
      class Registry #(type T = int) extends Base;
        T value;
      endclass
    endpackage
    package consumer;
      import origin::*;
      class Base; string unrelated; endclass
      typedef Registry#(bit [7:0]) Alias;
      typedef Alias Again;
      class Child extends Again; int extra; endclass
    endpackage''')
    facts = scan_sv_sources([source])
    for name in ('Alias', 'Again'):
        assert facts[f'consumer::{name}'].direct_base == 'origin::Base'
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class',
                 'consumer::Child', '--out', str(output)], out=StringIO()) == 0
    data = json.loads((output / 'inheritance.json').read_text())
    lineage = data['classes'][0]['base_lineage']
    assert [item['symbol'] for item in lineage] == ['origin::Base', 'consumer::Again']


@pytest.mark.parametrize('ranges,width,shape', [
    ('[19:16]', 4, None), ('[-2:-5]', 4, None), ('[2:5]', 4, None),
    ('[5:4][2:5]', 8, [2, 4]),
])
def test_packed_ranges_preserve_native_declaration_and_value_shape(tmp_path, ranges, width, shape):
    source = tmp_path / 'packed_ranges.sv'
    source.write_text(f'''package ranges;
      typedef bit {ranges} Value;
      typedef struct packed {{ bit {ranges} value; }} Record;
      class Item;
        bit {ranges} value;
        function bit {ranges} echo(input bit {ranges} data); return data; endfunction
      endclass
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--package', 'ranges',
                 '--out', str(output)], out=StringIO()) == 0
    data = json.loads((output / 'inheritance.json').read_text())
    field = data['classes'][0]['fields'][0]
    assert ranges in field['type']['sv'].replace(' ', '')
    annotation = svtypes.type_spec_from_identity(field['type']['svtypes'])
    schema = svtypes.schema_descriptor(svtypes.materialize_type_spec(annotation, location='test')).to_dict()['schema']
    assert schema['width'] == width
    assert schema.get('shape') == shape


@pytest.mark.parametrize('ranges', ['[12:5]', '[-2:-5]', '[2:5]', '[5:4][2:5]'])
@pytest.mark.parametrize('dimensions', ['[$]', '[]', '[2]', '[string]', '[2][$]', '[$][2]'])
def test_packed_ranges_under_containers_preserve_exact_ref_type(tmp_path, ranges, dimensions):
    source = tmp_path / 'packed_container.sv'
    source.write_text(f'''package packed_container;
      class Item;
        bit {ranges} data{dimensions};
        virtual task update(ref bit {ranges} data{dimensions}); endtask
      endclass
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'packed_container::Item',
                 '--out', str(output)], out=StringIO()) == 0
    data = json.loads((output / 'inheritance.json').read_text())
    item = data['classes'][0]
    bindings = [item['fields'][0]['type'], item['methods'][0]['parameters'][0]['type']]
    for binding in bindings:
        assert ranges in binding['sv'].replace(' ', '')
        assert binding['sv'].replace(' ', '').endswith(dimensions)
    support = '\n'.join(path.read_text() for path in output.rglob('*') if path.suffix in {'.sv', '.svh'})
    assert ranges in support.replace(' ', '')


def test_same_wire_collection_with_different_native_bounds_has_distinct_typedefs(tmp_path):
    from svx.generated_names import sv_name_scope
    from svx.inheritance import load_manifest, _sv_collection_typedef

    source = tmp_path / 'different_bounds.sv'
    source.write_text('''package different_bounds;
      class Item;
        virtual task update(ref bit [12:5] first[$], ref bit [7:0] second[$]); endtask
      endclass
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'different_bounds::Item',
                 '--out', str(output)], out=StringIO()) == 0
    parameters = load_manifest(output / 'inheritance.json').classes[0].methods[0].parameters
    assert parameters[0].type_binding.unified_type_name == parameters[1].type_binding.unified_type_name
    with sv_name_scope():
        first = _sv_collection_typedef(parameters[0].type_binding)
        second = _sv_collection_typedef(parameters[1].type_binding)
    assert first[0] != second[0]
    assert '[12:5]' in first[1].replace(' ', '')
    assert '[7:0]' in second[1].replace(' ', '')


def test_plain_mirror_reserves_receiver_for_constructor_virtual_calls(tmp_path):
    source = tmp_path / 'constructor.sv'
    source.write_text('''package p;
      class Item;
        int value;
        function new(int seed = 3); value = transform(seed); endfunction
        virtual function int transform(int seed); return seed + 1; endfunction
      endclass
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'p::Item',
                 '--out', str(output)], out=StringIO()) == 0
    sv = (output / 'mirrors.sv').read_text()
    py = (output / 'python/svx_mirror/p.py').read_text()
    assert '::enter(object_id, this)' in sv
    assert 'super.new(seed);' in sv
    assert '`SVX_COMPLETE_CONSTRUCTED_RECEIVER(' in sv
    method = sv.split('virtual function int transform', 1)[1].split('endfunction', 1)[0]
    assert method.index('this.__svx_reserve_early_receiver();') < method.index('svx_inheritance_call_python_function(')
    assert '__svx_direct_mirror_field_ids__' in py
    assert '_create_sv_with_direct_mirror(' in py


def test_randomization_hooks_preserve_method_qualifiers_and_validate(tmp_path):
    source = tmp_path / 'hooks.sv'
    source.write_text('''package p;
      virtual class Base;
        pure virtual function int check();
        static function int version(); return 7; endfunction
        function void pre_randomize(); endfunction
        function void post_randomize(); endfunction
      endclass
    endpackage''')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['p::Base'])
    methods = {m.name: m for m in manifest.classes[0].methods}
    assert methods['check'].virtual and methods['check'].pure_virtual
    assert methods['version'].is_static
    for name in ('pre_randomize', 'post_randomize'):
        assert not methods[name].is_static and not methods[name].pure_virtual
    output = tmp_path / 'generated'
    arguments = ['export', '--sv-source', str(source), '--class', 'p::Base', '--out', str(output)]
    assert main(arguments, out=StringIO()) == 0
    assert main([*arguments, '--check'], out=StringIO()) == 0


def test_mirror_handle_arguments_use_declared_base_target_and_live_identity(monkeypatch):
    class Mirror(SVMirror):
        __svx_foreign_class_id__ = 'sv://p/Child'
        __svx_foreign_class_ids__ = ('sv://p/Base', 'sv://p/Child')

    mirror = Mirror()
    mirror._svx_remote_object_id = 17
    monkeypatch.setattr(_native, 'inheritance_get', lambda oid: mirror if oid == 17 else None)
    codec = svtypes.RemoteRef['sv://p/Base']()
    normalize = _remote_ref_validator(codec)
    expected = svtypes.RemoteRefValue('sv://p/Base', 17)
    assert normalize(mirror) == expected
    assert normalize(expected) == expected
    assert normalize(None) is None
    collection = _remote_ref_validator(svtypes.Queue[svtypes.RemoteRef['sv://p/Base']]())
    assert collection([mirror, None]) == [expected, None]
    wrong = _remote_ref_validator(svtypes.RemoteRef['sv://p/Unrelated']())
    with pytest.raises(SVXInheritanceError, match='foreign object type mismatch'):
        wrong(mirror)
    monkeypatch.setattr(_native, 'inheritance_get', lambda oid: None)
    with pytest.raises(SVXInheritanceError, match='unknown or stale'):
        normalize(mirror)
    mirror._svx_remote_object_id = None
    with pytest.raises(SVXInheritanceError, match='unbound or retired'):
        normalize(mirror)


def test_class_value_graph_resolves_native_members_only_once():
    visits = Counter()

    class Node:
        genericClass = None
        def __init__(self, name, entries):
            self.name, self.entries = name, entries
        def __iter__(self):
            visits[self.name] += 1
            return iter(self.entries)
        def lookupName(self, name):
            visits['lookup'] += 1
            return next(entry for entry in self.entries if entry.name == name)

    leaf = Node('leaf', [])
    leaf.isClass = True
    alias = SimpleNamespace(name='Alias', kind=SimpleNamespace(name='TypeAlias'),
                            canonicalType=leaf, visibility=SimpleNamespace(name='Public'))
    root = Node('root', [alias])
    values = SourceValues({})
    for index in range(32):
        values.register_class_values(root, f'p::Owner{index}')
    assert visits == {'root': 1, 'leaf': 1}
    assert len(values.class_value_members) == 32


def test_class_value_cache_preserves_distinct_alias_paths(tmp_path):
    source = tmp_path / 'aliases.sv'
    source.write_text('''package p;
      class Leaf #(int WIDTH = 9);
        typedef enum bit [1:0] {Idle, Active} Mode;
      endclass
      class Root;
        typedef Leaf#(9) Left;
        typedef Leaf#(9) Right;
      endclass
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--type',
                 'p::Root::Left::Mode', 'p::Root::Right::Mode', '--out', str(output)],
                out=StringIO()) == 0
    manifest = json.loads((output / 'inheritance.json').read_text())
    assert {t['symbol'] for t in manifest['value_types']} >= {'p::Root::Left::Mode', 'p::Root::Right::Mode'}
