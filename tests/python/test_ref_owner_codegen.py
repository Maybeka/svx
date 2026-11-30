from io import StringIO

from svx.cli import main


def test_field_capture_keeps_foreign_callback_roots_without_extra_export_targets(tmp_path):
    from svx.declarations import manifest_from_declarations
    from svx.ref_field_roots import entry_name

    manifest = manifest_from_declarations(sv_source_files=['tests/integration/ref_root_lease.sv'],
                                          sv_package_targets=['ref_root_lease_pkg'])
    assert {owner.symbol for owner in manifest.classes} == {
        'ref_root_lease_pkg::Driver', 'ref_root_lease_pkg::Owner', 'ref_root_lease_pkg::Sink'}
    source = next(owner for owner in manifest.classes if owner.name == 'Driver')
    callback = next(method for method in source.methods if method.name == 'self_work')
    owner = next(owner for owner in manifest.classes if owner.name == 'Owner')
    assert callback.ref_capture_id is not None
    assert callback.canonical_id in {method.canonical_id for method in owner.ref_callback_sources}
    output = tmp_path/'generated'
    assert main(['export', '--sv-source', 'tests/integration/ref_root_lease.sv',
                 '--package', 'ref_root_lease_pkg', '--out', str(output)], out=StringIO()) == 0
    text = (output/'mirrors.sv').read_text()
    field_support = (output/'support/mirrors_fields.svh').read_text()
    transport = (output/'support/mirrors_call_records.svh').read_text()
    assert f'interface class {callback.ref_capture_id}#(' in transport
    assert f'virtual task {entry_name(callback)}(' in text
    assert f'_svx__root_provider.{entry_name(callback)}(' in text
    assert 'ref ref_root_lease_pkg::packet_t _svx__source_1' in field_support
    assert 'request.native_call._svx__has_roots()' in field_support
    assert '"sv://ref_root_lease_pkg/Sink#mix":' in field_support


def test_inherited_virtual_override_keeps_its_field_capture_context(tmp_path):
    from svx.declarations import manifest_from_declarations

    source = tmp_path/'capture.sv'
    source.write_text('''package capture;
      typedef int Words[$];
      class Base; virtual task update(ref Words words); endtask endclass
      class Derived extends Base; task update(ref Words words); endtask endclass
      class Owner; Words values; endclass
    endpackage''')
    manifest = manifest_from_declarations(sv_source_files=[source], sv_package_targets=['capture'])
    methods = [method for owner in manifest.classes if owner.name in {'Base', 'Derived'}
               for method in owner.methods if method.name == 'update']
    assert len(methods) == 2
    assert all(method.ref_capture_id is not None for method in methods)
    assert len({method.ref_capture_id for method in methods}) == 2
    owner = next(owner for owner in manifest.classes if owner.name == 'Owner')
    assert {method.ref_capture_id for method in methods} <= {
        method.ref_capture_id for method in owner.ref_callback_sources}


def test_root_ref_task_reuses_field_provider_in_joined_continuation(tmp_path):
    from pathlib import Path
    from pyslang import SourceManager
    from pyslang.syntax import SyntaxTree

    source = tmp_path / 'owner.sv'
    source.write_text('package owners; class Driver; int words[$]; '
                      'virtual task update(ref int value); endtask '
                      'endclass endpackage', encoding='utf-8')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'owners::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    manager = SourceManager()
    manager.addUserDirectories(str(output))
    manager.addUserDirectories(str(Path(__file__).resolve().parents[2]))
    tree = SyntaxTree.fromFile(str(output / 'mirrors.sv'), manager)
    assert not tree.diagnostics
    text = str(tree.root)
    pump = text[text.index('task _svx__pump_update('):]
    pump = pump[:pump.index('endtask')]
    assert '_svx__ref_task_pump::_svx__resolve_field(' in pump
    assert '_svx__root_provider._svx__capture_roots_update_0(_svx__field_id, _svx__operation,' in pump
    assert '$cast(_svx__root_provider, _svx__provider)' in pump
    assert '_svx__state.leases, value);' in pump
    assert '_svx__pump_update(value, _svx__state);' in pump
    assert 'join_none' not in pump and 'join' in {line.strip() for line in pump.splitlines()}
    assert 'unknown or released Ref parameter/lease' in pump


def test_owner_capture_reuses_holding_services_per_native_type(tmp_path):
    source = tmp_path / 'owners.sv'
    source.write_text('''package owners;
      class Base; int inherited[$]; endclass
      class Driver extends Base;
        int first[$]; int second[$]; int fixeds[2];
        typedef struct { int values[$]; } Packet;
        Packet packets[$];
      endclass
    endpackage''', encoding='utf-8')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'owners::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    text = (output / 'mirrors.sv').read_text(encoding='utf-8')
    assert 'svx_function_dispatchable, _svx__ref_field_owner;' in text
    assert 'virtual task _svx__capture_field(' in text
    assert '"sv://owners/Driver.first": _svx__field_Driver_inherited_slots::_svx__capture(this.first,' in text
    assert '"sv://owners/Driver.second": _svx__field_Driver_inherited_slots::_svx__capture(this.second,' in text
    assert '"sv://owners/Base.inherited": _svx__field_Driver_inherited_slots::_svx__capture(this.inherited,' in text
    assert '_svx__field_Driver_second_slots' not in text
    assert '_svx__field_Driver_fixeds_slots' not in text
    definitions = (output / 'support/mirrors_fields.svh').read_text(encoding='utf-8')
    assert '_svx__next(request, stop)' not in text
    assert '_svx__next(request, stop)' in definitions
    assert 'static task _svx__capture(ref int value[$],' in definitions
    assert 'static task _svx__capture(ref owners::Driver::Packet value[$],' in definitions
    assert 'missing field path' in text and 'native field borrowing is not generated' in text
    assert '_svx__endpoint._svx__invalidate({_svx__field_id, ": ", "invalid Ref element index"});' in definitions


def test_fixed_only_owner_does_not_emit_unused_capture_capability(tmp_path):
    source = tmp_path / 'fixed.sv'
    source.write_text('package owners; class Driver; int count; int fixeds[2]; '
                      'endclass endpackage', encoding='utf-8')
    output = tmp_path / 'generated'
    assert main(['export', '--sv-source', str(source), '--class', 'owners::Driver',
                 '--out', str(output)], out=StringIO()) == 0
    text = (output / 'mirrors.sv').read_text(encoding='utf-8')
    assert '_svx__ref_field_owner' not in text
    assert '_svx__capture_field(' not in text
    assert '_slots;' not in text
