#!/bin/bash
# Run inside the isolated manylinux2014 root, with the build directory at /job.
set -euo pipefail
cd /job
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1795186165
export PYTHONNOUSERSITE=1 PYTHONHASHSEED=0 PIP_CONFIG_FILE=/dev/null
export PIP_NO_INDEX=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
export PATH=/opt/rh/devtoolset-11/root/usr/bin:/usr/local/bin:/usr/bin:/bin
unset LD_LIBRARY_PATH PYTHONPATH
export CC=gcc CXX=g++ CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-2}"
export CFLAGS="-march=x86-64 -mtune=generic" CXXFLAGS="-march=x86-64 -mtune=generic"
mkdir -p src raw wheels
if [[ ! -d src/slang/.git ]]; then
    git clone --branch v12.2 inputs/slang.bundle src/slang
fi
test "$(git -C src/slang rev-parse HEAD)" = 1130e4d42f799d2915b3253dfa9ff429f8cd3e14
test "$(git -C src/slang rev-parse v12.2)" = e0cd2db0041e8be66aa3e7b0d8d76793f19b3461
test -z "$(git -C src/slang status --porcelain --untracked-files=all)"
for dep in fmt boost_regex tomlplusplus nanobind; do
    mkdir -p "src/$dep"
    tar -xzf "inputs/deps/$dep.tgz" -C "src/$dep" --strip-components=1
done
mkdir -p src/nanobind/ext/robin_map
tar -xzf inputs/deps/robin_map.tgz -C src/nanobind/ext/robin_map --strip-components=1
/job/python/bin/python3.12 -m venv /job/build-venv
export PATH=/job/build-venv/bin:$PATH
python -m pip install /job/inputs/pip/*.whl
gcc --version | head -1
cmake --version | head -1
python -VV
python -m pip wheel -v --no-build-isolation --no-deps -w raw ./src/nanobind/nanobind-backend
auditwheel repair --plat manylinux_2_17_x86_64 -w wheels raw/nanobind_backend-*.whl
python -m pip install wheels/nanobind_backend-*.whl
export CMAKE_ARGS="-DFETCHCONTENT_FULLY_DISCONNECTED=ON -DFETCHCONTENT_SOURCE_DIR_FMT=/job/src/fmt -DFETCHCONTENT_SOURCE_DIR_BOOST_REGEX=/job/src/boost_regex -DFETCHCONTENT_SOURCE_DIR_TOMLPLUSPLUS=/job/src/tomlplusplus"
python -m pip wheel -v --no-build-isolation --no-deps --config-settings=build-dir=/job/slang-build -w raw ./src/slang
auditwheel repair --plat manylinux_2_17_x86_64 -w wheels raw/pyslang-*.whl
python /recipe/wheel-licenses.py wheels/*.whl
for wheel in wheels/*.whl; do auditwheel show "$wheel"; done
