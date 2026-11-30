from io import StringIO

import pytest
import svtypes

from svx.cli import main
from svx.inheritance import _native_queue_replacement


@pytest.mark.parametrize('use_type', [False, True])
def test_integer_containers_keep_native_queue_types_and_fresh_replacement(tmp_path, use_type):
    out = tmp_path / 'generated'
    assert main(['export', '--sv-source', 'tests/integration/native_integer_containers.sv',
                 '--package', 'native_integer_containers_pkg', '--out', str(out),
                 *(['--use-type-reference'] if use_type else [])], out=StringIO()) == 0
    source = '\n'.join(path.read_text() for path in out.rglob('*') if path.suffix in {'.sv', '.svh'})
    assert "{_svx__native_queue_0'(field_wire)}" in source
    assert 'typedef byte _svx__native_queue_0[$];' in source
    if not use_type:
        assert 'typedef byte _svx__type_``NAME[$];' in source
        assert '`SVX_QUEUE_FIELD_ACCESSORS(' in source
    assert ('type(' in source) is use_type


def test_native_queue_conversion_is_only_needed_for_different_element_spelling():
    codec = svtypes.Queue[svtypes.Int]()
    assert _native_queue_replacement(codec, {'sv': 'int [$]', 'element': {'sv': 'int'}}) == ([], '{field_wire}')
    assert _native_queue_replacement(codec, None) == ([], '{field_wire}')
    assert _native_queue_replacement(svtypes.Int(), {'sv': 'int'}) == ([], '{field_wire}')


def test_native_queue_conversion_retains_named_queue_alias():
    declarations, value = _native_queue_replacement(svtypes.Queue[svtypes.Bit[8, svtypes.Signed]](),
        {'sv': 'types_pkg::Bytes', 'element': {'sv': 'byte'}}, 2)
    assert declarations == ['typedef types_pkg::Bytes _svx__native_queue_2;']
    assert value == "{_svx__native_queue_2'(field_wire)}"
