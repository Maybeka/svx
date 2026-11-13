from pathlib import Path

import pytest
import svtypes

from svx import inheritance
from svx.declarations import manifest_from_declarations


def assert_pack_precedes_removal(text, kind):
    start = text.index('if (operation.code == 5) begin')
    packed = text.index('::pack(', start)
    removed = text.index('.delete(', start) if kind != 'dynamic' else text.index('field_sequence = new', start)
    assert packed < removed
    if kind == 'dynamic':
        declaration = text.rfind('field_sequence[];', 0, start)
        assert declaration >= 0  # SV declarations precede the conditional pack.


@pytest.mark.parametrize('kind, annotation', [
    ('queue', svtypes.Queue[svtypes.Int]),
    ('dynamic', svtypes.DynArray[svtypes.Int]),
    ('associative', svtypes.AssocArray[svtypes.String, svtypes.Int]),
])
def test_value_pop_encodes_the_selected_value_before_removing_it(kind, annotation):
    text = '\n'.join(inheritance._emit_sv_deep_field_access(
        annotation(), 'this.values', 'sv://pop/Owner.values'))
    assert_pack_precedes_removal(text, kind)


@pytest.fixture(scope='module')
def native_handle_bindings():
    root = Path(__file__).resolve().parents[2]
    manifest = manifest_from_declarations(
        sv_source_files=(root / 'tests/integration/ref_export.sv',),
        sv_class_targets=('ref_export_pkg::Driver',))
    return [(binding, inheritance._codec_from_spec(binding.collection_binding.runtime_spec()))
            for binding in inheritance._manifest_handle_bindings(manifest)
            if binding.collection_binding is not None]


@pytest.mark.parametrize('kind, expected', [
    ('queue', svtypes.Queue), ('dynamic', svtypes.DynArray), ('associative', svtypes.AssocArray),
])
def test_handle_pop_encodes_identity_before_removal(native_handle_bindings, kind, expected):
    binding, codec = next((binding, codec) for binding, codec in native_handle_bindings
        if isinstance(codec, expected) and (kind != 'dynamic' or not isinstance(codec, svtypes.Queue)))
    _, node = inheritance._handle_collection_shape(binding)
    text = '\n'.join(inheritance._emit_sv_deep_handle_field_access(
        binding, codec, node, 'this.values', 'sv://pop/Owner.values'))
    assert_pack_precedes_removal(text, kind)
    start = text.index('if (operation.code == 5) begin')
    assert text.index('::encode(', start) < text.index('::pack(', start)
