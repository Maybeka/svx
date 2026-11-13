from types import SimpleNamespace

import pytest
import svtypes

from svx._svtypes_contract import SVTYPES_REF_APIS, require_ref_api
from svx.errors import SVXError


def test_current_dependency_provides_public_ref_storage_contract():
    require_ref_api(svtypes)


@pytest.mark.parametrize('name', SVTYPES_REF_APIS)
@pytest.mark.parametrize('value', [None, 'not callable'])
def test_missing_public_ref_api_names_dependency_and_remediation(name, value):
    dependency = SimpleNamespace(**{item: lambda: None for item in SVTYPES_REF_APIS})
    setattr(dependency, name, value)
    with pytest.raises(SVXError) as failure:
        require_ref_api(dependency)
    message = str(failure.value)
    assert name in message
    assert 'SvTypes' in message and 'pip install -e ../svtypes' in message
    assert 'version number alone' in message
