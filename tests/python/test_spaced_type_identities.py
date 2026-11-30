from copy import deepcopy
from io import StringIO
from pathlib import Path

import pytest
import svtypes

from svx.cli import main
from svx.declarations import _svtypes_binding
from svx.errors import SVXInheritanceError
from svx.inheritance import _type_binding


@pytest.mark.parametrize('target', [
    'sv://p/Packet#(9, bit[8:0])',
    'sv://p/Named#("a b")',
])
def test_public_type_identity_is_not_treated_as_a_source_identifier(target):
    data = _svtypes_binding(svtypes.RemoteRef[target], where='test')
    binding = _type_binding(data, 'Driver.item', allow_void=False)
    assert binding.unified_type_name == data['unified_type_name']
    tampered = deepcopy(data)
    tampered['unified_type_name'] += ' wrong'
    with pytest.raises(SVXInheritanceError, match=r'Driver.item.unified_type_name.*resolved'):
        _type_binding(tampered, 'Driver.item', allow_void=False)


def test_package_export_accepts_multi_parameter_and_string_parameter_handles(tmp_path):
    source = tmp_path / 'parameters.sv'
    source.write_bytes((Path(__file__).parents[1] / 'integration/spaced_handle_identities.sv').read_bytes())
    args = ['export', '--sv-source', str(source), '--package', 'parameters_pkg',
            '--out', str(tmp_path / 'generated')]
    assert main(args, out=StringIO()) == 0
    assert main([*args, '--check'], out=StringIO()) == 0
