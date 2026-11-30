# SVX Release Contract

This is the current installation and qualification reference for **SVX 1.2.0**.
The [1.0.0 release contract](RELEASE_1.0.0.md) is historical; its dependency floor
and version-pinned installation commands do not apply to current SVX.

## Compatibility

| Component | Current contract |
|---|---|
| Python | 3.11 or newer |
| SvTypes | `>=1.6.0,<2.0.0` |
| greenlet | `>=3.1,<4.0`, for internal synchronous constructor continuation |
| pyslang | `>=12.2,<13`, only for source analysis and generation (the `manifest` extra) |
| Simulator | SystemVerilog classes, DPI import/export, resumable exported DPI tasks and direct VPI C access |
| Native toolchain | CMake 3.20+, C++20 compiler and matching Python development headers |

The Python package, native library and SV support files must have the same full
SVX product version. Rebuild the native library and SV runtime together when
upgrading. Current runtime ABI is 3; generator ABI and inheritance manifest major
are 2. These versions do not replace qualification of the actual build inputs.

SvTypes supplies the only typed data contract. Version 1.5.0 includes the public
checked-call and scoped-storage APIs required by Ref. Startup and declaration
processing report missing required APIs by name. A matching package major alone
does not make an older dependency usable.
Version 1.6.0 additionally provides the public `CodecSession(retain_objects=False)`
API for non-owning Python value-graph registries and optional auxiliary diagnostics.
The original 1.5.0 artifact is insufficient. Startup reports the missing
constructor option rather than silently retaining objects.

## Installation Model

The Python distribution supplies the API, CLI, SV support and native sources.
Build `libsvx` with the same interpreter that the simulator will embed.
For source development, obtain the updated sibling checkout and install both projects:

```sh
python -m pip install -e ../svtypes
python -m pip install -e '.[manifest]'
```

The `manifest` extra installs pyslang and its `nanobind-backend` dependency.
For an offline installation, provide wheels for both packages that match the
target platform and Python interpreter. The backend wheel must match the
interpreter ABI even when the pyslang wheel uses the stable ABI (`abi3`).

For CentOS 7 x86_64 and CPython 3.12, see the
[pyslang wheel build and installation guide](../tools/pyslang-centos7/README.md).
It covers building the dependency wheels and publishing them with their checksums.

Alternatively, install matching release artifacts that you have built or obtained:

```sh
python -m pip install /path/to/svtypes-1.6.0-py3-none-any.whl \
  /path/to/svx-1.2.0-py3-none-any.whl
```

After either installation, build the matching native runtime:

```sh
cmake -S "$(svx native-source)" -B build \
  -DPython3_EXECUTABLE="$(python -c 'import sys; print(sys.executable)')" \
  -DSVX_SIMULATOR_INCLUDE_DIR=/path/to/simulator/include \
  -DSVX_REQUIRE_DIRECT_VPI=ON
cmake --build build -j2
```

Replace the wheel and header paths with the artifacts you actually have. A
repository version does not imply that the corresponding wheel has been uploaded
to a package index. For an editable checkout, use [Running Examples](../examples/RUNNING_EXAMPLES.md)
with the sibling SvTypes repository instead of the wheel installation above.

Use a fresh CMake build directory when changing Python interpreters. A native
build alone does not prove simulator loading: DPI symbols are supplied by the
simulator at runtime. Without VPI headers, the development stub does not provide
hierarchical signals or live simulator metadata and is not a qualified runtime.

`svx sv-files` and `svx compile-flags` report the installed SV inputs.
Set `SVX_LIB_DIR` to the native output directory for `svx libs`; use `SVX_SHARE_DIR`
only for SV support installed outside the usual Python data scheme.

## Supported Behavior

SystemVerilog owns simulation time and scheduling. Python has synchronous SVX
calls, not a separate asynchronous simulation model. Inheritance uses generated
adapters and public SvTypes contracts, not reflective invocation of arbitrary
native methods. Hierarchical signal access remains small-scale and temporary.

The [API reference](SVX_API_REFERENCE.md), [lineage contract](CROSS_LANGUAGE_INHERITANCE_LINEAGE.md#executable-scope)
and [generation workflow](SVX_GENERATION_WORKFLOW.md) own the detailed boundaries.
In particular, dynamic SV element Ref requires an explicit stable-path promise;
the release does not promise arbitrary structural mutation safety or forced
interruption of uncooperative Python or foreign code.

Default bootstrap startup does not hash generated files. Manual implementation
edits that preserve the wire contract can be used in a fresh simulation, with SV
recompiled as necessary. Explicit audits and legacy inventory startup remain
separate, opt-in validation paths.

## Release Gates

Run these checks on the exact candidate inputs after preparing the development
environment:

```sh
PYTHONPATH=python:../svtypes/python:incubator/uvmx/python:. python -m pytest --runxfail -q tests incubator/uvmx/tests/python
export SVX_SIMULATOR_INCLUDE_DIR=/path/to/simulator/include
cmake -S . -B .tmp/release-build \
  -DPython3_EXECUTABLE="$(python -c 'import sys; print(sys.executable)')" \
  -DSVX_SIMULATOR_INCLUDE_DIR="$SVX_SIMULATOR_INCLUDE_DIR" \
  -DSVX_REQUIRE_DIRECT_VPI=ON
cmake --build .tmp/release-build -j2
cmake -S . -B .tmp/release-sanitizer \
  -DPython3_EXECUTABLE="$(python -c 'import sys; print(sys.executable)')" \
  -DSVX_SIMULATOR_INCLUDE_DIR="$SVX_SIMULATOR_INCLUDE_DIR" \
  -DSVX_REQUIRE_DIRECT_VPI=ON -DSVX_ENABLE_SANITIZERS=ON
cmake --build .tmp/release-sanitizer -j2
python -m build
python docs/site/build.py
```

Both native configurations must require direct VPI; a core-only stub build
cannot satisfy these release gates. An expected-failure marker is not release
acceptance. Run the maintained simulator regression, generated examples and the
supported Ref matrix; run the sanitizer runtime where the toolchain supports it.
For the UVMX incubator, verify original SV tests and Python tests through ordinary
`run_test()`, including a Python-only added test with unchanged compiled SV.

Inspect the wheel and source archive, test a clean installation, and check that
no local build products are packaged. Document validation must include links and
site rendering. Record the exact source and dependency revisions, tool inputs,
results and untested limitations. Prior passing results cannot qualify changed
runtime sources without relevant reruns.

## Release Inputs

- Reviewed `CHANGELOG.md` and Apache-2.0 `LICENSE`.
- Matching Python, native and SV product versions and public dependency APIs.
- Qualification of the exact dependency and SVX artifacts being distributed.
- Clean committed release inputs after verification.
- A release tag and package publication only when explicitly requested.
