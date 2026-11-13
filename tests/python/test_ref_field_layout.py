import json
from io import StringIO

import pytest
import svtypes

from svx.cli import main
from svx.declarations import _svtypes_binding, manifest_dict, manifest_from_declarations
from svx.errors import SVXInheritanceError
from svx.inheritance import _parse_field, parse_manifest


@pytest.mark.parametrize('use_type', [False, True])
def test_export_fields_keep_source_native_layout_and_inherited_owner(tmp_path, use_type):
    source = tmp_path / 'fields.sv'
    source.write_text('''interface bus; int status; endinterface
    package types_pkg;
      typedef enum bit [2:0] {IDLE, BUSY} State;
      typedef bit [12:5] Bytes[$];
      typedef struct { State states[2]; Bytes bytes; } Packet;
      typedef Packet Rows[string];
      class Item; endclass
      class Base;
        Rows rows;
        Item handles[$];
        virtual bus ports[2];
        local int hidden;
      endclass
    endpackage
    package target_pkg;
      class Driver extends types_pkg::Base; int count; endclass
    endpackage''', encoding='utf-8')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'target_pkg::Driver',
                 '--out', str(output), *(['--use-type-reference'] if use_type else [])],
                out=StringIO()) == 0
    raw = json.loads((output / 'inheritance.json').read_text())
    assert raw['schema_version'] == '2.12.0'
    driver = next(item for item in raw['classes'] if item['symbol'] == 'target_pkg::Driver')
    base = next(item for item in driver['base_lineage'] if item['symbol'] == 'types_pkg::Base')
    fields = {field['name']: field for field in base['fields']}
    assert set(fields) == {'rows', 'handles', 'ports'}
    rows = fields['rows']['ref_layout']
    assert rows['sv'] == 'types_pkg::Rows' and rows['key_sv'] == 'string'
    assert rows['element']['sv'] == 'types_pkg::Packet'
    members = rows['element']['members']
    assert members['states']['element'] == {'sv': 'types_pkg::State'}
    assert members['bytes']['sv'] == 'types_pkg::Bytes'
    assert members['bytes']['element'] == {'sv': 'bit[12:5]'}
    assert fields['handles']['ref_layout'] == {
        'sv': 'types_pkg::Item [$]', 'element': {'sv': 'types_pkg::Item'}}
    assert fields['ports']['ref_layout'] == {
        'sv': 'virtual bus [2]', 'element': {'sv': 'virtual bus'}}
    assert driver['fields'][0]['ref_layout'] == {'sv': 'int'}
    assert manifest_dict(parse_manifest(raw)) == raw


@pytest.mark.parametrize('layout,match', [
    ({'sv': 'int', 'element': {'sv': 'int'}}, 'non-container'),
    ({'sv': ''}, 'nonempty'),
    ({'sv': 'int', 'extra': True}, 'unknown.*extra'),
])
def test_invalid_field_layout_reports_owner_field_and_layout_context(layout, match):
    with pytest.raises(SVXInheritanceError, match=match) as caught:
        _parse_field({'name': 'count', 'type': _svtypes_binding(svtypes.Int, where='test'),
                      'ref_layout': layout}, 'sv://pkg/Driver.fields.count')
    assert 'sv://pkg/Driver.fields.count.ref_layout' in str(caught.value)


def test_manual_legacy_field_has_no_inferred_native_layout():
    field = _parse_field({'name': 'count', 'type': _svtypes_binding(svtypes.Int, where='test')},
                         'Driver.count')
    assert field.ref_layout_json is None
    assert 'ref_layout' not in field.type_binding.runtime_spec()


def test_field_native_layout_is_not_part_of_runtime_value_contract():
    declaration = {'name': 'count', 'type': _svtypes_binding(svtypes.Int, where='test')}
    old = _parse_field(declaration, 'Driver.count')
    current = _parse_field({**declaration, 'ref_layout': {'sv': 'int'}}, 'Driver.count')
    assert json.loads(current.ref_layout_json) == {'sv': 'int'}
    assert current.type_binding.runtime_spec() == old.type_binding.runtime_spec()


def test_excluded_fields_are_not_resolved_for_native_layout(tmp_path):
    source = tmp_path / 'excluded.sv'
    source.write_text('package fields_pkg; class Driver; int count; semaphore hidden; '
                      'endclass endpackage', encoding='utf-8')
    manifest = manifest_from_declarations(sv_source_files=[source],
        sv_class_targets=['fields_pkg::Driver'], sv_exclude_members=['hidden'])
    assert [field.name for field in manifest.classes[0].fields] == ['count']
    assert json.loads(manifest.classes[0].fields[0].ref_layout_json) == {'sv': 'int'}


@pytest.mark.parametrize('native', ['string', 'real', 'shortreal'])
@pytest.mark.parametrize('shape', ['[$]', '[]', '[2]', '[string][2][$]'])
def test_nonintegral_native_fields_and_ref_parameters_have_valid_declarators(tmp_path, native, shape):
    source = tmp_path / 'nonintegral.sv'
    source.write_text('package native_fields; class Driver; '
                      f'{native} values{shape}; virtual task visit(ref {native} values{shape}); '
                      'endtask endclass endpackage', encoding='utf-8')
    manifest = manifest_from_declarations(sv_source_files=[source],
                                         sv_class_targets=['native_fields::Driver'])
    driver, = manifest.classes
    field_layout = json.loads(driver.fields[0].ref_layout_json)
    parameter_layout = json.loads(driver.methods[0].parameters[0].ref_layout_json)
    assert field_layout == parameter_layout
    assert field_layout['sv'] == native + ' ' + shape
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'native_fields::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    text = (output / 'mirrors.sv').read_text(encoding='utf-8')
    assert f'ref {native} value,' in text
