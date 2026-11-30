from io import StringIO
from pathlib import Path
import re

import pytest

pytest.importorskip('pyslang')


def test_ordinary_export_keeps_projected_python_int_ref_candidates(tmp_path):
    from svx.cli import main

    root = Path(__file__).resolve().parents[2]
    output = StringIO()
    result = main(['export', '--integrated', '--package', 'ref_alternating_pkg',
                   '--python-module', 'tests.integration.ref_alternating_entry',
                   '--sv-source', str(root/'tests/integration/ref_alternating.sv'),
                   '--sv-include-dir', str(root), '--out', str(tmp_path)], out=output)
    assert result == 0, output.getvalue()
    source = (tmp_path/'sv/source.sv').read_text()
    assert 'this.b_value, _svx__receiver_id, _svx__target_index, selectors, local_ids, fields, request, ok, response, error);' in source
    assert 'this.c_value, _svx__receiver_id, _svx__target_index, selectors, local_ids, fields, request, ok, response, error);' in source
    records = (tmp_path/'sv/support/source_call_records.svh').read_text()
    assert re.search(r'typedef\s+int\s+_svx__array_queue_int32\s*\[\$\]\s*;', records)
    assert 'ref svx_call_records_pkg::_svx__array_queue_int32 value' in source
    assert (tmp_path/'python/svx_bootstrap.py').exists()
    assert (tmp_path/'sv/sources.f').exists()


def test_nested_ref_cancellation_unwinds_independent_workers_before_legacy_depth_wait():
    root = Path(__file__).resolve().parents[2]
    invocation = (root/'sv/svx_inheritance.sv').read_text()
    cancellation = invocation.split('if (index >= 0) svx_proc_man::wait_for_cancel(index);', 1)[1]
    assert cancellation.index('_svx__ref_service_context::_svx__close_frames(worker);') < cancellation.index(
        'while (_svx__python_callback_depth(context_id) > callback_depth')
    assert '!svx_callback_contexts::ref_cancel_ready.exists(worker)' in cancellation
    service = (root/'sv/svx_ref_service.sv').read_text()
    close = service.split('static function void _svx__close_frames(process scope);', 1)[1].split('endfunction', 1)[0]
    assert 'closing_frames[frames[i]] = 1;' in close
    assert 'for (int i = frames.size() - 1; i >= 0; i--)' in close
    assert '_svx__ref_retire(frames[i], closed_ok, closed_error);' in close
    native = (root/'svx_runtime/src/ref_callbacks.cpp').read_text()
    retire = native.split('void _svx__ref_retire(', 1)[1].split('}', 1)[0]
    assert 'close_frame(identity, ok, error, true);' in retire
    assert '_svx__close_frames(owner);' in service
    assert 'for (int i = 0; i < native_frames[owner].size(); i++) closing_frames.delete(native_frames[owner][i]);' in service
    step = invocation.split('task automatic svx_ref_step_task(', 1)[1].split('endtask', 1)[0]
    assert step.index('_svx__frame_is_closing(identity)') < step.index('_svx__ref_step_native(identity,')
    assert 'error = "SVX_REF_CANCELLED";' in step


@pytest.mark.parametrize('scalar', [False, True])
def test_ref_only_collection_alias_is_emitted_without_ordinary_call_records(tmp_path, monkeypatch, scalar):
    from svx.cli import main

    root = Path(__file__).resolve().parents[2]
    module = tmp_path/'queue_ref_only.py'
    declaration = '''import svx
import svtypes
@svx.sv_mirror("sv://ref_only_pkg/A")
class AStub(svx.SVMirror):
    pass
@svx.inheritance_class()
class B(AStub):
    @svx.inheritance_method
    def edit(self, words: svtypes.Ref[svtypes.Queue[svtypes.Int]]) -> svx.Function:
        super().edit(words)
'''
    if scalar:
        declaration = declaration.replace('svtypes.Queue[svtypes.Int]', 'svtypes.Int')
    module.write_text(declaration)
    source = tmp_path/'source.sv'
    native = '''`include "sv/svx_defs.svh"
package ref_only_pkg;
  class A;
    virtual function void edit(ref int words[$]); words.push_back(1); endfunction
  endclass
  `SVX_PY_PROXY(BProxy, "py://queue_ref_only/B", A)
  class C extends BProxy;
  endclass
endpackage
'''
    if scalar:
        native = native.replace('ref int words[$]', 'ref int words').replace('words.push_back(1)', 'words++')
    source.write_text(native)
    monkeypatch.syspath_prepend(str(tmp_path))
    output = StringIO()
    generated = tmp_path/'generated'
    assert main(['export', '--integrated', '--package', 'ref_only_pkg',
                 '--python-module', 'queue_ref_only', '--sv-source', str(source),
                 '--sv-include-dir', str(root), '--out', str(generated)], out=output) == 0, output.getvalue()
    records = (generated/'sv/support/source_call_records.svh').read_text()
    if not scalar:
        assert re.search(r'typedef\s+int\s+_svx__array_queue_int32\s*\[\$\]\s*;', records)
    assert 'interface class _svx__ref_edit_' in records
    assert 'extends svtypes_pkg::sv_object' not in records
