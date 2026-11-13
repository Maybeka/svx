"""Shared callback ledger coverage, separate from simulator qualification."""

from pathlib import Path
import shutil
import subprocess

import pytest


def test_shared_native_inheritance_call_frame(tmp_path):
    compiler = shutil.which('c++')
    if compiler is None:
        pytest.skip('C++ compiler is unavailable')
    root = Path(__file__).resolve().parents[2]
    binary = tmp_path / 'inheritance_call_frame'
    built = subprocess.run([
        compiler, '-std=c++20', '-pthread', '-I' + str(root / 'svx_runtime/include'),
        str(root / 'tests/native/inheritance_call_frame.cpp'), '-o', str(binary),
    ], text=True, capture_output=True, timeout=60)
    assert built.returncode == 0, built.stdout + built.stderr
    result = subprocess.run([str(binary)], text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == 'INHERITANCE_CALL_FRAME_PASS'
