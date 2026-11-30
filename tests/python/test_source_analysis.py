from contextlib import contextmanager
from types import ModuleType, SimpleNamespace

import pytest

import svx.sv_frontend as frontend
from svx.declarations import manifest_dict, manifest_from_declarations
from svx.sv_scan import _parse_sources, _pyslang, scan_sv_sources
from svx.sv_source_options import _source_parse_options


pytest.importorskip('pyslang')


def test_class_inventory_reuse_is_local_isolated_and_policy_sensitive(tmp_path, monkeypatch):
    import svx.sv_scan as scan
    from svx.sv_library_search import _SearchContext, _search

    source = tmp_path / 'aliases.sv'
    source.write_text('package p; class A; endclass typedef A Alias; endpackage')
    original = scan.compile_source_trees
    calls = []
    def compiled(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(scan, 'compile_source_trees', compiled)
    library = _SearchContext((), ())
    token = _search.set(library)
    try:
        with frontend.source_analysis():
            first = scan_sv_sources([source])
            assert 'p::Alias' in first
            first.clear()
            assert 'p::Alias' in scan_sv_sources([source])
            assert len(calls) == 1
            library.owners.append(object())
            assert 'p::Alias' in scan_sv_sources([source])
            assert len(calls) == 2
            with frontend.source_elaboration('packages'):
                assert 'p::Alias' in scan_sv_sources([source])
            assert len(calls) == 3
        with frontend.source_analysis():
            assert 'p::Alias' in scan_sv_sources([source])
        assert len(calls) == 4
    finally:
        _search.reset(token)


@pytest.mark.parametrize('shared', [False, True])
def test_raw_syntax_shared_across_semantic_consumers(tmp_path, shared):
    source = tmp_path / 'driver.sv'
    source.write_text('package drivers; class Base; int count; '
                      'virtual function int status(); return count; endfunction '
                      'endclass endpackage', encoding='utf-8')
    module = ModuleType('analysis_driver')
    exec('import svx\n@svx.sv_mirror("sv://drivers/Base")\n'
         'class Mirror(svx.SVMirror): pass\n@svx.inheritance_class()\n'
         'class Driver(Mirror): pass\n', module.__dict__)
    kwargs = dict(python_modules=[module], sv_source_files=[source], sv_compilation_unit=shared)
    expected = manifest_dict(manifest_from_declarations(**kwargs))
    with frontend.source_analysis() as analysis:
        actual = manifest_dict(manifest_from_declarations(**kwargs))
    assert actual == expected
    assert analysis.parse_batches == 1
    assert analysis.syntax_reuses >= 5
    assert analysis.parse_seconds > 0


def test_audited_export_retains_model_without_rebuilding_discovery_semantics(tmp_path, monkeypatch):
    from io import StringIO
    from svx.cli import main
    from tests.python.test_semantic_handle_discovery import source_file

    source = source_file(tmp_path)
    sessions = []
    original = frontend.source_analysis
    @contextmanager
    def observed():
        with original() as state:
            sessions.append(state)
            yield state
    monkeypatch.setattr(frontend, 'source_analysis', observed)
    args = ['export', '--audit', '--class', 'p::A', '--sv-source', str(source),
            '--out', str(tmp_path / 'generated')]
    assert main(args, out=StringIO()) == 0
    assert len(sessions) == 1
    discovery = sessions[0]
    assert discovery.parse_batches == 0
    assert discovery.class_fact_builds > 0
    assert main(args + ['--check'], out=StringIO()) == 0
    assert len(sessions) == 2 and sessions[-1].parse_batches == 0
    assert sessions[-1].source_manager is not discovery.source_manager
    assert frontend._analysis.get() is None


def test_sessions_do_not_retain_previous_source_bytes(tmp_path):
    source = tmp_path / 'driver.sv'
    source.write_text('package drivers; class First; endclass endpackage', encoding='utf-8')
    with frontend.source_analysis() as first:
        assert 'drivers::First' in scan_sv_sources([source])
        with frontend.source_analysis() as nested:
            scan_sv_sources([source])
            assert nested.parse_batches == 1
        scan_sv_sources([source])
        assert first.parse_batches == 1 and first.syntax_reuses == 1
    source.write_text('package drivers; class Second; endclass endpackage', encoding='utf-8')
    with frontend.source_analysis() as second:
        assert set(scan_sv_sources([source])) == {'drivers::Second'}
        assert second.parse_batches == 1
    assert frontend._analysis.get() is None


def test_parse_options_and_compilation_units_are_not_conflated(tmp_path):
    source = tmp_path / 'conditional.sv'
    source.write_text('package drivers; `ifdef SELECT\nclass Selected; endclass\n'
                      '`else\nclass Default; endclass\n`endif\nendpackage', encoding='utf-8')
    selected = _source_parse_options({'SELECT': None}, (), ())
    default = _source_parse_options({}, (), ())
    with frontend.source_analysis() as analysis:
        assert set(scan_sv_sources([source], parse_options=selected)) == {'drivers::Selected'}
        assert set(scan_sv_sources([source], parse_options=default)) == {'drivers::Default'}
        scan_sv_sources([source], parse_options=default, compilation_unit=True)
        assert analysis.parse_batches == 3


def test_explicit_foreign_manager_is_not_replaced(tmp_path):
    from pyslang import SourceManager

    source = tmp_path / 'driver.sv'
    source.write_text('package drivers; endpackage', encoding='utf-8')
    manager = SourceManager()
    with frontend.source_analysis() as analysis:
        trees = tuple(_parse_sources(_pyslang(), [source], manager))
        assert trees[0][1].sourceManager is manager
        assert analysis.parse_batches == 0


def test_class_fact_reuse_is_immutable_and_result_dictionaries_are_independent(tmp_path):
    from dataclasses import FrozenInstanceError

    source = tmp_path / 'source.sv'
    source.write_text('package p; class Base; int first; endclass endpackage')
    with frontend.source_analysis() as analysis:
        first = scan_sv_sources([source])
        fact = first.pop('p::Base')
        with pytest.raises(FrozenInstanceError):
            fact.symbol = 'other'
        second = scan_sv_sources([source])
        assert second['p::Base'] is fact
        assert analysis.class_fact_builds == 1 and analysis.class_fact_reuses == 0
        assert analysis.class_inventory_builds == 1 and analysis.class_inventory_reuses == 1


def test_export_reads_members_only_for_selected_class_and_ancestors(tmp_path, monkeypatch):
    import svx.sv_scan as scan

    source = tmp_path / 'source.sv'
    source.write_text('''package p;
      class Base; function int run(); return 1; endfunction endclass
      class Selected extends Base; int value; endclass
      typedef Selected Alias;
      class Unselected; function int never_read(); return 2; endfunction endclass
    endpackage''')
    original = scan._class_member_facts
    members = []

    def read_members(node, **options):
        members.append(str(node.name).strip())
        return original(node, **options)

    monkeypatch.setattr(scan, '_class_member_facts', read_members)
    with frontend.source_analysis():
        facts = scan_sv_sources([source])
        assert set(facts) == {'p::Base', 'p::Selected', 'p::Alias', 'p::Unselected'}
        assert not members
        assert facts['p::Alias'].fields is facts['p::Selected'].fields
        assert members == ['Selected']
    members.clear()
    with frontend.source_analysis():
        manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['p::Selected'])
        assert manifest.classes[0].symbol == 'p::Selected'
        assert sorted(members) == ['Base', 'Selected']


