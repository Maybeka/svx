from io import StringIO
import json

import pytest

from svx.cli import main
from svx.declarations import manifest_from_declarations
from svx.errors import SVXInheritanceError
from svx.sv_value_scan import SourceValues


def test_exact_package_values_do_not_inventory_unselected_classes(tmp_path, monkeypatch):
    source = tmp_path / 'values.sv'
    source.write_text('''package p;
      typedef enum bit [1:0] {Idle, Active} Mode;
      typedef struct { Mode mode; int count; } Packet;
      parameter int ANSWER = 7;
      class Unselected #(int WIDTH = 8);
        typedef bit [WIDTH-1:0] Word;
        typedef enum bit [1:0] {Ready, Done} LocalMode;
      endclass
    endpackage''')

    def unnecessary(*args):
        pytest.fail('exact package values must not inventory unrelated class members')

    monkeypatch.setattr(SourceValues, '_class_value_entries', unnecessary)
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--type', 'p::Packet',
                 '--constant', 'p::ANSWER', '--out', str(output)], out=StringIO()) == 0
    data = json.loads((output / 'inheritance.json').read_text())
    assert not data['classes']
    assert {item['symbol'] for item in data['value_types']} == {'p::Packet', 'p::Mode'}
    assert [item['symbol'] for item in data['constants']] == ['p::ANSWER']


def test_exact_package_aliases_keep_generic_class_enum_and_container_dependencies(tmp_path):
    source = tmp_path / 'dependencies.sv'
    source.write_text('''package origin;
      class Holder #(int WIDTH = 4);
        typedef enum bit [WIDTH-1:0] {Idle=0, Active=3} Mode;
        typedef struct { Mode mode; bit [WIDTH-1:0] data; } Item;
      endclass
      typedef Holder#(9) Wide;
      typedef Wide::Mode ModeAlias;
      typedef Wide::Item ItemAlias;
    endpackage
    package consumer;
      typedef origin::ModeAlias Mode;
      typedef origin::ItemAlias Item;
      typedef Item Items[$];
    endpackage''')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--type', 'origin::ModeAlias',
                 'origin::ItemAlias', 'consumer::Items', '--out', str(output)], out=StringIO()) == 0
    data = json.loads((output / 'inheritance.json').read_text())
    assert {'origin::ModeAlias', 'origin::ItemAlias', 'consumer::Items'} <= {
        item['symbol'] for item in data['value_types']}
    assert not data['classes']


@pytest.mark.parametrize('selector', ['p::Holder::Mode', 'p::*::Mode', 'Mode'])
def test_class_relative_and_wildcard_value_selection_keeps_full_path(tmp_path, monkeypatch, selector):
    source = tmp_path / 'scoped.sv'
    source.write_text('package p; class Holder; typedef enum bit {Idle, Active} Mode; endclass endpackage')
    seen = []
    original = SourceValues._class_value_entries

    def entries(self, native):
        seen.append(native.name)
        return original(self, native)

    monkeypatch.setattr(SourceValues, '_class_value_entries', entries)
    model = manifest_from_declarations(sv_source_files=[source], sv_type_targets=[selector])
    assert seen
    assert any(item.symbol == 'p::Holder::Mode' for item in model.value_types)


def test_missing_exact_package_value_keeps_selector_context(tmp_path):
    source = tmp_path / 'missing.sv'
    source.write_text('package p; typedef int Present; endpackage')
    with pytest.raises(SVXInheritanceError, match="SV type selector 'p::Absent' matched no"):
        manifest_from_declarations(sv_source_files=[source], sv_type_targets=['p::Absent'])
