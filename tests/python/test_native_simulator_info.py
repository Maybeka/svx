from pathlib import Path
import shutil
import subprocess

import pytest


def test_direct_vpi_information_is_owned_cached_and_retryable(tmp_path):
    compiler = shutil.which('c++')
    if compiler is None:
        pytest.skip('C++ compiler is unavailable')
    root = Path(__file__).resolve().parents[2]
    (tmp_path / 'vpi_user.h').write_text('''
typedef struct { int argc; char **argv; char *product; char *version; } s_vpi_vlog_info;
extern "C" int vpi_get_vlog_info(s_vpi_vlog_info *);
''')
    (tmp_path / 'main.cpp').write_text('''
#include <cassert>
#include <cstring>
#include "svx/simulator_vpi.hpp"
#include "vpi_user.h"
int calls = 0;
int mode = 0;
char product[] = "Example";
char version[] = "1.2";
char argument[] = "+COUNT=008";
char *arguments[] = {argument};
extern "C" int vpi_get_vlog_info(s_vpi_vlog_info *result) {
  ++calls;
  if (!mode) return 0;
  *result = {mode == 1 ? -1 : 1, arguments, product, version};
  return 1;
}
int main() {
  _svx__vlog_info info{};
  assert(_svx__vpi_get_vlog_info(nullptr) == -1);
  assert(_svx__vpi_get_vlog_info(&info) == 0);
  mode = 1;
  assert(_svx__vpi_get_vlog_info(&info) == -1);
  mode = 2;
  assert(_svx__vpi_get_vlog_info(&info) == 1);
  assert(info.argc == 1 && std::strcmp(info.argv[0], "+COUNT=008") == 0);
  product[0] = 'X'; argument[1] = 'X';
  assert(_svx__vpi_get_vlog_info(&info) == 1);
  assert(std::strcmp(info.product, "Example") == 0);
  assert(std::strcmp(info.version, "1.2") == 0);
  assert(std::strcmp(info.argv[0], "+COUNT=008") == 0);
  assert(calls == 3);
}
''')
    binary = tmp_path / 'info'
    build = subprocess.run([compiler, '-std=c++20', '-pthread', '-I' + str(tmp_path),
        '-I' + str(root / 'svx_runtime/include'), str(tmp_path / 'main.cpp'),
        str(root / 'svx_runtime/src/simulator_dpi.cpp'), '-o', str(binary)],
        text=True, capture_output=True, timeout=60)
    assert build.returncode == 0, build.stdout + build.stderr
    result = subprocess.run([str(binary)], text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
