from types import SimpleNamespace

from svx.sv_frontend import source_analysis
from svx.sv_scan import _canonical_sv_handle_type, _semantic_class_selector
from svx.sv_value_scan import SourceValues


class NativeScope:
    def __init__(self, compilation):
        self.owner = compilation
        self.reads = 0

    @property
    def compilation(self):
        self.reads += 1
        return self.owner


class NativeClass:
    name = 'Item'
    isClass = True
    isVirtualInterface = False
    genericClass = None

    def __init__(self, path, compilation):
        self.path = path
        self.reads = 0
        self.parentScope = NativeScope(compilation)
        self.syntax = SimpleNamespace(kind='SyntaxKind.PackageDeclaration', parent=None)

    @property
    def canonicalType(self):
        return self

    @property
    def lexicalPath(self):
        self.reads += 1
        return self.path

    def __str__(self):
        return self.name


def test_native_class_names_are_reused_only_in_the_owned_analysis():
    first = NativeClass('p::Item', object())
    other = NativeClass('q::Item', object())
    with source_analysis():
        for _ in range(20):
            assert _canonical_sv_handle_type(first) == 'p::Item'
            assert _semantic_class_selector(first) == 'p::Item'
            assert _canonical_sv_handle_type(other) == 'q::Item'
        assert first.reads == other.reads == 1
        assert first.parentScope.reads == other.parentScope.reads == 2
    with source_analysis():
        assert _canonical_sv_handle_type(first) == 'p::Item'
        assert first.reads == 2
    assert _canonical_sv_handle_type(first) == 'p::Item'
    assert first.reads == 3


def test_source_value_path_reuse_keeps_alias_and_instance_precedence_live():
    actual = NativeClass('p::Item', object())
    values = SourceValues({})
    for _ in range(20):
        assert values.source_symbol(actual) == ('p::Item', None)
    assert actual.reads == 1
    assert actual.parentScope.reads == 1
    values.class_value_symbols[actual] = ('p::PublicAlias', None)
    assert values.source_symbol(actual) == ('p::PublicAlias', None)
    for instance in ('top.first', 'top.second'):
        scope = {'kind': 'instance', 'path': instance}
        values.current_instance = scope
        values.instance_symbols[instance] = {actual: instance+'::Item'}
        assert values.source_symbol(actual) == (instance+'::Item', scope)
    values.current_instance = None
    assert values.source_symbol(actual) == ('p::PublicAlias', None)
    assert actual.reads == 1
