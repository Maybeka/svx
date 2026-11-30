from types import SimpleNamespace

import pytest
import svtypes

from svx import inheritance


@pytest.mark.parametrize('annotation', [
    svtypes.Int,
    svtypes.Queue[svtypes.Int],
    svtypes.DynArray[svtypes.Bit[8]],
    svtypes.Array[svtypes.Queue[svtypes.Int], 3],
    svtypes.AssocArray[svtypes.String, svtypes.DynArray[svtypes.Int]],
])
def test_field_emission_reads_schema_without_copying_descriptor(monkeypatch, annotation):
    codec = annotation()
    expected = inheritance._emit_sv_deep_field_access(
        codec, 'this.values', 'sv://schema/Owner.values')
    original = svtypes.schema_descriptor
    reads = []

    def schema_view(value):
        descriptor = original(value)
        reads.append(descriptor)
        return SimpleNamespace(schema=descriptor.schema)

    monkeypatch.setattr(svtypes, 'schema_descriptor', schema_view)
    actual = inheritance._emit_sv_deep_field_access(
        codec, 'this.values', 'sv://schema/Owner.values')
    assert actual == expected
    assert reads
