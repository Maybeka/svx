import json
import re
from io import StringIO
from dataclasses import replace
from pathlib import Path

import pytest

from svx.cli import main
from svx.generated_names import sv_name_scope
from svx.ref_pump_routes import TaskPumpRoutes, _Table


def tables(count=8, *, incompatible=False):
    result = []
    for source in range(count):
        identity = f'sv://p/Driver#work{source}'
        declarations = {'value': f'ref bit [{source + 7}:0] value',
                        'amount': f'const ref {"string" if incompatible and source == 0 else "int"} amount'}
        routes = [('_svx__invoke', f'own{source}', ('value', 'amount'))]
        routes.extend((f'_svx__invoke:sv://p/Driver#work{target}', f'target{target}', ('amount',))
                      for target in range(count) if target != source)
        result.append(_Table(identity, False, declarations, tuple(routes), 'operation', 'state',
                             ('        state.ok = 0; state.error = "original default";',), f'MARKER{source}'))
    return result


def branches(text):
    result = {}
    for line in text.splitlines():
        match = re.fullmatch(r'\s*("(?:[^"\\]|\\.)*"):\s*(\w+\([^;]+\);)\s*', line)
        if match:
            result[json.loads(match[1])] = match[2]
    return result


def test_shared_table_preserves_every_route_and_own_explicit_rejection():
    with sv_name_scope():
        pool = TaskPumpRoutes()
        pool.tables = tables()
        source = []
        for index, table in enumerate(pool.tables):
            source.extend([f'BEGIN{index}', table.marker, f'END{index}'])
        emitted = '\n'.join(pool.finish(source))
    assert emitted.count('task _svx__root_dispatch(') == 1
    helper = emitted[emitted.index('    task _svx__root_dispatch('):]
    assert 'const ref int amount' in helper
    assert 'ref bit [' not in helper
    assert 'input _svx__ref_task_state _svx__state' in helper
    shared = branches(helper)
    assert len(shared) == 8
    all_slots = set(shared) | {'_svx__invoke', 'unknown', '_svx__field:123:value'}
    for index, table in enumerate(pool.tables):
        chunk = emitted.split(f'BEGIN{index}\n')[1].split(f'\nEND{index}')[0]
        exceptions = branches(chunk)
        missing = set(re.findall(r'state\.slot == ("[^"\n]+")', chunk))
        missing = {json.loads(value) for value in missing}
        assert missing == {'_svx__invoke:' + table.source}
        expected = {row[0]: table.call(row) for row in table.routes}
        for slot in all_slots:
            actual = exceptions.get(slot)
            if actual is None and slot not in missing:
                actual = shared.get(slot)
                if actual is not None:
                    actual = actual.replace('_svx__operation', 'operation').replace('_svx__state', 'state')
            assert actual == expected.get(slot), (index, slot)
        assert 'state.error = "original default"' in chunk
        assert 'if (!' in chunk


def test_small_or_incompatible_tables_keep_original_inline_body():
    for entries in (tables(4), tables(incompatible=True)):
        pool = TaskPumpRoutes()
        pool.tables = entries
        with sv_name_scope():
            assert pool.finish([table.marker for table in entries]) == [line for table in entries for line in table.inline()]


def test_same_prototype_tasks_share_request_loop_not_per_request_forwarder(tmp_path):
    source = tmp_path / 'source.sv'
    source.write_text('package p; class Driver;\n' + '\n'.join(
        f'virtual task work{i}(ref int value, const ref int amount); endtask' for i in range(4)) +
        '\nendclass endpackage')
    output = tmp_path / 'output'
    assert main(['export', '--sv-source', str(source), '--package', 'p', '--out', str(output)],
                out=StringIO()) == 0
    text = (output / 'mirrors.sv').read_text()
    assert text.count('task _svx__ref_pump(') == 1
    assert 'task _svx__root_dispatch(' not in text
    assert 'output bit _svx__capture_pending' in text
    assert 'output svx_field_operation _svx__operation' in text
    assert '"_svx__invoke": _svx__route_index = _svx__source_index;' in text
    for index in range(4):
        assert f'"sv://p/Driver#work{index}.value"' in text
        assert f'_svx__ref_pump(value, amount, _svx__state, {index},' in text


@pytest.mark.parametrize('array,holders', [('', 2), ('[$]', 3), ('[2]', 3)])
def test_native_holders_share_implementation_but_keep_source_capture(tmp_path, array, holders):
    source = tmp_path / 'source.sv'
    source.write_text('package p; class Driver; int stored[$];\n' + '\n'.join(
        f'virtual task work{i}(ref int value{array}, const ref int amount); endtask'
        for i in range(4)) + '\nendclass endpackage')
    output = tmp_path / 'output'
    assert main(['export', '--sv-source', str(source), '--package', 'p', '--out', str(output)],
                out=StringIO()) == 0
    text = (output / 'mirrors.sv').read_text()
    assert len(re.findall(r'    task _svx__hold_work\w*\(', text)) == holders
    assert len(re.findall(r'    task _svx__serve_work\w*\(', text)) == holders
    from pyslang import SourceManager
    from pyslang.syntax import SyntaxTree
    manager = SourceManager()
    manager.addUserDirectories(str(output))
    manager.addUserDirectories(str(Path(__file__).resolve().parents[2]))
    tree = SyntaxTree.fromFile(str(output / 'mirrors.sv'), manager)
    assert not tree.diagnostics
    text = str(tree.root)
    # Every callback still resumes through its own pump and owns its fork.
    for index in range(4):
        capture = text.split(f'task _svx__capture_work{index}_value(', 1)[1].split('endtask', 1)[0]
        assert f'_svx__hold_work0_value(_svx__selected, _svx__endpoint, _svx__state.leases, value, amount, "sv://p/Driver#work{index}");' in capture
        assert f'_svx__pump_work{index}(value, amount, _svx__state);' in capture
        assert 'fork' in capture and 'join' in capture
    assert '{_svx__source_context, ".value"}' in text
    assert 'ok, error, _svx__value_context)' in text
    if array:
        assert '{_svx__source_context, ".value_item"}' in text


def test_native_holder_key_preserves_full_roots_and_target_contract(tmp_path):
    from svx.declarations import manifest_from_declarations
    from svx.ref_generation import native_acquisition_key

    source = tmp_path / 'source.sv'
    source.write_text('package p; class Driver; '
                      'virtual task work0(ref int value); endtask '
                      'virtual task work1(ref int value); endtask endclass endpackage')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('p',))
    first, second = model.classes[0].methods
    parameter = first.parameters[0]
    original = native_acquisition_key(first, parameter)
    assert original is not None and original == native_acquisition_key(second, second.parameters[0])
    changed = replace(parameter, direction='const ref')
    assert original != native_acquisition_key(replace(first, parameters=(changed,)), changed)
    changed = replace(parameter, ref_layout_json=None)
    assert native_acquisition_key(replace(first, parameters=(changed,)), changed) is None
    assert original != native_acquisition_key(replace(first, is_static=True), parameter)
    target = first.ref_native_candidates[0]
    altered = replace(target, parameters=(replace(parameter, direction='const ref'),))
    assert original != native_acquisition_key(
        replace(first, ref_native_candidates=(altered, *first.ref_native_candidates[1:])), parameter)
    assert native_acquisition_key(replace(first, ref_native_candidates=()), parameter) is None