def test_unselected_duplicate_class_still_fails_discovery(tmp_path):
    from svx.errors import SVXInheritanceError

    source = tmp_path / 'source.sv'
    source.write_text('package p; class Selected; endclass '
                      'class Duplicate; endclass class Duplicate; endclass endpackage')
    with pytest.raises(SVXInheritanceError, match='duplicate SystemVerilog class definition p::Duplicate'):
        manifest_from_declarations(sv_source_files=[source], sv_class_targets=['p::Selected'])


def test_member_selection_only_reads_requested_lexical_parameters(tmp_path, monkeypatch):
    import svx.sv_scan as scan
    from svx.errors import SVXInheritanceError

    source = tmp_path / 'source.sv'
    source.write_text('''package p;
      class Driver;
        virtual function int selected(input int x, output int y);
          y = x; return x;
        endfunction
        task ignored(ref int x); endtask
      endclass
    endpackage''')
    actual = scan._method_parameters
    calls = []

    def parameters(declaration, prototype):
        calls.append(str(prototype.name).strip())
        return actual(declaration, prototype)

    monkeypatch.setattr(scan, '_method_parameters', parameters)
    with frontend.source_analysis():
        manifest = manifest_from_declarations(sv_source_files=[source], sv_class_targets=['p::Driver'],
                                              sv_member_targets=['selected'])
        assert [method.name for method in manifest.classes[0].methods] == ['selected']
        assert calls == ['selected']

    wrong = {'symbol': 'p::Driver', 'methods': [{'name': 'selected', 'parameters': [
        {'name': 'x', 'direction': 'input'}, {'name': 'y', 'direction': 'inout'}]}]}
    with pytest.raises(SVXInheritanceError, match=r'p::Driver.selected parameter 1 expects output y'):
        scan.validate_sv_declarations([wrong], [source])


