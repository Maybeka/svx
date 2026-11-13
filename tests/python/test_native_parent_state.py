"""Real Python thread-state identity, independent of simulator scheduling."""

from pathlib import Path
import shutil
import subprocess
import sysconfig

import pytest


def test_native_parent_state_uses_identity_not_only_address(tmp_path):
    compiler = shutil.which('c++')
    if compiler is None:
        pytest.skip('C++ compiler is unavailable')
    root = Path(__file__).resolve().parents[2]
    binary = tmp_path / 'parent_thread_state'
    built = subprocess.run([
        compiler, '-std=c++20', '-I' + str(root / 'svx_runtime/include'),
        '-I' + sysconfig.get_path('include'),
        str(root / 'svx_runtime/src/context.cpp'),
        str(root / 'tests/native/parent_thread_state.cpp'),
        '-L' + sysconfig.get_config_var('LIBDIR'),
        '-lpython' + sysconfig.get_config_var('LDVERSION'), '-o', str(binary),
    ], text=True, capture_output=True, timeout=60)
    assert built.returncode == 0, built.stdout + built.stderr
    result = subprocess.run([str(binary)], text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == 'PARENT_THREAD_STATE_IDENTITY_PASS'
