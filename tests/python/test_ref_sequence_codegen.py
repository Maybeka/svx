from types import SimpleNamespace
from pathlib import Path

import pytest
import svtypes

from svx.inheritance import _emit_sv_ref_typed_access


@pytest.mark.parametrize('sequence', [svtypes.Queue, svtypes.DynArray])
@pytest.mark.parametrize('leaf', [svtypes.Int, svtypes.String, svtypes.Logic[13]])
@pytest.mark.parametrize('readonly', [False, True])
def test_primitive_sequences_keep_native_formals_and_share_operations(sequence, leaf, readonly):
    codec = sequence[leaf]()
    direction = 'const ref ' if readonly else 'ref '
    text = '\n'.join(_emit_sv_ref_typed_access(SimpleNamespace(is_static=True), 'access',
        direction + 'pkg::Values value', codec, 'origin', readonly=readonly, source_context=True))
    assert direction + 'pkg::Values value' in text
    assert 'typedef pkg::Values _svx__sequence_0;' in text
    assert '_svx__ref_sequence#' in text
    storage = '_svx__ref_queue_storage' if sequence is svtypes.Queue else '_svx__ref_array_storage'
    assert storage in text
    assert '::read(value, operation, ok, error, 0)' in text if readonly else \
        '::operate(value, operation, ok, error, _svx__source_context, 0)' in text
    assert 'new(' not in text and 'value =' not in text and 'case (' not in text


def test_nested_sequence_connects_each_exact_native_type_without_type_expressions():
    codec = svtypes.Queue[svtypes.DynArray[svtypes.Int]]()
    text = '\n'.join(_emit_sv_ref_typed_access(SimpleNamespace(is_static=False), 'access',
        'ref p::Rows value', codec, 'origin', native_layout={
            'sv': 'p::Rows', 'element': {'sv': 'p::Row', 'element': {'sv': 'int unsigned'}}}))
    assert 'typedef p::Rows _svx__sequence_0;' in text
    assert 'typedef p::Row _svx__sequence_1;' in text
    assert 'typedef int unsigned _svx__sequence_2;' in text
    assert '_svx__ref_array_storage' in text and '_svx__ref_queue_storage' in text
    assert 'type(' not in text
    assert len(text.splitlines()) < 35
    assert 'operation.path_index[0]' in text and 'operation.path_index[1]' in text


@pytest.mark.parametrize('codec', [svtypes.Queue[svtypes.Array[svtypes.Int, 2]](),
                                  svtypes.Array[svtypes.Int, 2]()])
def test_other_aggregate_shapes_keep_their_explicit_typed_implementation(codec):
    text = '\n'.join(_emit_sv_ref_typed_access(SimpleNamespace(is_static=True), 'access',
        'ref p::Values value', codec, 'origin'))
    assert '_svx__ref_sequence#' not in text
    assert '::pack(' in text and '::unpack(' in text


@pytest.mark.parametrize('readonly', [False, True])
@pytest.mark.parametrize('codec', [svtypes.Queue[svtypes.Array[svtypes.Int, 2]](),
                                  svtypes.Array[svtypes.Int, 2]()])
def test_aggregate_ref_constructs_response_once_after_success(codec, readonly):
    direction = 'const ref ' if readonly else 'ref '
    text = '\n'.join(_emit_sv_ref_typed_access(SimpleNamespace(is_static=True), 'access',
        direction + 'p::Values value', codec, 'origin', readonly=readonly))
    assert text.count('svx_payload_from_byte_queue(') == 1
    assert 'if (!ok) return null;\n      return svx_payload_from_byte_queue(' in text
    assert 'chandle response;' not in text
    assert 'ok = 1;' in text and 'unsupported or out-of-range deep field path' in text
    assert ('::unpack(' in text) != readonly


def test_custom_leaf_codec_is_not_substituted_with_builtin_operations():
    class CustomInt(svtypes.Int):
        pass

    text = '\n'.join(_emit_sv_ref_typed_access(SimpleNamespace(is_static=True), 'access',
        'ref p::Values value', svtypes.Queue[CustomInt](), 'origin'))
    assert '_svx__ref_sequence#' not in text


def test_sdk_does_not_add_recursive_path_calls_or_payload_copies():
    source = (Path(__file__).resolve().parents[2] / 'sv/svx_ref_sequences.sv').read_text()
    assert 'Child::operate(' not in source and 'Child::read(' not in source
    assert 'decode_into(ref Native value, ref byte unsigned payload[$]' in source
    assert 'longint unsigned index;' in source
    assert 'operation = new' not in source
    assert 'const ref Element item' in source