def test_discovery_reuses_shared_base_lookup_only_in_this_compilation(tmp_path, monkeypatch):
    from collections import Counter
    import svx.sv_scan as scan

    source = tmp_path / 'ancestry.sv'
    classes = [f'Child{i}' for i in range(32)]
    source.write_text('package p; class Base; endclass ' +
                      ' '.join(f'class {name} extends Base; endclass' for name in classes) + ' endpackage')
    calls = Counter()
    original = scan._lookup_sv_symbol

    def lookup(compilation, symbol):
        calls[symbol] += 1
        return original(compilation, symbol)

    monkeypatch.setattr(scan, '_lookup_sv_symbol', lookup)
    for expected in (1, 2):
        declarations = scan.discover_sv_class_declarations(
            [source], [f'sv://p/{name}' for name in classes], binding=None)
        assert len(declarations) == len(classes) + 1
        assert all(item['discovery_base_id'] == 'sv://p/Base' for item in declarations[1:])
        assert calls['p::Base'] == expected


def test_proxy_context_is_applied_after_raw_syntax_reuse(tmp_path, monkeypatch):
    import svx.sv_scan as scan

    source = tmp_path / 'driver.sv'
    source.write_text('package drivers; endpackage', encoding='utf-8')
    contexts = []
    def transform(tree, context):
        contexts.append(context)
        return tree
    monkeypatch.setattr(scan, '_with_python_proxy_members', transform)
    with frontend.source_analysis() as analysis:
        tuple(_parse_sources(_pyslang(), [source], proxy_context=('first',)))
        tuple(_parse_sources(_pyslang(), [source], proxy_context=('second',)))
        assert analysis.parse_batches == 1 and analysis.syntax_reuses == 1
    assert contexts == [('first',), ('second',)]


def test_equal_parse_options_share_raw_trees_without_dependency_audits(tmp_path):
    from svx.sv_source_options import _source_parse_options
    source = tmp_path / 'driver.sv'
    source.write_text('package p; localparam int WIDTH=`WIDTH; endpackage', encoding='utf-8')
    with frontend.source_analysis() as analysis:
        first = tuple(_parse_sources(_pyslang(), [source],
                                    parse_options=_source_parse_options({'WIDTH': '8'}, ())))
        same = tuple(_parse_sources(_pyslang(), [source],
                                   parse_options=_source_parse_options({'WIDTH': '8'}, ())))
        changed = tuple(_parse_sources(_pyslang(), [source],
                                      parse_options=_source_parse_options({'WIDTH': '16'}, ())))
        assert first[0][1] is same[0][1]
        assert first[0][1] is not changed[0][1]
        assert analysis.parse_batches == 2 and analysis.syntax_reuses == 1


