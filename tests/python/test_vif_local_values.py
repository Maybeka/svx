import io
import json
from pathlib import Path

import pytest

from svx.cli import main
from svx.declarations import manifest_dict
from svx.errors import SVXInheritanceError
from svx.inheritance import load_manifest, parse_manifest

pytest.importorskip("pyslang")

SOURCE = Path(__file__).parents[1] / "integration" / "vif_local_enum.sv"


def export(output, *mode, sources=(SOURCE, SOURCE.with_name("vif_local_enum_api.sv"))):
    arguments = [argument for source in sources for argument in ("--sv-source", str(source))]
    return main(["export", "--class", "local_enum_api::Owner", *arguments,
                 "--out", str(output), *mode], out=io.StringIO())


def test_local_value_calls_put_typed_records_inside_original_interface(tmp_path):
    assert export(tmp_path, "--integrated", "--audit", "--sv-compilation-unit") == 0
    manifest_path = tmp_path / "inheritance.json"
    manifest = load_manifest(manifest_path)
    assert parse_manifest(manifest_dict(manifest), source_path=manifest_path) == manifest
    assert {value.symbol: value.interface_owner for value in manifest.value_types} == {
        "local_enum_bus::Mode": "local_enum_bus",
        "local_enum_bus::Packet": "local_enum_bus",
        "local_enum_bus::Message": "local_enum_bus",
        "local_enum_bus::Sample": "local_enum_bus",
    }
    text = (tmp_path / "sv" / "source.sv").read_text()
    native, shared = text.split("endinterface", 2)[1:]
    assert "typedef Mode SVXValue_14_local_enum_bus_Mode;" in native
    assert "typedef Packet SVXValue_14_local_enum_bus_Packet_t;" in native
    assert "typedef Message SVXValue_14_local_enum_bus_Message_t;" in native
    assert 'svx_pkg::svx_class_reference#(local_value_items::Item, "sv://local_value_items/Item")' in native
    assert 'svx_pkg::_svx__handle_codec#(virtual local_value_leaf.access)' in native
    assert 'svx_pkg::_svx__handle_codec_adapter#(virtual local_value_leaf.access,' in shared
    assert 'typedef virtual local_value_leaf.access _svx__vif_shape_' in native
    assert "function automatic void _svx__vif_call_4_view_update(" in native
    assert "task automatic _svx__vif_call_4_view_delayed(" in native
    assert "function automatic Mode _svx__vif_access_4_view_read_state();" in native
    assert "function automatic void _svx__vif_access_4_view_write_state(input Mode " in native
    assert "this.value._svx__vif_call_4_view_update(request, ok, response, error);" in shared
    assert "this.value._svx__vif_call_4_view_read_state(request, ok, response, error);" in shared
    assert "this.value._svx__vif_call_4_view_write_state(request, ok, response, error);" in shared
    assert "modport read_only(input state, packet_state, sample_state, import " in native
    assert "modport write_only(output state, packet_state, sample_state, import " in native
    assert "local_enum_bus::Mode" not in shared
    assert "local_enum_bus::Packet" not in shared
    assert "typedef SVXValue_14_local_enum_bus_Mode _svx__array_fixed2_enum [2];" in native
    assert "typedef Packet _svx__array_fixed2_struct[2];" in native
    view = (tmp_path / "python" / "svx_vif" / "local_enum_bus" / "view.py").read_text()
    assert "def hidden(" not in view and "_svx__vif_call_" not in view
    assert "def read_mode_queue(" in view and "def write_mode_queue(" in view
    readers = (tmp_path / "python" / "svx_vif" / "local_enum_bus" / "read_only.py").read_text()
    writers = (tmp_path / "python" / "svx_vif" / "local_enum_bus" / "write_only.py").read_text()
    assert "def read_state(" in readers and "def write_state(" not in readers
    assert "def write_state(" in writers and "def read_state(" not in writers
    assert "def read_packet_state(" in readers and "def write_packet_state(" not in readers
    assert "def write_sample_state(" in writers and "def read_sample_state(" not in writers


