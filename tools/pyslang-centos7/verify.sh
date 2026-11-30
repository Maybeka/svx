#!/bin/bash
# Run outside the build root, directly on CentOS 7 with a fresh venv.
set -euo pipefail
export LC_ALL=C
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH LD_PRELOAD
export PYTHONNOUSERSITE=1 PIP_CONFIG_FILE=/dev/null PIP_NO_INDEX=1 PIP_NO_CACHE_DIR=1
recipe=$(cd "$(dirname "$0")" && pwd)
job=$(pwd -P)
wheel_dir=${1:-"$job/wheels"}
test "$(uname -sm)" = "Linux x86_64"
test "$(getconf GNU_LIBC_VERSION)" = "glibc 2.17"
cat /etc/centos-release
uname -m
getconf GNU_LIBC_VERSION
rpm -q glibc libstdc++
venv=$(mktemp -d "$job/test-venv.XXXXXXXX")
"$job/python/bin/python3.12" -m venv "$venv"
"$venv/bin/python" -Im pip install --no-index --only-binary=:all: --find-links="$wheel_dir" pyslang==12.2.0 nanobind-backend==1.0.0
"$venv/bin/python" -Im pip check
"$venv/bin/python" -I "$recipe/smoke.py"
for so in "$venv"/lib/python3.12/site-packages/{pyslang,nanobind_backend}/*.so; do
    echo "$so"
    readelf -h "$so" | grep -E 'Class:|Machine:'
    readelf -d "$so" | grep -E 'NEEDED|RPATH|RUNPATH'
    readelf --version-info "$so" | grep -oE '(GLIBCXX|GLIBC|CXXABI|GCC)_[0-9.]+' | sort -Vu | xargs
    ldd "$so"
done
(cd "$wheel_dir" && sha256sum *.whl)

# The test archive is optional. Always run import, parsing and ELF checks above.
if [[ -d "$job/inputs/test" && -d "$job/src/slang/pyslang/tests" ]]; then
    "$venv/bin/python" -Im pip install --no-index --find-links="$job/inputs/test" pytest==9.0.3
    export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
    "$venv/bin/python" -IBm pytest -q -rs -p no:cacheprovider "$job/src/slang/pyslang/tests"
fi