def test_failed_analysis_scope_does_not_leak():
    with pytest.raises(RuntimeError):
        with frontend.source_analysis():
            raise RuntimeError('failed discovery')
    assert frontend._analysis.get() is None


def test_semantic_consumers_share_only_identical_command_trees(tmp_path):
    source = tmp_path / 'driver.sv'
    source.write_text('package drivers; class Base; endclass '
                      'typedef Base Alias; endpackage', encoding='utf-8')
    with frontend.source_analysis() as analysis:
        scan_sv_sources([source])
        trees = tuple(tree for _, tree in _parse_sources(_pyslang(), [source]))
        first = frontend.compile_source_trees(trees)
        assert frontend.compile_source_trees(trees) is first
        assert analysis.semantic_builds == 1 and analysis.semantic_reuses == 2
        assert analysis.semantic_seconds > 0
        with frontend.source_elaboration('packages'):
            other = frontend.compile_source_trees(trees)
            assert other is not first
            assert other.getRoot().topInstances[0].name == 'svx_export_analysis_root'
        assert frontend.compile_source_trees(trees) is first
        assert analysis.semantic_builds == 2
        probe = _pyslang().SyntaxTree.fromText('package probe; endpackage', analysis.source_manager)
        checked = frontend.compile_source_trees((*trees, probe))
        assert checked is not first and checked.getPackage('probe') is not None
        assert first.getPackage('probe') is None
    with frontend.source_analysis() as next_analysis:
        assert frontend.compile_source_trees(trees) is not first
        assert next_analysis.semantic_builds == 0


def test_semantic_reuse_preserves_library_top_selection():
    from svx.sv_library_search import library_search

    with frontend.source_analysis() as analysis:
        tree = _pyslang().SyntaxTree.fromText(
            'module First; endmodule module Second; endmodule', analysis.source_manager)
        def configuration(name):
            return SimpleNamespace(library_dirs=(), library_extensions=(), top_modules=(name,))
        with library_search(configuration('First')):
            first = frontend.compile_source_trees((tree,))
            assert [item.name for item in first.getRoot().topInstances] == ['First']
            with library_search(configuration('Second')):
                second = frontend.compile_source_trees((tree,))
                assert second is not first
                assert [item.name for item in second.getRoot().topInstances] == ['Second']
            assert frontend.compile_source_trees((tree,)) is first
        assert analysis.semantic_builds == 2 and analysis.semantic_reuses == 1


def test_cli_discovery_borrows_verified_syntax_without_leaking_analysis(tmp_path, monkeypatch):
    import io
    import svx.cli as cli
    from tests.python.test_manifest_input_stability import args_for

    args, _ = args_for(tmp_path)
    source = tmp_path / 'source.sv'
    source.write_text('package field_owner_pkg; class Base; int count; '
                      'function new(); endfunction '
                      'function int get_count(); return count; endfunction '
                      'function void set_count(input int value); count=value; endfunction '
                      'endclass endpackage', encoding='utf-8')
    original = frontend.source_analysis
    scopes = []
    @contextmanager
    def observed():
        with original() as state:
            scopes.append(state)
            yield state
    monkeypatch.setattr(frontend, 'source_analysis', observed)
    assert cli.main(args + ['--sv-source', str(source)], out=io.StringIO()) == 0
    assert len(scopes) == 1 and scopes[0].parse_batches == 0
    assert scopes[0].syntax_reuses >= 4
    assert frontend._analysis.get() is None
