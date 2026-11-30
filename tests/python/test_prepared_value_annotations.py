import sys
from types import ModuleType, new_class

import pytest
import svtypes

from svx.errors import SVXInheritanceError
from svx.sv_value_scan import SourceValues, with_value_discovery
from svx.value_exports import ValueModules, parse_value_exports, value_modules, native_value_name


def annotation(kind, module):
    if kind == 'enum':
        return new_class('State', (svtypes.Enum[svtypes.Bit[2]],), {}, lambda ns: ns.update(
            __module__=module, __qualname__='State', IDLE=0, BUSY=1))
    return type('State', (svtypes.SvStruct,), {'__module__': module,
                '__qualname__': 'State', 'data': svtypes.Bit[13](), 'count': svtypes.Int()})


@pytest.mark.parametrize('kind', ['enum', 'struct'])
def test_discovery_publishes_its_prepared_annotation_without_rebuilding(kind, monkeypatch):
    module = 'svx_mirror.prepared'
    original = ModuleType(module)
    monkeypatch.setitem(sys.modules, module, original)
    prepared = annotation(kind, module)
    def forbidden(*args, **kwargs):
        pytest.fail('discovery must not reconstruct an already-prepared declaration')
    monkeypatch.setattr('svx.value_exports.new_class', forbidden)

    @with_value_discovery
    def publish():
        values = SourceValues({})
        result = values._add('prepared::State', prepared)
        assert result is prepared
        assert sys.modules[module].State is prepared
        assert values.modules.annotations['prepared::State'] is prepared

    publish()
    assert sys.modules[module] is original


def test_prepared_declaration_still_checks_its_schema_and_restores_modules():
    module = 'svx_mirror.prepared_invalid'
    prepared = annotation('enum', module)
    identity = svtypes.type_spec_identity(prepared)
    schema = svtypes.schema_descriptor(prepared).to_dict()['schema']
    schema['items'][0][1] = 2
    declaration, = parse_value_exports([{'symbol': 'prepared_invalid::State',
                                         'svtypes': identity, 'schema': schema}])
    values = ValueModules()
    try:
        with pytest.raises(SVXInheritanceError, match='differs from its public SvTypes identity/schema'):
            values.add(declaration, annotation=prepared)
    finally:
        values.close()
    assert module not in sys.modules


def test_discovery_in_codegen_view_keeps_the_distinct_native_class_name():
    prepared = annotation('enum', 'svx_mirror.prepared_codegen')

    @with_value_discovery
    def publish():
        values = SourceValues({})
        result = values._add('prepared_codegen::State', prepared)
        assert result is not prepared
        assert result.__name__ == native_value_name('prepared_codegen::State', None)
        assert svtypes.type_spec_identity(result) == svtypes.type_spec_identity(prepared)

    with value_modules(codegen=True):
        publish()
