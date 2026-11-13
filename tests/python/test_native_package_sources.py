"""Installed native-source layouts must contain all implementation dependencies."""

from pathlib import Path
import tomllib


def test_native_package_data_contains_runtime_sources_and_headers():
    root = Path(__file__).resolve().parents[2]
    config = tomllib.loads((root / 'pyproject.toml').read_text(encoding='utf-8'))
    data = config['tool']['setuptools']['data-files']
    for directory, extension in [('include/svx', '*.hpp'), ('src', '*.cpp')]:
        source_dir = root / 'svx_runtime' / directory
        expected = {path.relative_to(root).as_posix() for path in source_dir.glob(extension)}
        packaged = set(data['share/svx/svx_runtime/' + directory])
        assert expected <= packaged, f'native package omits dependencies: {sorted(expected - packaged)}'
        assert all((root / path).is_file() for path in packaged)


def test_sv_package_data_contains_runtime_sources_and_included_support():
    root = Path(__file__).resolve().parents[2]
    config = tomllib.loads((root / 'pyproject.toml').read_text(encoding='utf-8'))
    packaged = set(config['tool']['setuptools']['data-files']['share/svx/sv'])
    expected = {path.relative_to(root).as_posix() for path in (root / 'sv').iterdir()
                if path.suffix in {'.sv', '.svh'}}
    assert expected <= packaged, f'SV package omits dependencies: {sorted(expected - packaged)}'
    assert all((root / path).is_file() for path in packaged)
