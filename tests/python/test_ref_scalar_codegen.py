from dataclasses import replace
from pathlib import Path

import pytest
import svtypes

from svx.inheritance import _emit_sv_ref_typed_access
from tests.python.test_ref_access_sharing import method


@pytest.mark.parametrize('codec', [svtypes.Int(), svtypes.LongInt(), svtypes.Bit[8](),
    svtypes.Logic[13](), svtypes.Real(), svtypes.ShortReal(), svtypes.RealTime(), svtypes.String()])
@pytest.mark.parametrize('readonly', [False, True])
def test_primitive_operations_share_sdk_without_copying_the_actual(codec, readonly):
    native = svtypes.sv_type_expression(codec)
    declaration = ('const ref ' if readonly else 'ref ') + native + ' value'
    text = '\n'.join(_emit_sv_ref_typed_access(method(), 'access', declaration, codec, 'origin',
                                              readonly=readonly, source_context=True))
    operation = 'read' if readonly else 'operate'
    assert f'_svx__ref_scalar#({native}, {native}, {svtypes.sv_packer_expression(codec)})::{operation}(' in text
    assert declaration in text
    assert 'new' not in text and 'bytes[$]' not in text and 'field_wire' not in text
    assert len(text.strip().splitlines()) == 4
    assert ('error, _svx__source_context)' in text) is not readonly


@pytest.mark.parametrize('native', ['logic [11:4]', 'int unsigned', 'pkg::Owner::Word',
    "pkg::Owner#(32'hffff)::Word"])
def test_native_type_is_not_replaced_by_wire_type(native):
    text = '\n'.join(_emit_sv_ref_typed_access(replace(method(), is_static=True), 'access',
                                              f'ref {native} value', svtypes.Int(), 'origin'))
    assert 'static function chandle access(' in text
    assert f'_svx__ref_scalar#({native}, int, svtypes_pkg::int_packer)' in text
    assert 'error, "origin")' in text


@pytest.mark.parametrize('declaration', ['ref type(value) value', 'ref pkg::\\Word  value',
    'ref int value[2]', 'input int value'])
def test_nonportable_or_nonref_formals_keep_explicit_operations(declaration):
    text = '\n'.join(_emit_sv_ref_typed_access(method(), 'access', declaration, svtypes.Int(), 'origin'))
    assert '_svx__ref_scalar#' not in text
    assert 'int_packer::pack(value, bytes)' in text


def test_aggregate_and_custom_scalar_codec_do_not_lose_their_operations():
    class CustomInt(svtypes.Int):
        pass

    for codec in (svtypes.Array[svtypes.Int, 2](), CustomInt()):
        text = '\n'.join(_emit_sv_ref_typed_access(method(), 'access', 'ref Value value', codec, 'origin'))
        assert '_svx__ref_scalar#' not in text
        assert '::pack(' in text and '::unpack(' in text


def test_sdk_keeps_const_and_mutable_entries_separate_and_does_not_store_refs():
    text = (Path(__file__).resolve().parents[2] / 'sv/svx_inheritance.sv').read_text()
    body = text.split('class _svx__ref_scalar #', 1)[1].split('endclass', 1)[0]
    read, write = body.split('static function chandle operate(', 1)
    assert 'const ref Native value' in read
    assert 'unpack(' not in read and 'value =' not in read
    assert 'ref Native value' in write
    assert 'Wire wire_value;' in write and 'value = wire_value;' in write
    assert 'svx_require_unpacked_all(source_context,' in write
    assert 'new(' not in body and 'task ' not in body
    assert 'unsupported or out-of-range deep field path' in body
    assert 'unsupported deep field operation or missing payload' in body
