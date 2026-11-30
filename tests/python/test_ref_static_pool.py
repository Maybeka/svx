from io import StringIO
from pathlib import Path
import json
import re

import pytest

from svx.cli import main
from svx.generated_names import sv_name_scope
from svx.ref_static_pool import StaticBindingPool, TypeArguments, next_call


def test_pool_preserves_nominal_types_and_target_identity():
    with sv_name_scope():
        pool = StaticBindingPool('Owner')
        leaves = [pool.terminal(name, 'function void', 'endfunction',
                                f'ref p::{native} value', [f'      receiver.{name}(value);'])
                  for name, native in [('first', 'State'), ('second', 'OtherState')]]
        nodes = []
        for leaf, native in zip(leaves, ('p::State', 'p::OtherState')):
            types = TypeArguments()
            node, created = pool.stage(leaf.name + '_select', 'function void', 'endfunction',
                                       f'ref {types(native)} value',
                                       [f'      {next_call()}(value);'], types, leaf.marker)
            assert created
            nodes.append(node)
        pool.prepare()
        assert len(pool.templates) == 1
        assert len(pool.name_plans) == 1
        text = '\n'.join([*pool.definitions(), *(line for node in pool.nodes for line in pool.emit(node))])
        template = next(iter(pool.templates.values()))
        assert pool.emit(nodes[0]) == [f'    `{template}({nodes[0].name}, first, p::State)', '']
        assert pool.emit(nodes[1]) == [f'    `{template}({nodes[1].name}, second, p::OtherState)', '']
        assert 'receiver.first(value)' in text and 'receiver.second(value)' in text
        assert 'NEXT(value)' in text
        assert pool.resolve(nodes[0].marker) == nodes[0].name
        assert 'virtual' not in text and 'new(' not in text


def test_unique_stage_stays_an_inline_static_function():
    with sv_name_scope():
        pool = StaticBindingPool('Owner')
        leaf = pool.terminal('target', 'task', 'endtask', 'ref int value', ['      receiver.run(value);'])
        types = TypeArguments()
        node, _ = pool.stage('select', 'task', 'endtask', f'ref {types("int")} value',
                             [f'      {next_call()}(value);'], types, leaf.marker)
        pool.prepare()
        assert pool.definitions() == []
        assert pool.name_plans == {}
        assert pool.emit(node) == [f'    static task {node.name}(ref int value);',
                                   '      target(value);', '    endtask', '']
        assert pool.resolve(leaf.marker) == 'target'


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_export_shares_static_ref_selection_across_native_types(tmp_path, timing):
    kind, ending = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    source = tmp_path / 'source.sv'
    source.write_text('package p; typedef int Words[$]; class Driver; Words items;\n' + '\n'.join(
        f'virtual {kind} work{i}(ref bit [{i + 7}:0] value, const ref int amount); {ending}'
        for i in range(4)) + '\nendclass endpackage')
    output = tmp_path / 'output'
    assert main(['export', '--sv-source', str(source), '--package', 'p', '--out', str(output)],
                out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in output.rglob('*.sv*'))
    assert '`define _SVX__STATIC_REF_BIND_' in text
    assert 'NEXT(' in text
    assert '_svx__STATIC_REF_CALL_' not in text
    assert '_svx__T0' not in text
    for width in range(7, 11):
        assert f'bit [{width}:0]' in text


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_moving_root_templates_keep_each_target_diagnostic_and_original_types(tmp_path, timing):
    from pyslang import SourceManager
    from pyslang.syntax import SyntaxTree

    kind, ending = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    source = tmp_path / 'source.sv'
    source.write_text('package p; typedef int Words[$]; class Driver; Words stored;\n' + '\n'.join(
        f'virtual {kind} work{i}(ref Words values, const ref int amount); {ending}'
        for i in range(4)) + '\nendclass endpackage')
    output = tmp_path / 'output'
    assert main(['export', '--sv-source', str(source), '--package', 'p', '--out', str(output)],
                out=StringIO()) == 0
    text = '\n'.join(path.read_text() for path in output.rglob('*.sv*'))
    assert 'case (invocation.method_id)' in text
    manager = SourceManager()
    manager.addUserDirectories(str(output))
    manager.addUserDirectories(str(Path(__file__).resolve().parents[2]))
    tree = SyntaxTree.fromFile(str(output / 'mirrors.sv'), manager)
    assert not tree.diagnostics
    expanded = str(tree.root)
    assert '_svx__STATIC_REF_CALL_' not in expanded
    assert '_svx__T0' not in expanded
    for index in range(4):
        assert f'"sv://p/Driver#work{index}": begin' in expanded
        assert re.search(rf'receiver\._svx__ref_call_work{index}(?:_\d+)?\(', expanded)
    assert '".values -> ", invocation.method_id, ".values:' in expanded
    assert 'ref p::Words _svx__source_0' in expanded


def test_diagnostic_literals_are_lexical_arguments_not_runtime_conversions():
    from pyslang.syntax import SyntaxTree

    messages = ('first target: comma, quote " and newline\n', 'second target: comma, quote " and newline\n')
    with sv_name_scope():
        pool = StaticBindingPool('Owner')
        leaf = pool.terminal('target', 'function void', 'endfunction', 'ref int value', [])
        nodes = []
        for message in messages:
            types = TypeArguments()
            native = types('int')
            diagnostic = types(json.dumps(message))
            node, _ = pool.stage('select', 'function void', 'endfunction', f'ref {native} value',
                                 ['      string error;', f'      error = {diagnostic};',
                                  f'      {next_call()}(value);'], types, leaf.marker)
            nodes.append(node)
        pool.prepare()
        assert len(pool.templates) == 1
        text = '\n'.join(['class Owner;', *pool.definitions(),
                          *(line for node in pool.nodes for line in pool.emit(node)), 'endclass'])
        tree = SyntaxTree.fromText(text)
        assert not tree.diagnostics
        expanded = str(tree.root)
        for message in messages:
            assert 'error = ' + json.dumps(message) + ';' in expanded
