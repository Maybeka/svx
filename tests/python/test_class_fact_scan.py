from types import SimpleNamespace

import pytest

from svx import sv_scan as scan


def test_inventory_skips_only_intrinsically_nonclass_typedefs(tmp_path, monkeypatch):
    source = tmp_path / 'aliases.sv'
    source.write_text('''
package origin;
  class Base; endclass
  typedef Base Named;
  Base handle;
  typedef type(handle) FromExpression;
  typedef logic [3:0] Bits;
  typedef struct { int field; } Record;
  typedef enum { Idle } State;
  typedef string Label;
  class Outer;
    typedef Named Nested;
    typedef real Sample;
  endclass
endpackage
package consumer;
  import origin::Named;
  class Derived extends Named; endclass
endpackage
''', encoding='utf-8')
    lookups = []
    lookup = scan._lookup_sv_symbol

    def observe(compilation, symbol):
        lookups.append(symbol)
        return lookup(compilation, symbol)

    monkeypatch.setattr(scan, '_lookup_sv_symbol', observe)
    facts = scan.scan_sv_sources([source])
    assert set(lookups) == {'origin::Named', 'origin::FromExpression', 'origin::Outer::Nested', 'consumer'}
    assert facts['consumer::Derived'].direct_base == 'origin::Named'
    for name in ('Named', 'FromExpression', 'Outer::Nested'):
        assert facts['origin::' + name].members is facts['origin::Base'].members


@pytest.mark.parametrize('constructor_position', ['first', 'last', 'absent'])
def test_class_facts_parse_each_member_once(monkeypatch, constructor_position):
    ctor = '\nfunction new(input int seed=3); endfunction\n'
    body = '''rand int values[N], count;
      virtual function int status(input int a, b, output bit [3:0] c); return a; endfunction
      extern static function void external_method(input T item);
      pure virtual task required(input int n);
    '''
    text = ('virtual class Driver #(type T=int, int N=3);'
            + (ctor if constructor_position == 'first' else '') + body
            + (ctor if constructor_position == 'last' else '') + 'endclass')
    tree = scan._pyslang().SyntaxTree.fromText(text)
    scan._check_source_diagnostics(tree, '<class-fact-test>')
    node = tree.root
    visits, parsed = [], []
    class Items:
        def __iter__(self):
            visits.append(True)
            yield from node.items
    member = SimpleNamespace(items=Items(), extendsClause=node.extendsClause,
                             parameters=node.parameters, attributes=node.attributes)
    original = scan._method_fact
    def parse(item, **kwargs):
        parsed.append(item)
        return original(item, **kwargs)
    monkeypatch.setattr(scan, '_method_fact', parse)
    fact = scan._class_fact('p::Driver', member)
    assert len(visits) == 1 and len(parsed) == len(node.items)
    assert [m.name for m in fact.methods] == ['status', 'external_method', 'required']
    assert fact.virtual_methods == frozenset({'status', 'required'})
    assert fact.static_methods == frozenset({'external_method'})
    assert fact.parameter_kinds == ('type', 'value')
    assert [p.direction for p in fact.methods[0].parameters] == ['input', 'input', 'output']
    assert [(f.name, f.sv_type, f.has_dimensions) for f in fact.fields] == [
        ('values', 'int', True), ('count', 'int', False)]
    assert all(f.qualifiers == frozenset({'rand'}) for f in fact.fields)
    if constructor_position == 'absent':
        assert fact.constructor is None
    else:
        assert fact.constructor.name == 'new'
        assert fact.constructor.parameters[0].name == 'seed'
    assert scan._class_fact('p::Alias', member, concrete_alias=True).parameter_kinds == ()
