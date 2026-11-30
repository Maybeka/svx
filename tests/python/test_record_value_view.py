from svx import inheritance
from svx.declarations import manifest_from_declarations


def test_sv_emitter_builds_records_in_its_existing_value_view(tmp_path, monkeypatch):
    source = tmp_path / 'values.sv'
    source.write_text('''package values_pkg;
typedef enum bit [1:0] {IDLE, BUSY} State;
typedef struct {State state; int count;} Record;
class Driver;
  function Record echo(input Record value); return value; endfunction
endclass
endpackage
''')
    manifest = manifest_from_declarations(
        sv_source_files=(source,), sv_class_targets=('values_pkg::Driver',))
    expected = inheritance.emit_sv_mirrors(manifest)
    records = inheritance._manifest_sv_record_types(manifest)
    assert len(records) == 2

    def forbidden(*args, **kwargs):
        raise AssertionError('SV emission already owns the codegen-name view')

    monkeypatch.setattr(inheritance, '_manifest_sv_record_types', forbidden)
    assert inheritance.emit_sv_mirrors(manifest) == expected