@pytest.mark.parametrize("include_interface", [False, True])
def test_local_value_operations_preserve_independent_units(tmp_path, include_interface):
    original = SOURCE
    if include_interface:
        original = tmp_path / "interface_root.sv"
        original.write_text(f'`include "{SOURCE.as_posix()}"\n')
    output = tmp_path / "generated"
    api = SOURCE.with_name("vif_local_enum_api.sv")
    assert export(output, "--integrated", "--audit", sources=(original, api)) == 0
    artifacts = json.loads((output / "artifacts.json").read_text())
    native, shared = [(output / unit).read_text() for unit in artifacts["systemverilog_compile_order"]]
    assert "function automatic void _svx__vif_call_4_view_update(" in native
    assert "package svx_exports_pkg;" not in native
    assert "this.value._svx__vif_call_4_view_update(request, ok, response, error);" in shared
    assert "local_enum_bus::Mode" not in shared


def test_local_value_calls_require_integrated_source_and_publish_no_partial_files(tmp_path):
    output = tmp_path / "generated"
    with pytest.raises(SVXInheritanceError, match="interface-local value operations require source integration"):
        export(output)
    assert not output.exists()


def test_interface_alias_of_package_struct_still_supports_direct_export(tmp_path):
    source = tmp_path / "package_value.sv"
    source.write_text("""
package data_types;
  typedef struct packed {bit [7:0] data;} Packet;
endpackage
interface local_enum_bus;
  typedef data_types::Packet Alias;
  function automatic Alias echo(input Alias payload);
    return payload;
  endfunction
  modport view(import echo);
endinterface
package local_enum_api;
  class Owner;
    static function virtual local_enum_bus.view get_bus();
      return null;
    endfunction
  endclass
endpackage
""")
    output = tmp_path / "generated"
    assert export(output, sources=(source,)) == 0
    manifest = load_manifest(output / "inheritance.json")
    assert any(value.symbol == "data_types::Packet" for value in manifest.value_types)
    assert all(value.interface_owner is None for value in manifest.value_types)


def test_local_nominal_value_codecs_are_specialized_by_native_interface_parameters(tmp_path):
    source = SOURCE.with_name("vif_local_specializations.sv")
    assert main(["export", "--package", "specialized_api", "--sv-source", str(source),
                 "--out", str(tmp_path), "--integrated", "--audit"], out=io.StringIO()) == 0
    manifest = load_manifest(tmp_path / "inheritance.json")
    enums = [value for value in manifest.value_types if value.name == "Mode"]
    assert {value.as_dict()["schema"]["width"] for value in enums} == {4, 9}
    assert len({value.symbol for value in enums}) == 2
    assert all(value.interface_owner == "specialized_bus" for value in enums)
    text = (tmp_path / "sv" / "source.sv").read_text()
    assert "_svx__vif_call_0_6_access_echo" in text and "_svx__vif_call_1_6_access_echo" in text


def test_local_type_parameter_specializations_isolate_native_record_bodies(tmp_path):
    source = SOURCE.with_name("vif_local_type_specializations.sv")
    assert main(["export", "--package", "typed_local_api", "--sv-source", str(source),
                 "--out", str(tmp_path), "--integrated", "--audit"], out=io.StringIO()) == 0
    manifest = load_manifest(tmp_path / "inheritance.json")
    packets = [value for value in manifest.value_types if value.name == "Packet"]
    enums = [value for value in manifest.value_types if value.name == "Mode"]
    assert {value.as_dict()["schema"]["fields"][0]["type"]["width"] for value in packets} == {4, 9}
    assert {value.as_dict()["schema"]["width"] for value in enums} == {4, 9}
    text = (tmp_path / "sv" / "source.sv").read_text()
    assert "typedef Packet SVXScopedValue_" in text
    assert "type(T) == type(int)" in text and "type(T) == type(string)" in text
    assert "W === 2" in text and "W === 5" in text
    assert "typedef Message SVXScopedValue_" in text
    assert "svx_pkg::_svx__handle_codec#(virtual typed_value_leaf.read_only)" in text
    assert "VIF codec specialization mismatch" in text


