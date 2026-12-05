import os
import json
from pathlib import Path
import subprocess
import sys

import pytest

pytest.importorskip('pyslang')


@pytest.mark.parametrize('source_first', [False, True])
@pytest.mark.parametrize('whole_package', [False, True])
def test_package_type_graph_with_alternating_and_native_families(tmp_path, source_first, whole_package):
    root = Path(__file__).resolve().parents[2]
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
    selection = (['--package', 'export_chain_pkg'] if whole_package else
                 ['--class', 'export_chain_pkg::C', 'export_chain_pkg::CLeaf'])
    arguments = [sys.executable, '-m', 'svx', 'export', '--audit', '--integrated', *selection, '--python-module',
                 'tests.integration.package_export_alternating', '--sv-source',
                 str(root / 'tests/integration/package_export_alternating.sv'),
                 '--sv-include-dir', str(root), '--out', str(tmp_path)]
    result = subprocess.run(arguments, env=environment, text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    artifact = json.loads((tmp_path / 'artifacts.json').read_text(encoding='utf-8'))
    assert artifact['systemverilog_startup'] == 'svx_exports_pkg::initialize'
    generated = (tmp_path / 'sv' / 'source.sv').read_text(encoding='utf-8')
    native_enum = generated.index('typedef enum bit [3:0]')
    records = generated.index('lineage_records.sv')
    first_mirror = generated.index('class _svx_mirror_A')
    assert native_enum < records < first_mirror
    if whole_package:
        native = generated.index('endpackage\n', generated.index('package export_chain_pkg;'))
        calls = generated.index('package svx_package_calls_16_export_chain_pkg;')
        assert native < calls
        support = generated.index('package svx_package_callable_handles_pkg;')
        assert native < support < calls
        assert 'svx_class_reference#(export_chain_handles::Token, "sv://export_chain_handles/Token")' in generated[support:calls]
        early = generated.index('package svx_lineage_vif_handles_pkg;')
        assert early < generated.index('package export_chain_pkg;')
        assert 'this.value._svx__vif_call_7_control_set_state(' in generated[early:native]
        assert 'import svx_lineage_vif_handles_pkg::_svx__ref_virtual_export_chain_bus_control;' in generated[calls:]
        assert generated.count('class _svx__ref_virtual_export_chain_bus_controlEndpoint implements') == 1
        assert generated.count('class _svx__ref_virtual_export_chain_bus_control_queue_handle;') == 1
        assert 'import svx_package_callable_handles_pkg::*;' in generated[calls:]
        assert 'svx_package_callable_handles_pkg::_svx__ref_virtual_export_chain_bus_control_dynamic_handle::native_type' in generated[calls:]
        assert 'export_chain_pkg::Controls _svx__value_outgoing;' in generated[calls:]
    program = f'''
from pathlib import Path
from svx import runtime
if {source_first!r}:
    import tests.integration.package_export_alternating
else:
    from svx_mirror.export_chain_pkg import CLeaf
runtime._load_artifact_manifest(Path({str(tmp_path / 'artifacts.json')!r}), runtime._read_svtypes_capabilities())
from tests.integration.package_export_alternating import B
from svx_mirror.export_chain_pkg import A, C, CLeaf
assert issubclass(B, A) and issubclass(C, B)
assert CLeaf.__bases__ == (C,)
namespace = {{}}
exec('from svx_mirror.export_chain_pkg import *', namespace)
assert namespace['CLeaf'] is CLeaf and namespace['C'] is C
if {whole_package!r}:
    from svx_mirror.export_chain_pkg import NativeBase, NativeDriver
    assert NativeDriver.__bases__ == (NativeBase,)
    assert namespace['NativeDriver'] is NativeDriver
    assert callable(namespace['scale']) and callable(namespace['advance'])
    assert callable(namespace['echo_mode']) and int(namespace['Mode'].ACTIVE) == 14
'''
    environment['PYTHONPATH'] = os.pathsep.join([str(tmp_path / 'python'), *sys.path])
    imported = subprocess.run([sys.executable, '-c', program], env=environment,
                              text=True, capture_output=True, timeout=30)
    assert imported.returncode == 0, imported.stdout + imported.stderr


@pytest.mark.parametrize('layout', ['one-source', 'shared-unit', 'whole-packages'])
def test_alternating_nominal_records_across_consumer_packages(tmp_path, layout):
    root = Path(__file__).resolve().parents[2]
    fixtures = root / 'tests' / 'integration'
    source = tmp_path / 'chain.sv'
    base = (fixtures / 'package_export_alternating.sv').read_text(encoding='utf-8')
    derived = (fixtures / 'package_export_alternating_derived.sv').read_text(encoding='utf-8')
    sv_sources = ['--sv-source', str(source)]
    if layout == 'shared-unit':
        source.write_text(base, encoding='utf-8')
        sv_sources += ['--sv-source', str(fixtures / 'package_export_alternating_derived.sv'),
                       '--sv-compilation-unit']
    else:
        source.write_text(base + '\n' + derived, encoding='utf-8')
    output = tmp_path / 'generated'
    selection = (['--package', 'export_chain_pkg', 'export_chain_derived_pkg'] if layout == 'whole-packages'
                 else ['--class', 'export_chain_derived_pkg::RemoteLeaf',
                       '--callable', 'export_chain_derived_pkg::echo_late'])
    result = subprocess.run(
        [sys.executable, '-m', 'svx', 'export', '--integrated', '--audit', *selection, '--python-module',
         'tests.integration.package_export_alternating', *sv_sources,
         '--sv-include-dir', str(root), '--out', str(output)],
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path)),
        text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    generated = (output / 'sv' / 'source.sv').read_text(encoding='utf-8')
    base, derived = generated.split('package export_chain_derived_pkg;', 1)
    assert 'lineage_records.sv' in base and 'lineage_records.sv' in derived
    assert 'LateSample' not in base
    assert 'import export_chain_pkg::_svx__call_' in derived
    assert 'import export_chain_pkg::*;' not in derived.split('endpackage', 1)[0]