def test_unpacked_local_value_with_type_parameter_is_emitted_in_matching_scope(tmp_path):
    source = tmp_path / "type_parameter.sv"
    source.write_text("""
interface typed_bus #(parameter type T=bit[3:0]);
  typedef struct {T data;} Packet;
  function automatic Packet echo(input Packet value);
    return value;
  endfunction
  modport view(import echo);
endinterface
package local_enum_api;
  class Owner;
    static function virtual typed_bus.view get_bus();
      return null;
    endfunction
  endclass
endpackage
""")
    output = tmp_path / "generated"
    assert export(output, "--integrated", sources=(source,)) == 0
    text = (output / "sv/source.sv").read_text()
    assert "type(T) == type(bit[3:0])" in text or "type(T) == type(bit [3:0])" in text


@pytest.mark.parametrize("owners", ["unit", "module", "package"])
@pytest.mark.parametrize("cyclic", [False, True])
def test_local_nominal_vif_can_be_consumed_by_scoped_classes(tmp_path, owners, cyclic):
    source = SOURCE.with_name("vif_local_unit.sv")
    targets = ["$unit[0]::ScopedOwner"]
    if owners != "unit":
        targets.append("vif_local_unit_tb.ModuleOwner")
    callables = ["--callable", "scoped_local_api::get_bus"] if owners == "package" else []
    defines = ["-D", "SCOPED_VIF_CYCLE"] if cyclic else []
    assert main(["export", "--class", *targets, "--sv-source", str(source),
                 "--out", str(tmp_path), "--integrated", "--audit", *callables, *defines], out=io.StringIO()) == 0
    unit = (tmp_path / "sv" / "source.sv").read_text()
    assert unit.count("function automatic void _svx__vif_call_6_access_update(") == 1
    if cyclic:
        adapters = unit.split("package svx_scoped_vif_handles_pkg;", 1)[1].split("endpackage", 1)[0]
        assert "typedef class _svx__ref_virtual_scoped_local_bus_access;" in adapters
        assert "_svx__handle_codec_adapter#(virtual scoped_local_leaf.view," in adapters
        assert "this.value._svx__vif_call_4_view_bounce(" in adapters
        assert "this.value._svx__vif_call_6_access_reflect(" in adapters
    else:
        adapters = (tmp_path / "sv" / "native_handles.sv").read_text()
        assert "this.value._svx__vif_call_6_access_get_leaf(request, ok, response, error, SVXForwardedCodec_0::_svx__instance);" in adapters
        assert "this.value._svx__vif_call_6_access_get_leaves(request, ok, response, error, SVXForwardedCodec_1::_svx__instance);" in adapters
        assert "type SVXElementAdapter" in adapters
    assert "this.value._svx__vif_call_6_access_update(request, ok, response, error);" in adapters
    assert "scoped_local_bus::Mode" not in adapters
    if owners != "unit":
        assert (tmp_path / "python/svx_mirror_instance/vif_local_unit_tb/classes/__init__.py").exists()


def test_scoped_vif_cycles_keep_independent_source_units(tmp_path):
    fixture = SOURCE.with_name("vif_local_unit.sv").read_text(encoding="utf-8")
    definitions, marker, consumers = fixture.partition("package scoped_local_api;")
    assert marker
    native = tmp_path / "interfaces.sv"
    owners = tmp_path / "consumers.sv"
    native.write_text(definitions, encoding="utf-8")
    owners.write_text(marker + consumers, encoding="utf-8")
    output = tmp_path / "generated"
    assert main(["export", "--class", "$unit[1]::ScopedOwner", "vif_local_unit_tb.ModuleOwner",
                 "--callable", "scoped_local_api::get_bus", "--sv-source", str(native), "--sv-source", str(owners),
                 "--out", str(output), "--integrated", "--audit", "-D", "SCOPED_VIF_CYCLE"],
                out=io.StringIO()) == 0
    artifacts = json.loads((output / "artifacts.json").read_text())
    interfaces, consumers, _ = [(output / path).read_text() for path in artifacts["systemverilog_compile_order"]]
    assert interfaces.count("package svx_scoped_vif_handles_pkg;") == 1
    assert "package svx_scoped_vif_handles_pkg;" not in consumers
    assert "svx_scoped_vif_handles_pkg::_svx__ref_virtual_scoped_local_bus_access" in consumers
